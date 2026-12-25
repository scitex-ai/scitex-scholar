#!/usr/bin/env python3
"""Add what is known about a paper to the record the library holds of it."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping, Optional

__all__ = ["add_metadata", "as_nested", "bibtex_record"]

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
