"""The default PubMed search query.

This is the same query the original script used. Write your own query in a text file
and pass it with ``--query-file`` to override it. Use standard PubMed search syntax, the
same as you would type into https://pubmed.ncbi.nlm.nih.gov/. The date range is added
separately from ``--start`` / ``--end``, so leave it out of the query.
"""

from __future__ import annotations

from pathlib import Path

DEFAULT_QUERY = (
    '("Ciliogenesis"[MeSH Terms] OR Ciliogen*[Title/Abstract])'
    ' AND ("assembl*"[Title/Abstract] OR "disassembl*"[Title/Abstract]'
    ' OR "biogenes*"[Title/Abstract] OR "axonem*"[Title/Abstract] OR "IFT"[Title/Abstract])'
    ' AND ("required for"[Title/Abstract] OR "essential for"[Title/Abstract]'
    ' OR "loss of"[Title/Abstract] OR "knockout"[Title/Abstract]'
    ' OR "proteom*"[Title/Abstract] OR "interactom*"[Title/Abstract])'
    ' NOT ("review"[Publication Type] OR "case report"[Title/Abstract]'
    ' OR "Published Erratum"[Publication Type])'
)


def load_query(path: str | Path | None) -> str:
    """Return the query in *path*, or the default query when *path* is None.

    Lines starting with ``#`` are comments, and the remaining lines are joined
    with spaces, so a long query can be split across several lines.
    """
    if path is None:
        return DEFAULT_QUERY
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    query = " ".join(line.strip() for line in lines if line.strip() and not line.strip().startswith("#"))
    if not query:
        raise ValueError(f"Query file {path} is empty")
    return query
