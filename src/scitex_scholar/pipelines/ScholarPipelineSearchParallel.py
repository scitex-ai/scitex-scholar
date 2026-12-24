#!/usr/bin/env python3
# File: ./src/scitex/scholar/pipelines/ScholarPipelineSearchParallel.py

"""
ScholarPipelineSearchParallel - Parallel academic paper search across multiple engines

Functionalities:
  - Searches multiple academic databases in parallel (PubMed, CrossRef, arXiv, etc.)
  - Aggregates and deduplicates results
  - Fast parallel execution with controlled concurrency
  - Supports query-based search with filters

Pipeline Steps:
  1. Execute search queries across all engines in parallel
  2. Collect results from each engine
  3. Deduplicate by DOI/title
  4. Aggregate metadata
  5. Return ranked results

Dependencies:
  - API engines (PubMed, CrossRef, arXiv, Semantic Scholar, OpenAlex)

IO:
  - input: Search query string, filters, max_results
  - output: List of Paper objects matching the query
"""

import asyncio
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import scitex_logging as logging

from scitex_scholar.core import Paper, normalize_journal_name
from scitex_scholar.pipelines._background import in_background
from scitex_scholar.pipelines._engine_results import rank_papers, read_answer
from scitex_scholar.pipelines._literature_reach import reach_of
from scitex_scholar.pipelines._search_thresholds import (
    apply_threshold_filters,
    engine_filters,
    left_out_report,
    year_bounds,
)
from scitex_scholar.pipelines._title_lookup import (
    TitleLookup,
    settle,
    title_lookup_for,
)
from scitex_scholar.search_engines._source_tiers import (
    build_tiered_engines,
    declared_source_tiers,
    normalize_sources,
    resolve_tier,
    select_engines,
)

logger = logging.getLogger(__name__)


