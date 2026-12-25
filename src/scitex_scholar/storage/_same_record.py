#!/usr/bin/env python3
"""Which record of a library is the paper that comes in.

The command line, the web page and the hub make different ids for one paper, so
the id alone does not tell. Two DOIs decide alone, in any spelling. If one of
the two has none, the title must be the same and first author, year, volume and
first page must not contradict (see ``is_same_entry``); besides, the first
author or the year must be known on both sides, for there are many papers called
"Editorial". A paper that fits several records is none of them.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .. import _library_files as library_files
from .._utils.text._cite_keys import plain_doi
from .._utils.text._same_paper import paper_words
from ._bibtex._entries import is_same_entry
from ._mixins import MetadataConversionMixin
from ._mixins._stored_metadata import as_nested

__all__ = ["StoredPapers"]


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _entry(metadata: Mapping[str, Any]) -> SimpleNamespace:
    """The fields that tell papers apart, as ``is_same_entry`` reads them."""
    ids, basic, publication = (
        section if isinstance(section, dict) else {}
        for section in map(metadata.get, ("id", "basic", "publication"))
    )
    authors = basic.get("authors")
    return SimpleNamespace(
        metadata=SimpleNamespace(
            id=SimpleNamespace(doi=_text(ids.get("doi"))),
            basic=SimpleNamespace(
                title=_text(basic.get("title")),
                authors=authors if isinstance(authors, (list, str)) else None,
                year=basic.get("year"),
            ),
            publication=SimpleNamespace(
                volume=publication.get("volume"),
                first_page=publication.get("first_page"),
                pages=publication.get("pages"),
            ),
        )
    )


def _known_on_both(one: SimpleNamespace, other: SimpleNamespace) -> bool:
    a, b = one.metadata.basic, other.metadata.basic
    return bool((a.authors and b.authors) or (a.year and b.year))


class StoredPapers:
    """The papers of the library in ``root``, read once."""

    def __init__(self, root: Path) -> None:
        self._by_doi: Dict[str, str] = {}
        self._by_title: Dict[str, List[Tuple[str, SimpleNamespace]]] = defaultdict(list)
        for file in sorted((Path(root) / "MASTER").glob("*/metadata.json")):
            paper_id = file.parent.name
            try:
                name = library_files.paper_name(paper_id)
                self._add(paper_id, self._metadata(root, name))
            except (OSError, ValueError):
                continue  # not to be read, so nothing can be compared with it

    @staticmethod
    def _metadata(root: Path, name: str) -> Mapping[str, Any]:
        record = json.loads(library_files.read_text(root, name))
        if not isinstance(record, dict):
            raise ValueError("this is no record")
        convert = MetadataConversionMixin()._convert_to_standardized_metadata
        metadata = as_nested(record, convert).get("metadata")
        return metadata if isinstance(metadata, dict) else {}

    def _add(self, paper_id: str, metadata: Mapping[str, Any]) -> None:
        entry = _entry(metadata)
        doi = plain_doi(entry.metadata.id.doi)
        if doi:
            self._by_doi.setdefault(doi, paper_id)
        title = "".join(paper_words(entry.metadata.basic.title))
        if title:
            self._by_title[title].append((paper_id, entry))

    def add(self, paper_id: str, paper: Any) -> None:
        """Take in a paper that was stored in the meantime."""
        self._add(paper_id, paper.to_dict()["metadata"])

    def find(self, paper: Any) -> Optional[str]:
        """The id of the record that is ``paper``; None if there is none."""
        entry = _entry(paper.to_dict()["metadata"])
        doi = plain_doi(entry.metadata.id.doi)
        if doi and doi in self._by_doi:
            return self._by_doi[doi]
        title = "".join(paper_words(entry.metadata.basic.title))
        same = {
            paper_id
            for paper_id, held in self._by_title.get(title, [])
            if is_same_entry(held, entry) and _known_on_both(held, entry)
        }
        return same.pop() if len(same) == 1 else None


# EOF
