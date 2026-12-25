#!/usr/bin/env python3
"""What an export changes in an item that is already in the Zotero library.

The library is the user's. An export adds what scholar knows and leaves
everything else as it is: tags, collections, notes in "Extra", and fields
scholar knows nothing about.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from scitex_scholar._utils.text._same_paper import is_same_paper, same_title
from scitex_scholar.core.Paper import Paper

__all__ = ["changes_for", "is_item_of", "item_doi"]

#: Lines of "Extra" that scholar writes, and may therefore replace.
_OUR_EXTRA = ("SciTeX-ID:", "Citation-Count:", "Impact-Factor:")


def _plain_doi(doi: Optional[str]) -> str:
    return (doi or "").strip().lower().split("doi.org/")[-1].removeprefix("doi:").strip()


def item_doi(data: Dict[str, Any]) -> str:
    """The DOI of an item; types without the field have it in "Extra"."""
    if data.get("DOI"):
        return _plain_doi(data["DOI"])
    for line in (data.get("extra") or "").splitlines():
        if line.lower().startswith("doi:"):
            return _plain_doi(line)
    return ""


def is_item_of(data: Dict[str, Any], paper: Paper) -> bool:
    """Whether a Zotero item is ``paper``: the same DOI, or title and author."""
    if data.get("itemType") in ("attachment", "note", "annotation"):
        return False
    ours, theirs = _plain_doi(paper.metadata.id.doi), item_doi(data)
    if ours and theirs:
        return ours == theirs
    basic = paper.metadata.basic
    names = [
        creator.get("name")
        or f"{creator.get('lastName', '')}, {creator.get('firstName', '')}"
        for creator in data.get("creators") or []
        if creator.get("creatorType") == "author"
    ]
    return same_title(basic.title, data.get("title")) and is_same_paper(
        basic.title,
        data.get("title"),
        year=basic.year,
        found_year=data.get("date"),
        authors=basic.authors,
        found_authors=names,
    )


def _merged_extra(theirs: str, ours: str) -> str:
    """The lines of the user, then those of scholar as they are now."""
    fresh = [line for line in ours.splitlines() if line.startswith(_OUR_EXTRA)]
    replaced = {line.split(":")[0] for line in fresh}
    kept = [line for line in theirs.splitlines() if line.split(":")[0] not in replaced]
    return "\n".join(kept + fresh)


def _merged_creators(theirs: List[dict], ours: List[dict]) -> List[dict]:
    """Our authors when they are more; editors and others always stay."""
    authors = [c for c in theirs if c.get("creatorType") == "author"]
    if len(ours) <= len(authors):
        return theirs
    return ours + [c for c in theirs if c.get("creatorType") != "author"]


def changes_for(
    data: Dict[str, Any], item: Dict[str, Any], collection_key: Optional[str] = None
) -> Dict[str, Any]:
    """The fields of ``item`` to send for the existing item ``data``.

    A value scholar does not know is not sent, and neither is a field that the
    type of the existing item does not have.
    """
    changes = {
        name: value
        for name, value in item.items()
        if value and name in data and name != "itemType"
    }
    if changes.get("date") and changes["date"] in (data["date"] or ""):
        del changes["date"]  # theirs has the month and the day, too
    if "tags" in changes:
        known = {tag["tag"].lower() for tag in data["tags"]}
        new = [tag for tag in changes["tags"] if tag["tag"].lower() not in known]
        changes["tags"] = data["tags"] + new
    if "creators" in changes:
        changes["creators"] = _merged_creators(data["creators"], changes["creators"])
    if "extra" in changes:
        changes["extra"] = _merged_extra(data["extra"], changes["extra"])
    changes.pop("collections", None)
    collections = data.get("collections") or []
    if collection_key and collection_key not in collections:
        changes["collections"] = [*collections, collection_key]
    return {name: value for name, value in changes.items() if value != data.get(name)}


# EOF
