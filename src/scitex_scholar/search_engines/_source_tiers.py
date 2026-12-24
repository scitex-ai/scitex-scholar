#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Source-tier policy: NAS-local corpora first, public APIs only as fallback.

``config/_categories/search_engines.yaml`` (and ``config/default.yaml``) declare::

    source_tiers:
      primary:         [CrossRefLocal, OpenAlexLocal]
      online_fallback: [CrossRef, OpenAlex]

Until this module existed that declaration was DECLARATIVE ONLY: the config
named the local corpora as primary, and both search pipelines still built a
hardcoded dict of the five ONLINE engines, so the GUI queried the network first
and the NAS corpora never at all. This module turns the declaration into
execution:

* :class:`LocalCorpusSearchEngine` adapts the local CrossRef/OpenAlex corpora
  (``local_dbs.unified``) to the same ``search_by_keywords`` interface the
  online engines implement, so a tier is just a dict of engines.
* :func:`declared_source_tiers` reads the policy from config (env-overridable
  through the normal ScholarConfig cascade).
* :func:`build_tiered_engines` resolves each configured NAME to an instance.
* :func:`resolve_tier` decides which tier served a query and why, so the
  fallback is explicit and reportable instead of silent.
"""

from __future__ import annotations

from typing import Any, Collection, Dict, List, Optional, Tuple

import scitex_logging as logging

from scitex_scholar.pipelines._literature_reach import read_reach
from scitex_scholar.pipelines._search_thresholds import (
    TEXT_FILTERS,
    in_years,
    year_bounds,
)
from scitex_scholar.search_engines._BaseSearchEngine import BaseSearchEngine
from scitex_scholar.search_engines._local_query import (
    TITLE_WORKS_READ,
    keyword_queries,
    titled_works,
)
from scitex_scholar.search_engines.individual.ArXivSearchEngine import ArXivSearchEngine
from scitex_scholar.search_engines.individual.CrossRefSearchEngine import (
    CrossRefSearchEngine,
)
from scitex_scholar.search_engines.individual.OpenAlexSearchEngine import (
    OpenAlexSearchEngine,
)
from scitex_scholar.search_engines.individual.BioRxivSearchEngine import (
    BioRxivSearchEngine,
)
from scitex_scholar.search_engines.individual.DOAJSearchEngine import (
    DOAJSearchEngine,
)
from scitex_scholar.search_engines.individual.PLOSSearchEngine import (
    PLOSSearchEngine,
)
from scitex_scholar.search_engines.individual.PMCSearchEngine import (
    PMCSearchEngine,
)
from scitex_scholar.search_engines.individual.PubMedSearchEngine import (
    PubMedSearchEngine,
)
from scitex_scholar.search_engines.individual.SemanticScholarSearchEngine import (
    SemanticScholarSearchEngine,
)

logger = logging.getLogger(__name__)

#: Configured name -> the local corpora it queries (``local_dbs.unified``
#: source names). These are the NAS adapters, not network clients.
LOCAL_CORPUS_SOURCES: Dict[str, Tuple[str, ...]] = {
    "CrossRefLocal": ("crossref",),
    "OpenAlexLocal": ("openalex",),
}

#: Fields a local corpus can search on their own.
SEARCHABLE_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "crossref": ("title", "authors"),
    "openalex": ("title",),
}

#: Works read per title query, where fewer than the default. OpenAlex reads
#: its records one by one: 1000 of them take minutes.
TITLE_WORKS_OF: Dict[str, int] = {"openalex": 100}

#: Configured name -> the online engine class. Only reached as a fallback.
ONLINE_ENGINES: Dict[str, type] = {
    "PubMed": PubMedSearchEngine,
    "CrossRef": CrossRefSearchEngine,
    "arXiv": ArXivSearchEngine,
    "Semantic_Scholar": SemanticScholarSearchEngine,
    "OpenAlex": OpenAlexSearchEngine,
    "BioRxiv": BioRxivSearchEngine,
    "DOAJ": DOAJSearchEngine,
    "PLOS": PLOSSearchEngine,
    "PMC": PMCSearchEngine,
}

#: Used when config carries no ``source_tiers`` block at all. Keeps a
#: mis-specified config from silently reverting to online-first behaviour.
DEFAULT_SOURCE_TIERS: Dict[str, List[str]] = {
    "primary": ["CrossRefLocal", "OpenAlexLocal"],
    "online_fallback": ["CrossRef", "OpenAlex"],
}


def available_local_corpora() -> set:
    """Which local corpora this install can actually query.

    The corpora ship as optional packages (``crossref_local`` /
    ``openalex_local``); a deployment without them must SAY it fell back to the
    network, not pretend the primary tier ran.
    """
    from scitex_dev import try_import_optional

    available = set()
    if try_import_optional("crossref_local") is not None:
        available.add("crossref")
    if try_import_optional("openalex_local") is not None:
        available.add("openalex")
    return available


def unavailable_local_sources(selected, available=None):
    """Canonical selected names whose local corpus is not installed here.

    ``selected`` is anything ``normalize_sources`` accepts; the return is
    the subset naming a ``LOCAL_CORPUS_SOURCES`` engine whose corpora are
    all absent from ``available`` (default: this install's
    ``available_local_corpora``). Online engines are never reported -- they
    fail per-request, not per-install. The ``available`` parameter is the
    injection seam (mirrors ``LocalCorpusSearchEngine``): production passes
    nothing, a test drives the corpus-absent path without patching imports.
    """
    wanted = normalize_sources(selected)
    if not wanted:
        return []
    avail = set(available) if available is not None else available_local_corpora()
    return [
        name
        for name in wanted
        if name in LOCAL_CORPUS_SOURCES
        and not set(LOCAL_CORPUS_SOURCES[name]) & avail
    ]


class CorpusUnavailable(RuntimeError):
    """A configured local corpus cannot be queried in this installation."""


def default_corpus_search(query: str, limit: int, sources: list):
    """Query the installed local corpora through ``local_dbs.unified``.

    The ``local_dbs`` PACKAGE re-exports its crossref/openalex shims, and those
    raise ImportError when the optional corpora are absent -- translated here
    into :class:`CorpusUnavailable` so "this deployment has no NAS corpora" is
    a reportable state rather than an exception that kills the user's search.
    """
    try:
        from scitex_scholar.local_dbs import unified
    except ImportError as exc:
        raise CorpusUnavailable(str(exc)) from exc
    return unified.search(query, limit=limit, sources=sources)


class LocalCorpusSearchEngine(BaseSearchEngine):
    """Search the NAS-local corpora through the online engines' interface.

    Wraps ``local_dbs.unified`` so the pipelines treat a local corpus exactly
    like any other engine: same ``search_by_keywords(query, filters,
    max_results)`` call, same standardized result dicts, same Paper conversion
    downstream. No network client is constructed here at all.

    ``available`` and ``search`` are injection seams (the collaborators, as
    parameters): production passes neither, and they exist so a test can drive
    the corpus-absent path and inspect the work mapping without patching
    anything.
    """

    def __init__(
        self,
        engine_name: str,
        sources: Tuple[str, ...],
        available=None,
        search=None,
    ):
        self._engine_name = engine_name
        self._sources = tuple(sources)
        self._available = available or available_local_corpora
        self._search = search or default_corpus_search

    @property
    def name(self) -> str:
        """Engine name for logging (the configured tier name)."""
        return self._engine_name

    @property
    def sources(self) -> Tuple[str, ...]:
        """Local corpora this engine queries, e.g. ``("crossref",)``."""
        return self._sources

    def search_by_keywords(
        self,
        query: str,
        filters: Optional[Dict[str, Any]] = None,
        max_results: int = 100,
    ) -> List[Dict[str, Any]]:
        """Query the local corpora; ``[]`` when this install cannot.

        The corpora know no filter. With a year bound or wanted words more
        works are read, and those out of range are dropped here; otherwise the
        best matches of all years would use up ``max_results``. Works without
        a year follow after ``max_results``: the pipelines leave them out and
        say so. The other thresholds are applied by the pipelines after
        aggregation.
        """
        first, last = year_bounds(filters)
        worded = any((filters or {}).get(name) for name in TEXT_FILTERS)
        narrowed = worded or first is not None or last is not None
        limit = min(max_results * 5, 1000) if narrowed else max_results
        limit = max(limit, max_results)

        columns = [
            column
            for column in ("title", "authors")
            if all(column in SEARCHABLE_COLUMNS[source] for source in self._sources)
        ]
        works: List[Any] = []
        for text in keyword_queries(query, filters, columns):
            works = self._works(text, limit)
            if works:
                break
        # Wanted words are checked by the pipelines, so all works go there.
        dated = [work for work in works if in_years(work.year, first, last)]
        if not worded:
            dated = dated[:max_results]
        dateless = [work for work in works if work.year is None and work not in dated]
        return [self._to_result_dict(work) for work in [*dated, *dateless]]

    def search_by_title(
        self, title: str, filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """The works called ``title`` in the years of ``filters``."""
        first, last = year_bounds(filters)
        limit = min(TITLE_WORKS_OF.get(name, TITLE_WORKS_READ) for name in self._sources)
        return [
            self._to_result_dict(work)
            for work in titled_works(title, self._works, limit)
            if work.year is None or in_years(work.year, first, last)
        ]

    @property
    def quick_title_lookup(self) -> bool:
        """Whether a title lookup is cheap enough to try with any query."""
        return not any(source in TITLE_WORKS_OF for source in self._sources)

    def literature_reach(self) -> Dict[str, Optional[str]]:
        """How far this corpus reaches (see ``local_dbs.literature_reach``)."""
        if not self._available().intersection(self._sources):
            return read_reach({})
        from scitex_scholar.local_dbs.unified import literature_reach

        return literature_reach(self._sources[0])

    def _works(self, query: str, limit: int) -> List[Any]:
        """What the installed corpora answer to ``query``; ``[]`` if they cannot."""
        usable = self._available().intersection(self._sources)
        if not usable:
            logger.warning(
                f"{self._engine_name}: local corpus unavailable "
                f"(sources={list(self._sources)} not installed)"
            )
            return []

        try:
            return list(self._search(query, limit=limit, sources=sorted(usable)).works)
        except CorpusUnavailable as exc:
            logger.warning(
                f"{self._engine_name}: local corpus package not importable ({exc})"
            )
        except Exception as exc:  # a broken corpus must not kill the search
            logger.error(f"{self._engine_name}: local corpus search failed: {exc}")
        return []

    def _to_result_dict(self, work) -> Dict[str, Any]:
        """One ``local_dbs`` UnifiedWork in the engines' standardized shape."""
        doi = work.doi or None
        return {
            "id": {"doi": doi, "doi_engines": [self._engine_name]},
            "basic": {
                "title": work.title,
                "authors": list(work.authors or []),
                "abstract": work.abstract,
            },
            "publication": {"year": work.year, "journal": work.journal},
            "metrics": {
                "citation_count": work.citation_count,
                "is_open_access": work.is_open_access,
            },
            "urls": {
                "doi_url": f"https://doi.org/{doi}" if doi else None,
                "pdf": work.oa_url,
            },
        }


