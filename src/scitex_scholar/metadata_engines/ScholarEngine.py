#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2025-10-13 11:01:42 (ywatanabe)"
# File: src/scitex_scholar/metadata_engines/ScholarEngine.py
# ----------------------------------------
from __future__ import annotations

import os

__FILE__ = "./src/scitex/scholar/metadata_engines/ScholarEngine.py"
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------
import json

__FILE__ = __file__

import asyncio
import hashlib
import time
from typing import Dict, List, Optional

import scitex_logging as logging
from tqdm import tqdm

from scitex_scholar._utils.text._same_paper import is_same_paper
from scitex_scholar._utils.text._title_match import title_score
from scitex_scholar.config import ScholarConfig

from .individual import (
    ArXivEngine,
    CrossRefEngine,
    CrossRefLocalEngine,
    OpenAlexEngine,
    OpenAlexLocalEngine,
    PubMedEngine,
    SemanticScholarEngine,
    URLDOIEngine,
)

logger = logging.getLogger(__name__)


class ScholarEngine:
    """Aggregates metadata from multiple engines for enrichment."""

    def __init__(
        self,
        engines: List[str] = None,
        config: ScholarConfig = None,
        use_cache=True,
        clear_cache=False,
        email: str | None = None,
    ):
        self.name = self.__class__.__name__
        self.email = email
        self.config = config if config else ScholarConfig()
        _engines_resolved = self.config.resolve("engines", engines)
        self.engines: List[str] = (
            list(_engines_resolved)
            if isinstance(_engines_resolved, (list, tuple))
            else []
        )
        self.use_cache = self.config.resolve("use_cache_engine", use_cache)
        self._engine_instances = {}
        self.rotation_manager = None

        # Initialize cache
        self._setup_cache(clear_cache)

    def _setup_cache(self, clear_cache=False):
        """Setup cache directory and files."""
        self.cache_dir = self.config.path_manager.get_cache_engine_dir()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_file = self.cache_dir / "search_results.json"

        if clear_cache and self.cache_file.exists():
            self.cache_file.unlink()
            logger.info(f"{self.name}Cleared engine search cache")

        self._load_cache()

    def _load_cache(self):
        """Load cache from file."""
        if self.use_cache and self.cache_file.exists():
            try:
                with open(self.cache_file, "r") as f:
                    self._cache = json.load(f)
                # self._cache = stx.io.load(self.cache_file)
            except Exception as exc:
                logger.debug(
                    f"ScholarEngine cache unreadable at {self.cache_file}, "
                    f"resetting ({type(exc).__name__}: {exc})"
                )
                self._cache = {}
        else:
            self._cache = {}

    def _save_cache(self):
        """Save cache to file."""
        if self.use_cache:
            try:
                with open(self.cache_file, "w") as f:
                    json.dump(self._cache, f, indent=2)
                # stx.io.save(self._cache, self.cache_file)
            except Exception as e:
                logger.warning(f"Failed to save engine cache: {e}")

    def _get_cache_key(self, title: str = None, doi: str = None, **kwargs):
        """Generate cache key for search parameters."""
        params = {"title": title, "doi": doi, **kwargs}
        # Remove None values
        params = {k: v for k, v in params.items() if v is not None}
        # Create hash from sorted params
        import json

        param_str = json.dumps(params, sort_keys=True)
        return hashlib.md5(param_str.encode()).hexdigest()

    async def search_async(
        self, title: str = None, doi: str = None, **kwargs
    ) -> Optional[Dict[str, Dict]]:
        """Search all engines and return combined results."""

        def _build_readable_query_str(title, doi):
            # Log failure if no results found
            query_str = (
                f"title: {title}"
                if title
                else f"doi: {doi}"
                if doi
                else "unknown query"
            )
            N_PRINT = 50
            if len(query_str) < N_PRINT:
                return query_str
            else:
                return f"{query_str[:N_PRINT]}..."

        # Check cache first
        cache_key = self._get_cache_key(title, doi, **kwargs)
        asked = {"title": title, "doi": doi, **kwargs}
        cached = self._cache.get(cache_key) if self.use_cache else None
        # Caches written before 1.35 also hold failed requests and other papers.
        if self._has_answer(cached, asked) and self._is_what_was_asked(cached, asked):
            logger.debug("Using cached search result")
            return cached

        self._attempted_engines = set()

        if self.rotation_manager:
            paper_info = {"title": title, **kwargs}
            engine_order = self.rotation_manager.get_optimal_engine_order(
                paper_info, self.engines, max_engines=len(self.engines)
            )
        else:
            engine_order = self.engines

        tasks, asked_engines = [], []
        for engine_name in engine_order:
            engine = self._get_engine(engine_name)
            if engine:
                self._attempted_engines.add(engine_name)
                task = self._search_engine_with_timeout(
                    engine, engine_name, title, doi, **kwargs
                )
                tasks.append(task)
                asked_engines.append(engine_name)

        results = await asyncio.gather(*tasks, return_exceptions=True)

        engine_results = {}
        for engine_name, result in zip(asked_engines, results):
            if isinstance(result, Exception):
                logger.debug(f"Error from {engine_name}: {result}")
                continue
            if result:
                logger.debug(
                    f"{engine_name} returned title: {result.get('basic', {}).get('title', 'N/A')}"
                )
                engine_results[engine_name] = result

        combined_result = self._combine_metadata(engine_results, asked)

        query_str = _build_readable_query_str(title, doi)

        if not combined_result:
            logger.fail(f"No metadata found for {query_str}")
            return None

        if self.use_cache:
            self._cache[cache_key] = combined_result
            self._save_cache()

        logger.success(f"Metadata retrieved for this query: {query_str}")

        return combined_result

    async def search_batch_async(
        self,
        titles: List[str] = None,
        dois: List[str] = None,
    ) -> List[Optional[Dict[str, Dict]]]:
        """Search multiple papers in batch with parallel processing."""

        def _print_stats(queries, results):
            failed_queries = []
            found_count = 0

            for query, result in zip(queries, results):
                if isinstance(result, Exception):
                    failed_queries.append((query, str(result)))
                elif result and result.get("id", {}).get("doi"):
                    found_count += 1
                else:
                    failed_queries.append((query, "No metadata found"))

            n_total = len(queries)
            success_rate = (
                round(100.0 * found_count / n_total, 1) if n_total > 0 else 0.0
            )

            msg = f"Search engines found {found_count}/{n_total} DOIs from publications (= {success_rate}%)"
            if found_count == n_total:
                logger.success(msg)
            else:
                logger.warning(msg)
                for query, error in failed_queries:
                    logger.fail(f"Failed query '{query}': {error}")

        if dois:
            batched_metadata = [await self.search_async(doi=doi) for doi in tqdm(dois)]
            _print_stats(dois, batched_metadata)
            return batched_metadata

        if titles:
            batched_metadata = [
                await self.search_async(title=title) for title in tqdm(titles)
            ]
            _print_stats(titles, batched_metadata)
            return batched_metadata

        return []

    def _get_engine(self, name: str):
        if name not in self._engine_instances:
            engine_classes = {
                "URL": URLDOIEngine,
                "CrossRef": CrossRefEngine,
                "CrossRefLocal": CrossRefLocalEngine,
                "OpenAlex": OpenAlexEngine,
                "OpenAlexLocal": OpenAlexLocalEngine,
                "PubMed": PubMedEngine,
                "Semantic_Scholar": SemanticScholarEngine,
                "arXiv": ArXivEngine,
            }
            if name in engine_classes:
                if name == "url_doi_engine":
                    self._engine_instances[name] = engine_classes[name](
                        email=self.email
                    )
                elif name == "CrossRefLocal":
                    # Get API URL from config (supports SCITEX_SCHOLAR_CROSSREF_API_URL env var)
                    api_url = self.config.resolve(
                        "crossref_api_url", default="http://127.0.0.1:3333"
                    )
                    self._engine_instances[name] = engine_classes[name](
                        email=self.email, api_url=api_url
                    )
                elif name == "OpenAlexLocal":
                    # Get API URL from config (supports SCITEX_SCHOLAR_OPENALEX_API_URL env var)
                    api_url = self.config.resolve(
                        "openalex_api_url", default="http://127.0.0.1:31292"
                    )
                    self._engine_instances[name] = engine_classes[name](
                        email=self.email, api_url=api_url
                    )
                else:
                    self._engine_instances[name] = engine_classes[name](
                        email=self.email
                    )
        return self._engine_instances.get(name)

    async def _search_engine_with_timeout(
        self,
        engine,
        engine_name: str,
        title: str = None,
        doi: str = None,
        timeout: int = 15,
        **kwargs,
    ):
        """Search single engine with timeout."""
        try:
            # Record attempt if rotation manager available
            if self.rotation_manager:
                start_time = time.time()

            # Create search task
            loop = asyncio.get_event_loop()
            search_task = loop.run_in_executor(
                None, lambda: engine.search(title=title, doi=doi, **kwargs)
            )

            # Wait with timeout
            result = await asyncio.wait_for(search_task, timeout=timeout)

            # Record success
            if self.rotation_manager and result:
                response_time = time.time() - start_time
                self.rotation_manager.record_attempt(
                    engine_name,
                    {"title": title, **kwargs},
                    success=True,
                    response_time=response_time,
                )

            return result

        except asyncio.TimeoutError:
            logger.debug(f"Timeout from {engine_name}")
            if self.rotation_manager:
                self.rotation_manager.record_attempt(
                    engine_name, {"title": title, **kwargs}, success=False
                )
            return None
        except Exception as exc:
            logger.debug(f"Error from {engine_name}: {exc}")
            if self.rotation_manager:
                self.rotation_manager.record_attempt(
                    engine_name, {"title": title, **kwargs}, success=False
                )
            return None

    @staticmethod
    def _has_answer(metadata: Optional[Dict], asked: Dict) -> bool:
        """Whether the record says anything that was not in the question.

        An engine that failed or found nothing gives back the title or the
        DOI it was asked for.
        """

        def plain(value) -> str:
            text = str(value).strip().casefold()
            for prefix in ("https://doi.org/", "http://doi.org/"):
                text = text.removeprefix(prefix)
            return text

        def leaves(value):
            if isinstance(value, (list, tuple)):
                return [leaf for item in value for leaf in leaves(item)]
            return [] if value in (None, "", False) else [plain(value)]

        known = {leaf for value in asked.values() for leaf in leaves(value)}
        return any(
            leaf not in known
            for section, fields in (metadata or {}).items()
            if section != "system" and isinstance(fields, dict)
            for key, value in fields.items()
            if not key.endswith("_engines")
            for leaf in leaves(value)
        )

    @staticmethod
    def _is_what_was_asked(metadata: Dict, asked: Dict) -> bool:
        """Whether the record is the paper asked for.

        A DOI names one paper; a title given with it only guards against a
        wrong DOI, so a typing error in it does no harm.
        """
        title = asked.get("title")
        if not title:
            return True
        basic = metadata.get("basic") or {}
        if asked.get("doi") and title_score(title, basic.get("title")):
            return True
        return is_same_paper(
            title,
            basic.get("title"),
            subtitle=basic.get("subtitle"),
            year=asked.get("year"),
            found_year=basic.get("year"),
            authors=asked.get("authors"),
            found_authors=basic.get("authors"),
        )

    @staticmethod
    def _is_one_paper(one: Dict, other: Dict) -> bool:
        """Whether two records of the same question describe one paper."""
        dois = [str((m.get("id") or {}).get("doi") or "").lower() for m in (one, other)]
        if dois[0] and dois[0] == dois[1]:
            return True
        a, b = one.get("basic") or {}, other.get("basic") or {}
        if not a.get("title") or not b.get("title"):
            return True
        return is_same_paper(
            a["title"],
            b["title"],
            subtitle=b.get("subtitle"),
            year=a.get("year"),
            found_year=b.get("year"),
            authors=a.get("authors"),
            found_authors=b.get("authors"),
        )

    def _combine_metadata(
        self, engine_results: Dict[str, Dict], asked: Dict
    ) -> Optional[Dict]:
        """One record from the answers that are the paper asked for, or None."""
        answers = {
            name: metadata
            for name, metadata in engine_results.items()
            if self._has_answer(metadata, asked)
        }
        valid_engines: Dict[str, Dict] = {}
        for name, metadata in answers.items():
            found = (metadata.get("basic") or {}).get("title")
            if not self._is_what_was_asked(metadata, asked):
                logger.warning(f"{name} found another paper, not used: {found}")
            elif not all(
                self._is_one_paper(kept, metadata) for kept in valid_engines.values()
            ):
                logger.warning(f"{name} has another paper of this title, not used")
            else:
                valid_engines[name] = metadata

        if not valid_engines:
            return None

        # Start with the first valid engine as base
        base_metadata = list(valid_engines.values())[0].copy()

        # Merge all other valid engines
        for engine_name, metadata in list(valid_engines.items())[1:]:
            base_metadata = self._merge_metadata_structures(base_metadata, metadata)

        # The DOI as it was asked for: databases differ in upper and lower case.
        doi = (asked.get("doi") or "").split("doi.org/")[-1]
        ids = base_metadata.get("id") or {}
        if doi and str(ids.get("doi") or "").lower() == doi.lower():
            ids["doi"] = doi

        # Track all attempted searches
        if "system" not in base_metadata:
            base_metadata["system"] = {}

        for engine_name in self.engines:
            key = f"searched_by_{engine_name}"
            base_metadata["system"][key] = engine_name in valid_engines

        return base_metadata

    def _merge_metadata_structures(self, base: Dict, additional: Dict) -> Dict:
        """Merge two metadata structures with engine priority."""
        merged = base.copy()
        engine_priority = {
            "URL": 6,
            "CrossRefLocal": 5,
            "OpenAlexLocal": 5,
            "CrossRef": 4,
            "OpenAlex": 3,
            "Semantic_Scholar": 2,
            "PubMed": 1,
            "arXiv": 1,
        }

        def rank(engines) -> int:
            if isinstance(engines, str):
                engines = [engines]
            return engine_priority.get(engines[0] if engines else "", 0)

        # First and last page describe one range: both from the same engine.
        additional = {name: dict(data) for name, data in additional.items()}
        pages = additional.get("publication", {})
        if merged.get("publication", {}).get("first_page") and pages.get("first_page"):
            keys = ("first_page", "last_page")
            if rank(pages.get("first_page_engines")) > rank(
                merged["publication"].get("first_page_engines")
            ):
                for key in keys:
                    merged["publication"][key] = None
                    merged["publication"][f"{key}_engines"] = []
            else:
                for key in keys:
                    pages.pop(key, None)

        for section, section_data in additional.items():
            if section not in merged:
                merged[section] = section_data.copy()
                continue

            for key, value in section_data.items():
                if key.endswith("_engines") or value is None:
                    continue

                current_value = merged[section].get(key)
                current_engines = merged[section].get(f"{key}_engines")
                new_engines = section_data.get(f"{key}_engines")

                if not isinstance(new_engines, (str, list)) or not new_engines:
                    continue

                # Initialize engine lists if needed
                if not isinstance(current_engines, list):
                    current_engines = [current_engines] if current_engines else []
                    merged[section][f"{key}_engines"] = current_engines

                # Convert single engine to list
                if isinstance(new_engines, str):
                    new_engines = [new_engines]

                should_replace = False
                if current_value is None:
                    should_replace = True
                elif engine_priority.get(new_engines[0], 0) > engine_priority.get(
                    current_engines[0] if current_engines else "", 0
                ):
                    should_replace = True
                elif isinstance(value, list) and isinstance(current_value, list):
                    if len(value) > len(current_value):
                        should_replace = True
                elif isinstance(value, str) and isinstance(current_value, str):
                    # The longer text is the fuller abstract or title. For the
                    # venue, longer means nothing ("Machine-mediated learning"
                    # is not a better "Machine Learning"): priority decides.
                    if section != "publication" and len(value) > len(current_value):
                        should_replace = True

                if should_replace:
                    merged[section][key] = value
                    merged[section][f"{key}_engines"] = new_engines
                elif current_value == value:
                    # Add new engines to list if value is the same
                    for new_engine in new_engines:
                        if new_engine not in current_engines:
                            current_engines.append(new_engine)

        return merged


if __name__ == "__main__":
    import asyncio
    from pprint import pformat

    from scitex_scholar.metadata_engines.ScholarEngine import ScholarEngine

    async def main_async():
        # Query
        TITLE = "Attention is All You Need"
        TITLE = "Epileptic seizure forecasting with long short-term memory (LSTM) neural networks"
        # DOI = "10.1038/nature14539"

        # Example: Unified Engine
        engine = ScholarEngine(use_cache=False)
        outputs = {}

        # Search by Title
        outputs["metadata_by_title"] = await engine.search_async(
            title=TITLE,
        )

        # # Search by DOI
        # outputs["metadata_by_doi"] = await engine.search_async(
        #     doi=DOI,
        # )

        for k, v in outputs.items():
            logger.info("----------------------------------------")
            logger.info(k)
            logger.info("----------------------------------------")
            logger.info(pformat(v))
            time.sleep(1)

    asyncio.run(main_async())

# python -m scitex_scholar.engines.ScholarEngine

# EOF
