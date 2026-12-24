#!/usr/bin/env python3
"""From the answers of the search engines to one list of papers.

Shared by the parallel and the single search, so that both read an answer the
same way and order it the same way.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from scitex_scholar.core import Paper
from scitex_scholar.core.Paper import FIRST_YEAR, LAST_YEAR
from scitex_scholar.pipelines._search_thresholds import in_years, year_bounds

__all__ = ["known_year", "paper_from_result", "read_answer"]


def known_year(value: Any) -> Optional[int]:
    """The year a database gives; None for one that cannot be, such as 9999.

    One such record must not cost the answer it stands in.
    """
    try:
        year = int(value)
    except (TypeError, ValueError):
        return None
    return year if FIRST_YEAR <= year <= LAST_YEAR else None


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
        meta.id.doi_engines = ids.get("doi_engines") or [engine_name]
    if ids.get("pmid"):
        meta.id.pmid = ids["pmid"]
    if ids.get("arxiv"):
        meta.id.arxiv_id = ids["arxiv"]
        meta.id.arxiv_id_engines = [engine_name]

    for name in ("title", "authors", "abstract", "keywords"):
        if basic.get(name):
            setattr(meta.basic, name, basic[name])
    # Metadata engines keep the year with the title, search engines with the
    # journal.
    meta.basic.year = known_year(publication.get("year") or basic.get("year"))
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


# EOF