def title_sources(
    fallback: Dict[str, Any], tiers: Dict[str, List[str]]
) -> Dict[str, Any]:
    """The public databases a title is looked up in.

    The declared online fallback and arXiv: many works are registered nowhere
    else, and only a later namesake would be found. None where the
    configuration declares no online fallback.
    """
    declared = tiers.get("online_fallback") or []
    names = [*declared, "arXiv"] if declared else []
    return {name: engine for name, engine in fallback.items() if name in names}


def declared_source_tiers() -> Dict[str, List[str]]:
    """The configured tier policy (``source_tiers``), or the shipped default.

    Read through ScholarConfig, so the usual cascade applies: a deployment can
    point the corpora or the fallback list elsewhere by env/config without any
    code change.
    """
    try:
        from scitex_scholar.config import ScholarConfig

        declared = ScholarConfig().get("source_tiers")
    except Exception as exc:  # config is optional at this level
        logger.warning(f"source_tiers: falling back to defaults ({exc})")
        declared = None
    if not declared:
        return {tier: list(names) for tier, names in DEFAULT_SOURCE_TIERS.items()}
    return {tier: list(names) for tier, names in declared.items()}


def declared_engines() -> List[str]:
    """The configured ``engines:`` list -- every engine the leaf may call."""
    try:
        from scitex_scholar.config import ScholarConfig

        declared = ScholarConfig().get("engines")
    except Exception as exc:
        logger.warning(f"engines: falling back to the tier lists ({exc})")
        declared = None
    if not declared:
        return list(LOCAL_CORPUS_SOURCES) + list(ONLINE_ENGINES)
    return list(declared)


