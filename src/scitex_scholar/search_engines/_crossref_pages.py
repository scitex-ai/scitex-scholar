"""Page-sized access to the local Crossref corpus without a total-result cap.

The provider's total counts source matches BEFORE Scholar's post-search
threshold filters and page-local DOI/title deduplication. It is never advertised
as a count of filtered or globally deduplicated papers.
"""
from __future__ import annotations

from datetime import datetime

import scitex_logging as logging

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._engine_results import known_year
from scitex_scholar.pipelines._same_title import Namesakes, rank_papers
from scitex_scholar.pipelines._search_thresholds import (
    left_out_report,
    merge_filters,
)
from scitex_scholar._utils.text._title_match import may_be_title
from scitex_scholar.pipelines.SearchQueryParser import SearchQueryParser

from ._local_query import plain_query, titled_works

logger = logging.getLogger(__name__)


class UnsupportedPageFilter(ValueError):
    """A query requests metadata this provider cannot filter reliably."""


def search_crossref_page(query, *, offset, page_size, filters, pipeline, search=None):
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")
    if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 1000:
        raise ValueError("page_size must be between 1 and 1000")
    if search is None:
        from crossref_local import search

    started = datetime.now()
    parsed = SearchQueryParser.read(query)
    combined = merge_filters(parsed, filters)
    unsupported = {"open_access", "document_type"}.intersection(combined)
    if unsupported:
        raise UnsupportedPageFilter(
            "Paged local Crossref cannot reliably filter open-access status or document type. "
            "Use a bounded search with an appropriate additional source for these filters."
        )
    if not parsed.get("positive_keywords"):
        raise UnsupportedPageFilter("Paged local Crossref search requires a keyword as well as any filters.")
    clean_query = " ".join(parsed["positive_keywords"])
    raw = search(plain_query(clean_query), limit=page_size, offset=offset)
    works = list(raw.works)
    total = raw.total
    if isinstance(total, bool) or not isinstance(total, int) or total < 0:
        raise RuntimeError("Crossref returned an invalid source match count")
    if not works and offset < total:
        raise RuntimeError("Crossref returned an empty page before its reported total")
    # The first page starts with the paper of that title, wherever the database
    # has it: its own order knows no relevance.
    titled = []
    if offset == 0 and may_be_title(clean_query):
        try:
            titled = titled_works(
                clean_query, lambda text, limit: search(text, limit=limit).works
            )
        except Exception as exc:  # the page itself has been read
            logger.warning(f"title lookup failed for {clean_query!r}: {exc}")
    papers = []
    for work in [*titled, *works]:
        paper = Paper()
        paper.metadata.id.doi = work.doi
        paper.metadata.id.doi_engines = ["CrossRefLocal"]
        paper.metadata.basic.title = work.title
        paper.metadata.basic.authors = list(work.authors or [])
        paper.metadata.basic.abstract = work.abstract
        paper.metadata.basic.year = known_year(work.year)
        paper.metadata.publication.journal = work.journal
        paper.metadata.publication.impact_factor = getattr(work, "impact_factor", None)
        paper.metadata.citation_count.total = work.citation_count
        papers.append(paper)
    namesakes = Namesakes.of(clean_query, papers)
    papers = pipeline._deduplicate_papers(rank_papers(papers, clean_query, namesakes))
    papers = pipeline._enrich_impact_factors(papers)
    undated = [paper for paper in papers if paper.metadata.basic.year is None]
    papers = pipeline._apply_threshold_filters(papers, combined)
    results = [pipeline._paper_to_dict(paper) for paper in papers]
    if titled:
        namesakes.outside_limits(papers)
        namesakes.mark(results, clean_query)
    for result in results:
        result["source"] = "CrossRefLocal"
    next_offset = offset + len(works)
    has_more = bool(works) and next_offset < total
    return {
        "results": results,
        "metadata": {
            "query": clean_query,
            "original_query": query,
            "parsed_query": clean_query,
            "filters": combined,
            "total_results": len(results),
            "engines_used": ["CrossRefLocal"],
            "engine_counts": {"CrossRefLocal": len(results)},
            "engine_events": [{"engine": "CrossRefLocal", "status": "completed", "count": len(results)}],
            "sources_selected": ["CrossRefLocal"],
            "source_tier": "selected",
            "search_time": (datetime.now() - started).total_seconds(),
            "left_out": left_out_report(undated, papers, combined),
            "title_lookup": namesakes.as_metadata() if titled else None,
            "cached": False,
            "pagination": {
                "source": "CrossRefLocal",
                "offset": offset,
                "page_size": page_size,
                "source_returned": len(works),
                "returned": len(results),
                "total": total,
                "total_scope": "source_matches_before_filters_and_deduplication",
                "has_more": has_more,
                "next_offset": next_offset if has_more else None,
            },
        },
    }
