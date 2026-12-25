#!/usr/bin/env python3
# File: src/scitex_scholar/storage/_bibtex/_merging.py
"""Multi-file merge and deduplication for :class:`~..BibTeXHandler.BibTeXHandler`."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union

import scitex_logging as logging

from ._entries import EntryIndex, add_keys, alias_keys, free_key, merge, moved_key_text

if TYPE_CHECKING:
    from scitex_scholar.core.Paper import Paper
    from scitex_scholar.core.Papers import Papers

logger = logging.getLogger(__name__)

__all__ = ["BibTeXMergingMixin"]


class BibTeXMergingMixin:
    """Merge several BibTeX files into one, reconciling duplicate papers."""

    def merge_bibtex_files(
        self,
        file_paths: List[Union[str, Path]],
        output_path: Optional[Union[str, Path]] = None,
        dedup_strategy: str = "smart",
        return_details: bool = False,
        validate: bool = True,
    ) -> Union[Papers, Dict[str, Any]]:
        """Merge multiple BibTeX files intelligently handling duplicates.

        Args:
            file_paths: List of BibTeX files to merge
            output_path: Optional path to save merged BibTeX
            dedup_strategy: 'smart' (merge metadata), 'keep_first', 'keep_all'
            return_details: If True, return dict with papers and metadata
            validate: If True, validate all files before merging

        Returns:
            Merged Papers collection, or dict with 'papers', 'file_papers', 'stats'
        """
        from ...core.Papers import Papers

        # Validate all files before merging
        if validate:
            from .._BibTeXValidator import BibTeXValidator

            validator = BibTeXValidator()
            can_merge, results = validator.validate_before_merge(file_paths)

            if not can_merge:
                error_msgs = []
                for result in results:
                    if result.has_errors:
                        for error in result.errors:
                            error_msgs.append(f"{result.file_path}: {error}")
                raise ValueError(
                    "Cannot merge BibTeX files due to validation errors:\n"
                    + "\n".join(error_msgs)
                )

            # Log warnings
            for result in results:
                if result.has_warnings:
                    for warning in result.warnings:
                        logger.warning(f"BibTeX {result.file_path}: {warning}")

        all_papers = []
        file_papers = {}  # Track which papers came from which file
        duplicate_stats = {
            "total_input": 0,
            "duplicates_found": 0,
            "duplicates_merged": 0,
            "unique_papers": 0,
            "files_processed": [],
            "files_failed": [],
        }

        # Load all papers from files
        for file_path in file_paths:
            file_path = Path(file_path)
            try:
                papers = self.papers_from_bibtex(file_path)
                all_papers.extend(papers)
                file_papers.setdefault(file_path.stem, []).extend(papers)
                duplicate_stats["total_input"] += len(papers)
                duplicate_stats["files_processed"].append(file_path)
                logger.info(f"Loaded {len(papers)} papers from {file_path}")
            except Exception as e:
                duplicate_stats["files_failed"].append(file_path)
                logger.error(f"The entries of {file_path} are missing: {e}")

        if dedup_strategy != "keep_all":
            all_papers = self._deduplicate_papers(
                all_papers, strategy=dedup_strategy, stats=duplicate_stats
            )
        duplicate_stats["unique_papers"] = len(all_papers)
        self._separate_keys(all_papers, duplicate_stats)
        merged_papers = Papers(all_papers)

        # Save if output path provided
        if output_path:
            self.papers_to_bibtex_with_sources(
                merged_papers,
                output_path,
                source_files=duplicate_stats["files_processed"],
                file_papers=file_papers,
                stats=duplicate_stats,
            )

        # Log statistics
        logger.info(
            f"Merge complete: {duplicate_stats['unique_papers']} unique papers "
            f"from {duplicate_stats['total_input']} total "
            f"({duplicate_stats['duplicates_found']} duplicates)"
        )

        if return_details:
            return {
                "papers": merged_papers,
                "file_papers": file_papers,
                "stats": duplicate_stats,
            }
        else:
            return merged_papers

    def _deduplicate_papers(
        self,
        papers: List[Paper],
        strategy: str = "smart",
        stats: Optional[Dict] = None,
    ) -> List[Paper]:
        """One entry per paper, in the order they came.

        Args:
            papers: List of Paper objects
            strategy: 'smart' joins the entries of a paper, 'keep_first' keeps
                the first one; both keep the keys of all of them
            stats: Optional dict to track statistics

        Returns:
            List of unique papers
        """
        stats = {} if stats is None else stats
        found = 0
        unique: List[Paper] = []
        index = EntryIndex()
        for paper in papers:
            at = index.find(paper)
            if at is None:
                index.add(paper, len(unique))
                unique.append(paper)
                continue
            found += 1
            if strategy == "smart":
                unique[at] = merge(unique[at], paper)
                index.add(unique[at], at)
            else:
                key = getattr(paper, "_bibtex_key", None)
                add_keys(unique[at], [*([key] if key else []), *alias_keys(paper)])
        stats["duplicates_found"] = found
        stats["duplicates_merged"] = found if strategy == "smart" else 0
        stats["unique_papers"] = len(unique)
        return unique

    def _separate_keys(self, papers: List[Paper], stats: Dict) -> None:
        """Give every entry a key of its own, and say which keys changed.

        BibTeX refuses a file in which two entries have one key, and a paper
        would be cited as another.
        """
        used: Dict[str, Paper] = {}
        stats["renamed_keys"], stats["merged_keys"] = [], {}
        stats["moved_keys"] = []
        for paper in papers:
            key = self.paper_to_bibtex_entry(paper)["key"]
            own = free_key(key, used)
            if own != key:
                paper._bibtex_key = own
                stats["renamed_keys"].append((key, own, paper.metadata.basic.title))
            used[own.lower()] = paper
        holders: Dict[str, List[Paper]] = {}
        for paper in papers:
            for key in {key.lower() for key in alias_keys(paper)}:
                holders.setdefault(key, []).append(paper)
        for paper in papers:
            aliases = alias_keys(paper)
            if not aliases:
                continue
            paper._original_bibtex_fields.pop("ids")
            kept = []
            for key in aliases:
                now = used.get(key.lower())
                if now is None and len(holders[key.lower()]) == 1:
                    kept.append(key)
                elif now is not paper:
                    meaning = now.metadata.basic.title if now is not None else None
                    stats["moved_keys"].append(
                        (key, meaning, paper._bibtex_key, paper.metadata.basic.title)
                    )
            add_keys(paper, kept)
            stats["merged_keys"].update(dict.fromkeys(kept, paper._bibtex_key))
        for old, new, title in stats["renamed_keys"]:
            logger.warning(
                f"Two papers have the key {old}: cite '{title}' as {new} from now on"
            )
        for moved in stats["moved_keys"]:
            logger.warning(moved_key_text(*moved))
        if stats["merged_keys"]:
            pairs = ", ".join(f"{k} -> {v}" for k, v in stats["merged_keys"].items())
            logger.warning(
                "Papers that came with several keys are in the file once. biblatex "
                f"finds them by every key, BibTeX only by the last one: {pairs}"
            )


# EOF