def build_tiered_engines(
    tiers: Optional[Dict[str, List[str]]] = None,
    email: Optional[str] = None,
    available=None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Resolve tier names to engine instances.

    Returns ``(primary, fallback)``. The fallback tier carries every declared
    online engine: the ones named in ``source_tiers.online_fallback`` first,
    then the rest of the configured ``engines`` list. That ORDER is the policy
    (the same-corpus public API is tried before the other databases); coverage
    is not narrowed by it, because dropping PubMed/arXiv/Semantic Scholar from a
    search would silently change results for reasons no user could see.

    A configured name that resolves to nothing is dropped WITH a warning rather
    than silently retried online -- an unresolvable primary name must be
    visible, because it changes which corpus answers the user's query.
    """
    tiers = tiers or declared_source_tiers()
    primary: Dict[str, Any] = {}
    fallback: Dict[str, Any] = {}

    for name in tiers.get("primary", []):
        sources = LOCAL_CORPUS_SOURCES.get(name)
        if sources is None:
            logger.warning(
                f"source_tiers: primary entry {name!r} has no local adapter; "
                f"skipped (known: {sorted(LOCAL_CORPUS_SOURCES)})"
            )
            continue
        primary[name] = LocalCorpusSearchEngine(name, sources, available=available)

    ordered_fallbacks = list(tiers.get("online_fallback", []))
    ordered_fallbacks += [
        name
        for name in declared_engines()
        if name in ONLINE_ENGINES
        and name not in ordered_fallbacks
        and name not in primary
    ]

    for name in ordered_fallbacks:
        engine_cls = ONLINE_ENGINES.get(name)
        if engine_cls is None:
            logger.warning(
                f"source_tiers: online_fallback entry {name!r} has no engine; "
                f"skipped (known: {sorted(ONLINE_ENGINES)})"
            )
            continue
        fallback[name] = engine_cls(email=email)

    return primary, fallback


def select_sources(
    primary: Dict[str, Any],
    fallback: Dict[str, Any],
    sources: Optional[Collection[str]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Narrow both tiers to the requested source names (old-direct parity).

    The Details column's Sources checkboxes name engines; this is the
    backend half. Unknown names are dropped -- the view validates against
    supported engines and refuses them loudly, so by the time a request
    reaches a pipeline only known names remain. ``None``/empty means no
    narrowing. Selecting nothing at all yields two empty tiers, and the
    tier runners' empty-tier fast path returns no papers.
    """
    if not sources:
        return primary, fallback
    wanted = {name.strip() for name in sources if name and name.strip()}
    return (
        {name: engine for name, engine in primary.items() if name in wanted},
        {name: engine for name, engine in fallback.items() if name in wanted},
    )


def resolve_tier(
    primary_results: int,
    primary_engines: Dict[str, Any],
    min_primary_results: int = 1,
    available=None,
) -> Tuple[str, str]:
    """Which tier should serve the query, and the reason, from primary results.

    ``("primary", "")`` when the local corpora answered. Otherwise
    ``("online_fallback", <reason>)`` -- the reason distinguishes "the corpora
    answered with nothing" from "the corpora are not installed here", which
    have different fixes and must not read the same in a bug report.

    ``available`` is the corpus-availability collaborator as a parameter
    (defaults to the real probe), so a test can drive both reasons directly.
    """
    if primary_results >= min_primary_results:
        return "primary", ""
    if not primary_engines:
        return "online_fallback", "no primary (local corpus) engine configured"
    availability = available or available_local_corpora
    missing = sorted(
        {
            source
            for engine in primary_engines.values()
            for source in getattr(engine, "sources", ())
        }
        - availability()
    )
    if missing:
        return (
            "online_fallback",
            f"local corpora unavailable: {', '.join(missing)}",
        )
    return "online_fallback", "local corpora returned no results"


#: Hub/UI spelling -> canonical engine name. The old-direct Sources grid
#: posts lowercase ``crossref_local``-style values (see hub
#: ``api_unified._get_sources_to_search``); the leaf engine registry keys
#: are the ``LOCAL_CORPUS_SOURCES`` / ``ONLINE_ENGINES`` names. Canonical
#: names map to themselves so already-canonical callers pass through, and
#: matching is case-insensitive (``normalize_sources`` casefolds first).
SOURCE_ALIASES: Dict[str, str] = {
    "crossreflocal": "CrossRefLocal",
    "crossref_local": "CrossRefLocal",
    "openalexlocal": "OpenAlexLocal",
    "openalex_local": "OpenAlexLocal",
    "pubmed": "PubMed",
    "arxiv": "arXiv",
    "semantic": "Semantic_Scholar",
    "semanticscholar": "Semantic_Scholar",
    "semantic_scholar": "Semantic_Scholar",
    "crossref": "CrossRef",
    "openalex": "OpenAlex",
    "biorxiv": "BioRxiv",
    "doaj": "DOAJ",
    "plos": "PLOS",
    "pmc": "PMC",
    "crossreflocal_corpus": "CrossRefLocal",
    "openalexlocal_corpus": "OpenAlexLocal",
}


def normalize_sources(raw: Any) -> Optional[List[str]]:
    """Map a user source selection to canonical engine names.

    Accepts the hub ``?sources=a,b,c`` comma string or a list. Unknown
    names are dropped with a warning (hub parity: never fail the search
    for a bad source value); an empty selection or an all-unknown one
    returns None, meaning the tiered default path stays in charge.
    Duplicates collapse, order is preserved.
    """
    if raw is None:
        return None
    parts = raw.split(",") if isinstance(raw, str) else list(raw)
    known_fold = {k.lower(): k for k in list(LOCAL_CORPUS_SOURCES) + list(ONLINE_ENGINES)}
    out: List[str] = []
    for part in parts:
        key = str(part).strip().lower().replace(" ", "")
        if not key:
            continue
        canonical = SOURCE_ALIASES.get(key, known_fold.get(key))
        if canonical is None:
            logger.warning(f"source selection: unknown source {str(part).strip()!r} dropped")
            continue
        if canonical not in out:
            out.append(canonical)
    return out or None


def select_engines(engines: Dict[str, Any], sources: Any) -> Dict[str, Any]:
    """Restrict an engine mapping to an explicit selection.

    ``sources`` is anything ``normalize_sources`` accepts. Unresolvable
    names are already dropped there; names absent from THIS mapping (e.g.
    not installed here) are skipped with a warning rather than retried.
    """
    wanted = normalize_sources(sources)
    if not wanted:
        return dict(engines)
    selected = {}
    for name in wanted:
        if name in engines:
            selected[name] = engines[name]
        else:
            logger.warning(f"source selection: {name!r} not available here; skipped")
    return selected


# EOF
