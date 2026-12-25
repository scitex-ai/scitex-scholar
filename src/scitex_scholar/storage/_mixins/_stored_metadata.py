#!/usr/bin/env python3
"""Add what is known about a paper to the record the library holds of it."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from pydantic import BaseModel

from scitex_scholar._library_names import family_name
from scitex_scholar._utils.text._cite_keys import plain_doi

__all__ = [
    "add_metadata",
    "as_nested",
    "bibtex_record",
    "fill_record",
    "with_unknown_fields",
]

#: Lists that one source gives as a whole. All other lists grow.
_WHOLE_LISTS = frozenset({"authors"})
_PAGES = ("pages", "first_page", "last_page")
#: Records of earlier versions hold these on the top level.
_FLAT = (
    "doi title authors year abstract citation_count journal short_journal "
    "impact_factor issn volume issue pages publisher pdf_path url_doi "
    "url_publisher url_openurl_query url_openurl_resolved urls_pdf"
).split()
_FLAT_CONTAINER = ("projects", "scitex_id", "created_at", "created_by")


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _joined_keys(stored: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    """The BibTeX record of a paper that two .bib files hold.

    The stored key stays, since a manuscript cites it. The other key is kept
    in the field ``ids``, where biblatex finds it.
    """
    fields = {**(new.get("fields") or {}), **(stored.get("fields") or {})}
    keys: List[str] = []
    for record in (stored, new):
        ids = (record.get("fields") or {}).get("ids") or ""
        keys += [record.get("key") or "", *(part.strip() for part in ids.split(","))]
    others = [key for key in dict.fromkeys(keys) if key and key != stored.get("key")]
    if stored.get("key") and others:
        fields["ids"] = ", ".join(others)
    return {**new, **stored, "fields": fields}


def add_metadata(stored: Mapping[str, Any], new: Mapping[str, Any]) -> Dict[str, Any]:
    """``stored`` with what ``new`` knows. An empty new value erases nothing."""
    added = dict(stored)
    if any(not _is_empty(new.get(name)) for name in _PAGES):
        for name in _PAGES:  # one statement; halves of two would not fit
            if name in added:
                added[name] = None
    for name, value in new.items():
        old = added.get(name)
        if _is_empty(value) and name in added:
            continue
        if name == "bibtex" and old:
            added[name] = _joined_keys(old, value)
        elif isinstance(old, Mapping) and isinstance(value, Mapping):
            added[name] = add_metadata(old, value)
        elif isinstance(old, list) and isinstance(value, list) and (
            name not in _WHOLE_LISTS
        ):
            added[name] = old + [item for item in value if item not in old]
        else:
            added[name] = value
    return added


def _differing(stored: Mapping[str, Any], new: Mapping[str, Any]) -> List[str]:
    """Which of title, authors, year and DOI both give, and give differently."""

    def basic(record: Mapping[str, Any], name: str) -> Any:
        return (record.get("basic") or {}).get(name)

    def words(title: Any) -> List[str]:
        return "".join(c for c in str(title) if c not in "{}").casefold().split()

    def names(authors: Any) -> List[str]:
        authors = authors if isinstance(authors, list) else [authors]
        return [family_name(author).casefold() for author in authors]

    def doi(record: Mapping[str, Any]) -> Any:
        return (record.get("id") or {}).get("doi")

    pairs = [
        ("title", basic(stored, "title"), basic(new, "title"), words),
        ("authors", basic(stored, "authors"), basic(new, "authors"), names),
        ("year", basic(stored, "year"), basic(new, "year"), str),
        ("doi", doi(stored), doi(new), plain_doi),
    ]
    return [
        name
        for name, old, value, same in pairs
        if not _is_empty(old) and not _is_empty(value) and same(old) != same(value)
    ]


def _filled(stored: Mapping[str, Any], new: Mapping[str, Any]) -> Dict[str, Any]:
    filled, changed = dict(stored), set()
    has_pages = any(not _is_empty(stored.get(name)) for name in _PAGES)
    for name, value in new.items():
        old = stored.get(name)
        if _is_empty(value) or name.endswith("_engines"):
            continue
        if name in _PAGES and has_pages:  # halves of two statements do not fit
            continue
        if name == "bibtex":
            filled[name] = _joined_keys(old, value) if old else value
        elif isinstance(old or {}, Mapping) and isinstance(value, Mapping):
            inner = _filled(old or {}, value)
            if inner:
                filled[name] = inner
        elif _is_empty(old):
            filled[name] = value
        elif isinstance(old, list) and isinstance(value, list) and (
            name not in _WHOLE_LISTS
        ):
            filled[name] = old + [item for item in value if item not in old]
        if filled.get(name) != old:
            changed.add(f"{name}_engines")
    for name in changed & set(new):  # who gave a value, only for values taken
        old = stored.get(name) or []
        sources = [item for item in new[name] or [] if item not in old]
        if sources:
            filled[name] = old + sources
    return filled


def fill_record(
    stored: Mapping[str, Any], new: Mapping[str, Any]
) -> Tuple[Dict[str, Any], List[str]]:
    """``stored`` with what an import gives in addition, and what differs.

    An import replaces and removes nothing: it fills empty fields and adds to
    lists (keywords, projects). The names of the fields for which it says
    something else are returned. With another DOI it is about another version
    of the paper, and nothing of its metadata is taken.
    """
    differs = _differing(stored.get("metadata") or {}, new.get("metadata") or {})
    if "doi" in differs:
        new = {name: value for name, value in new.items() if name != "metadata"}
    return _filled(stored, new), differs


def with_unknown_fields(stored: Mapping[str, Any], paper: Any) -> Dict[str, Any]:
    """The record of ``paper``, with the fields of ``stored`` its model lacks.

    A newer version, or a person, put those there. A value of the model counts
    as a whole: what is missing in the .bib entry of ``container.bibtex`` was
    removed, and does not come back.
    """

    def joined(
        old: Mapping[str, Any], new: Mapping[str, Any], model: Any
    ) -> Dict[str, Any]:
        whole = dict(new)
        for name, value in old.items():
            part = getattr(model, name, None)
            if name not in new:
                whole[name] = value
            elif isinstance(part, BaseModel) and isinstance(value, Mapping):
                whole[name] = joined(value, new[name], part)
        return whole

    return joined(stored, paper.to_dict(), paper)


def as_nested(
    stored: Mapping[str, Any], convert: Callable[[Dict[str, Any]], Mapping[str, Any]]
) -> Dict[str, Any]:
    """A stored record in today's layout; ``convert`` reads the flat fields."""
    flat = {name: stored[name] for name in _FLAT if not _is_empty(stored.get(name))}
    rest = {name: value for name, value in stored.items() if name not in _FLAT}
    if flat:
        rest["metadata"] = add_metadata(convert(flat), stored.get("metadata") or {})
    held = {name: rest.pop(name) for name in _FLAT_CONTAINER if rest.get(name)}
    if held:
        rest["container"] = add_metadata(held, rest.get("container") or {})
    return rest


def bibtex_record(paper: Any) -> Optional[Dict[str, Any]]:
    """Key, type and all fields of the .bib entry a paper was read from."""
    if not (hasattr(paper, "_bibtex_key") or hasattr(paper, "_original_bibtex_fields")):
        return getattr(getattr(paper, "container", None), "bibtex", None)
    return {
        "key": getattr(paper, "_bibtex_key", None),
        "entry_type": getattr(paper, "_bibtex_entry_type", None),
        "fields": dict(getattr(paper, "_original_bibtex_fields", None) or {}),
    }


# EOF