class ScholarPipelineSearchParallel:
    """Orchestrates parallel academic paper search across multiple engines."""

    def __init__(
        self,
        max_workers: int = 5,
        timeout_per_engine: float = 30.0,
        use_cache: bool = True,
        email: str = None,
        engines: Optional[Dict[str, Any]] = None,
        source_tiers: Optional[Dict[str, List[str]]] = None,
        min_primary_results: int = 1,
    ):
        """Initialize parallel search pipeline.

        Args:
            max_workers: Maximum number of parallel engine queries
            timeout_per_engine: Timeout for each engine in seconds
            use_cache: Whether to use caching for API results
            email: User email for API rate limit benefits (PubMed, CrossRef, OpenAlex)
            engines: Explicit engine mapping (tests / embedders). When given,
                tier membership is still decided by ``source_tiers``.
            source_tiers: Tier policy; defaults to the configured
                ``source_tiers`` (local corpora primary, online fallback).
            min_primary_results: Results the PRIMARY tier must return before the
                online fallback is considered. Default 1: the local corpora
                answer whenever they can, and the network is the last resort.
        """
        self.name = self.__class__.__name__
        self.max_workers = max_workers
        self.timeout_per_engine = timeout_per_engine
        self.use_cache = use_cache
        self.email = email or "research@scitex.io"
        self.min_primary_results = min_primary_results

        # Initialize search engines with email for rate limit benefits.
        # Tiers come from config (source_tiers), so the policy that used to be
        # declarative-only now decides what actually runs.
        self.source_tiers = source_tiers or declared_source_tiers()
        primary, fallback = build_tiered_engines(self.source_tiers, email=self.email)
        if engines is not None:
            declared_primary = list(self.source_tiers.get("primary", []))
            primary = {n: e for n, e in engines.items() if n in declared_primary}
            fallback = {n: e for n, e in engines.items() if n not in primary}
        self.primary_engines = primary
        self.fallback_engines = fallback
        # Combined view (primary first): statistics and capability lookups are
        # keyed by it, and every engine the pipeline may call appears here.
        self.engines = {**primary, **fallback}

        # Statistics
        self.stats = {
            "total_searches": 0,
            "successful_searches": 0,
            "failed_searches": 0,
            "cache_hits": 0,
            "total_time": 0.0,
            "parallel_speedup": 0.0,
            "engine_stats": {
                name: {
                    "attempts": 0,
                    "successes": 0,
                    "failures": 0,
                    "avg_response_time": 0.0,
                    "total_results": 0,
                }
                for name in self.engines.keys()
            },
        }

        logger.info(
            f"{self.name}: Initialized with {max_workers} workers, "
            f"engines: {', '.join(self.engines.keys())}"
        )

    async def search_async(
        self,
        query: str = None,
        title: str = None,
        doi: str = None,
        search_fields: List[str] = None,
        filters: Dict = None,
        max_results: int = 100,
        on_progress: Optional[Callable[[str, str, int], None]] = None,
        sources: Any = None,
    ) -> Dict[str, Any]:
        """Search for papers across multiple engines in parallel.

        Args:
            query: Search query string
            title: Title to search for (alternative to query)
            doi: DOI to search for (alternative to query)
            search_fields: Fields to search in ['title', 'abstract', 'keywords']
            filters: Additional filters (year_min, year_max, open_access, etc.).
                Papers whose year is unknown are left out as soon as a year
                bound is given; ``metadata["left_out"]`` counts them.
            max_results: Maximum number of results to return
            on_progress: Optional callback(engine_name, status, count) called for each engine
                - engine_name: Name of the search engine (str)
                - status: 'loading', 'completed', or 'error' (str)
                - count: Number of results found (int)
            sources: Optional explicit source selection (hub ``?sources=a,b,c``
                or canonical engine names). Runs exactly those engines with
                no tier short-circuit. None/empty keeps the tiered default.

        Returns:
            Dict with:
                - results: List of paper dictionaries
                - metadata: Search metadata (engines used, timing, engine_counts, etc.)
        """
        start_time = datetime.now()
        self.stats["total_searches"] += 1

        # Determine search mode
        search_query = query or title or doi
        if not search_query:
            raise ValueError("Must provide query, title, or doi")

        logger.info(
            f"{self.name}: Starting parallel search: query='{search_query[:50]}...', "
            f"fields={search_fields}, filters={filters}"
        )

        # Prepare search parameters
        filters = filters or {}
        year_bounds(filters)  # a bound that is no year is an error, not ignored
        search_fields = search_fields or ["title", "abstract"]

        # --- Explicit source selection (old-direct Sources grid) ------------
        # A user selection runs exactly those engines in parallel with no
        # tier short-circuit -- hub parity runs every checked source. None
        # or empty keeps the tiered default path below untouched.
        engine_counts = {}
        wanted = normalize_sources(sources)
        selected: Dict[str, Any] = {}
        undated: List[Paper] = []
        if wanted:
            selected = select_engines(self.engines, wanted)
        declared = self.source_tiers.get("online_fallback", [])
        lookup, reads_like_title = title_lookup_for(
            search_query,
            is_title=bool(title and not query),
            local=selected if wanted else self.primary_engines,
            online=(
                {}
                if wanted
                else {n: e for n, e in self.fallback_engines.items() if n in declared}
            ),
            filters=filters,
            undated=undated,
        )
        title_task = asyncio.ensure_future(lookup) if lookup is not None else None
        # Only a query that reads like a title is done when its paper is found.
        leading = title_task if reads_like_title else None
        late: List[str] = []
        if wanted:
            all_papers, engines_used = await self._search_tier(
                engines=selected,
                query=search_query,
                search_fields=search_fields,
                filters=filters,
                max_results=max_results,
                on_progress=on_progress,
                engine_counts=engine_counts,
                undated=undated,
                title_task=leading,
                late=late,
            )
            source_tier = "selected"
            fallback_reason = (
                f"explicit selection: {', '.join(selected)}"
                if selected
                else f"explicit selection {', '.join(wanted)} not available here"
            )
        else:
            # --- Tier 1: the NAS-local corpora (primary) --------------------------
            # The configured policy names CrossRefLocal/OpenAlexLocal primary, so
            # they run FIRST and alone. The online engines below are reached only
            # when this tier cannot answer (see resolve_tier for the reason).
            all_papers, engines_used = await self._search_tier(
                engines=self.primary_engines,
                query=search_query,
                search_fields=search_fields,
                filters=filters,
                max_results=max_results,
                on_progress=on_progress,
                engine_counts=engine_counts,
                undated=undated,
                title_task=leading,
                late=late,
            )

            source_tier, fallback_reason = resolve_tier(
                len(all_papers), self.primary_engines, self.min_primary_results
            )

            if source_tier == "online_fallback":
                logger.warning(
                    f"{self.name}: online fallback ({fallback_reason}); "
                    f"querying {len(self.fallback_engines)} public API engines"
                )
                all_papers, engines_used = await self._search_tier(
                    engines=self.fallback_engines,
                    query=search_query,
                    search_fields=search_fields,
                    filters=filters,
                    max_results=max_results,
                    on_progress=on_progress,
                    engine_counts=engine_counts,
                    undated=undated,
                    title_task=leading,
                    late=late,
                )

        titled = await title_task if title_task is not None else TitleLookup()

        # A paper of exactly the searched title first, then as the sources sent
        # them. Before deduplication, which keeps the first of two.
        all_papers = rank_papers([*titled.papers, *all_papers], search_query)
        engines_used += [n for n in titled.found_by if n not in engines_used]
        unique_papers = self._deduplicate_papers(all_papers)

        # Enrich papers with missing citation counts (e.g., from PubMed). This
        # is a NETWORK call through OpenAlex, so it is part of the fallback, not
        # of a local-corpus answer -- running it after a primary hit would put
        # the network back on the local path. An explicit selection containing
        # online engines gets the same enrichment as a fallback answer.
        selected_online = any(name in self.fallback_engines for name in selected)
        if source_tier == "online_fallback" or (
            source_tier == "selected" and selected_online
        ):
            unique_papers = await self._enrich_citations(unique_papers)

        # Enrich papers with impact factors
        unique_papers = self._enrich_impact_factors(unique_papers)

        # Apply threshold filters
        unique_papers = self._apply_threshold_filters(unique_papers, filters)

        # Sort if requested
        sort_by = filters.get("sort_by", "relevance")
        if sort_by and sort_by != "relevance":
            unique_papers = self._sort_papers(
                unique_papers, sort_by, filters.get("sort_order", "desc")
            )

        left_out = left_out_report(undated, unique_papers, filters)

        # Limit to max_results
        unique_papers = unique_papers[:max_results]

        # Convert to response format
        response_papers = [self._paper_to_dict(paper) for paper in unique_papers]

        # Calculate timing
        end_time = datetime.now()
        search_time = (end_time - start_time).total_seconds()
        self.stats["total_time"] += search_time
        self.stats["successful_searches"] += 1

        tier_size = (
            len(selected)
            if source_tier == "selected"
            else (
                len(self.primary_engines)
                if source_tier == "primary"
                else len(self.fallback_engines)
            )
        )

        logger.success(
            f"{self.name}: Parallel search completed in {search_time:.2f}s, "
            f"tier={source_tier}, "
            f"{len(engines_used)}/{tier_size} engines returned results, "
            f"found {len(response_papers)} unique papers"
        )

        return {
            "results": response_papers,
            "metadata": {
                "query": search_query,
                "search_fields": search_fields,
                "filters": filters,
                "engines_used": engines_used,
                "total_engines": tier_size,
                "successful_engines": len(engines_used),
                "total_results": len(response_papers),
                "search_time": search_time,
                "timestamp": datetime.now().isoformat(),
                "engine_counts": engine_counts,  # Per-engine result counts
                # Which tier answered, and why it was that one.
                "source_tier": source_tier,
                "source_tier_reason": fallback_reason,
                "primary_engines": sorted(self.primary_engines),
                "fallback_engines": sorted(self.fallback_engines),
                # Papers a year bound left out because they carry no year.
                "left_out": left_out,
                # The search for the query as a title, None if there was none.
                "title_lookup": titled.as_metadata() if titled.asked else None,
                # Engines still searching when the paper of that title was there.
                "not_waited_for": late,
                # How far the local databases asked here reach.
                "literature_reach": await reach_of(
                    selected if source_tier == "selected" else self.primary_engines
                ),
            },
        }

    async def _search_tier(
        self,
        engines: Dict[str, Any],
        query: str,
        search_fields: List[str],
        filters: Dict,
        max_results: int,
        on_progress: Optional[Callable[[str, str, int], None]] = None,
        engine_counts: Dict[str, int] = None,
        undated: Optional[List[Paper]] = None,
        title_task: Optional["asyncio.Task[TitleLookup]"] = None,
        late: Optional[List[str]] = None,
    ) -> tuple:
        """Run ONE tier's engines in parallel; return (papers, engines_used).

        The per-engine limit is derived from THIS tier's size, so a two-engine
        primary tier is not starved by the five-engine fallback's arithmetic.
        Once ``title_task`` has found the paper of the searched title, engines
        that take much longer are left behind; their names go to ``late``.
        """
        engine_counts = {} if engine_counts is None else engine_counts
        if not engines:
            return [], []

        per_engine_limit = max(10, max_results // len(engines))

        tasks = {
            engine_name: asyncio.ensure_future(
                self._search_engine(
                    engine_name=engine_name,
                    engine=engine,
                    query=query,
                    search_fields=search_fields,
                    filters=filters,
                    max_results=per_engine_limit,
                    on_progress=on_progress,
                    engine_counts=engine_counts,
                    undated=undated,
                )
            )
            for engine_name, engine in engines.items()
        }
        for engine_name in await settle(tasks, title_task):
            tasks.pop(engine_name)
            if late is not None:
                late.append(engine_name)
            if on_progress:
                on_progress(engine_name, "error", 0)
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)

        papers = []
        engines_used = []
        for engine_name, result in zip(tasks, results):
            if isinstance(result, Exception):
                logger.error(f"{self.name}: {engine_name} search failed: {result}")
                self.stats["engine_stats"][engine_name]["failures"] += 1
                continue

            logger.info(
                f"{self.name}: {engine_name} returned {len(result) if result else 0} results (type: {type(result).__name__})"
            )

            if result:
                papers.extend(result)
                engines_used.append(engine_name)
                self.stats["engine_stats"][engine_name]["successes"] += 1
                self.stats["engine_stats"][engine_name]["total_results"] += len(result)

        return papers, engines_used

    async def _search_engine(
        self,
        engine_name: str,
        engine: Any,
        query: str,
        search_fields: List[str],
        filters: Dict,
        max_results: int,
        on_progress: Optional[Callable[[str, str, int], None]] = None,
        engine_counts: Dict[str, int] = None,
        undated: Optional[List[Paper]] = None,
    ) -> List[Paper]:
        """Search a single engine with timeout and progress callback.

        Args:
            engine_name: Name of the search engine
            engine: Engine instance
            query: Search query
            search_fields: Fields to search in
            filters: Search filters
            max_results: Maximum results to return
            on_progress: Optional callback(engine_name, status, count)
            engine_counts: Shared dictionary to store per-engine counts
            undated: Shared list of papers left out for want of a year
        """
        self.stats["engine_stats"][engine_name]["attempts"] += 1
        engine_start = datetime.now()

        # Notify start of search
        if on_progress:
            try:
                on_progress(engine_name, "loading", 0)
                logger.info(
                    f"{self.name}: Called on_progress for {engine_name}: loading, 0"
                )
            except Exception as e:
                logger.error(
                    f"{self.name}: Progress callback error for {engine_name}: {e}"
                )

        try:
            # Prepare filters for API
            api_filters = engine_filters(filters)

            # Search with timeout using new search_by_keywords method
            results_list = await asyncio.wait_for(
                in_background(
                    lambda: engine.search_by_keywords(
                        query=query, filters=api_filters, max_results=max_results
                    )
                ),
                timeout=self.timeout_per_engine,
            )

            results = read_answer(results_list, engine_name, filters, undated)

            # Update stats
            response_time = (datetime.now() - engine_start).total_seconds()
            stats = self.stats["engine_stats"][engine_name]
            n = stats["attempts"]
            stats["avg_response_time"] = (
                stats["avg_response_time"] * (n - 1) + response_time
            ) / n

            # Store engine count
            if engine_counts is not None:
                engine_counts[engine_name] = len(results)

            # Notify completion
            if on_progress:
                try:
                    on_progress(engine_name, "completed", len(results))
                    logger.info(
                        f"{self.name}: Called on_progress for {engine_name}: completed, {len(results)}"
                    )
                except Exception as e:
                    logger.error(
                        f"{self.name}: Progress callback error for {engine_name}: {e}"
                    )

            logger.info(
                f"{self.name}: {engine_name} returned {len(results)} results "
                f"in {response_time:.2f}s"
            )

            return results

        except asyncio.TimeoutError:
            logger.warning(
                f"{self.name}: {engine_name} timed out after {self.timeout_per_engine}s"
            )
            # Notify error
            if on_progress:
                try:
                    on_progress(engine_name, "error", 0)
                except Exception as cb_exc:
                    logger.debug(
                        f"{self.name}: on_progress callback raised "
                        f"({type(cb_exc).__name__}: {cb_exc})"
                    )
            return []
        except Exception as e:
            logger.error(f"{self.name}: {engine_name} search failed: {e}")
            import traceback

            logger.error(
                f"{self.name}: {engine_name} traceback:\n{traceback.format_exc()}"
            )
            # Notify error
            if on_progress:
                try:
                    on_progress(engine_name, "error", 0)
                except Exception as cb_exc:
                    logger.debug(
                        f"{self.name}: on_progress callback raised "
                        f"({type(cb_exc).__name__}: {cb_exc})"
                    )
            return []

    async def _enrich_citations(self, papers: List[Paper]) -> List[Paper]:
        """Enrich papers with citation counts from OpenAlex (fast and comprehensive).

        Args:
            papers: List of Paper objects

        Returns:
            Papers with enriched citation counts
        """
        enriched = 0
        for paper in papers:
            # Skip if already has citations
            if (
                hasattr(paper.metadata, "citation_count")
                and paper.metadata.citation_count.total
                and paper.metadata.citation_count.total > 0
            ):
                continue

            # Try to enrich via DOI using OpenAlex (fastest)
            doi = None
            if hasattr(paper.metadata, "id") and paper.metadata.id.doi:
                doi = paper.metadata.id.doi

            if doi:
                try:
                    # Use OpenAlex engine for citation lookup
                    result = await asyncio.wait_for(
                        in_background(
                            lambda: self.engines["OpenAlex"].get_metadata_by_doi(doi)
                        ),
                        timeout=2.0,  # Quick timeout for enrichment
                    )

                    if result and result.get("metrics", {}).get("citation_count"):
                        paper.metadata.citation_count.total = result["metrics"][
                            "citation_count"
                        ]
                        enriched += 1

                except asyncio.TimeoutError:
                    logger.debug(f"{self.name}: citation enrich timeout for {doi}")
                except Exception as exc:
                    logger.debug(
                        f"{self.name}: citation enrich failed for {doi} "
                        f"({type(exc).__name__}: {exc})"
                    )

        if enriched > 0:
            logger.info(f"{self.name}: Enriched {enriched} papers with citation counts")

        return papers

    def _enrich_impact_factors(self, papers: List[Paper]) -> List[Paper]:
        """Enrich papers with impact factors from JCR database.

        Args:
            papers: List of Paper objects

        Returns:
            Papers with enriched impact factors
        """
        from scitex_scholar.impact_factor import ImpactFactorEngine

        engine = ImpactFactorEngine()
        enriched = 0

        for paper in papers:
            # Skip if already has impact factor
            if (
                hasattr(paper.metadata, "publication")
                and paper.metadata.publication.impact_factor
            ):
                continue

            # Get journal name
            journal = None
            if (
                hasattr(paper.metadata, "publication")
                and paper.metadata.publication.journal
            ):
                journal = paper.metadata.publication.journal

            if journal:
                try:
                    metrics = engine.get_metrics(journal)
                    if metrics and metrics.get("impact_factor"):
                        paper.metadata.publication.impact_factor = metrics[
                            "impact_factor"
                        ]
                        if not hasattr(
                            paper.metadata.publication, "impact_factor_engines"
                        ):
                            paper.metadata.publication.impact_factor_engines = []
                        paper.metadata.publication.impact_factor_engines.append(
                            metrics.get("source", "ImpactFactorEngine")
                        )
                        enriched += 1
                except Exception as exc:
                    logger.debug(
                        f"{self.name}: impact-factor enrich skipped for paper "
                        f"({type(exc).__name__}: {exc})"
                    )

        if enriched > 0:
            logger.info(f"{self.name}: Enriched {enriched} papers with impact factors")

        return papers

    def _apply_threshold_filters(
        self, papers: List[Paper], filters: Dict[str, Any]
    ) -> List[Paper]:
        """Apply threshold filters to papers.

        Single implementation lives in :mod:`_search_thresholds` so the
        single pipeline honors the identical bounds; this wrapper keeps the
        established method name for existing callers.

        Args:
            papers: List of Paper objects
            filters: Dictionary containing threshold filters:
                - year_min / year_max: publication-year bounds
                - min_citations / max_citations: citation-count bounds
                - min_impact_factor / max_impact_factor: journal IF bounds

        Returns:
            Filtered list of papers
        """
        return apply_threshold_filters(papers, filters)

    def _sort_papers(
        self, papers: List[Paper], sort_by: str, sort_order: str = "desc"
    ) -> List[Paper]:
        """Sort papers by specified criteria (supports multi-level sorting).

        Args:
            papers: List of Paper objects
            sort_by: Sort criterion string. Can be:
                - Single: 'citations', 'year', 'title'
                - Multi-level (comma-separated): 'citations:desc,year:desc,title:asc'
            sort_order: Default sort order ('asc' or 'desc') - used when not specified in sort_by

        Returns:
            Sorted list of papers
        """
        # Parse sort criteria (supports both old single format and new multi-level format)
        sort_criteria = []

        if "," in sort_by:
            # Multi-level sorting: "citations:desc,year:desc,title:asc"
            for criterion in sort_by.split(","):
                criterion = criterion.strip()
                if ":" in criterion:
                    field, order = criterion.split(":", 1)
                    sort_criteria.append((field.strip(), order.strip()))
                else:
                    sort_criteria.append((criterion, sort_order))
        else:
            # Single-level sorting (backward compatible)
            sort_criteria = [(sort_by, sort_order)]

        def get_sort_value(paper, field):
            """Get sortable value for a specific field."""
            if field == "citations":
                if hasattr(paper.metadata, "citation_count"):
                    return paper.metadata.citation_count.total or 0
                return 0
            elif field == "year":
                if hasattr(paper.metadata, "basic"):
                    return paper.metadata.basic.year or 0
                return 0
            elif field == "title":
                if hasattr(paper.metadata, "basic"):
                    return (paper.metadata.basic.title or "").lower()
                return ""
            elif field == "impact_factor":
                if (
                    hasattr(paper.metadata, "publication")
                    and paper.metadata.publication.impact_factor
                ):
                    return paper.metadata.publication.impact_factor or 0
                return 0
            return 0

        def get_sort_key(paper):
            """Generate multi-level sort key tuple."""
            key_tuple = []
            for field, order in sort_criteria:
                value = get_sort_value(paper, field)
                # Negate numeric values for descending order (so higher values come first)
                if order == "desc" and isinstance(value, (int, float)):
                    value = -value
                # For strings, we'll handle reverse in the sorted() call
                key_tuple.append(value)
            return tuple(key_tuple)

        # Sort by the multi-level key
        # String fields need special handling for desc order
        has_string_fields = any(field in ["title"] for field, _ in sort_criteria)

        if has_string_fields:
            # Use multiple sorted() passes for mixed numeric/string fields (stable sort)
            sorted_papers = papers[:]
            for field, order in reversed(sort_criteria):
                reverse = order == "desc"
                sorted_papers = sorted(
                    sorted_papers,
                    key=lambda p: get_sort_value(p, field),
                    reverse=reverse,
                )
        else:
            # Pure numeric sorting can use single pass
            sorted_papers = sorted(papers, key=get_sort_key)

        if len(sort_criteria) > 1:
            criteria_str = ", then by ".join(
                [f"{field} ({order})" for field, order in sort_criteria]
            )
            logger.info(f"{self.name}: Sorted {len(papers)} papers by {criteria_str}")
        else:
            field, order = sort_criteria[0]
            logger.info(
                f"{self.name}: Sorted {len(papers)} papers by {field} ({order})"
            )

        return sorted_papers

    def _deduplicate_papers(self, papers: List[Paper]) -> List[Paper]:
        """Deduplicate papers by DOI and title."""
        seen_dois = set()
        seen_titles = set()
        unique_papers = []

        for paper in papers:
            # Get DOI
            doi = None
            if hasattr(paper, "metadata") and hasattr(paper.metadata, "id"):
                doi = paper.metadata.id.doi

            # Get title
            title = None
            if hasattr(paper, "metadata") and hasattr(paper.metadata, "basic"):
                title = paper.metadata.basic.title

            # Skip if duplicate
            if doi and doi in seen_dois:
                continue
            if title and title.lower().strip() in seen_titles:
                continue

            # Add to unique set
            if doi:
                seen_dois.add(doi)
            if title:
                seen_titles.add(title.lower().strip())

            unique_papers.append(paper)

        logger.info(
            f"{self.name}: Deduplicated {len(papers)} papers to {len(unique_papers)} unique"
        )

        return unique_papers

    def _paper_to_dict(self, paper: Paper) -> Dict[str, Any]:
        """Convert Paper object to dictionary for API response."""
        result = {
            "title": "",
            "authors": [],
            "year": None,
            "abstract": "",
            "journal": "",
            "volume": "",
            "issue": "",
            "pages": "",
            "publisher": "",
            "impact_factor": None,
            "doi": "",
            "pmid": "",
            "arxiv_id": "",
            "citation_count": 0,
            "is_open_access": False,
            "pdf_url": "",
            "external_url": "",
            "document_type": "article",
            "keywords": [],
            "source_engines": [],
        }

        if not hasattr(paper, "metadata"):
            return result

        meta = paper.metadata

        # Basic info
        if hasattr(meta, "basic"):
            result["title"] = meta.basic.title or ""
            result["authors"] = meta.basic.authors or []
            result["abstract"] = meta.basic.abstract or ""
            result["keywords"] = meta.basic.keywords or []
            result["year"] = meta.basic.year

        # IDs
        if hasattr(meta, "id"):
            result["doi"] = meta.id.doi or ""
            result["pmid"] = meta.id.pmid or ""
            result["arxiv_id"] = meta.id.arxiv_id or ""
            result["source_engines"] = meta.id.doi_engines or []

        # Publication info
        if hasattr(meta, "publication"):
            journal_raw = meta.publication.journal or ""
            result["journal"] = (
                normalize_journal_name(journal_raw) if journal_raw else ""
            )
            result["impact_factor"] = meta.publication.impact_factor
            for name in ("volume", "issue", "pages", "publisher"):
                result[name] = getattr(meta.publication, name) or ""

        # Metrics
        if hasattr(meta, "citation_count"):
            result["citation_count"] = meta.citation_count.total or 0

        # Access metadata
        if hasattr(meta, "access"):
            result["is_open_access"] = meta.access.is_open_access or False
            result["oa_status"] = meta.access.oa_status
            result["oa_url"] = meta.access.oa_url
        else:
            result["is_open_access"] = False

        # URLs
        if hasattr(meta, "url"):
            # Extract first PDF URL from pdfs list
            result["pdf_url"] = meta.url.pdfs[0]["url"] if meta.url.pdfs else ""
            result["external_url"] = meta.url.publisher or meta.url.doi or ""

        return result

    def get_statistics(self) -> Dict[str, Any]:
        """Get pipeline statistics."""
        return {
            **self.stats,
            "success_rate": (
                100 * self.stats["successful_searches"] / self.stats["total_searches"]
                if self.stats["total_searches"] > 0
                else 0
            ),
            "average_time": (
                self.stats["total_time"] / self.stats["successful_searches"]
                if self.stats["successful_searches"] > 0
                else 0
            ),
        }

    def get_engine_capabilities(self, engine_name: str) -> Dict[str, Any]:
        """Get capabilities of a specific engine."""
        if engine_name not in self.engines:
            return {}

        return {
            "name": engine_name,
            "supports_query_search": True,
            "supports_doi_lookup": True,
            "supports_filters": True,
            "max_results": 1000,
            "stats": self.stats["engine_stats"].get(engine_name, {}),
        }


# EOF
