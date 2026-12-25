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
import os
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import (
    Any,
    Dict,
    Iterator,
    List,
    Mapping,
    NamedTuple,
    Optional,
    Tuple,
)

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


def _without_title(entry: SimpleNamespace) -> SimpleNamespace:
    """The entry with a title that is the same for all."""
    parts = vars(entry.metadata)
    basic = SimpleNamespace(**{**vars(parts["basic"]), "title": "Untitled"})
    return SimpleNamespace(metadata=SimpleNamespace(**{**parts, "basic": basic}))


def _known_on_both(one: SimpleNamespace, other: SimpleNamespace) -> bool:
    a, b = one.metadata.basic, other.metadata.basic
    return bool((a.authors and b.authors) or (a.year and b.year))


class _Record(NamedTuple):
    """What is kept of a record: which file it was, and what tells the paper apart."""

    file: Tuple[int, int, int]
    doi: str
    title: str
    entry: SimpleNamespace


_SURE_AFTER = 2  # seconds
_NOTHING = SimpleNamespace(
    metadata=SimpleNamespace(basic=SimpleNamespace(authors=None, year=None))
)


def _read(root: Path, paper_id: str, file: Tuple[int, int, int]) -> _Record:
    """The record of a paper; one without DOI and title if it cannot be read."""
    try:
        record = json.loads(library_files.read_text(root, library_files.paper_name(paper_id)))
        convert = MetadataConversionMixin()._convert_to_standardized_metadata
        metadata = as_nested(record, convert).get("metadata")
        return _named(metadata if isinstance(metadata, dict) else {}, file)
    except (OSError, ValueError, AttributeError):
        return _Record(file, "", "", _NOTHING)


def _named(metadata: Mapping[str, Any], file: Tuple[int, int, int] = (0, 0, 0)) -> _Record:
    entry = _entry(metadata)
    title = "".join(paper_words(entry.metadata.basic.title))
    return _Record(file, plain_doi(entry.metadata.id.doi), title, entry)


@lru_cache(maxsize=16)
def _read_before(root: str) -> Dict[str, _Record]:
    """The records of a library that this process has read."""
    return {}


def _records(root: Path) -> Iterator[Tuple[str, _Record]]:
    """The records of a library by id. Only a file that is new or changed is read."""
    held = _read_before(os.path.abspath(root))
    there = set()
    for file in sorted((Path(root) / "MASTER").glob("*/metadata.json")):
        paper_id = file.parent.name
        try:
            state = file.stat()
        except OSError:
            continue
        now = (state.st_ino, state.st_size, state.st_mtime_ns)
        record = held.get(paper_id)
        if record is None or record.file != now:
            record = _read(root, paper_id, now)
            # Written a moment ago, it may change again within one tick of the clock
            if abs(time.time() - state.st_mtime) > _SURE_AFTER:
                held[paper_id] = record
        there.add(paper_id)
        yield paper_id, record
    for paper_id in set(held) - there:
        held.pop(paper_id, None)


class StoredPapers:
    """The papers of the library in ``root``, as they are now."""

    def __init__(self, root: Path) -> None:
        self._entries: Dict[str, SimpleNamespace] = {}
        self._by_doi: Dict[str, List[str]] = defaultdict(list)
        self._by_title: Dict[str, List[Tuple[str, SimpleNamespace]]] = defaultdict(list)
        for paper_id, record in _records(root):
            self._add(paper_id, record)

    def _add(self, paper_id: str, record: _Record) -> None:
        if record.entry is not _NOTHING:
            self._entries[paper_id] = record.entry
        if record.doi:
            if paper_id not in self._by_doi[record.doi]:
                self._by_doi[record.doi].append(paper_id)
        if record.title:
            self._by_title[record.title].append((paper_id, record.entry))

    def add(self, paper_id: str, paper: Any) -> None:
        """Take in a paper that was stored in the meantime."""
        self._add(paper_id, _named(paper.to_dict()["metadata"]))

    def find(self, paper: Any) -> Optional[str]:
        """The id of the record that is ``paper``; None if there is none."""
        new = _named(paper.to_dict()["metadata"])
        if new.doi and new.doi in self._by_doi:
            return self._by_doi[new.doi][0]
        same = {
            paper_id
            for paper_id, held in self._by_title.get(new.title, [])
            if is_same_entry(held, new.entry) and _known_on_both(held, new.entry)
        }
        return same.pop() if len(same) == 1 else None

    def other_with_doi(self, paper_id: str, paper: Any) -> Optional[str]:
        """The id of another record that has the DOI of ``paper``, if this one has not."""
        doi = plain_doi(_text(paper.metadata.id.doi))
        held = self._by_doi.get(doi, []) if doi else []
        return held[0] if held and paper_id not in held else None

    def is_another(self, paper_id: str, paper: Any) -> bool:
        """Whether the record with this id contradicts ``paper``.

        An id made from a title says nothing: "Editorial" gives the same id for
        each paper of that name. The title in the record may have been corrected
        since, so it is not compared.
        """
        held = self._entries.get(paper_id)
        if held is None:
            return False
        new = _entry(paper.to_dict()["metadata"])
        return not is_same_entry(_without_title(held), _without_title(new))


# EOF
