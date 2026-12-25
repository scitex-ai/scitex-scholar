#!/usr/bin/env python3
# Timestamp: "2026-01-24 (ywatanabe)"
# File: /home/ywatanabe/proj/scitex-python/src/scitex/scholar/core/_mixins/_pdf_download.py

"""
PDF download mixin for Scholar class.

Provides PDF downloading functionality from DOIs and BibTeX files.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from itertools import islice, zip_longest
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple, Union

import scitex_logging as logging

from scitex_scholar.auth.core.AuthenticationGateway import AuthenticationGateway
from scitex_scholar.config.core._path_helpers import stored_paper_id
from scitex_scholar.pdf_download.ScholarPDFDownloader import ScholarPDFDownloader

if TYPE_CHECKING:
    from ..Paper import Paper, PathMetadata
    from ..Papers import Papers

logger = logging.getLogger(__name__)


def _name_first(record: PathMetadata, pdf: Path, method: str) -> None:
    """Name ``pdf`` first in a paper's record, before the PDFs named already.

    ``pdfs_engines`` says for each of ``pdfs`` how it came into the library.
    """
    # A library may have moved: the folder and the name tell the file.
    old = zip_longest(record.pdfs, record.pdfs_engines, fillvalue="unknown")
    others = [
        (path, engine)
        for path, engine in islice(old, len(record.pdfs))
        if Path(path).parts[-2:] != pdf.parts[-2:]
    ]
    record.pdfs = [str(pdf), *(path for path, _ in others)]
    record.pdfs_engines = [method, *(engine for _, engine in others)]


class PDFDownloadMixin:
    """Mixin providing PDF download methods."""

    async def download_pdfs_from_dois_async(
        self,
        dois: List[str],
        output_dir: Optional[Path] = None,
        max_concurrent: int = 1,
    ) -> Dict[str, int]:
        """Download the PDFs of these DOIs into the library, one after the other.

        Args:
            dois: List of DOI strings
            output_dir: Not used: a PDF is stored with its paper in the library
            max_concurrent: Not used: one browser takes one paper at a time

        Returns
        -------
            Dictionary with download statistics
        """
        results = {"downloaded": 0, "failed": 0, "errors": 0}
        if not dois:
            return results

        manager = self._browser_manager
        _, context = await manager.get_authenticated_browser_and_context_async()
        try:
            gateway = AuthenticationGateway(
                auth_manager=self._auth_manager,
                browser_manager=manager,
                config=self.config,
            )
            downloader = ScholarPDFDownloader(context=context, config=self.config)
            for doi in dois:
                logger.info(f"{self.name}: Processing DOI: {doi}")
                try:
                    await gateway.prepare_context_async(doi=doi, context=context)
                    urls = await self._find_urls_for_doi_async(doi, context)
                    stored = await self._download_into_library(
                        doi, urls.get("urls_pdf") or [], downloader
                    )
                    results["downloaded" if stored else "failed"] += 1
                except Exception as e:
                    logger.error(f"{self.name}: Failed to process {doi}: {e}")
                    results["errors"] += 1
                    results["failed"] += 1
        finally:
            await manager.close()
        logger.info(f"{self.name}: PDF download complete: {results}")
        return results

    async def _download_into_library(
        self, doi: str, pdf_urls: List, downloader
    ) -> Optional[Path]:
        """Store the first PDF these addresses give; None if none gives one."""
        with tempfile.TemporaryDirectory() as folder:
            for entry in pdf_urls:
                url = entry.get("url") if isinstance(entry, dict) else entry
                if not url:
                    continue
                pdf = await downloader.download_from_url(
                    pdf_url=url, output_path=Path(folder) / "paper.pdf", doi=doi
                )
                if pdf and Path(pdf).exists():
                    paper_id, paper = await self._paper_with_doi(doi)
                    context = getattr(downloader, "context", None)
                    by_hand = getattr(context, "_scitex_is_manual_mode", False)
                    method = "manual_download" if by_hand else "automated"
                    return self._store_downloaded_pdf(
                        paper_id, paper, Path(pdf), method
                    )
        logger.warning(f"{self.name}: No PDF could be downloaded for DOI: {doi}")
        return None

    async def _paper_with_doi(self, doi: str) -> Tuple[str, Paper]:
        """The stored paper with this DOI, or a new one with its metadata."""
        from ..Paper import Paper
        from ..Papers import Papers

        paper_id = stored_paper_id(doi, self.config.get_library_master_dir())
        if self._library_manager.has_metadata(paper_id):
            return paper_id, self._library_manager.load_stored_paper(paper_id)
        paper = Paper()
        paper.metadata.set_doi(doi)
        paper = (await self.enrich_papers_async(Papers([paper])))[0]
        paper.container.scitex_id = paper_id
        return paper_id, paper

    def _store_downloaded_pdf(
        self, paper_id: str, paper: Paper, pdf: Path, method: str = "automated"
    ) -> Optional[Path]:
        """Put ``pdf`` beside the record of ``paper`` and name it there.

        A PDF that may be of another paper never replaces an earlier one.
        """
        from scitex_scholar.pipelines._pdf_identity import is_pdf_of

        doi = paper.metadata.id.doi
        folder = self.config.get_library_master_dir() / paper_id
        stored = folder / f"DOI_{doi.replace('/', '_').replace(':', '_')}.pdf"
        if not is_pdf_of(pdf, paper):
            told = (
                f"{self.name}: The PDF downloaded for {doi} shows neither this DOI "
                "nor the title on its first pages."
            )
            if stored.exists():
                logger.warning(f"{told} The PDF in the library stays.")
                return None
            logger.warning(f"{told} Please check that it is this paper.")
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pdf, stored)

        _name_first(paper.metadata.path, stored, method)
        paper.container.pdf_size_bytes = stored.stat().st_size
        self._library_manager.save_paper_incremental(paper_id, paper)
        if self.project not in ["master", "MASTER"]:
            self._library_manager.update_symlink(
                master_storage_path=folder, project=self.project
            )
        logger.success(f"{self.name}: Downloaded PDF for {doi}: {stored}")
        return stored

    def download_pdfs_from_dois(
        self, dois: List[str], output_dir: Optional[Path] = None
    ) -> Dict[str, int]:
        """Download PDFs for given DOIs.

        Args:
            dois: List of DOI strings
            output_dir: Output directory (uses config default if None)

        Returns
        -------
            Dictionary with download statistics
        """
        return asyncio.run(self.download_pdfs_from_dois_async(dois, output_dir))

    def download_pdfs_from_bibtex(
        self,
        bibtex_input: Union[str, Path, Papers],
        output_dir: Optional[Path] = None,
    ) -> Dict[str, int]:
        """Download PDFs from BibTeX file or Papers collection.

        Args:
            bibtex_input: BibTeX file path, content string, or Papers collection
            output_dir: Output directory (uses config default if None)

        Returns
        -------
            Dictionary with download statistics
        """
        from ..Papers import Papers

        if isinstance(bibtex_input, Papers):
            papers = bibtex_input
        else:
            papers = self.load_bibtex(bibtex_input)

        dois = [paper.metadata.id.doi for paper in papers if paper.metadata.id.doi]

        if not dois:
            logger.warning(f"{self.name}: No papers with DOIs found in BibTeX input")
            return {"downloaded": 0, "failed": 0, "errors": 0}

        logger.info(
            f"{self.name}: Found {len(dois)} papers with DOIs "
            f"out of {len(papers)} total papers"
        )

        return self.download_pdfs_from_dois(dois, output_dir)


# EOF
