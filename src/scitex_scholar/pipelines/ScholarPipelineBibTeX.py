#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2026-01-22 16:32:41 (ywatanabe)"
# File: /home/ywatanabe/proj/scitex-code/src/scitex/scholar/pipelines/ScholarPipelineBibTeX.py


"""
Functionalities:
  - Processes BibTeX files through parallel paper acquisition pipeline
  - Loads papers from BibTeX parallel download update BibTeX with results
  - Supports resumable processing (skips already downloaded papers)
  - Updates BibTeX with enriched metadata and download status

Dependencies:
  - packages:
    - playwright
    - asyncio

IO:
  - input-files:
    - BibTeX files (.bib)

  - output-files:
    - library/MASTER/{paper_id}/metadata.json (multiple papers)
    - library/MASTER/{paper_id}/main.pdf (multiple papers)
    - library/{project}/{paper_id} -> ../MASTER/{paper_id} (multiple symlinks)
    - {input_bibtex}_processed.bib (enriched BibTeX with download status)
"""

import asyncio
from pathlib import Path
from typing import List, Optional, Union

import scitex_logging as logging
from scitex_session import INJECTED, session

from scitex_scholar.core import Paper, Papers
from scitex_scholar.pipelines.ScholarPipelineParallel import ScholarPipelineParallel
from scitex_scholar.storage import BibTeXHandler

logger = logging.getLogger(__name__)


def _metadata_pending(paper: Paper) -> bool:
    """True when the single pipeline found no metadata for ``paper``.

    ``_step_04_resolve_metadata`` marks that case with a placeholder title
    whose engine list is ``["pending"]``.
    """
    return "pending" in (paper.metadata.basic.title_engines or [])


def _title_text(title: Optional[str]) -> str:
    """Compare titles as words, ignoring case-protecting braces and case."""
    return " ".join((title or "").replace("{", "").replace("}", "").split()).casefold()


def _carry_input_identity(source: Paper, processed: Paper) -> Paper:
    """Keep what the user's BibTeX entry owns on the enriched paper.

    The citation key and entry type are what the manuscript cites, and the
    input title carries the author's case protection ({DNA}); a metadata
    engine returns the same title as plain text. Enrichment adds fields, it
    does not rename the entry or strip its braces.
    """
    for attr in ("_bibtex_key", "_bibtex_entry_type", "_original_bibtex_fields"):
        if hasattr(source, attr):
            setattr(processed, attr, getattr(source, attr))
    source_title = source.metadata.basic.title
    if _title_text(source_title) == _title_text(processed.metadata.basic.title):
        processed.metadata.basic.title = source_title
    return processed


"""Functions & Classes"""


