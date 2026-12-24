#!/usr/bin/env python3
"""From the answers of the search engines to one list of papers.

Shared by the parallel and the single search, so that both read an answer the
same way and order it the same way.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._search_thresholds import in_years, year_bounds
from scitex_scholar.pipelines._title_match import rank_by_title

__all__ = ["paper_from_result", "rank_papers", "read_answer"]


def paper_from_result(result: Dict[str, Any], engine_name: str) -> Paper:
    """One standardized result dict (see ``BaseSearchEngine``) as a Paper."""
    paper = Paper()
    meta = paper.metadata
    ids = result.get("id") or {}
    basic = result.get("basic") or {}
    publication = result.get("publication") or {}
    metrics = result.get("metrics") or {}
    urls = result.get("urls") or {}

    if ids.get("doi"):
        meta.id.doi = ids["doi"]
        meta.id.doi_engines = ids.get("doi_engines") or []
    if ids.get("pmid"):
        meta.id.pmid = ids["pmid"]
    if ids.get("arxiv"):
        meta.id.arxiv_id = ids["arxiv"]

    for name in ("title", "authors", "abstract", "keywords"):
        if basic.get(name):
            setattr(meta.basic, name, basic[name])
    # Metadata engines keep the year with the title, search engines with the
    # journal.
    year = publication.get("year") or basic.get("year")
    if year:
        meta.basic.year = year
    if publication.get("journal"):
        meta.publication.journal = publication["journal"]

    if metrics.get("citation_count"):
        meta.citation_count.total = metrics["citation_count"]
    if "is_open_access" in metrics:
        meta.access.is_open_access = metrics["is_open_access"]
        meta.access.is_open_access_engines = [engine_name]

    if urls.get("pdf"):
        meta.url.pdfs = [{"url": urls["pdf"], "source": "search"}]
        if meta.access.is_open_access:
            meta.access.oa_url = urls["pdf"]
            meta.access.oa_url_engines = [engine_name]
    if urls.get("publisher"):
        meta.url.publisher = urls["publisher"]
    if urls.get("doi_url"):
        meta.url.doi = urls["doi_url"]
    return paper


def read_answer(
    results: Optional[List[Dict[str, Any]]],
    engine_name: str,
    filters: Dict[str, Any],
    undated: Optional[List[Paper]] = None,
) -> List[Paper]:
    """The papers of one engine's answer that lie in the asked years.

    An engine may know no year filter, or read it differently. Dropped here,
    so that a local corpus with nothing in range still hands over to the
    online engines. Papers left out because their year is unknown are added to
    ``undated``.
    """
    first, last = year_bounds(filters)
    papers = []
    for result in results or []:
        paper = paper_from_result(result, engine_name)
        year = paper.metadata.basic.year
        if in_years(year, first, last):
            papers.append(paper)
        elif year is None and undated is not None:
            undated.append(paper)
    return papers


def rank_papers(papers: List[Paper], query: str) -> List[Paper]:
    """``papers`` with those first whose title is what was searched for."""
    return rank_by_title(
        papers,
        query,
        title_of=lambda paper: paper.metadata.basic.title,
        citations_of=lambda paper: paper.metadata.citation_count.total,
    )


# EOF
