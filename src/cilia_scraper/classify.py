"""Keyword tagging of articles from user-editable lookup tables.

Two tables are supported, each a .csv or .xlsx file with a header row:

* **Indications** (``indication,synonym``): if *synonym* appears in an article, the
  article is tagged with *indication*. Sources are checked in order (MeSH terms,
  author keywords, title, abstract) and the first source with any match wins.
* **Research types** (``term,type``): if *term* appears in the MeSH terms or title,
  the article is tagged with *type*. Articles whose publication type is a clinical
  trial, study or case report are always tagged "Clinical Research (Publication Type)".

Matching is case-insensitive substring matching, so "cilia" also matches "ciliary".
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path

from cilia_scraper.parser import Article

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Rule:
    match: str  # text to look for
    label: str  # tag to apply when found


def _read_rows(path: Path) -> list[list[str]]:
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook

        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            return [["" if v is None else str(v).strip() for v in row] for row in wb.active.iter_rows(values_only=True)]
        finally:
            wb.close()
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [[c.strip() for c in row] for row in csv.reader(f)]


def load_rules(path: str | Path, match_col: str, label_col: str, legacy_order: tuple[int, int]) -> list[Rule]:
    """Load a lookup table.

    The header row must name *match_col* and *label_col*. For compatibility with the
    original script's spreadsheets, a file without those headers is read by position,
    using ``legacy_order`` = (match column index, label column index), with every row as data.
    """
    path = Path(path)
    rows = [r for r in _read_rows(path) if any(r)]
    if not rows:
        return []
    header = [h.lower() for h in rows[0]]
    if match_col in header and label_col in header:
        mi, li = header.index(match_col), header.index(label_col)
        rows = rows[1:]
    else:
        mi, li = legacy_order
        log.info("%s has no '%s,%s' header row; reading columns by position", path, match_col, label_col)
    rules = []
    for row in rows:
        if len(row) > max(mi, li) and row[mi] and row[li]:
            rules.append(Rule(match=row[mi], label=row[li]))
    return rules


def load_indications(path: str | Path) -> list[Rule]:
    # Original spreadsheet layout: column A = indication, column B = synonym.
    return load_rules(path, "synonym", "indication", legacy_order=(1, 0))


def load_research_types(path: str | Path) -> list[Rule]:
    # Original spreadsheet layout: column A = term, column B = type.
    return load_rules(path, "term", "type", legacy_order=(0, 1))


def _matches(rules: list[Rule], text: str, source: str) -> list[str]:
    lower = text.lower()
    return [f"{r.label} ('{r.match}' in {source})" for r in rules if r.match.lower() in lower]


def tag_indications(article: Article, rules: list[Rule]) -> str:
    sources = [
        ("MeSH Terms", "; ".join(article.mesh_terms)),
        ("Other Terms", "; ".join(article.keywords)),
        ("Title", article.title),
        ("Abstract", article.abstract),
    ]
    for name, text in sources:
        found = _matches(rules, text, name) if text else []
        if found:
            return "; ".join(dict.fromkeys(found))
    return ""


CLINICAL_PUB_TYPES = ("Clinical Trial", "Study", "Case Report")


def tag_research_type(article: Article, rules: list[Rule]) -> str:
    if any(marker in pt for pt in article.pub_types for marker in CLINICAL_PUB_TYPES):
        return "Clinical Research (Publication Type)"
    found = _matches(rules, "; ".join(article.mesh_terms), "MeSH Terms") + _matches(rules, article.title, "Title")
    return "; ".join(dict.fromkeys(found))
