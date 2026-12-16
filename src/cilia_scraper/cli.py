"""Command-line entry point: ``cilia-scraper --start 2024/01/01``."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

from cilia_scraper import __version__
from cilia_scraper.classify import load_indications, load_research_types, tag_indications, tag_research_type
from cilia_scraper.excel import write_workbook
from cilia_scraper.parser import Article, parse_xml
from cilia_scraper.pubmed import PubMedClient, PubMedError
from cilia_scraper.query import load_query

log = logging.getLogger("cilia_scraper")

DEFAULT_INDICATIONS = Path("data/indications.csv")
DEFAULT_RESEARCH_TYPES = Path("data/research_types.csv")


def _date(value: str) -> str:
    for fmt in ("%Y/%m/%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y/%m/%d")
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"'{value}' is not a date in YYYY/MM/DD format")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cilia-scraper",
        description="Search PubMed for primary-cilia papers and export them to an Excel spreadsheet, "
        "optionally with AI-generated summaries.",
    )
    p.add_argument("--start", type=_date, help="earliest publication date, YYYY/MM/DD (asked for if omitted)")
    p.add_argument(
        "--end", type=_date, default=date.today().strftime("%Y/%m/%d"), help="latest publication date (default: today)"
    )
    p.add_argument(
        "-o", "--output", type=Path,
        help="output .xlsx path (default: output/Publication_data_<today>.xlsx)",
    )  # fmt: skip
    p.add_argument("--query-file", type=Path, help="text file with a custom PubMed query (see queries/)")
    p.add_argument("--max-results", type=int, help="only fetch this many articles (handy for a quick test)")
    p.add_argument("--no-llm", action="store_true", help="skip the OpenAI summary / gene / effect columns")
    p.add_argument("--model", help="OpenAI model for annotations (default: $OPENAI_MODEL or gpt-4o-mini)")
    p.add_argument("--workers", type=int, default=4, help="parallel OpenAI requests (default: 4)")
    p.add_argument(
        "--indications", type=Path, default=DEFAULT_INDICATIONS,
        help="indication synonyms table, .csv or .xlsx (default: data/indications.csv; skipped if missing)",
    )  # fmt: skip
    p.add_argument(
        "--research-types", type=Path, default=DEFAULT_RESEARCH_TYPES,
        help="MeSH term to research type table, .csv or .xlsx (default: data/research_types.csv; skipped if missing)",
    )  # fmt: skip
    p.add_argument("--save-xml", type=Path, metavar="DIR", help="also save the raw PubMed XML to this folder")
    p.add_argument("-v", "--verbose", action="store_true", help="show debug logging")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _load_table(path: Path, loader, name: str):
    if path.exists():
        rules = loader(path)
        log.info("Loaded %d %s rules from %s", len(rules), name, path)
        return rules
    log.warning("%s table %s not found; that column will be empty", name.capitalize(), path)
    return []


def run(args: argparse.Namespace, client: PubMedClient | None = None, annotator=None) -> Path:
    started = time.monotonic()
    output = args.output or Path("output") / f"Publication_data_{date.today():%Y-%m-%d}.xlsx"
    if output.suffix.lower() != ".xlsx":
        output = output.with_suffix(".xlsx")
    if output.exists():
        try:  # On Windows an open workbook is locked; fail now rather than after the slow part.
            with output.open("r+b"):
                pass
        except OSError:
            raise SystemExit(f"{output} is open in another program. Close it and run again.") from None

    query = load_query(args.query_file)
    indication_rules = _load_table(args.indications, load_indications, "indication")
    type_rules = _load_table(args.research_types, load_research_types, "research type")

    if not args.no_llm and annotator is None:
        from cilia_scraper.llm import Annotator

        annotator = Annotator(model=args.model)  # fails fast if OPENAI_API_KEY is missing

    client = client or PubMedClient(api_key=os.environ.get("NCBI_API_KEY"), email=os.environ.get("NCBI_EMAIL"))

    log.info("1/4 Searching PubMed for articles published %s to %s", args.start, args.end)
    pmids = client.search(query, args.start, args.end, max_results=args.max_results)
    log.info("    Found %d articles", len(pmids))

    log.info("2/4 Downloading records")
    articles: list[Article] = []
    if args.save_xml:
        args.save_xml.mkdir(parents=True, exist_ok=True)
    for i, xml in enumerate(client.fetch(pmids)):
        if args.save_xml:
            (args.save_xml / f"records_{i + 1:04d}.xml").write_text(xml, encoding="utf-8")
        articles.extend(parse_xml(xml))
    log.info("    Parsed %d of %d records", len(articles), len(pmids))

    indications = {a.pmid: tag_indications(a, indication_rules) for a in articles} if indication_rules else {}
    research_types = {a.pmid: tag_research_type(a, type_rules) for a in articles}

    llm_results = {}
    if annotator is not None and articles:
        log.info("3/4 Generating AI annotations with %s", getattr(annotator, "model", "LLM"))

        def progress(done, total):
            if done == total or done % 10 == 0:
                log.info("    %d/%d annotated", done, total)

        llm_results = annotator.annotate_all(articles, workers=args.workers, progress=progress)
    else:
        log.info("3/4 Skipping AI annotations")

    log.info("4/4 Writing %s", output)
    write_workbook(output, articles, indications, research_types, llm_results)
    log.info("Done in %.0fs: %d articles written to %s", time.monotonic() - started, len(articles), output)
    return output


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(message)s")
    if not args.verbose:
        for noisy in ("httpx", "openai", "urllib3"):
            logging.getLogger(noisy).setLevel(logging.WARNING)

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:  # pragma: no cover
        pass

    if args.start is None:
        if not sys.stdin.isatty():
            build_parser().error("--start is required")
        while args.start is None:
            try:
                args.start = _date(input("Start date for the search (YYYY/MM/DD): ").strip())
            except argparse.ArgumentTypeError as exc:
                print(exc)
    if args.start > args.end:
        build_parser().error(f"--start {args.start} is after --end {args.end}")

    try:
        run(args)
    except (PubMedError, RuntimeError) as exc:
        log.error("Error: %s", exc)
        return 1
    except KeyboardInterrupt:
        log.error("Interrupted")
        return 130
    return 0
