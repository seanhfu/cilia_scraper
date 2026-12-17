"""Optional LLM annotations: a short summary, the gene/protein studied, and its effect on primary cilia.

Uses the OpenAI API. Set ``OPENAI_API_KEY`` (in the environment or a ``.env`` file),
and optionally ``OPENAI_MODEL``. To change what is asked, edit ``SYSTEM_PROMPT`` and
``FIELDS`` below; each key in ``FIELDS`` becomes a column in the spreadsheet.
"""

from __future__ import annotations

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable

from cilia_scraper.parser import Article

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gpt-4o-mini"
MAX_INPUT_CHARS = 4000

# Spreadsheet column header -> instruction given to the model.
FIELDS = {
    "Summary": "Summarize the article in about 3 sentences.",
    "Gene/Protein": (
        "The name of the gene and/or protein that was found to affect primary cilia. "
        "State only the gene and/or protein and nothing else. "
        'If no gene or protein was found, write "No Gene or Protein Was Found".'
    ),
    "Effect on Primary Cilia": (
        "What was the effect of the gene/protein on primary cilia? Be concise. "
        'If no gene/protein or no effect was identified, write "N/A".'
    ),
}

SYSTEM_PROMPT = (
    "You are a biomedical research assistant reading PubMed abstracts about primary cilia. "
    "Answer only from the text provided. Respond with a JSON object with exactly these keys:\n"
    + "\n".join(f'- "{key}": {instruction}' for key, instruction in FIELDS.items())
)

NO_ABSTRACT = "No abstract available"


class Annotator:
    def __init__(self, model: str | None = None, api_key: str | None = None, client=None):
        self.model = model or os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL
        if client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:  # pragma: no cover
                raise RuntimeError("The 'openai' package is required for LLM annotations: pip install openai") from exc
            key = api_key or os.environ.get("OPENAI_API_KEY")
            if not key:
                raise RuntimeError(
                    "OPENAI_API_KEY is not set. Add it to a .env file (see .env.example) "
                    "or run with --no-llm to skip the AI-generated columns."
                )
            client = OpenAI(api_key=key)
        self.client = client

    def annotate(self, article: Article) -> dict[str, str]:
        if not article.abstract:
            return {key: NO_ABSTRACT for key in FIELDS}
        text = f"Title: {article.title}\n\nAbstract: {article.abstract}"[:MAX_INPUT_CHARS]
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": text},
                ],
            )
            data = json.loads(resp.choices[0].message.content or "{}")
        except Exception as exc:  # one bad request shouldn't lose the whole run
            log.warning("LLM annotation failed for PMID %s: %s", article.pmid, exc)
            return {key: f"ERROR: {exc}"[:500] for key in FIELDS}
        return {key: str(data.get(key, "")).strip() for key in FIELDS}

    def annotate_all(
        self,
        articles: Iterable[Article],
        workers: int = 4,
        progress: Callable[[int, int], None] | None = None,
    ) -> dict[str, dict[str, str]]:
        """Annotate articles in parallel. Returns {pmid: {column: value}}."""
        articles = list(articles)
        results: dict[str, dict[str, str]] = {}
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            for done, (article, result) in enumerate(zip(articles, pool.map(self.annotate, articles)), start=1):
                results[article.pmid] = result
                if progress:
                    progress(done, len(articles))
        return results
