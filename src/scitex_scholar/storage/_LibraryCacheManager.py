#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2025-08-12 14:26:28 (ywatanabe)"
# File: /home/ywatanabe/proj/scitex_repo/src/scitex/scholar/storage/_LibraryCacheManager.py
# ----------------------------------------
from __future__ import annotations

import os

__FILE__ = __file__
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------

"""Result caching and Scholar library management for DOI resolution."""

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import scitex_logging as logging

from scitex_scholar._library_files import read_record, write_record
from scitex_scholar._library_names import family_name, link_name
from scitex_scholar.config import ScholarConfig

logger = logging.getLogger(__name__)


def _read_fields(record_file: Path) -> Dict[str, Any]:
    """A record's fields side by side, as records of earlier versions have them."""
    record = read_record(record_file)
    nested = record.get("metadata")
    if not isinstance(nested, dict):
        return record
    sections = [nested.get(name) or {} for name in ("basic", "publication", "id")]
    return {**record, **sections[0], **sections[1], **sections[2]}


class LibraryCacheManager:
    """Handles DOI caching, result persistence, and retrieval.

    Responsibilities:
    - Scholar library checking and DOI retrieval
    - DOI caching and result persistence
    - Unresolved entry tracking
    - Project symlink management
    - Library integration and file management
    """

    def __init__(
        self,
        project: Optional[str] = None,
        config: Optional[ScholarConfig] = None,
    ):
        """Initialize result cache manager.

        Args:
            config: ScholarConfig instance
            project: Project name for library organization
        """
        self.config = config or ScholarConfig()
        self.project = self.config.resolve("project", project)
        logger.debug(f"LibraryCacheManager initialized for project: {project}")

    def is_doi_stored(
        self,
        title: str,
        year: Optional[int] = None,
    ) -> Optional[str]:
        """Check if DOI already exists in the primary Scholar library before making API requests.

        Args:
            title: Paper title to search for
            year: Publication year (optional, for better matching)

        Returns:
            DOI string if found in library, None otherwise
        """
        try:
            if not title:
                return None

            master_dir = self.config.get_library_master_dir()
            if not master_dir.exists():
                return None

            title_lower = title.lower().strip()
            for paper_dir in master_dir.iterdir():
                if paper_dir.is_dir() and len(paper_dir.name) == 8:
                    metadata_file = paper_dir / "metadata.json"
                    if metadata_file.exists():
                        try:
                            metadata = _read_fields(metadata_file)
                            stored_title = (metadata.get("title") or "").lower().strip()
                            stored_year = metadata.get("year")
                            stored_doi = metadata.get("doi")

                            title_match = stored_title == title_lower
                            year_match = (
                                year is None
                                or stored_year is None
                                or stored_year == year
                            )

                            if title_match and year_match and stored_doi:
                                logger.info(
                                    f"DOI found in master Scholar library: {stored_doi} (paper_id: {paper_dir.name})"
                                )
                                return stored_doi

                        except (ValueError, KeyError) as e:
                            logger.debug(
                                f"Error reading metadata from {metadata_file}: {e}"
                            )
                            continue
            return None

        except Exception as e:
            logger.debug(f"Error checking master Scholar library: {e}")
            return None

    def save_entry(
        self,
        title: str,
        doi: Optional[str] = None,
        year: Optional[int] = None,
        authors: Optional[List[str]] = None,
        source: Optional[str] = None,
        metadata: Optional[Dict] = None,
        bibtex_source: Optional[str] = None,
        force_symlink: Optional[bool] = True,
    ) -> bool:
        """Save paper entry - automatically routes to resolved or unresolved.

        Args:
            title: Paper title
            doi: DOI if resolved (None for unresolved)
            year: Publication year
            authors: List of authors
            source: DOI resolution source
            metadata: Additional metadata
            bibtex_source: BibTeX source information

        Returns:
            True if saved successfully
        """
        if doi:
            return self._save_resolved_entry(
                title,
                doi,
                year,
                authors,
                source,
                metadata,
            )
        else:
            return self._save_unresolved_entry(
                title,
                year,
                authors,
                bibtex_source,
                force_symlink,
            )

    def _save_resolved_entry(
        self,
        title: str,
        doi: str,
        year: Optional[int] = None,
        authors: Optional[List[str]] = None,
        source: Optional[str] = None,
        metadata: Optional[Dict] = None,
    ) -> bool:
        """Add what is given to the stored record; nothing in it is emptied."""
        from ._LibraryManager import LibraryManager

        names = ("journal", "publisher", "abstract", "issn", "volume", "issue")
        given = {name: (metadata or {}).get(name) for name in names}
        try:
            manager = LibraryManager(project=self.project, config=self.config)
            manager.save_resolved_paper(
                title=title,
                doi=doi,
                year=year,
                authors=authors,
                source=source,
                project=self.project,
                **given,
            )
            return True
        except Exception as exc_:
            logger.error(f"Error saving to Scholar library: {exc_}")
            return False

    def _save_unresolved_entry(
        self,
        title: str,
        year: Optional[int] = None,
        authors: Optional[List[str]] = None,
        bibtex_source: Optional[str] = None,
        force_symlink: Optional[bool] = True,
    ) -> bool:
        try:
            storage_path, readable_name, paper_id = (
                self.config.path_manager.get_paper_storage_paths(
                    title=title, year=year, authors=authors, project="MASTER"
                )
            )

            # Ensure the primary-store directory exists BEFORE writing metadata
            storage_path.mkdir(parents=True, exist_ok=True)

            metadata_file = storage_path / "metadata.json"
            if metadata_file.exists():
                logger.debug(f"Unresolved entry already exists: {paper_id}")
                return True

            unresolved_metadata = {
                "title": title,
                "title_source": bibtex_source if bibtex_source else "input",
                "year": year,
                "year_source": (bibtex_source if bibtex_source and year else "input"),
                "authors": authors or [],
                "authors_source": (
                    bibtex_source if bibtex_source and authors else "input"
                ),
                "doi": None,
                "doi_source": None,
                "doi_resolution_failed": True,
                "doi_last_attempt": datetime.now().isoformat(),
                "scholar_id": paper_id,
                "created_at": datetime.now().isoformat(),
                "resolution_status": "unresolved",
                "journal": None,
            }

            write_record(metadata_file, unresolved_metadata)

            logger.info(f"Saved unresolved entry: {paper_id} ({title[:50]}...)")

            self._ensure_project_symlink(
                title,
                authors,
                year,
                None,
                paper_id,
                force_symlink=force_symlink,
            )
            return True

        except Exception as exc_:
            logger.error(f"Error saving unresolved entry: {exc_}")
            return False

    # # Loud
    # def _ensure_project_symlink(
    #     self,
    #     title: str,
    #     authors: Optional[List[str]] = None,
    #     year: Optional[int] = None,
    #     journal: Optional[str] = None,
    #     paper_id: Optional[str] = None,
    #     force_symlink: Optional[bool] = True,
    # ) -> bool:
    #     try:
    #         if not paper_id:
    #             _, _, paper_id = (
    #                 self.config.path_manager.get_paper_storage_paths(
    #                     title=title,
    #                     year=year,
    #                     authors=authors,
    #                     project="primary",
    #                 )
    #             )

    #         readable_name = self._generate_readable_name(
    #             authors, year, journal
    #         )
    #         project_dir = self.config.path_manager.get_library_project_dir(
    #             self.project
    #         )
    #         symlink_path = project_dir / readable_name
    #         relative_path = f"../MASTER/{paper_id}"

    #         if symlink_path.exists() or symlink_path.is_symlink():
    #             symlink_path.unlink()

    #         symlink_path.symlink_to(relative_path)
    #         logger.success(
    #             f"Created symlink:\n{symlink_path} -> {relative_path}"
    #         )
    #         return True

    #     except Exception as exc_:
    #         logger.error(f"Error ensuring project symlink: {exc_}")
    #         return False

    def _ensure_project_symlink(
        self,
        title: str,
        authors: Optional[List[str]] = None,
        year: Optional[int] = None,
        journal: Optional[str] = None,
        paper_id: Optional[str] = None,
        force_symlink: Optional[bool] = True,
    ) -> bool:
        try:
            if not paper_id:
                _, _, paper_id = self.config.path_manager.get_paper_storage_paths(
                    title=title,
                    year=year,
                    authors=authors,
                    project="MASTER",
                )

            readable_name = self._generate_readable_name(authors, year, journal)
            project_dir = self.config.path_manager.get_library_project_dir(self.project)
            readable_name = link_name(project_dir, readable_name, paper_id)
            symlink_path = project_dir / readable_name
            relative_path = f"../MASTER/{paper_id}"

            # Check if symlink already points to correct target
            if symlink_path.is_symlink():
                existing_target = symlink_path.readlink()
                if str(existing_target) == relative_path:
                    return True
                symlink_path.unlink()
            elif symlink_path.exists():
                symlink_path.unlink()

            symlink_path.symlink_to(relative_path)
            logger.success(f"Created symlink:\n{symlink_path} -> {relative_path}")

            # Sync container.projects in primary metadata so the field stays
            # consistent with the filesystem symlink.
            try:
                from scitex_scholar.storage._project_reconcile import (
                    add_project_to_master,
                )

                library_root = self.config.path_manager.get_library_master_dir().parent
                add_project_to_master(library_root, paper_id, self.project)
            except Exception as exc_meta:
                logger.warning(
                    f"Symlink created but failed to update container.projects: {exc_meta}"
                )

            return True

        except Exception as exc_:
            logger.error(f"Error ensuring project symlink: {exc_}")
            return False

    def _generate_readable_name(
        self,
        authors: Optional[List[str]] = None,
        year: Optional[int] = None,
        journal: Optional[str] = None,
    ) -> str:
        """Generate human-readable name for symlink.

        Args:
            title: Paper title
            year: Publication year
            journal: Journal name

        Returns:
            Human-readable name
        """
        # Get first author's last name
        if authors and len(authors) > 0:
            first_author = family_name(authors[0])
        else:
            first_author = "Unknown"

        # Year
        year_str = str(year) if year else "Unknown"

        # Journal (clean up for filename usage)
        if journal:
            # Clean journal name for filename usage, keep it as-is but remove problematic chars
            journal_cleaned = "".join(c for c in journal if c.isalnum() or c in "._-")
            journal = journal_cleaned if journal_cleaned else "Unknown"
        else:
            journal = "Unknown"

        # Format: AUTHOR-YEAR-JOURNAL
        readable_name = f"{first_author}-{year_str}-{journal}"

        # Clean up filename
        readable_name = "".join(c for c in readable_name if c.isalnum() or c in "._-")
        return readable_name

    def get_unresolved_entries(self, project_name: Optional[str] = None) -> List[Dict]:
        """Get list of unresolved entries from Scholar library.

        Args:
            project_name: Project name (None for current project)

        Returns:
            List of unresolved entry dictionaries
        """
        try:
            collection_name = project_name or self.project
            collection_dir = self.config.path_manager.get_library_project_dir(
                collection_name
            )

            if not collection_dir.exists():
                return []

            unresolved_entries = []

            # Search through all paper directories
            for paper_dir in collection_dir.iterdir():
                if paper_dir.is_dir() and len(paper_dir.name) == 8:
                    metadata_file = paper_dir / "metadata.json"
                    if metadata_file.exists():
                        try:
                            metadata = _read_fields(metadata_file)

                            # Check if entry is unresolved
                            if (
                                metadata.get("doi_resolution_failed")
                                or metadata.get("resolution_status") == "unresolved"
                                or not metadata.get("doi")
                            ):
                                unresolved_entries.append(
                                    {
                                        "paper_id": paper_dir.name,
                                        "title": metadata.get("title", "Unknown"),
                                        "year": metadata.get("year"),
                                        "authors": metadata.get("authors", []),
                                        "last_attempt": metadata.get(
                                            "doi_last_attempt"
                                        ),
                                        "metadata_file": str(metadata_file),
                                    }
                                )

                        except (ValueError, KeyError) as e:
                            logger.debug(
                                f"Error reading metadata from {metadata_file}: {e}"
                            )
                            continue

            logger.info(
                f"Found {len(unresolved_entries)} unresolved entries in {collection_name}"
            )
            return unresolved_entries

        except Exception as e:
            logger.error(f"Error getting unresolved entries: {e}")
            return []

    def copy_bibtex_to_library(
        self, bibtex_path: str, project_name: Optional[str] = None
    ) -> str:
        """Copy BibTeX file to Scholar library for reference.

        Args:
            bibtex_path: Path to BibTeX file
            project_name: Project name (None for current project)

        Returns:
            Path to copied BibTeX file in library
        """
        try:
            collection_name = project_name or self.project
            collection_dir = self.config.get_library_project_info_dir(collection_name)

            # Copy BibTeX file to collection directory
            bibtex_source = Path(bibtex_path)
            bibtex_dest = collection_dir / f"{bibtex_source.name}"

            shutil.copy2(bibtex_source, bibtex_dest)
            logger.info(f"Copied BibTeX to library: {bibtex_dest}")

            return str(bibtex_dest)

        except Exception as e:
            logger.error(f"Error copying BibTeX to library: {e}")
            return ""

    def get_cache_statistics(self) -> Dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with cache statistics
        """
        try:
            master_dir = self.config.get_library_master_dir()

            if not master_dir.exists():
                return {
                    "total_papers": 0,
                    "resolved_papers": 0,
                    "unresolved_papers": 0,
                }

            total_papers = 0
            resolved_papers = 0
            unresolved_papers = 0

            for paper_dir in master_dir.iterdir():
                if paper_dir.is_dir() and len(paper_dir.name) == 8:
                    total_papers += 1
                    metadata_file = paper_dir / "metadata.json"

                    if metadata_file.exists():
                        try:
                            metadata = _read_fields(metadata_file)

                            if metadata.get("doi"):
                                resolved_papers += 1
                            else:
                                unresolved_papers += 1
                        except Exception as exc:
                            logger.debug(
                                f"DOI-resolution scan: unreadable metadata "
                                f"{metadata_file} ({type(exc).__name__}: {exc})"
                            )
                            unresolved_papers += 1
                    else:
                        unresolved_papers += 1

            return {
                "total_papers": total_papers,
                "resolved_papers": resolved_papers,
                "unresolved_papers": unresolved_papers,
                "resolution_rate": (
                    resolved_papers / total_papers if total_papers > 0 else 0
                ),
            }

        except Exception as e:
            logger.error(f"Error getting cache statistics: {e}")
            return {"error": str(e)}


if __name__ == "__main__":
    # Example usage
    from pathlib import Path

    logger.info("LibraryCacheManager Test:")

    # This would require a real config in practice
    # manager = LibraryCacheManager(config, "test_project")

    logger.info("Note: Full testing requires ScholarConfig instance")
    logger.info("Core functionality:")
    logger.info("- is_doi_stored(): Search for existing DOIs")
    logger.info("- save_to_scholar_library(): Cache resolved DOIs")
    logger.error("- save_unresolved_entry(): Track failed resolutions")
    logger.info("- get_unresolved_entries(): List papers needing resolution")
    logger.info("- get_cache_statistics(): Get cache metrics")

# EOF
