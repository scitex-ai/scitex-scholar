#!/usr/bin/env python3
# Timestamp: "2026-01-22 (ywatanabe)"
# File: src/scitex/scholar/pipelines/ScholarPipelineParallel.py
"""
Functionalities:
  - Orchestrates parallel paper acquisition using multiple browser profiles
  - Distributes DOI/title queries across N workers (default: 4)
  - Each worker uses ScholarPipelineSingle with dedicated chrome profile
  - Supports resumable processing (skips completed papers)
  - Checks the cached institutional session once before spawning workers
    (never logs in; skips SSO-dependent steps when a login is required)

Dependencies:
  - packages:
    - playwright
    - asyncio

IO:
  - input-files:
    - None (starts from queries or Papers collection)

  - output-files:
    - library/MASTER/{paper_id}/metadata.json (multiple papers)
    - library/MASTER/{paper_id}/main.pdf (multiple papers)
    - library/{project}/{paper_id} -> ../MASTER/{paper_id} (multiple symlinks)
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, List, Optional

import scitex_logging as logging
from scitex_browser.core import ChromeProfileManager
from scitex_session import INJECTED, session

from scitex_scholar.auth import ScholarAuthManager
from scitex_scholar.auth.ScholarAuthManager import (
    SESSION_AUTHENTICATED,
    SESSION_NOT_CONFIGURED,
)
from scitex_scholar.core import Paper

if TYPE_CHECKING:
    from scitex_scholar.core.Papers import Papers
from scitex_scholar.pipelines.ScholarPipelineSingle import ScholarPipelineSingle

logger = logging.getLogger(__name__)

"""Functions & Classes"""


class ScholarPipelineParallel:
    """Orchestrates parallel paper acquisition using multiple workers"""

    def __init__(
        self,
        num_workers: int = 4,
        browser_mode: str = "stealth",
        base_chrome_profile: str = "system",
    ):
        """Initialize parallel pipeline.

        Args:
            num_workers: Number of parallel workers (default: 4)
            browser_mode: Browser mode for all workers ('stealth' or 'interactive')
            base_chrome_profile: Base chrome profile to sync from (default: 'system')
        """
        self.name = self.__class__.__name__
        self.num_workers = num_workers
        self.browser_mode = browser_mode
        self.base_chrome_profile = base_chrome_profile

        logger.info(
            f"{self.name}: Initialized with {num_workers} workers, mode={browser_mode}"
        )

    async def _resolve_institutional_access_async(self) -> bool:
        """Decide once, before spawning workers, whether SSO steps may run.

        A batch never logs in: it reads the cached session state only, so it
        cannot prompt for, fill in or otherwise handle credentials. When a
        provider is configured but its session is missing or expired, the
        SSO-dependent steps (browser, PDF URLs, PDF download) are skipped for
        every paper with a single warning, and metadata enrichment continues.

        Returns
        -------
            True when the browser steps run (valid session, or no provider
            configured so access is anonymous); False when they are skipped.
        """
        state = await ScholarAuthManager().session_state_async()
        if state == SESSION_AUTHENTICATED:
            logger.success(f"{self.name}: Institutional session is valid")
            return True
        if state == SESSION_NOT_CONFIGURED:
            logger.info(
                f"{self.name}: No institutional provider configured; "
                "PDF steps run anonymously (open access only)"
            )
            return True
        logger.warning(
            f"{self.name}: Institutional SSO login required (no valid cached "
            "session). Skipping SSO-dependent steps (PDF URL discovery and "
            "download) for this import; metadata enrichment continues. To "
            "fetch PDFs later, log in with `scitex-scholar auth login` and "
            "re-run the import."
        )
        return False

    def _prepare_worker_profiles(self, num_workers: int = None) -> List[str]:
        """Prepare chrome profiles for each worker by syncing from base profile.

        Args:
            num_workers: Number of workers to prepare (defaults to self.num_workers)

        Returns
        -------
            List of worker profile names
        """
        workers_to_prepare = (
            num_workers if num_workers is not None else self.num_workers
        )

        logger.info(
            f"{self.name}: Preparing {workers_to_prepare} worker profiles from '{self.base_chrome_profile}'..."
        )

        worker_profiles = []
        for i in range(workers_to_prepare):
            worker_profile_name = f"{self.base_chrome_profile}_worker_{i}"
            worker_profiles.append(worker_profile_name)

            # Sync from base profile using ChromeProfileManager.
            # Resolve chrome_cache_dir lazily from ScholarConfig so that
            # scitex_browser stays oblivious to scholar (one-way dep).
            from scitex_scholar.config import ScholarConfig

            _scholar_cfg = ScholarConfig()
            profile_manager = ChromeProfileManager(
                worker_profile_name,
                chrome_cache_dir=_scholar_cfg.get_cache_chrome_dir(
                    worker_profile_name
                ).parent,
            )
            success = profile_manager.sync_from_profile(self.base_chrome_profile)

            if success:
                logger.debug(f"{self.name}: Worker {i}: Profile synced successfully")
            else:
                logger.warning(
                    f"{self.name}: Worker {i}: Profile sync failed, will create fresh profile"
                )

        logger.success(
            f"{self.name}: All worker profiles prepared: {', '.join(worker_profiles)}"
        )
        return worker_profiles

    async def _process_paper_with_worker_async(
        self,
        doi_or_title: str,
        project: Optional[str],
        worker_id: int,
        worker_profile: str,
        institutional_access: bool = True,
    ) -> Optional[Paper]:
        """Process a single paper using a dedicated worker.

        Args:
            doi_or_title: DOI or title string
            project: Project name for symlinking
            worker_id: Worker ID for logging
            worker_profile: Chrome profile name for this worker
            institutional_access: False skips the SSO-dependent steps

        Returns
        -------
            Paper object if successful, None otherwise
        """
        logger.info(
            f"{self.name}: Worker {worker_id}: Processing '{doi_or_title[:50]}...'"
        )

        try:
            # Create dedicated pipeline for this worker
            pipeline = ScholarPipelineSingle(
                browser_mode=self.browser_mode,
                chrome_profile=worker_profile,
                institutional_access=institutional_access,
            )

            # Process paper using single pipeline
            # Returns (paper, symlink_path) tuple
            paper, _symlink_path = await pipeline.process_single_paper(
                doi_or_title=doi_or_title,
                project=project,
            )

            logger.success(
                f"{self.name}: Worker {worker_id}: Completed '{doi_or_title[:50]}...'"
            )
            return paper

        except Exception as e:
            logger.error(
                f"{self.name}: Worker {worker_id}: Failed '{doi_or_title[:50]}...': {e}"
            )
            return None

    async def process_papers_from_list_async(
        self,
        doi_or_title_list: List[str],
        project: Optional[str] = None,
    ) -> List[Paper]:
        """Process multiple papers in parallel from a list of DOIs/titles.

        Args:
            doi_or_title_list: List of DOI or title strings
            project: Project name for symlinking (optional)

        Returns
        -------
            List of successfully processed Paper objects
        """
        aligned = await self.process_papers_aligned_async(
            doi_or_title_list=doi_or_title_list, project=project
        )
        return [paper for paper in aligned if paper is not None]

    async def process_papers_aligned_async(
        self,
        doi_or_title_list: List[str],
        project: Optional[str] = None,
    ) -> List[Optional[Paper]]:
        """Process papers in parallel, keeping one result slot per query.

        Args:
            doi_or_title_list: List of DOI or title strings
            project: Project name for symlinking (optional)

        Returns
        -------
            A list aligned with ``doi_or_title_list``: the processed Paper, or
            None where that query failed. A caller holding the input records
            (a BibTeX import) uses the alignment to keep the metadata it
            already has for the queries that failed.
        """
        if not doi_or_title_list:
            logger.warning(f"{self.name}: Empty input list, nothing to process")
            return []

        total = len(doi_or_title_list)

        # Cap workers by number of papers (no point having more workers than papers)
        effective_workers = min(self.num_workers, total)

        logger.info(
            f"{self.name}: Starting parallel processing of {total} papers with {effective_workers} workers"
        )

        # Step 1: Decide once whether SSO-dependent steps run (never logs in)
        institutional_access = await self._resolve_institutional_access_async()

        # Step 2: Prepare worker profiles -- only the browser steps use them
        if institutional_access:
            worker_profiles = self._prepare_worker_profiles(
                num_workers=effective_workers
            )
        else:
            worker_profiles = [self.base_chrome_profile] * effective_workers

        # Step 3: Create task queue with semaphore for concurrency control
        semaphore = asyncio.Semaphore(effective_workers)

        async def process_with_semaphore(
            doi_or_title: str, index: int
        ) -> Optional[Paper]:
            """Process one paper with semaphore control."""
            async with semaphore:
                worker_id = index % effective_workers
                worker_profile = worker_profiles[worker_id]

                logger.info(
                    f"{self.name}: [{index + 1}/{total}] Assigned to Worker {worker_id}"
                )

                return await self._process_paper_with_worker_async(
                    doi_or_title=doi_or_title,
                    project=project,
                    worker_id=worker_id,
                    worker_profile=worker_profile,
                    institutional_access=institutional_access,
                )

        # Step 4: Create tasks for all papers
        tasks = [
            process_with_semaphore(doi_or_title, i)
            for i, doi_or_title in enumerate(doi_or_title_list)
        ]

        # Step 5: Process with controlled parallelism
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Step 6: Normalise failures to None, keeping one slot per query
        aligned: List[Optional[Paper]] = []
        errors = 0
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"{self.name}: Paper {i + 1} raised exception: {result}")
                errors += 1
                aligned.append(None)
            else:
                aligned.append(result)
        n_ok = sum(1 for paper in aligned if paper is not None)

        # Summary
        logger.info(f"\n{'=' * 60}")
        logger.info(f"{self.name}: Parallel Processing Complete")
        logger.info(f"  Total: {total}")
        logger.info(f"  Successful: {n_ok}")
        logger.info(f"  Failed: {total - n_ok}")
        logger.info(f"  Errors: {errors}")
        logger.info(f"  Workers: {effective_workers}")
        logger.info(f"{'=' * 60}\n")

        return aligned

    @staticmethod
    def query_for(paper: Paper) -> Optional[str]:
        """Return the query used to process ``paper``: its DOI, else its title."""
        return paper.metadata.id.doi or paper.metadata.basic.title or None

    async def process_papers_from_collection_async(
        self,
        papers: Papers,
        project: Optional[str] = None,
    ) -> List[Paper]:
        """Process multiple papers in parallel from a Papers collection.

        Args:
            papers: Papers collection
            project: Project name for symlinking (optional, uses papers.project if None)

        Returns
        -------
            List of successfully processed Paper objects
        """
        # Extract DOIs or titles from papers
        doi_or_title_list = []
        for paper in papers:
            query = self.query_for(paper)
            if query:
                doi_or_title_list.append(query)
            else:
                logger.warning(f"{self.name}: Paper has no DOI or title, skipping")

        # Use project from Papers collection if not specified
        if project is None and hasattr(papers, "project"):
            project = papers.project

        return await self.process_papers_from_list_async(
            doi_or_title_list=doi_or_title_list,
            project=project,
        )


@session
def main(
    dois: str = None,
    titles: str = None,
    project: str = None,
    num_workers: int = 4,
    browser_mode: str = "stealth",
    chrome_profile: str = "system",
    CONFIG=INJECTED,
    logger=INJECTED,
) -> int:
    """Orchestrate parallel paper acquisition pipeline.

    Parameters
    ----------
    dois : str
        Comma-separated DOIs (e.g., '10.1038/...,10.1016/...')
    titles : str
        Comma-separated paper titles
    project : str
        Project name for symlinking (optional)
    num_workers : int
        Number of parallel workers (default: 4)
    browser_mode : str
        Browser mode: 'stealth' or 'interactive' (default: stealth)
    chrome_profile : str
        Base Chrome profile name to sync from (default: system)

    Returns
    -------
    int
        Exit status code (0 for success)
    """
    # Parse input queries
    queries = []
    if dois:
        queries.extend(dois.split(","))
    if titles:
        queries.extend(titles.split(","))

    if not queries:
        logger.error("No queries provided. Use --dois or --titles")
        return 1

    logger.info(f"Processing {len(queries)} queries with {num_workers} workers")

    # Create parallel pipeline
    parallel_pipeline = ScholarPipelineParallel(
        num_workers=num_workers,
        browser_mode=browser_mode,
        base_chrome_profile=chrome_profile,
    )

    # Run pipeline
    papers = asyncio.run(
        parallel_pipeline.process_papers_from_list_async(
            doi_or_title_list=queries,
            project=project,
        )
    )

    logger.success(f"Parallel processing complete: {len(papers)} papers processed")
    return 0


if __name__ == "__main__":
    main()

# Usage:
#     # With DOIs (4 workers)
#     python -m scitex_scholar.pipelines.ScholarPipelineParallel \
#         --dois "10.1212/wnl.0000000000200348,10.1038/s41598-017-02626-y" \
#         --project neurovista \
#         --num-workers 4 \
#         --browser-mode stealth \
#         --chrome-profile system
#
#     # With titles (2 workers)
#     python -m scitex_scholar.pipelines.ScholarPipelineParallel \
#         --titles "Attention Is All You Need,BERT: Pre-training" \
#         --project transformers \
#         --num-workers 2
#
#     # Mixed DOIs and titles (8 workers)
#     python -m scitex_scholar.pipelines.ScholarPipelineParallel \
#         --dois "10.1038/s41593-025-01990-7" \
#         --titles "Neural State Monitoring in the Treatment of Epilepsy" \
#         --project epilepsy \
#         --num-workers 8

# EOF
