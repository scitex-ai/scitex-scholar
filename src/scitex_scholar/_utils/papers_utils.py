#!/usr/bin/env python3
"""Papers collection utilities — dict / DataFrame / BibTeX conversion.

These are module-level helpers for turning a ``Papers`` collection into
other formats. Historically they were referenced from multiple sites
(``core/Papers.py``, ``cli/handlers/project_handler.py``) but the module
did not exist, leading to ``ImportError`` at runtime on deprecated code
paths. This file fills that gap.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = [
    "filter_papers_advanced",
    "papers_statistics",
    "papers_to_bibtex",
    "papers_to_dataframe",
    "papers_to_dict",
    "sort_papers_multi",
]

#: Short field name -> where the value sits in a ``Paper``.
_FIELD_PATHS = {
    "title": ("metadata", "basic", "title"),
    "authors": ("metadata", "basic", "authors"),
    "year": ("metadata", "basic", "year"),
    "abstract": ("metadata", "basic", "abstract"),
    "keywords": ("metadata", "basic", "keywords"),
    "doi": ("metadata", "id", "doi"),
    "journal": ("metadata", "publication", "journal"),
    "publisher": ("metadata", "publication", "publisher"),
    "impact_factor": ("metadata", "publication", "impact_factor"),
    "journal_impact_factor": ("metadata", "publication", "impact_factor"),
    "citation_count": ("metadata", "citation_count", "total"),
    "pdfs": ("metadata", "url", "pdfs"),
    "created_at": ("container", "created_at"),
    "updated_at": ("container", "updated_at"),
}


def _field(paper: Any, name: str) -> Any:
    """Value of a short field name (``year``, ``citation_count``, ...)."""
    if name not in _FIELD_PATHS:
        raise ValueError(f"Unknown paper field {name!r}. Use: {', '.join(_FIELD_PATHS)}")
    value = paper
    for part in _FIELD_PATHS[name]:
        value = getattr(value, part)
    return value


def _within(value: Any, low: Any, high: Any) -> bool:
    """True inside the bounds; an unknown value never meets a bound."""
    if low is None and high is None:
        return True
    if value is None:
        return False
    return (low is None or value >= low) and (high is None or value <= high)


def _contains(value: Any, needle: Optional[str]) -> bool:
    """Case-insensitive partial match on a string or a list of strings."""
    if not needle:
        return True
    values = value if isinstance(value, list) else [value]
    return any(needle.lower() in str(item).lower() for item in values if item)


def _present(value: Any, wanted: Optional[bool]) -> bool:
    return wanted is None or bool(value) is wanted


def filter_papers_advanced(
    papers: Any,
    *,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
    has_doi: Optional[bool] = None,
    has_abstract: Optional[bool] = None,
    has_pdf: Optional[bool] = None,
    min_citations: Optional[int] = None,
    max_citations: Optional[int] = None,
    min_impact_factor: Optional[float] = None,
    max_impact_factor: Optional[float] = None,
    journal: Optional[str] = None,
    author: Optional[str] = None,
    keyword: Optional[str] = None,
    publisher: Optional[str] = None,
) -> Any:
    """Papers that meet every given criterion, as a new collection.

    A paper whose year, citation count or impact factor is unknown is left
    out as soon as a bound is given for that value.
    """

    def keep(paper: Any) -> bool:
        def get(name: str) -> Any:
            return _field(paper, name)

        return (
            _within(get("year"), year_min, year_max)
            and _within(get("citation_count"), min_citations, max_citations)
            and _within(get("impact_factor"), min_impact_factor, max_impact_factor)
            and _present(get("doi"), has_doi)
            and _present(get("abstract"), has_abstract)
            and _present(get("pdfs"), has_pdf)
            and _contains(get("journal"), journal)
            and _contains(get("authors"), author)
            and _contains(get("publisher"), publisher)
            and any(
                _contains(get(name), keyword)
                for name in ("keywords", "title", "abstract")
            )
        )

    return type(papers)([paper for paper in papers if keep(paper)])


def sort_papers_multi(papers: Any, criteria: List[Any], reverse: bool = False) -> Any:
    """Papers sorted by field names and/or functions, the first one first.

    Papers without a value come last in both directions.
    """
    ordered = list(papers)
    for criterion in reversed(criteria):
        key = (
            criterion
            if callable(criterion)
            else lambda paper, name=criterion: _field(paper, name)
        )
        known = [paper for paper in ordered if key(paper) is not None]
        unknown = [paper for paper in ordered if key(paper) is None]
        ordered = sorted(known, key=key, reverse=reverse) + unknown
    return type(papers)(ordered)


def papers_statistics(papers: Any) -> Dict[str, Any]:
    """Counts over a collection: size, coverage of key fields, year range."""
    rows = list(papers)
    years = [year for year in (_field(p, "year") for p in rows) if year is not None]
    return {
        "total": len(rows),
        "with_doi": sum(bool(_field(p, "doi")) for p in rows),
        "with_abstract": sum(bool(_field(p, "abstract")) for p in rows),
        "with_pdf": sum(bool(_field(p, "pdfs")) for p in rows),
        "year_min": min(years, default=None),
        "year_max": max(years, default=None),
    }


def _paper_flat_row(paper: Any) -> Dict[str, Any]:
    """Flatten Paper metadata into a single row dict for CSV/DataFrame."""
    d = paper.to_dict() if hasattr(paper, "to_dict") else {}
    meta = d.get("metadata", {}) if isinstance(d, dict) else {}
    basic = meta.get("basic", {}) if isinstance(meta, dict) else {}
    pub = meta.get("publication", {}) if isinstance(meta, dict) else {}
    ids = meta.get("id", {}) if isinstance(meta, dict) else {}
    authors = basic.get("authors") or []
    if isinstance(authors, list):
        authors = "; ".join(str(a) for a in authors)
    return {
        "title": basic.get("title"),
        "authors": authors,
        "year": basic.get("year"),
        "journal": pub.get("journal"),
        "doi": ids.get("doi"),
        "abstract": basic.get("abstract"),
    }


def papers_to_dict(papers: Any) -> List[Dict[str, Any]]:
    """Convert a Papers collection into a list of dicts."""
    return [p.to_dict() if hasattr(p, "to_dict") else dict(p) for p in papers]


def papers_to_dataframe(papers: Any):
    """Convert a Papers collection into a pandas DataFrame.

    Raises ``ImportError`` if pandas is not available — callers should
    catch and degrade gracefully.
    """
    import pandas as pd

    return pd.DataFrame([_paper_flat_row(p) for p in papers])


def papers_to_bibtex(papers: Any, output_path: Any = None) -> str:
    """Render a Papers collection as a BibTeX string.

    Delegates to ``scitex_scholar.storage.BibTeXHandler.papers_to_bibtex``
    so the formatting stays in sync with the canonical writer.
    """
    from scitex_scholar.storage.BibTeXHandler import BibTeXHandler

    content = BibTeXHandler().papers_to_bibtex(papers)
    if output_path is not None:
        from pathlib import Path

        Path(output_path).write_text(content, encoding="utf-8")
    return content
