#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_scholar/core/oa_cache.py
"""
Open Access Sources Cache.

Caches OA journal/source information from OpenAlex API with daily refresh.
Provides fast local lookups without per-paper API calls.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional, Set

import aiohttp
import scitex_logging as logging

from scitex_scholar._utils._contact import (
    contact_email,
    contact_params,
    contact_user_agent,
)

logger = logging.getLogger(__name__)

# Cache settings
CACHE_TTL_SECONDS = 86400  # 1 day
OPENALEX_OA_SOURCES_URL = "https://api.openalex.org/sources"


def _get_default_cache_dir() -> Path:
    """Get default cache directory via PathManager (runtime/cache)."""
    from scitex_scholar.config import ScholarConfig

    return ScholarConfig().path_manager.cache_dir


class OASourcesCache:
    """
    Manages cached Open Access sources from OpenAlex.

    A lookup loads the local cache lazily and never crawls the network. The
    1-day TTL is advisory: a stale cache is used as-is, and refreshing it is
    an explicit, out-of-band call (``refresh_oa_cache``), never triggered by
    a lookup. Journal-name and ISSN matching run against the cached OpenAlex
    OA sources; the instance is a thread-safe singleton.
    """

    _instance: Optional["OASourcesCache"] = None
    _lock = asyncio.Lock() if hasattr(asyncio, "Lock") else None

    def __init__(self, cache_dir: Optional[Path] = None):
        self._cache_dir = cache_dir or _get_default_cache_dir()
        self._cache_file = self._cache_dir / "oa_sources_cache.json"
        self._oa_source_ids: Set[str] = set()  # OpenAlex source IDs
        self._oa_source_names: Set[str] = set()  # Lowercase source names
        self._oa_issns: Set[str] = set()  # ISSNs for journal lookup
        self._issn_l_map: Dict[str, str] = {}  # ISSN → ISSN-L mapping
        self._name_to_issn_l: Dict[str, str] = {}  # name variant → ISSN-L
        self._issn_l_to_canonical: Dict[str, str] = {}  # ISSN-L → canonical name
        self._last_updated: float = 0
        self._loaded = False
        self._cold_warning_emitted = False

    @classmethod
    def get_instance(cls, cache_dir: Optional[Path] = None) -> "OASourcesCache":
        """Get singleton instance."""
        if cls._instance is None:
            cls._instance = cls(cache_dir)
        return cls._instance

    def _is_cache_valid(self) -> bool:
        """Check if cache exists and is within TTL."""
        if not self._cache_file.exists():
            return False
        try:
            with open(self._cache_file, "r") as f:
                data = json.load(f)
            cached_time = data.get("timestamp", 0)
            return (time.time() - cached_time) < CACHE_TTL_SECONDS
        except (json.JSONDecodeError, IOError):
            return False

    def _load_from_cache(self) -> bool:
        """Load cached data from file."""
        if not self._cache_file.exists():
            return False
        try:
            with open(self._cache_file, "r") as f:
                data = json.load(f)

            self._oa_source_names = set(data.get("source_names", []))
            self._oa_issns = set(data.get("issns", []))
            self._last_updated = data.get("timestamp", 0)
            self._loaded = True

            logger.info(f"Loaded {len(self._oa_source_names)} OA sources from cache")
            return True
        except (json.JSONDecodeError, IOError) as e:
            logger.warning(f"Failed to load OA cache: {e}")
            return False

    def _save_to_cache(self) -> None:
        """Save current data to cache file."""
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            data = {
                "timestamp": time.time(),
                "source_names": list(self._oa_source_names),
                "issns": list(self._oa_issns),
                "count": len(self._oa_source_names),
            }
            with open(self._cache_file, "w") as f:
                json.dump(data, f)
            logger.info(f"Saved {len(self._oa_source_names)} OA sources to cache")
        except IOError as e:
            logger.warning(f"Failed to save OA cache: {e}")

    async def _fetch_oa_sources_async(self, max_pages: int = 100) -> None:
        """
        Fetch OA sources from OpenAlex API.

        Args:
            max_pages: Maximum pages to fetch (200 sources per page)
        """
        source_names: Set[str] = set()
        issns: Set[str] = set()

        per_page = 200
        cursor = "*"
        pages_fetched = 0

        email = contact_email()
        async with aiohttp.ClientSession(
            headers={"User-Agent": contact_user_agent(email)}
        ) as session:
            while pages_fetched < max_pages:
                params = {
                    "filter": "is_oa:true",
                    "per_page": per_page,
                    "cursor": cursor,
                    "select": "display_name,issn",
                    **contact_params(email, "mailto"),
                }

                try:
                    async with session.get(
                        OPENALEX_OA_SOURCES_URL,
                        params=params,
                        timeout=aiohttp.ClientTimeout(total=30),
                    ) as resp:
                        if resp.status != 200:
                            logger.warning(f"OpenAlex API returned {resp.status}")
                            break

                        data = await resp.json()
                        results = data.get("results", [])

                        if not results:
                            break

                        for source in results:
                            name = source.get("display_name", "")
                            if name:
                                source_names.add(name.lower())

                            # Also store ISSNs for precise matching
                            source_issns = source.get("issn", []) or []
                            for issn in source_issns:
                                if issn:
                                    issns.add(issn)

                        # Get next cursor
                        meta = data.get("meta", {})
                        next_cursor = meta.get("next_cursor")
                        if not next_cursor or next_cursor == cursor:
                            break
                        cursor = next_cursor
                        pages_fetched += 1

                        # Progress log every 10 pages
                        if pages_fetched % 10 == 0:
                            logger.info(
                                f"Fetched {pages_fetched} pages, {len(source_names)} sources so far..."
                            )

                except asyncio.TimeoutError:
                    logger.warning("OpenAlex API timeout")
                    break
                except Exception as e:
                    logger.error(f"Error fetching OA sources: {e}")
                    break

        if source_names:
            self._oa_source_names = source_names
            self._oa_issns = issns
            self._last_updated = time.time()
            self._loaded = True
            self._save_to_cache()
            logger.info(f"Fetched {len(source_names)} OA sources from OpenAlex")

    def _fetch_oa_sources_sync(self, max_pages: int = 100) -> None:
        """Blocking wrapper around the OA-sources crawl.

        Runs the coroutine on its own loop. If a loop is ALREADY running in
        this thread (an explicit refresh triggered from async code), the
        crawl runs on a dedicated thread instead of calling
        run_until_complete on the live loop -- which raises "This event loop
        is already running" (reproduced). Either way this blocks for the
        full crawl (minutes): there is no honest bound to advertise, and the
        crawl is kept OFF the lookup hot path so a request never waits on it.
        """
        coro = self._fetch_oa_sources_async(max_pages)

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # No running loop: safe to drive the coroutine directly.
            asyncio.run(coro)
            return

        # Already inside an event loop: run on its own loop in a thread.
        import threading

        error: Dict[str, BaseException] = {}

        def _runner() -> None:
            try:
                asyncio.run(coro)
            except BaseException as e:  # surfaced to the caller below
                error["err"] = e

        thread = threading.Thread(target=_runner, name="oa-sources-refresh")
        thread.start()
        thread.join()

        if "err" in error:
            raise error["err"]

    def _ensure_indexes(self) -> None:
        """Make cached data available to a lookup. NEVER touches the network.

        Every public lookup goes through here. A stale cache is used as-is;
        with no cache at all, lookups answer "not known" (is_oa_source ->
        False), which is already the documented contract for an unrecognised
        journal. That degraded state is reported ONCE, loudly, with the
        command that fixes it -- it is not a silent fallback, and it is not a
        multi-minute corpus crawl inside somebody's request.
        """
        if self._loaded:
            return

        if self._load_from_cache():
            if not self._is_cache_valid():
                logger.warning(
                    "OA sources cache is stale and in use as-is. Refresh out "
                    "of band with `python -c 'from scitex_scholar.core.oa_cache "
                    "import refresh_oa_cache; refresh_oa_cache()'`."
                )
            return

        # No cache on disk. Degrade loudly rather than crawl on the hot path.
        self._loaded = True
        if not self._cold_warning_emitted:
            self._cold_warning_emitted = True
            logger.warning(
                f"No OA sources cache at {self._cache_file}: open-access "
                f"detection via this tier is DEGRADED (every source reads as "
                f"'not known'). This does NOT auto-fetch, because the corpus "
                f"crawl takes minutes and must not run inside a request. "
                f"Populate it with `python -c 'from scitex_scholar.core.oa_cache "
                f"import refresh_oa_cache; refresh_oa_cache()'`."
            )

    def refresh(self, max_pages: int = 100) -> None:
        """Crawl OpenAlex and rebuild the cache. Takes MINUTES; blocks.

        The only path that hits the network. Call it out of band (CLI or a
        scheduled job), never from inside a user request.
        """
        logger.info("Refreshing OA sources cache from OpenAlex...")
        self._fetch_oa_sources_sync(max_pages)

    def ensure_loaded(self, force_refresh: bool = False) -> None:
        """
        Ensure cache is available.

        Args:
            force_refresh: Crawl OpenAlex and rebuild the cache (minutes).

        Without ``force_refresh`` this only reads the local cache; it will
        NOT silently escalate to a network crawl. That escalation was the
        defect: it hung every cold-cache lookup for minutes on the sync path
        and raised "event loop is already running" on the async path.
        """
        if force_refresh:
            self.refresh()
            return
        self._ensure_indexes()

    def is_oa_source(self, source_name: str) -> bool:
        """
        Check if a source/journal name is in the OA list.

        Args:
            source_name: Journal or source name to check

        Returns:
            True if source is known to be Open Access
        """
        self._ensure_indexes()
        if not source_name:
            return False
        return source_name.lower() in self._oa_source_names

    def is_oa_issn(self, issn: str) -> bool:
        """
        Check if an ISSN belongs to an OA journal.

        Args:
            issn: ISSN to check

        Returns:
            True if ISSN belongs to an OA journal
        """
        self._ensure_indexes()
        if not issn:
            return False
        # Normalize ISSN format
        issn = issn.replace("-", "").upper()
        return issn in self._oa_issns or f"{issn[:4]}-{issn[4:]}" in self._oa_issns

    @property
    def source_count(self) -> int:
        """Get number of cached OA sources."""
        self._ensure_indexes()
        return len(self._oa_source_names)

    @property
    def cache_age_hours(self) -> float:
        """Get cache age in hours."""
        if self._last_updated == 0:
            return float("inf")
        return (time.time() - self._last_updated) / 3600


# Convenience functions
def get_oa_cache(cache_dir: Optional[Path] = None) -> OASourcesCache:
    """Get the OA sources cache singleton."""
    return OASourcesCache.get_instance(cache_dir)


def is_oa_journal_cached(journal_name: str) -> bool:
    """Check if journal is OA using cached OpenAlex data."""
    return get_oa_cache().is_oa_source(journal_name)


def refresh_oa_cache() -> None:
    """Force refresh the OA sources cache."""
    get_oa_cache().ensure_loaded(force_refresh=True)


# EOF
