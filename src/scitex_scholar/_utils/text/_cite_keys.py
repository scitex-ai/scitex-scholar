#!/usr/bin/env python3
"""Citation keys that name one paper each, and the names in an author field."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ._same_paper import paper_words

__all__ = ["author_names", "keys_apart", "plain_doi"]

_LITTLE_WORDS = {"a", "an", "and", "in", "of", "on", "the", "to"}
_JUNIOR = re.compile(r"(?:jr|sr)\.?|i{2,3}|iv", re.IGNORECASE)


def _split(text: str, separator: str) -> List[str]:
    """Split where ``separator`` matches outside of braces."""
    parts, depth, start = [], 0, 0
    pattern = re.compile(rf"(?P<brace>[{{}}])|{separator}", re.IGNORECASE)
    for match in pattern.finditer(text):
        if match["brace"]:
            depth = max(0, depth + (1 if match["brace"] == "{" else -1))
        elif not depth:
            parts.append(text[start : match.start()])
            start = match.end()
    return [part.strip() for part in [*parts, text[start:]] if part.strip()]


def _is_one_name(parts: Sequence[str]) -> bool:
    """Whether the comma stands inside a name: "Smith, John", "Roe, Jr., Max"."""
    if len(parts) == 3:
        return bool(_JUNIOR.fullmatch(parts[1]))
    if len(parts) != 2:
        return len(parts) == 1
    family, given = parts
    return " " not in family or " " not in given or family[0].islower()


def author_names(text: Optional[str]) -> List[str]:
    """The names in an author field, each as it is written there.

    BibTeX puts " and " between names, and a comma belongs to a name. A list
    from a search page has commas between the names: "Ann Roe, Max Doe".
    """
    pieces = _split(text or "", r"\s+and\s+")
    listed = len(pieces) == 1 or any(piece.endswith(",") for piece in pieces)
    names = []
    for piece in pieces:
        parts = _split(piece, ",")
        if listed and not _is_one_name(parts):
            names += parts
        elif parts and parts != ["others"]:
            names.append(piece.rstrip(", "))
    return [
        name[1:-1] if re.fullmatch(r"\{[^{}]*\}", name) else name for name in names
    ]


def plain_doi(text: Optional[str]) -> str:
    """The DOI in one spelling; "" if there is none."""
    doi = (text or "").strip().lower()
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi)


def _which_papers(keys: List[str], papers: Sequence[Tuple[str, str, str]]) -> List[str]:
    """What tells the papers of one key apart: the DOI, else the title.

    An entry without DOI is the paper of the same title and key that has one.
    Two DOIs stay two papers, also when such an entry fits both: it then
    counts with the first DOI in the alphabet, whatever the order.
    """
    titles = ["".join(paper_words(title)) for _, title, _ in papers]
    places = [(key.lower(), title) for key, title in zip(keys, titles)]
    dois = [plain_doi(doi) for _, _, doi in papers]
    known: Dict[Tuple[str, str], str] = {}
    for place, doi in zip(places, dois):
        if doi and place[1]:
            known[place] = min(doi, known.get(place, doi))
    return [doi or known.get(place, place[1]) for place, doi in zip(places, dois)]


def keys_apart(
    papers: Sequence[Tuple[str, str, str]], former: Sequence[str] = ()
) -> List[str]:
    """One key for each (key, title, DOI), so that no two papers share a key.

    When papers share a key, each of them gets a word of its title. None keeps
    the shared key: which one that is could change with the order of the
    papers, and a citation would then point to the other paper unnoticed. For
    the same reason a key in ``former``, the earlier key of each paper, is not
    given to another paper.
    """
    keys = [key for key, _, _ in papers]

    def shared() -> Set[str]:
        held: Dict[str, Set[str]] = defaultdict(set)
        which = _which_papers(keys, papers)
        for key, identity in [*zip(keys, which), *zip(former, which)]:
            held[key.lower()].add(identity)  # BibTeX does not tell case apart
        return {key for key, papers_ in held.items() if len(papers_) > 1}

    clashing = shared()
    for i, (key, title, _) in enumerate(papers):
        if key.lower() in clashing:
            words = [w for w in paper_words(title) if w not in _LITTLE_WORDS]
            keys[i] += re.sub(r"[^a-z0-9]", "", words[0]) if words else ""
    clashing = shared()
    for i, identity in enumerate(_which_papers(keys, papers)):
        if keys[i].lower() in clashing:
            keys[i] += "-" + hashlib.sha1(identity.encode()).hexdigest()[:6]
    return keys
