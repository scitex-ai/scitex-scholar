#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zotero importer - Import data from Zotero to Scholar library.

Features:
- Import bibliography with collections and tags
- Import PDF annotations and notes
- Import metadata enrichment
- Batch import with progress tracking
"""

from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import scitex_logging as logging

from scitex_scholar.core.Paper import Paper
from scitex_scholar.core.Papers import Papers
from scitex_scholar.storage import LibraryManager

from .mapper import ZoteroMapper

logger = logging.getLogger(__name__)

#: The most that Zotero sends in one answer.
PAGE_SIZE = 100


def _all_pages(
    zot, call: Callable[..., List[Dict]], *args: Any, limit: Optional[int] = None, **kw
) -> Tuple[List[Dict], int]:
    """What ``call`` finds, from all pages, and how many Zotero has of it."""
    size = min(limit or PAGE_SIZE, PAGE_SIZE)
    found = list(call(*args, limit=size, **kw))
    total = int(zot.request.headers.get("Total-Results", len(found)))
    while limit is None or len(found) < limit:
        page = zot.follow()
        if not page:
            break
        found.extend(page)
    return found[:limit], max(total, len(found))


class ZoteroImporter:
    """Import data from Zotero to Scholar library."""

    def __init__(
        self,
        library_id: Optional[str] = None,
        library_type: str = "user",
        api_key: Optional[str] = None,
        project: str = "default",
        config=None,
    ):
        """Initialize Zotero importer.

        Args:
            library_id: Zotero library ID (user ID or group ID)
            library_type: 'user' or 'group'
            api_key: Zotero API key (from https://www.zotero.org/settings/keys)
            project: Scholar project name
            config: Optional ScholarConfig instance
        """
        self.library_id = library_id
        self.library_type = library_type
        self.api_key = api_key
        self.project = project
        self.config = config

        self.mapper = ZoteroMapper(config=config)
        self.library_manager = LibraryManager(project=project, config=config)

        self._zot = None  # Lazy-initialized pyzotero client

    def _get_client(self):
        """Get or create pyzotero client."""
        if self._zot is None:
            if not self.library_id or not self.api_key:
                raise ValueError(
                    "library_id and api_key required for Zotero API access. "
                    "Get API key from: https://www.zotero.org/settings/keys"
                )

            try:
                from pyzotero import zotero  # type: ignore[import-not-found]

                self._zot = zotero.Zotero(
                    library_id=self.library_id,
                    library_type=self.library_type,
                    api_key=self.api_key,
                )
                logger.info(
                    f"Connected to Zotero {self.library_type} library: {self.library_id}"
                )
            except ImportError:
                raise ImportError(
                    "pyzotero not installed. Install with: pip install pyzotero"
                )

        return self._zot

    def import_collection(
        self,
        collection_id: Optional[str] = None,
        collection_name: Optional[str] = None,
        limit: Optional[int] = None,
        include_pdfs: bool = True,
        include_annotations: bool = True,
    ) -> Papers:
        """Import items from a Zotero collection.

        Args:
            collection_id: Zotero collection ID (takes precedence over name)
            collection_name: Collection name (searches for matching collection)
            limit: Maximum number of items to import (None = all)
            include_pdfs: Whether to download PDF attachments
            include_annotations: Whether to import PDF annotations

        Returns:
            Papers collection with imported papers
        """
        zot = self._get_client()

        # Get collection ID from name if needed
        if not collection_id and collection_name:
            collections, _ = _all_pages(zot, zot.collections)
            for coll in collections:
                if coll["data"]["name"] == collection_name:
                    collection_id = coll["key"]
                    logger.info(
                        f"Found collection '{collection_name}': {collection_id}"
                    )
                    break

            if not collection_id:
                raise ValueError(f"Collection not found: {collection_name}")

        # Fetch items
        if collection_id:
            logger.info(f"Importing from collection: {collection_id}")
            items, total = _all_pages(
                zot, zot.collection_items_top, collection_id, limit=limit
            )
        else:
            logger.info("Importing all top-level items")
            items, total = _all_pages(zot, zot.top, limit=limit)

        logger.info(f"Retrieved {len(items)} of {total} items from Zotero")

        # Convert to Papers
        papers = []
        for i, item in enumerate(items, 1):
            try:
                # Skip attachments and notes (import separately)
                if item["data"]["itemType"] in ["attachment", "note"]:
                    continue

                paper = self.mapper.zotero_to_paper(item)

                # Mark as part of this collection
                if collection_id:
                    paper.container.projects.append(f"zotero_{collection_id}")

                self._import_children(
                    zot, item["key"], paper, include_pdfs, include_annotations
                )

                papers.append(paper)

                logger.info(
                    f"[{i}/{len(items)}] Imported: {paper.metadata.basic.title[:50]}..."
                )

            except Exception as e:
                logger.error(f"Failed to import item {item.get('key')}: {e}")
                continue

        papers_collection = Papers(papers, project=self.project)
        self._tell_result(len(papers), len(items), total, "from Zotero")

        return papers_collection

    def import_by_tags(
        self,
        tags: List[str],
        match_all: bool = False,
        limit: Optional[int] = None,
        include_pdfs: bool = True,
        include_annotations: bool = True,
    ) -> Papers:
        """Import items with specific tags.

        Args:
            tags: List of tag names
            match_all: If True, require all tags; if False, require any tag
            limit: Maximum number of items to import
            include_pdfs: Whether to download PDF attachments
            include_annotations: Whether to import PDF annotations

        Returns:
            Papers collection with imported papers
        """
        zot = self._get_client()

        # Zotero takes "a || b" for any of the tags, a list for all of them
        tag = list(tags) if match_all else " || ".join(tags)
        logger.info(f"Searching Zotero for {'all' if match_all else 'any'} of {tags}")
        items, total = _all_pages(zot, zot.top, limit=limit, tag=tag)

        logger.info(f"Found {total} items matching tags: {tags}")

        # Convert to Papers
        papers = []
        for i, item in enumerate(items, 1):
            try:
                if item["data"]["itemType"] in ["attachment", "note"]:
                    continue

                paper = self.mapper.zotero_to_paper(item)

                self._import_children(
                    zot, item["key"], paper, include_pdfs, include_annotations
                )

                papers.append(paper)

                logger.info(
                    f"[{i}/{len(items)}] Imported: {paper.metadata.basic.title[:50]}..."
                )

            except Exception as e:
                logger.error(f"Failed to import item {item.get('key')}: {e}")
                continue

        papers_collection = Papers(papers, project=self.project)
        self._tell_result(len(papers), len(items), total, "by tags")

        return papers_collection

    def import_all(
        self,
        limit: Optional[int] = None,
        include_pdfs: bool = True,
        include_annotations: bool = True,
    ) -> Papers:
        """Import all items from Zotero library.

        Args:
            limit: Maximum number of items to import
            include_pdfs: Whether to download PDF attachments
            include_annotations: Whether to import PDF annotations

        Returns:
            Papers collection with all imported papers
        """
        return self.import_collection(
            collection_id=None,
            limit=limit,
            include_pdfs=include_pdfs,
            include_annotations=include_annotations,
        )

    def _tell_result(self, saved: int, asked: int, total: int, how: str) -> None:
        """Say how many papers came, and name what did not."""
        message = f"Imported {saved} papers {how}"
        if asked < total:
            message += f"; the limit left out {total - asked} of {total} items"
        logger.success(message)

    def _import_children(
        self, zot, item_key: str, paper: Paper, pdfs: bool, annotations: bool
    ) -> None:
        """Add the PDF attachments of an item, and the highlights in them.

        Zotero keeps a highlight below the PDF it is in, not below the paper.
        """
        if not (pdfs or annotations):
            return
        try:
            children, _ = _all_pages(zot, zot.children, item_key)
            attached = [
                child
                for child in children
                if child["data"]["itemType"] == "attachment"
                and "pdf" in (child["data"].get("contentType") or "").lower()
            ]
            if pdfs:
                self._add_attachments(attached, paper)
            if annotations:
                for child in attached:
                    below, _ = _all_pages(zot, zot.children, child["key"])
                    self._add_annotations(below, paper)
        except Exception as e:
            logger.warning(f"Attachments of {item_key} are missing or incomplete: {e}")

    def _add_attachments(self, attached: List[Dict], paper: Paper) -> None:
        """Store the addresses of the PDF files."""
        library = f"{self.library_type}s/{self.library_id}"
        for child in attached:
            pdf_entry = {
                "url": f"https://api.zotero.org/{library}/items/{child['key']}/file",
                "source": "zotero",
                "zotero_key": child["key"],
            }
            if pdf_entry not in paper.metadata.url.pdfs:
                paper.metadata.url.pdfs.append(pdf_entry)
                paper.metadata.url.pdfs_engines.append("zotero")

    def _add_annotations(self, children: List[Dict], paper: Paper) -> None:
        """Store the highlights and comments found below a PDF."""
        annotations = [
            {
                "type": child["data"].get("annotationType", ""),
                "text": child["data"].get("annotationText", ""),
                "comment": child["data"].get("annotationComment", ""),
                "color": child["data"].get("annotationColor", ""),
                "page": child["data"].get("annotationPageLabel", ""),
                "date": child["data"].get("dateModified", ""),
            }
            for child in children
            if child["data"]["itemType"] == "annotation"
        ]
        if annotations:
            earlier = getattr(paper, "_zotero_annotations", [])
            paper._zotero_annotations = earlier + annotations

    def import_to_library(
        self,
        papers: Union[Papers, List[Paper]],
        update_existing: bool = True,
    ) -> Dict[str, str]:
        """Import Papers into Scholar library storage.

        Args:
            papers: Papers collection or list of Paper objects
            update_existing: Whether to update existing papers

        Returns:
            Dict mapping paper titles to library IDs
        """
        if isinstance(papers, Papers):
            paper_list = papers.papers
        else:
            paper_list = papers

        results = {}

        for i, paper in enumerate(paper_list, 1):
            try:
                # Save to library
                paper_id = self.library_manager.save_resolved_paper(
                    paper_data=paper, project=self.project
                )

                results[paper.metadata.basic.title or f"paper_{i}"] = paper_id

                logger.info(f"[{i}/{len(paper_list)}] Saved to library: {paper_id}")

            except Exception as e:
                logger.error(
                    f"Failed to save paper to library: {paper.metadata.basic.title[:50]}... - {e}"
                )
                continue

        logger.success(
            f"Imported {len(results)}/{len(paper_list)} papers to Scholar library"
        )

        return results


# EOF
