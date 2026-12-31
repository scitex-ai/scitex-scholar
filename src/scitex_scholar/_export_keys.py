"""The key of a paper in ``library export --format bibtex``: once given, it stays.

A manuscript cites the key, so a key that changes breaks the manuscript. The key
is kept in the record, in ``container.export_key``. It is written there when a
paper is saved with author and year, or else by the first export.

Importing this needs no storage stack.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Mapping

from ._library_names import family_name

__all__ = ["FIELD", "key_as_before", "stored_key", "with_export_key"]

FIELD = "export_key"


def _part(record: Mapping[str, Any], *names: str) -> Dict[str, Any]:
    part: Any = record
    for name in names:
        part = part.get(name) if isinstance(part, dict) else None
    return part if isinstance(part, dict) else {}


def stored_key(record: Mapping[str, Any]) -> str:
    """The key that the record keeps; empty if it has none."""
    key = _part(record, "container").get(FIELD)
    return key if isinstance(key, str) else ""


def key_as_before(paper_id: str, record: Mapping[str, Any]) -> str:
    """The key that every export up to 1.37.1 gave.

    Only for papers that were stored without a key: "Smith, John" is "John" here.
    Do not correct it, there are manuscripts that cite these keys.
    """
    basic = _part(record, "metadata", "basic")
    authors = basic.get("authors") or []
    first = authors[0] if authors and isinstance(authors, (list, str)) else None
    name = "Unknown"
    if isinstance(first, str):
        name = (first.replace(",", " ").split() or [name])[-1]
    elif isinstance(first, dict):
        name = first.get("family") or first.get("last") or first.get("name") or name
    return f"{name}{basic.get('year') or '0000'}_{paper_id}"


def _new_key(paper_id: str, record: Mapping[str, Any]) -> str:
    """The key for a paper that is new: the family name in plain letters."""
    basic = _part(record, "metadata", "basic")
    first = basic["authors"][0]
    if isinstance(first, dict):
        first = first.get("family") or first.get("last") or first.get("name")
    plain = unicodedata.normalize("NFKD", family_name(first or ""))
    name = re.sub(r"[^A-Za-z-]", "", plain) or "Unknown"
    year = re.sub(r"[^0-9A-Za-z-]", "", str(basic["year"])) or "0000"
    return f"{name}{year}_{paper_id}"


def _names_it(record: Mapping[str, Any]) -> bool:
    """Whether author and year are known, of which the key is made."""
    basic = _part(record, "metadata", "basic")
    return bool(isinstance(basic.get("authors"), list) and basic["authors"] and basic.get("year"))


def with_export_key(paper_id: str, before: Mapping[str, Any], record: Any) -> Any:
    """``record``, which replaces ``before``, with the key that the paper keeps.

    ``before`` decides, so that a corrected author or year does not change the key.
    A key that comes from outside with a new paper is not taken.
    """
    if not isinstance(record, dict):
        return record
    key = stored_key(before)
    if not key and _names_it(before):
        key = key_as_before(paper_id, before)
    elif not key and _names_it(record):
        key = _new_key(paper_id, record)
    container = {k: v for k, v in _part(record, "container").items() if k != FIELD}
    if key:
        container[FIELD] = key
    elif not container:
        return record
    return {**record, "container": container}


# EOF
