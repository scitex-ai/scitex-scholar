#!/usr/bin/env python3
# Timestamp: "2026-01-24 (ywatanabe)"
# File: /home/ywatanabe/proj/scitex-python/src/scitex/scholar/storage/_mixins/_symlink_handlers.py

"""
Symlink handling mixin for LibraryManager.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional

import scitex_logging as logging

from scitex_scholar._library_names import family_name, leads_to, link_name

from ...config.core._path_helpers import sanitize_collection_name
from .._project_reconcile import add_project_to_master

logger = logging.getLogger(__name__)


class SymlinkHandlersMixin:
    """Mixin providing symlink handling methods."""

    def _generate_readable_name(
        self,
        comprehensive_metadata: Dict,
        master_storage_path: Path,
        authors: Optional[List[str]] = None,
        year: Optional[int] = None,
        journal: Optional[str] = None,
    ) -> str:
        """Generate readable symlink name from metadata."""
        # GUARDED, not declared (PS-233): scitex-dict is not a core dependency
        # of this distribution, so the import is wrapped and fails loudly with
        # the distribution to install rather than a bare ModuleNotFoundError.
        try:
            from scitex_dict import DotDict
        except ImportError as exc:
            raise ImportError(
                "SymlinkHandlersMixin needs scitex-dict (DotDict), which is not "
                "installed. Install it with: pip install scitex-dict"
            ) from exc

        from scitex_scholar.config.core._path_helpers import sanitize_filename

        # Extract author
        first_author = "Unknown"
        if authors and len(authors) > 0:
            first_author = family_name(authors[0])
            first_author = "".join(c for c in first_author if c.isalnum() or c == "-")[
                :20
            ]

        # Format year
        if isinstance(year, DotDict):
            year = None

        if isinstance(year, str) and year.isdigit():
            year = int(year)

        year_str = f"{year:04d}" if isinstance(year, int) else "0000"

        # Clean journal name
        journal_clean = "Unknown"
        if journal:
            journal_clean = sanitize_filename(
                journal, self.config.path_manager.constraints
            )[:30]
            if not journal_clean:
                journal_clean = "Unknown"

        # Get citation count and impact factor
        cc, if_val = self._extract_cc_and_if(comprehensive_metadata)

        # Count PDFs
        pdf_files = list(master_storage_path.glob("*.pdf"))
        n_pdfs = len(pdf_files)

        readable_name = f"PDF-{n_pdfs:02d}_CC-{cc:06d}_IF-{int(if_val):03d}_{year_str}_{first_author}_{journal_clean}"
        return readable_name

    def _extract_cc_and_if(self, comprehensive_metadata: Dict) -> tuple:
        """Extract citation count and impact factor from metadata."""
        if "metadata" in comprehensive_metadata:
            metadata_section = comprehensive_metadata.get("metadata", {})
            cc_val = metadata_section.get("citation_count", {})
            if isinstance(cc_val, dict):
                cc = cc_val.get("total", 0) or 0
            else:
                cc = cc_val or 0

            publication_section = metadata_section.get("publication", {})
            if_val = publication_section.get("impact_factor", 0.0) or 0.0
        else:
            cc_val = comprehensive_metadata.get("citation_count", 0)
            if isinstance(cc_val, dict):
                cc = cc_val.get("total", 0) or 0
            else:
                cc = cc_val or 0

            if_val = (
                comprehensive_metadata.get("journal_impact_factor")
                or comprehensive_metadata.get("impact_factor")
                or comprehensive_metadata.get("publication", {}).get("impact_factor")
            )
            if isinstance(if_val, dict):
                if_val = if_val.get("value", 0.0) or 0.0
            else:
                if_val = if_val or 0.0

        return cc, if_val

    def update_symlink(
        self,
        master_storage_path: Path,
        project: str,
        metadata: Optional[Dict] = None,
        library: Optional[Path] = None,
    ) -> Optional[Path]:
        """Update project symlink to reflect current paper status.

        ``library`` holds the paper, if it is not the library of the settings.
        """
        try:
            if metadata is None:
                metadata_file = master_storage_path / "metadata.json"
                if metadata_file.exists():
                    with open(metadata_file) as f:
                        metadata = json.load(f)
                else:
                    logger.warning(f"No metadata found for {master_storage_path.name}")
                    return None

            # Extract metadata from nested structure if needed
            if metadata is None:
                return None
            if "metadata" in metadata:
                meta_section = metadata.get("metadata", {})
                basic_section = meta_section.get("basic", {})
                pub_section = meta_section.get("publication", {})
                authors = basic_section.get("authors")
                year = basic_section.get("year")
                journal = pub_section.get("journal")
            else:
                authors = metadata.get("authors")
                year = metadata.get("year")
                journal = metadata.get("journal")

            readable_name = self._generate_readable_name(
                comprehensive_metadata=metadata,
                master_storage_path=master_storage_path,
                authors=authors,
                year=year,
                journal=journal,
            )

            return self._create_project_symlink(
                master_storage_path=master_storage_path,
                project=project,
                readable_name=readable_name,
                library=library,
            )
        except Exception as exc_:
            logger.error(
                f"Failed to update symlink for {master_storage_path.name}: {exc_}"
            )
            return None

    def _library_of(self, master_storage_path: Path) -> Path:
        """The library that holds the paper.

        MASTER may be a link to another disk, and the path one on that disk: the
        library of the settings is asked first.
        """
        master = Path(master_storage_path).parent
        library = Path(self.config.path_manager.dirs["library_dir"])
        if (library / "MASTER").resolve() == master.resolve():
            return library
        if master.name != "MASTER":
            raise ValueError(f"{master} is not the MASTER folder of a library")
        return master.parent

    def _create_project_symlink(
        self,
        master_storage_path: Path,
        project: str,
        readable_name: str,
        library: Optional[Path] = None,
    ) -> Optional[Path]:
        """Create symlink in project directory pointing to primary storage."""
        try:
            library = Path(library or self._library_of(master_storage_path))
            constraints = self.config.path_manager.constraints
            project_dir = library / sanitize_collection_name(project, constraints)
            if project_dir.name.upper() == "MASTER":
                raise ValueError("MASTER is no project")
            project_dir.mkdir(parents=True, exist_ok=True)
            master_id = master_storage_path.name
            readable_name = link_name(project_dir, readable_name, master_id)
            symlink_path = project_dir / readable_name

            # Remove old symlinks pointing to the same primary entry
            for existing_link in project_dir.iterdir():
                if not existing_link.is_symlink():
                    continue

                try:
                    if existing_link.name != readable_name and leads_to(
                        existing_link, master_id
                    ):
                        logger.debug(f"Removing old symlink: {existing_link.name}")
                        existing_link.unlink()
                except Exception as e:
                    logger.debug(f"Skipping broken symlink {existing_link.name}: {e}")
                    continue

            # Create new symlink
            if not symlink_path.exists():
                target = Path("..", "MASTER", master_id)
                if not (project_dir.resolve() / target).exists():
                    # The folder of the project is a link to another place
                    target = library.resolve() / "MASTER" / master_id
                symlink_path.unlink(missing_ok=True)  # it leads nowhere
                symlink_path.symlink_to(target)
                logger.success(f"Created project symlink: {symlink_path} -> {target}")
            else:
                logger.debug(f"Project symlink already exists: {symlink_path}")

            # The commands that list or export a project read it in the record
            add_project_to_master(library, master_id, project_dir.name)
            return symlink_path

        except Exception as exc_:
            logger.warning(f"Failed to create project symlink: {exc_}")
            return None

    def _create_project_local_symlink(
        self,
        master_storage_path: Path,
        readable_name: str,
    ) -> Optional[Path]:
        """Create symlink inside the project's own directory tree.

        Target location: ``{project_dir}/.scitex/scholar/library/{project}/{readable_name}``
        Target of symlink: absolute path to the primary storage entry.

        This mirrors the ``~/.scitex/scholar/library/{project}/`` view directly
        inside the user's code project so papers are visible alongside source code.

        Args:
            master_storage_path: Absolute path to the primary entry directory.
            readable_name: Human-readable symlink name (PDF-xx_CC-... format).

        Returns
        -------
            Path to the created symlink, or None on failure.
        """
        if not getattr(self, "project_dir", None):
            return None
        if not self.project or self.project in ("master", "MASTER"):
            return None

        try:
            local_lib = (
                Path(self.project_dir)
                / ".scitex"
                / "scholar"
                / "library"
                / self.project
            )
            local_lib.mkdir(parents=True, exist_ok=True)

            master_id = master_storage_path.name
            readable_name = link_name(local_lib, readable_name, master_id)
            symlink_path = local_lib / readable_name

            # Remove stale symlinks pointing to the same primary entry
            for existing in local_lib.iterdir():
                if not existing.is_symlink():
                    continue
                try:
                    if existing.name != readable_name and leads_to(
                        existing, master_id
                    ):
                        existing.unlink()
                except Exception as exc:
                    # Stale-symlink cleanup is best-effort; failure just
                    # leaves the old entry in place. Log at debug so real
                    # issues (permissions, symlink loop) are diagnosable.
                    logger.debug(
                        f"Stale symlink cleanup skipped ({existing}): "
                        f"{type(exc).__name__}: {exc}"
                    )

            if not symlink_path.exists():
                # Use absolute path — relative would break across project moves
                # The id stays the last part, also when the paper's folder is a link
                symlink_path.symlink_to(master_storage_path.parent.resolve() / master_id)
                logger.success(
                    f"Created project-local symlink: {symlink_path} -> {master_storage_path}"
                )
            return symlink_path

        except Exception as exc_:
            logger.warning(f"Failed to create project-local symlink: {exc_}")
            return None

    def _ensure_project_symlink(
        self,
        title: str,
        year: Optional[int] = None,
        authors: Optional[List[str]] = None,
        paper_id: str = None,
        master_storage_path: Path = None,
    ) -> None:
        """Ensure project symlink exists for paper in the primary library."""
        try:
            if not paper_id or not master_storage_path:
                return

            project_lib_path = (
                self.config.path_manager.get_scholar_library_path() / self.project
            )
            project_lib_path.mkdir(parents=True, exist_ok=True)

            paper_info = {"title": title, "year": year, "authors": authors or []}
            readable_paths = self._call_path_manager_get_storage_paths(
                paper_info=paper_info, collection_name=self.project
            )
            readable_name = link_name(
                project_lib_path, readable_paths["readable_name"], paper_id
            )
            symlink_path = project_lib_path / readable_name
            relative_path = f"../MASTER/{paper_id}"

            if not symlink_path.exists():
                symlink_path.symlink_to(relative_path)
                logger.info(
                    f"Created project symlink: {readable_name} -> {relative_path}"
                )
        except Exception as exc_:
            logger.debug(f"Error creating project symlink: {exc_}")


# EOF
