#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2025-09-30 04:18:54 (ywatanabe)"
# File: src/scitex_scholar/storage/ScholarLibrary.py
# ----------------------------------------
from __future__ import annotations

import json
import os

__FILE__ = __file__
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------

from copy import copy
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union

from scitex_scholar._library_files import paper_name, read_text
from scitex_scholar.config import ScholarConfig
from scitex_scholar.config.core._PathManager import PathManager

if TYPE_CHECKING:
    from scitex_scholar.core.Paper import Paper

from ._LibraryCacheManager import LibraryCacheManager
from ._LibraryManager import LibraryManager
from .BibTeXHandler import BibTeXHandler


def _config_for(library: Path, config: ScholarConfig) -> ScholarConfig:
    """``config`` with the library in the folder ``library``; itself unchanged."""
    if library.resolve() == config.path_manager.dirs["library_dir"].resolve():
        return config
    config = copy(config)
    config.path_manager = PathManager(scholar_dir=library.parent)
    return config


class ScholarLibrary:
    """Unified Scholar library management combining cache and storage operations."""

    def __init__(
        self, project: Union[str, Path] = None, config: Optional[ScholarConfig] = None
    ):
        """Initialize ScholarLibrary.

        Args:
            project: Project name (str) or library directory path (Path)
            config: Optional ScholarConfig instance
        """
        self.config = config or ScholarConfig()

        if isinstance(project, Path):
            # The folder of a library, or of a project in one
            whole = project.name == "library"
            library = project if whole else project.parent
            if library.name == "library":
                self.config = _config_for(library, self.config)
            self.project = (
                self.config.resolve("project", None)
                if whole
                else project.name if project.is_dir() else project.stem
            )
        else:
            self.project = self.config.resolve("project", project)

        self._cache_manager = LibraryCacheManager(
            project=self.project, config=self.config
        )
        self._library_manager = LibraryManager(project=self.project, config=self.config)
        self.bibtex_handler = BibTeXHandler(project=self.project, config=self.config)

    def load_paper(self, library_id: str) -> Dict[str, Any]:
        """Read a stored metadata record by ID. Raise FileNotFoundError if absent."""
        if (
            not library_id
            or library_id in {".", ".."}
            or any(char in library_id for char in ("/", "\\", "\x00"))
        ):
            raise ValueError("Expected a single library ID")
        root = self.config.path_manager.library_dir
        record = json.loads(read_text(root, paper_name(library_id)))
        if not isinstance(record, dict):
            raise ValueError("Stored paper metadata must be a JSON object")
        return record

    def _extract_primitive(self, value):
        """Extract primitive value from DotDict or nested structure."""
        # GUARDED, not declared (PS-233). scitex-dict arrives transitively via
        # scitex-session; the guard is loud rather than silent when it does
        # not, and names the distribution to install.
        try:
            from scitex_dict import DotDict
        except ImportError as exc:
            raise ImportError(
                "ScholarLibrary needs scitex-dict (DotDict), which is not "
                "installed. Install it with: pip install scitex-dict"
            ) from exc

        if value is None:
            return None
        if isinstance(value, DotDict):
            # Convert DotDict to plain dict first
            value = dict(value)
        if isinstance(value, dict):
            # For nested dict structures, return as-is (will be handled by save_resolved_paper)
            return value
        # Return primitive types as-is
        return value

    def save_paper(self, paper: "Paper", force: bool = False) -> Optional[str]:
        """Save paper to library with explicit parameters.

        A paper that is there already is only filled where its record is empty,
        unless ``paper`` was read from the library, or with ``force``.

        Supports both old flat Paper and new Pydantic Paper structures.
        """
        # Check if this is a Pydantic Paper (has metadata attribute)
        if hasattr(paper, "metadata"):
            # New Pydantic Paper structure
            return self._library_manager.save_resolved_paper(
                paper_data=paper, project=self.project, replace=force or None
            )
        else:
            # Old flat Paper structure (legacy support)
            paper_dict = paper.to_dict() if hasattr(paper, "to_dict") else {}

            return self._library_manager.save_resolved_paper(
                # Required fields
                title=self._extract_primitive(
                    getattr(paper, "title", paper_dict.get("title", ""))
                ),
                doi=self._extract_primitive(
                    getattr(paper, "doi", paper_dict.get("doi", ""))
                ),
                # Optional bibliographic fields
                year=self._extract_primitive(
                    getattr(paper, "year", paper_dict.get("year"))
                ),
                authors=self._extract_primitive(
                    getattr(paper, "authors", paper_dict.get("authors"))
                ),
                journal=self._extract_primitive(
                    getattr(paper, "journal", paper_dict.get("journal"))
                ),
                abstract=self._extract_primitive(
                    getattr(paper, "abstract", paper_dict.get("abstract"))
                ),
                # Additional bibliographic fields
                volume=self._extract_primitive(
                    getattr(paper, "volume", paper_dict.get("volume"))
                ),
                issue=self._extract_primitive(
                    getattr(paper, "issue", paper_dict.get("issue"))
                ),
                pages=self._extract_primitive(
                    getattr(paper, "pages", paper_dict.get("pages"))
                ),
                publisher=self._extract_primitive(
                    getattr(paper, "publisher", paper_dict.get("publisher"))
                ),
                issn=self._extract_primitive(
                    getattr(paper, "issn", paper_dict.get("issn"))
                ),
                # Enrichment fields
                citation_count=self._extract_primitive(
                    getattr(paper, "citation_count", paper_dict.get("citation_count"))
                ),
                impact_factor=self._extract_primitive(
                    getattr(
                        paper,
                        "journal_impact_factor",
                        paper_dict.get("journal_impact_factor"),
                    )
                ),
                # Source tracking
                doi_source=self._extract_primitive(
                    getattr(paper, "doi_source", paper_dict.get("doi_source"))
                ),
                title_source=self._extract_primitive(
                    getattr(paper, "title_source", paper_dict.get("title_source"))
                ),
                abstract_source=self._extract_primitive(
                    getattr(paper, "abstract_source", paper_dict.get("abstract_source"))
                ),
                # Library management
                library_id=self._extract_primitive(
                    getattr(paper, "library_id", paper_dict.get("library_id"))
                ),
                project=self.project,
            )

    def papers_from_bibtex(self, bibtex_input: Union[str, Path]) -> List["Paper"]:
        """Create Papers from BibTeX file or content."""
        return self.bibtex_handler.papers_from_bibtex(bibtex_input)

    def paper_from_bibtex_entry(self, entry: Dict[str, Any]) -> Optional["Paper"]:
        """Convert BibTeX entry to Paper."""
        return self.bibtex_handler.paper_from_bibtex_entry(entry)

    def check_existing_doi(
        self, title: str, year: Optional[int] = None
    ) -> Optional[str]:
        """Check if DOI exists in library."""
        return self._cache_manager.is_doi_stored(title, year)


if __name__ == "__main__":
    # Implement main guard to demonstrate typical usage of this script
    def main():
        pass

    main()

# EOF
