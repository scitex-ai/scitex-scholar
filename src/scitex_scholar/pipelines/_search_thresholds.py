#!/usr/bin/env python3
"""Shared post-search threshold filters (old-direct unification slice 2).

Both search pipelines trim merged results by year / citation / impact-factor
bounds here, so parallel and single mode honor the same range filters --
old-direct's Filters section applies server-side whatever the mode. A paper
missing the year fails BOTH year bounds (an undated paper must not pass a
year gate either way); missing citations/impact factor read as 0, so they
fail lower bounds and pass upper bounds >= 0.

A year bound goes by several names in this package (:data:`YEAR_NAMES`). Read
it with :func:`year_bounds` only: ``year_start`` was handed to the engines and
never held against their answers, because this module knew ``min_year`` alone.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

import scitex_logging as logging

from scitex_scholar.core import Paper

logger = logging.getLogger(__name__)


#: Every name a year bound has in this package. They all mean "from this year
#: on" and "up to this year", both included.
YEAR_NAMES = (
    ("year_min", "year_start", "year_from", "min_year"),
    ("year_max", "year_end", "year_to", "max_year"),
)


def year_bounds(
    filters: Optional[Dict[str, Any]],
) -> Tuple[Optional[int], Optional[int]]:
    """First and last year of ``filters``; None where there is no bound.

    When one bound is given under two names, the stricter one counts. A value
    that is no year raises ValueError: a bound is never dropped silently.
    """
    given: List[List[int]] = []
    for names in YEAR_NAMES:
        years = []
        for name in names:
            value = (filters or {}).get(name)
            if value is None or value == "":
                continue
            try:
                years.append(int(value))
            except (TypeError, ValueError):
                raise ValueError(f"{name} must be a year, not {value!r}") from None
        given.append(years)
    return max(given[0], default=None), min(given[1], default=None)


def in_years(year: Any, first: Optional[int], last: Optional[int]) -> bool:
    """Whether ``year`` lies in the bounds. An unknown year meets no bound."""
    if first is None and last is None:
        return True
    try:
        year = int(year)
    except (TypeError, ValueError):
        return False
    return (first is None or year >= first) and (last is None or year <= last)


#: Words a title, author or journal must have or must not have.
TEXT_FILTERS = tuple(
    f"{field}_{kind}"
    for field in ("title", "author", "journal")
    for kind in ("includes", "excludes")
)


def engine_filters(filters: Dict[str, Any]) -> Dict[str, Any]:
    """The part of ``filters`` that engines understand, under their names."""
    first, last = year_bounds(filters)
    words = ("negative_keywords", *TEXT_FILTERS)
    return {
        "year_start": first,
        "year_end": last,
        "open_access": filters.get("open_access"),
        **{name: filters[name] for name in words if filters.get(name)},
    }


def matches_words(paper: Paper, filters: Dict[str, Any]) -> bool:
    """Whether ``paper`` has the wanted words and none of the unwanted ones.

    Title, author and journal words are looked for in their field, excluded
    keywords in title and abstract. Case does not matter; part of a word is
    enough.
    """
    basic = paper.metadata.basic
    fields = {
        "title": basic.title or "",
        "author": " ".join(str(author) for author in basic.authors or []),
        "journal": paper.metadata.publication.journal or "",
    }

    def has(text: str, word: Any) -> bool:
        return str(word).casefold() in text.casefold()

    body = f"{basic.title or ''} {basic.abstract or ''}"
    if any(has(body, word) for word in filters.get("negative_keywords") or []):
        return False
    return all(
        all(has(text, word) for word in filters.get(f"{field}_includes") or [])
        and not any(has(text, word) for word in filters.get(f"{field}_excludes") or [])
        for field, text in fields.items()
    )


def _identity(paper: Paper) -> str:
    title = (paper.metadata.basic.title or "").strip().casefold()
    return title or (paper.metadata.id.doi or "").casefold()


def left_out_report(
    undated: Iterable[Paper], shown: Iterable[Paper], filters: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """How many papers a year bound left out because their year is unknown.

    None without a year bound. ``undated`` are the papers dropped from the
    answers of the sources; one that another source knew with its year is
    among ``shown`` and not counted.
    """
    if year_bounds(filters) == (None, None):
        return None
    wanted = {_identity(p) for p in undated if matches_words(p, filters)}
    count = len(wanted - {_identity(p) for p in shown})
    noun, were = ("paper", "was") if count == 1 else ("papers", "were")
    return {
        "year_unknown": count,
        "message": (
            f"{count} {noun} whose year is unknown {were} left out, "
            "because a year limit was given."
            if count
            else ""
        ),
    }


def merge_filters(
    parsed: Dict[str, Any], given: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """Filters from the query text, replaced by the ones ``given`` explicitly.

    A given year bound also replaces a parsed one that has another name.
    Title, author and journal words of both are all kept.
    """
    given = {key: value for key, value in (given or {}).items() if value is not None}
    replaced = {
        name for names in YEAR_NAMES if given.keys() & set(names) for name in names
    }
    words = {
        name: [*parsed.get(name, []), *given[name]]
        for name in TEXT_FILTERS
        if name in given
    }
    return {
        **{key: value for key, value in parsed.items() if key not in replaced},
        **given,
        **words,
    }


def apply_threshold_filters(papers: List[Paper], filters: Dict[str, Any]) -> List[Paper]:
    """Trim papers to the year, citation and impact-factor bounds, and to
    the wanted title, author and journal words.

    Args:
        papers: Merged, deduplicated papers.
        filters: Threshold bounds; absent keys mean unbounded on that side.

    Returns:
        Filtered list of papers.
    """
    first, last = year_bounds(filters)
    filtered_papers = []
    filter_stats = {
        "words": 0,
        "min_year": 0,
        "max_year": 0,
        "min_citations": 0,
        "max_citations": 0,
        "min_impact_factor": 0,
        "max_impact_factor": 0,
    }

    for paper in papers:
        if not matches_words(paper, filters):
            filter_stats["words"] += 1
            continue

        # Check year range
        year = paper.metadata.basic.year if hasattr(paper.metadata, "basic") else None
        if first is not None and not in_years(year, first, None):
            filter_stats["min_year"] += 1
            continue
        if last is not None and not in_years(year, None, last):
            filter_stats["max_year"] += 1
            continue

        # Check minimum citations
        if "min_citations" in filters:
            try:
                min_citations = int(filters["min_citations"])
                citations = 0
                if hasattr(paper.metadata, "citation_count"):
                    citations = paper.metadata.citation_count.total or 0
                if citations < min_citations:
                    filter_stats["min_citations"] += 1
                    continue
            except (ValueError, AttributeError):
                pass

        # Check maximum citations
        if "max_citations" in filters:
            try:
                max_citations = int(filters["max_citations"])
                citations = None
                if hasattr(paper.metadata, "citation_count"):
                    citations = paper.metadata.citation_count.total
                if citations is not None and citations > max_citations:
                    filter_stats["max_citations"] += 1
                    continue
            except (ValueError, AttributeError):
                pass

        # Check minimum impact factor
        if "min_impact_factor" in filters:
            try:
                min_if = float(filters["min_impact_factor"])
                impact_factor = 0.0
                if (
                    hasattr(paper.metadata, "publication")
                    and paper.metadata.publication.impact_factor
                ):
                    impact_factor = paper.metadata.publication.impact_factor or 0.0
                if impact_factor < min_if:
                    filter_stats["min_impact_factor"] += 1
                    continue
            except (ValueError, AttributeError):
                pass

        # Check maximum impact factor (a missing factor reads as 0.0, same
        # convention as the minimum bound, so it passes any max >= 0).
        if "max_impact_factor" in filters:
            try:
                max_if = float(filters["max_impact_factor"])
                impact_factor = 0.0
                if (
                    hasattr(paper.metadata, "publication")
                    and paper.metadata.publication.impact_factor
                ):
                    impact_factor = paper.metadata.publication.impact_factor or 0.0
                if impact_factor > max_if:
                    filter_stats["max_impact_factor"] += 1
                    continue
            except (ValueError, AttributeError):
                pass

        # Paper passed all filters
        filtered_papers.append(paper)

    # Log filter statistics
    total_filtered = sum(filter_stats.values())
    if total_filtered > 0:
        filter_msgs = [
            f"{count} by {name}"
            for name, count in filter_stats.items()
            if count > 0
        ]
        logger.info(
            f"Threshold filters: filtered {total_filtered} papers ({', '.join(filter_msgs)}), "
            f"{len(filtered_papers)} remain"
        )

    return filtered_papers


# EOF