class ScholarPipelineBibTeX:
    """Processes BibTeX files through parallel paper acquisition pipeline"""

    def __init__(
        self,
        num_workers: int = 4,
        browser_mode: str = "stealth",
        base_chrome_profile: str = "system",
    ):
        """Initialize BibTeX pipeline.

        Args:
            num_workers: Number of parallel workers (default: 4)
            browser_mode: Browser mode for all workers ('stealth' or 'interactive')
            base_chrome_profile: Base chrome profile to sync from (default: 'system')
        """
        self.name = self.__class__.__name__
        self.num_workers = num_workers
        self.browser_mode = browser_mode
        self.base_chrome_profile = base_chrome_profile

        # Initialize parallel pipeline
        self.parallel_pipeline = ScholarPipelineParallel(
            num_workers=num_workers,
            browser_mode=browser_mode,
            base_chrome_profile=base_chrome_profile,
        )

        logger.info(
            f"{self.name}: Initialized with {num_workers} workers, mode={browser_mode}"
        )

    async def _process_keeping_inputs_async(
        self, papers: List[Paper], project: Optional[str]
    ) -> List[Paper]:
        """Process every entry; keep the input entry where processing failed.

        An import must finish with the metadata it has: an entry whose
        lookup failed (no DOI found, metadata still pending, a worker error)
        is written back as it was read, not dropped from the output.
        """
        indexed = [
            (index, query)
            for index, paper in enumerate(papers)
            if (query := self.parallel_pipeline.query_for(paper))
        ]
        aligned = await self.parallel_pipeline.process_papers_aligned_async(
            doi_or_title_list=[query for _, query in indexed],
            project=project,
        )
        results = list(papers)
        n_kept = len(papers) - len(indexed)
        for (index, _), processed in zip(indexed, aligned):
            if processed is None or _metadata_pending(processed):
                n_kept += 1
                continue
            results[index] = _carry_input_identity(papers[index], processed)
        if n_kept:
            logger.info(
                f"{self.name}: Kept the input metadata for {n_kept}/{len(papers)} "
                "entries that could not be enriched"
            )
        return results

    async def process_bibtex_file_async(
        self,
        bibtex_path: Union[str, Path],
        project: Optional[str] = None,
        output_bibtex_path: Optional[Union[str, Path]] = None,
    ) -> Papers:
        """Process all papers from a BibTeX file in parallel.

        Args:
            bibtex_path: Path to input BibTeX file
            project: Project name for symlinking (optional)
            output_bibtex_path: Path to save enriched BibTeX (optional, defaults to {input}_processed.bib)

        Returns
        -------
            Papers collection with processed papers
        """
        bibtex_path = Path(bibtex_path)
        if not bibtex_path.exists():
            raise FileNotFoundError(f"BibTeX file not found: {bibtex_path}")

        logger.info(f"{self.name}: Processing BibTeX file: {bibtex_path}")

        # Step 1: Load papers from BibTeX
        bibtex_handler = BibTeXHandler(project=project)
        papers = bibtex_handler.papers_from_bibtex(bibtex_path)

        if not papers:
            logger.warning(f"{self.name}: No papers found in BibTeX file")
            return Papers([], project=project)

        logger.info(f"{self.name}: Loaded {len(papers)} papers from BibTeX")

        # Step 2: Process papers in parallel using ScholarPipelineParallel
        processed_papers = await self._process_keeping_inputs_async(papers, project)

        # Step 3: Save enriched BibTeX with processing results
        if output_bibtex_path is None:
            # Default: save as {input}_processed.bib
            output_bibtex_path = (
                bibtex_path.parent / f"{bibtex_path.stem}_processed.bib"
            )
        else:
            output_bibtex_path = Path(output_bibtex_path)

        # Convert processed papers to Papers collection
        processed_collection = Papers(processed_papers, project=project)

        # Save enriched BibTeX
        bibtex_handler.papers_to_bibtex(
            processed_collection,
            output_path=output_bibtex_path,
        )

        logger.success(
            f"{self.name}: Processed {len(processed_papers)}/{len(papers)} papers"
        )
        logger.success(f"{self.name}: Saved enriched BibTeX: {output_bibtex_path}")

        # Update project bibliography if project specified
        if project:
            try:
                from scitex_scholar.config import ScholarConfig

                config = ScholarConfig()
                bib_handler = BibTeXHandler(project=project, config=config)

                # The processed file holds every input entry (enriched, or as
                # read when enrichment failed) under its original key, so it
                # alone is linked: linking the input too would put each key
                # in the project bibliography twice.
                bib_handler.setup_project_bibliography(
                    project=project,
                    bibtex_files=[output_bibtex_path],
                )

                logger.success(f"{self.name}: Updated project bibliography: {project}")
            except Exception as e:
                logger.warning(f"Failed to update bibliography: {e}")

        return processed_collection

    async def process_bibtex_text_async(
        self,
        bibtex_text: str,
        project: Optional[str] = None,
        output_bibtex_path: Optional[Union[str, Path]] = None,
    ) -> Papers:
        """Process papers from BibTeX text content in parallel.

        Args:
            bibtex_text: BibTeX content as string
            project: Project name for symlinking (optional)
            output_bibtex_path: Path to save enriched BibTeX (optional)

        Returns
        -------
            Papers collection with processed papers
        """
        logger.info(f"{self.name}: Processing BibTeX text content")

        # Step 1: Load papers from BibTeX text
        bibtex_handler = BibTeXHandler(project=project)
        papers = bibtex_handler.papers_from_bibtex(bibtex_text)

        if not papers:
            logger.warning(f"{self.name}: No papers found in BibTeX text")
            return Papers([], project=project)

        logger.info(f"{self.name}: Loaded {len(papers)} papers from BibTeX text")

        # Step 2: Process papers in parallel
        processed_papers = await self._process_keeping_inputs_async(papers, project)

        # Step 3: Save enriched BibTeX if path provided
        processed_collection = Papers(processed_papers, project=project)

        if output_bibtex_path:
            output_bibtex_path = Path(output_bibtex_path)
            bibtex_handler.papers_to_bibtex(
                processed_collection,
                output_path=output_bibtex_path,
            )
            logger.success(f"{self.name}: Saved enriched BibTeX: {output_bibtex_path}")

        logger.success(
            f"{self.name}: Processed {len(processed_papers)}/{len(papers)} papers"
        )

        return processed_collection


@session
def main(
    bibtex: str = None,
    project: str = None,
    output: str = None,
    num_workers: int = 4,
    browser_mode: str = "stealth",
    chrome_profile: str = "system",
    CONFIG=INJECTED,
    logger=INJECTED,
) -> int:
    """Process BibTeX files through parallel paper acquisition pipeline.

    Parameters
    ----------
    bibtex : str
        Path to BibTeX file (required)
    project : str
        Project name for symlinking (optional)
    output : str
        Output BibTeX path (default: {input}_processed.bib)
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
    if not bibtex:
        logger.error("No BibTeX file provided. Use --bibtex")
        return 1

    bibtex_path = Path(bibtex)
    if not bibtex_path.exists():
        logger.error(f"BibTeX file not found: {bibtex_path}")
        return 1

    logger.info(f"Processing BibTeX file: {bibtex_path}")
    logger.info(f"Workers: {num_workers}")
    logger.info(f"Project: {project or 'None'}")

    # Create BibTeX pipeline
    bibtex_pipeline = ScholarPipelineBibTeX(
        num_workers=num_workers,
        browser_mode=browser_mode,
        base_chrome_profile=chrome_profile,
    )

    # Run pipeline
    papers = asyncio.run(
        bibtex_pipeline.process_bibtex_file_async(
            bibtex_path=bibtex_path,
            project=project,
            output_bibtex_path=output,
        )
    )

    logger.success(f"BibTeX processing complete: {len(papers)} papers processed")
    return 0


if __name__ == "__main__":
    main()

"""
python -m scitex_scholar.pipelines.ScholarPipelineBibTeX \
    --bibtex ./data/scholar/bib_files/neurovista.bib \
    --project neurovista \
    --num-workers 8 \
    --chrome-profile system \
    --browser-mode interactive
"""

# EOF
