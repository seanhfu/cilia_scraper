"""A small client for the NCBI E-utilities API (esearch + efetch).

API documentation: https://www.ncbi.nlm.nih.gov/books/NBK25499/
"""

from __future__ import annotations

import logging
import time
from typing import Iterator

import requests

log = logging.getLogger(__name__)

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"

# esearch returns at most 10,000 IDs for PubMed. Narrow the date range to get more.
ESEARCH_MAX = 10_000
# NCBI suggests fetching about 200 records per efetch request.
EFETCH_BATCH = 200


class PubMedError(RuntimeError):
    pass


class PubMedClient:
    """Search PubMed and download records as XML.

    NCBI allows 3 requests per second without an API key and 10 with one.
    Get a free key at https://account.ncbi.nlm.nih.gov/settings/ .
    """

    def __init__(
        self,
        api_key: str | None = None,
        email: str | None = None,
        tool: str = "cilia_scraper",
        session: requests.Session | None = None,
        max_retries: int = 4,
        timeout: float = 60,
    ):
        self.api_key = api_key or None
        self.email = email or None
        self.tool = tool
        self.session = session or requests.Session()
        self.max_retries = max_retries
        self.timeout = timeout
        self._min_interval = 0.11 if self.api_key else 0.34
        self._last_request = 0.0

    def _params(self, **extra) -> dict:
        params = {"db": "pubmed", "tool": self.tool, **extra}
        if self.api_key:
            params["api_key"] = self.api_key
        if self.email:
            params["email"] = self.email
        return params

    def _request(self, endpoint: str, data: dict) -> requests.Response:
        url = EUTILS_BASE + endpoint
        for attempt in range(self.max_retries + 1):
            wait = self._min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            try:
                # POST is used so long ID lists don't overflow the URL length limit.
                resp = self.session.post(url, data=data, timeout=self.timeout)
            except requests.RequestException as exc:
                error = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code == 200:
                    return resp
                error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code not in (429, 500, 502, 503, 504):
                    raise PubMedError(f"{endpoint} failed with {error}")
            if attempt < self.max_retries:
                backoff = 2**attempt
                log.warning("%s failed (%s); retrying in %ss", endpoint, error, backoff)
                time.sleep(backoff)
        raise PubMedError(f"{endpoint} failed after {self.max_retries + 1} attempts: {error}")

    def search(self, query: str, start: str, end: str, max_results: int | None = None) -> list[str]:
        """Return the PMIDs matching *query* published between *start* and *end* (YYYY/MM/DD)."""
        retmax = min(max_results or ESEARCH_MAX, ESEARCH_MAX)
        resp = self._request(
            "esearch.fcgi",
            self._params(
                term=query,
                datetype="pdat",
                mindate=start,
                maxdate=end,
                retmax=retmax,
                retmode="json",
            ),
        )
        try:
            result = resp.json()["esearchresult"]
        except (ValueError, KeyError) as exc:
            raise PubMedError(f"Unexpected esearch response: {resp.text[:300]}") from exc
        if "ERROR" in result:
            raise PubMedError(f"PubMed rejected the query: {result['ERROR']}")
        total = int(result.get("count", 0))
        ids = list(dict.fromkeys(result.get("idlist", [])))
        if total > len(ids) and max_results is None:
            log.warning(
                "The query matched %d articles but PubMed only returns the first %d. "
                "Split the date range into smaller pieces to get them all.",
                total,
                len(ids),
            )
        return ids

    def fetch(self, pmids: list[str], batch_size: int = EFETCH_BATCH) -> Iterator[str]:
        """Yield the PubMed XML for *pmids*, one string per batch."""
        for i in range(0, len(pmids), batch_size):
            batch = pmids[i : i + batch_size]
            log.info("Fetching records %d-%d of %d", i + 1, i + len(batch), len(pmids))
            resp = self._request("efetch.fcgi", self._params(id=",".join(batch), retmode="xml"))
            yield resp.text
