#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_scholar/_operations.py

"""The Python API behind the scholar REST/MCP operations (:mod:`._rest`).

Two request-sized operations over the package's existing machinery, with no
search or enrichment logic of their own:

- :func:`papers_list` -- one page of :class:`ScholarSearchEngine` results
  (the same tiered, de-duplicated search the CLI and GUI use);
- :func:`bibtex_entries_enrich` -- BibTeX text in, enriched BibTeX text out,
  through :meth:`Scholar.enrich_papers_async` (metadata only: no browser, no
  PDF download, nothing written to the library).

Both are bounded so a web host can answer them inside one request: a wall
deadline, a page window, and an input size/entry cap. They run their async
work on a private event loop in a worker thread, so they are callable from
sync code and from inside a running loop alike.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
from typing import Any, Callable, Dict, List, Optional

#: The deepest result a search page may reach (offset + limit).
MAX_SEARCH_WINDOW = 200
#: Default wall deadline of one search, in seconds.
SEARCH_TIMEOUT_SECONDS = 25.0
#: Largest BibTeX text one enrichment accepts.
MAX_BIBTEX_BYTES = 200_000
#: Most entries one enrichment accepts.
MAX_BIBTEX_ENTRIES = 50
#: Default wall deadline of one enrichment, in seconds.
ENRICH_TIMEOUT_SECONDS = 30.0
#: Entries looked up at the same time during one enrichment.
ENRICH_CONCURRENCY = 4

# An entry header at the start of a line: ``@article{`` / ``@book(``.
_ENTRY_HEADER = re.compile(r"^[ \t]*@([A-Za-z]+)[ \t]*[{(]", re.MULTILINE)
# BibTeX commands that are not bibliography entries.
_NON_ENTRIES = frozenset({"comment", "string", "preamble"})


class ScholarInputError(ValueError):
    """A request the operation refuses before doing any work.

    ``status`` is the HTTP status a host answers with; ``code`` the machine
    code (``scholar.<reason>``).
    """

    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


class ScholarTimeout(TimeoutError):
    """The search did not finish inside its deadline."""


def _run_bounded(make_coro: Callable[[], Any], timeout: float):
    """Run ``make_coro()`` on a private loop in a daemon thread; wait ``timeout``.

    Returns ``(finished, result)``. The result is handed over as soon as the
    coroutine returns, not when the loop has shut down: closing the loop
    waits for executor threads that a timed-out engine call may still hold.
    When the deadline passes, the thread is left to wind down on its own
    (every engine call has its own timeout) and ``finished`` is False.
    """
    box: Dict[str, Any] = {}
    ready = threading.Event()

    async def runner():
        try:
            box["result"] = await make_coro()
        finally:
            ready.set()

    def target():
        try:
            asyncio.run(runner())
        except BaseException as exc:  # handed back to the caller below
            box.setdefault("error", exc)
            ready.set()

    worker = threading.Thread(target=target, name="scitex-scholar-op", daemon=True)
    worker.start()
    if not ready.wait(max(0.0, float(timeout))):
        return False, None
    if "error" in box and "result" not in box:
        raise box["error"]
    return True, box.get("result")


def _json_safe(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


# --- papers ------------------------------------------------------------------


def papers_list(
    q: str,
    *,
    sources: Optional[str] = None,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    limit: int = 20,
    offset: int = 0,
    timeout: float = SEARCH_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """One page of scholarly papers matching ``q``.

    Args:
        q: Search query (the search engine's query syntax).
        sources: Comma-separated source names (``pubmed,arxiv,crossref,
            openalex,semantic``...); ``None`` keeps the tiered default.
        year_min / year_max: Publication-year bounds.
        limit / offset: The page window; ``offset + limit`` is capped at
            :data:`MAX_SEARCH_WINDOW`.
        timeout: Wall deadline in seconds.

    Returns:
        ``{"results": [paper dict, ...], "has_more": bool, "metadata": {...}}``;
        ``metadata["left_out"]`` counts the papers a year bound left out
        because their year is unknown;
        each paper carries title, authors, year, journal, doi, pmid,
        arxiv_id, abstract, citation_count, is_open_access, external_url and
        the engines that found it.

    Raises:
        ScholarInputError: blank query or a window past the cap.
        ScholarTimeout: the search did not finish within ``timeout``.
    """
    query = (q or "").strip()
    if not query:
        raise ScholarInputError(400, "scholar.invalid_query", "q must not be blank")
    if year_min is not None and year_max is not None and year_min > year_max:
        raise ScholarInputError(
            400, "scholar.invalid_query", "year_min must not exceed year_max"
        )
    offset, limit = max(0, int(offset)), max(1, int(limit))
    if offset >= MAX_SEARCH_WINDOW:
        raise ScholarInputError(
            400,
            "scholar.window_exceeded",
            f"a search reaches at most {MAX_SEARCH_WINDOW} results; narrow the query",
        )
    want = min(offset + limit + 1, MAX_SEARCH_WINDOW + 1)

    filters: Dict[str, Any] = {}
    if year_min is not None:
        filters["year_start"] = int(year_min)
    if year_max is not None:
        filters["year_end"] = int(year_max)

    def make():
        from .search_engines.ScholarSearchEngine import ScholarSearchEngine

        engine = ScholarSearchEngine(default_mode="parallel")
        # A slow or throttled source is dropped (its results only) well
        # before the deadline, so the sources that answered still count.
        engine.parallel_pipeline.timeout_per_engine = max(
            1.0, min(engine.parallel_pipeline.timeout_per_engine, timeout * 0.6)
        )
        return engine.search(
            query, filters=filters or None, max_results=want, sources=sources
        )

    finished, found = _run_bounded(make, timeout)
    if not finished:
        raise ScholarTimeout(f"the search did not finish within {timeout:g} s")
    results = list((found or {}).get("results") or [])
    end = min(offset + limit, MAX_SEARCH_WINDOW)
    page = results[offset:end]
    metadata = (found or {}).get("metadata") or {}
    return {
        "results": _json_safe(page),
        "has_more": len(results) > end and end < MAX_SEARCH_WINDOW,
        "metadata": _json_safe(
            {
                k: metadata.get(k)
                for k in (
                    "engines_used",
                    "source_tier",
                    "search_time",
                    "left_out",
                    "title_lookup",
                    "not_waited_for",
                    "literature_reach",
                )
                if k in metadata
            }
        ),
    }


# --- BibTeX enrichment ---------------------------------------------------------


def _entry_headers(text: str) -> List[re.Match]:
    return [
        m
        for m in _ENTRY_HEADER.finditer(text)
        if m.group(1).lower() not in _NON_ENTRIES
    ]


def bibtex_entries_enrich(
    bibtex: str, *, timeout: float = ENRICH_TIMEOUT_SECONDS
) -> Dict[str, Any]:
    """Enrich BibTeX text with metadata (DOI, abstract, citation count ...).

    Each entry is looked up by title/year/first author through the same
    metadata engines and merge rules as ``scitex-scholar bibtex enrich``
    (:meth:`Scholar.enrich_papers_async`); fields the input already has are
    kept. Cite keys are preserved. Nothing is written to the library, no
    browser is started and no PDF is downloaded.

    Args:
        bibtex: BibTeX source text (at most :data:`MAX_BIBTEX_BYTES` bytes and
            :data:`MAX_BIBTEX_ENTRIES` entries). Never treated as a path.
        timeout: Wall deadline in seconds; entries not finished by then come
            back as they were and are counted in ``timed_out``.

    Returns:
        A dict with ``bibtex`` (the enriched text), ``entries`` (entries
        read and written back), ``enriched`` (of them, changed by the
        lookup), ``timed_out`` (left as given at the deadline) and
        ``skipped`` (input entries that could not be read; an entry needs a
        title).

    Raises:
        ScholarInputError: not BibTeX, too large, or too many entries.
    """
    text = bibtex if isinstance(bibtex, str) else ""
    if len(text.encode("utf-8")) > MAX_BIBTEX_BYTES:
        raise ScholarInputError(
            413,
            "scholar.bibtex_too_large",
            f"the BibTeX text exceeds {MAX_BIBTEX_BYTES} bytes",
        )
    headers = _entry_headers(text)
    if not headers:
        raise ScholarInputError(
            400, "scholar.invalid_bibtex", "no BibTeX entry (@type{key, ...}) found"
        )
    if len(headers) > MAX_BIBTEX_ENTRIES:
        raise ScholarInputError(
            413,
            "scholar.too_many_entries",
            f"at most {MAX_BIBTEX_ENTRIES} entries per call ({len(headers)} given)",
        )
    # Start at the first entry, so the loader always reads it as text, never
    # as a file path; what precedes the first entry is ignored by BibTeX.
    first = text.index("@", headers[0].start())
    source = text[first:]

    from .core.Papers import Papers
    from .core.Scholar import Scholar

    scholar = Scholar()
    papers = list(scholar.load_bibtex(source))

    def render(paper) -> str:
        return scholar.save_papers_as_bibtex(Papers([paper], project=scholar.project))

    done: Dict[int, Any] = {}

    async def enrich_all():
        gate = asyncio.Semaphore(ENRICH_CONCURRENCY)

        async def one(index, paper):
            async with gate:
                result = await scholar.enrich_papers_async(
                    Papers([paper], project=scholar.project)
                )
                done[index] = list(result)[0]

        await asyncio.gather(
            *(one(i, p) for i, p in enumerate(papers)), return_exceptions=True
        )

    if papers and timeout > 0:
        _run_bounded(enrich_all, timeout)
    finished = dict(done)  # a snapshot: late lookups no longer count

    out, changed = [], 0
    for index, paper in enumerate(papers):
        enriched = finished.get(index, paper)
        if index in finished and render(enriched) != render(paper):
            changed += 1
        out.append(enriched)
    return {
        "bibtex": scholar.save_papers_as_bibtex(Papers(out, project=scholar.project)),
        "entries": len(papers),
        "enriched": changed,
        "timed_out": len(papers) - len(finished),
        "skipped": len(headers) - len(papers),
    }


__all__ = [
    "ENRICH_TIMEOUT_SECONDS",
    "MAX_BIBTEX_BYTES",
    "MAX_BIBTEX_ENTRIES",
    "MAX_SEARCH_WINDOW",
    "SEARCH_TIMEOUT_SECONDS",
    "ScholarInputError",
    "ScholarTimeout",
    "bibtex_entries_enrich",
    "papers_list",
]

# EOF
