"""Write articles to a formatted Excel workbook with three sheets:

* **One-to-one data** - one row per article
* **Authors** - one row per author per affiliation
* **MeSH Terms** - one row per article per MeSH term
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import xlsxwriter

from cilia_scraper.parser import Article, affiliation_emails

# Excel refuses cells longer than this.
MAX_CELL = 32_767

# (header, column width, value getter, style). Style is "link", "wrap" or "top".
Column = tuple[str, int, Callable[[Article], str], str]

ARTICLE_COLUMNS: list[Column] = [
    ("PubMed ID", 10, lambda a: a.pmid, "pmid"),
    ("DOI Link", 12, lambda a: a.doi_url, "link"),
    ("PMC Link", 12, lambda a: a.pmc_url, "link"),
    ("Article Title", 40, lambda a: a.title, "wrap"),
    ("Author List", 30, lambda a: a.author_list, "wrap"),
    ("First / Last Author", 29, lambda a: a.first_last_author, "wrap"),
    ("Corresponding Author(s)", 20, lambda a: a.corresponding_authors, "wrap"),
    ("Article Reference", 20, lambda a: a.reference, "wrap"),
    ("Potential Indications", 22, lambda a: "", "top"),  # filled from tags
    ("Potential R/T Types", 20, lambda a: "", "top"),  # filled from tags
    ("Publication Date", 17, lambda a: a.pub_date, "top"),
    ("Publication Type", 17, lambda a: "; ".join(a.pub_types), "top"),
    ("Publication Status", 19, lambda a: a.status, "top"),
    ("Clinical Trial ID(s)", 19, lambda a: "; ".join(a.trial_ids), "top"),
    ("Grant(s)", 15, lambda a: "; ".join(a.grants), "top"),
    ("Conflicts of Interest", 22, lambda a: a.coi, "top"),
    ("Abstract", 10, lambda a: a.abstract, "top"),
    ("Website Page", 15, lambda a: "", "top"),
    ("Consolidated Web Info", 40, lambda a: a.citation, "citation"),
    ("Pubmed Link", 34, lambda a: a.pubmed_url, "top"),
]


def write_workbook(
    path: str | Path,
    articles: list[Article],
    indications: dict[str, str] | None = None,
    research_types: dict[str, str] | None = None,
    llm_results: dict[str, dict[str, str]] | None = None,
) -> Path:
    """Write *articles* to *path*. The dict arguments map PMID -> extra column values."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    indications = indications or {}
    research_types = research_types or {}
    llm_results = llm_results or {}
    llm_columns = list(dict.fromkeys(k for r in llm_results.values() for k in r))

    wb = xlsxwriter.Workbook(str(path), {"strings_to_urls": False})
    try:
        base = {"font_name": "Arial", "font_size": 10, "valign": "top"}
        fmt = {
            "header": wb.add_format({**base, "font_color": "blue", "bold": True}),
            "top": wb.add_format(base),
            "wrap": wb.add_format({**base, "text_wrap": True}),
            "link": wb.add_format({**base, "font_color": "blue", "underline": True}),
            "citation": wb.add_format({"font_name": "Helvetica", "font_size": 12, "valign": "top"}),
        }

        def cell(ws, row, col, value, style):
            value = (value or "")[:MAX_CELL]
            if style == "pmid":
                ws.write_url(row, col, f"https://pubmed.ncbi.nlm.nih.gov/{value}/", fmt["top"], string=value)
            elif style == "link" and value.startswith("http"):
                # Show a short label (the DOI or PMC ID) rather than the whole URL.
                url = value.rstrip("/")
                label = url.split("/", 3)[-1] if "doi.org" in url else url.rsplit("/", 1)[-1]
                ws.write_url(row, col, value, fmt["link"], string=label)
            else:
                ws.write_string(row, col, value, fmt["link" if style == "link" else style])

        # Sheet 1: one row per article
        ws = wb.add_worksheet("One-to-one data")
        headers = [c[0] for c in ARTICLE_COLUMNS] + llm_columns
        for col, header in enumerate(headers):
            ws.write_string(0, col, header, fmt["header"])
        for col, (_, width, _, _) in enumerate(ARTICLE_COLUMNS):
            ws.set_column(col, col, width)
        if llm_columns:
            ws.set_column(len(ARTICLE_COLUMNS), len(headers) - 1, 34)
        ws.freeze_panes(1, 4)
        for row, art in enumerate(articles, start=1):
            for col, (header, _, getter, style) in enumerate(ARTICLE_COLUMNS):
                value = getter(art)
                if header == "Potential Indications":
                    value = indications.get(art.pmid, "")
                elif header == "Potential R/T Types":
                    value = research_types.get(art.pmid, "")
                cell(ws, row, col, value, style)
            for offset, key in enumerate(llm_columns):
                value = llm_results.get(art.pmid, {}).get(key, "")
                cell(ws, row, len(ARTICLE_COLUMNS) + offset, value, "wrap")
        if articles:
            ws.autofilter(0, 0, len(articles), len(headers) - 1)

        # Sheet 2: one row per author per affiliation
        ws = wb.add_worksheet("Authors")
        author_columns = [
            ("PubMed ID", 10),
            ("Author Name", 30),
            ("Author Affiliation", 80),
            ("Author Email", 40),
            ("ORCID_ID URL", 31),
        ]
        for col, (header, width) in enumerate(author_columns):
            ws.write_string(0, col, header, fmt["header"])
            ws.set_column(col, col, width)
        ws.freeze_panes(1, 0)
        row = 1
        for art in articles:
            for author in art.authors:
                for aff in author.affiliations or [""]:
                    cell(ws, row, 0, art.pmid, "top")
                    cell(ws, row, 1, author.full_name, "top")
                    cell(ws, row, 2, aff, "wrap")
                    cell(ws, row, 3, ";".join(affiliation_emails(aff)), "top")
                    cell(ws, row, 4, author.orcid, "link")
                    row += 1

        # Sheet 3: one row per MeSH term
        ws = wb.add_worksheet("MeSH Terms")
        for col, (header, width) in enumerate([("PubMed ID", 10), ("MeSH Term", 50)]):
            ws.write_string(0, col, header, fmt["header"])
            ws.set_column(col, col, width)
        ws.freeze_panes(1, 0)
        row = 1
        for art in articles:
            for term in art.mesh_terms:
                cell(ws, row, 0, art.pmid, "top")
                cell(ws, row, 1, term, "top")
                row += 1
    finally:
        wb.close()
    return path
