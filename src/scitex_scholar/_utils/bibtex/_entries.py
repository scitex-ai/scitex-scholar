#!/usr/bin/env python3
"""BibTeX text as a list of plain dicts, with bibtexparser 1 or 2.

``pyproject.toml`` allows both. They share no function: version 1 has
``loads``, version 2 has ``parse_string``. Every reader in the package that
wants bibtexparser goes through :func:`bibtex_entries`.
"""

from __future__ import annotations

from typing import Any, Dict, List

import bibtexparser
import scitex_logging as logging

logger = logging.getLogger(__name__)

__all__ = ["bibtex_entries"]


def bibtex_entries(text: str) -> List[Dict[str, Any]]:
    """The entries of ``text`` in their order, of every type.

    Each entry is a flat dict: ``ENTRYTYPE`` and ``ID``, then the fields with
    lower-case names. ``@string`` abbreviations are replaced by their text.
    Entries that cannot be read are left out and counted in a warning.
    """
    if hasattr(bibtexparser, "parse_string"):
        return _entries_v2(text)
    return _entries_v1(text)


def _entries_v1(text: str) -> List[Dict[str, Any]]:
    from bibtexparser.bparser import BibTexParser

    # By default version 1 leaves out types such as @online or @software.
    parser = BibTexParser(common_strings=True, ignore_nonstandard_types=False)
    return [dict(entry) for entry in parser.parse(text).entries]


def _entries_v2(text: str) -> List[Dict[str, Any]]:
    library = bibtexparser.parse_string(text)
    entries = [(entry, _fields(entry)) for entry in library.entries]
    unread = 0
    for block in library.failed_blocks:
        # A second entry with the same key, or with a field given twice, is
        # reported as failed but was read.
        entry = getattr(block, "ignore_error_block", None)
        if hasattr(entry, "fields"):
            entries.append((entry, _raw_fields(entry, library.strings_dict)))
        else:
            unread += 1
    if unread:
        logger.warning(f"BibTeX: {unread} block(s) could not be read and were left out")
    entries.sort(key=lambda pair: pair[0].start_line or 0)
    return [
        {"ENTRYTYPE": entry.entry_type.lower(), "ID": entry.key, **fields}
        for entry, fields in entries
    ]


def _fields(entry: Any) -> Dict[str, str]:
    return {field.key.lower(): str(field.value) for field in entry.fields}


def _raw_fields(entry: Any, strings: Dict[str, Any]) -> Dict[str, str]:
    """Fields of a failed block: delimiters and abbreviations are still there."""
    return {
        name: _undelimited(str(strings[value].value) if value in strings else value)
        for name, value in _fields(entry).items()
    }


def _undelimited(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return unwrap_braces(text)


def unwrap_braces(text: str) -> str:
    """``{Title}`` as ``Title``; ``The {DNA}`` and ``{A} and {B}`` unchanged."""
    if not (text.startswith("{") and text.endswith("}")):
        return text
    depth = 0
    for index, char in enumerate(text):
        depth += (char == "{") - (char == "}")
        if depth == 0:
            return text[1:-1] if index == len(text) - 1 else text
    return text


# EOF
