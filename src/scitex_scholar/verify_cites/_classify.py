#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_scholar/verify_cites/_classify.py
# ----------------------------------------
"""Stub detection, title similarity, and status classification."""
from __future__ import annotations

import datetime as _dt
import difflib
import re
from typing import Callable, List, Optional

from .._utils.text._same_paper import (
    PUBLICATION_LAG_YEARS,
    is_cut_short,
    is_cut_title,
    other_first_author,
    other_words,
    other_year,
)
from .._utils.text._title_match import main_title
from ._model import (
    HALLUCINATED,
    LOOKUP_FAILED,
    STUB,
    UNVERIFIED,
    VERIFIED,
    CiteStatus,
)
from ._resolve import LookupFailed, ResolvedRef, _authors_list

# Markers auto-writers leave on placeholder entries.
_STUB_JOURNAL = "pending scitex-scholar"
_STUB_NOTE = "auto-generated stub"
_STUB_TITLE = "[stub]"


def normalize_title(title: Optional[str]) -> str:
    if not title:
        return ""
    # Strip simple LaTeX braces/commands, punctuation, and collapse whitespace.
    t = re.sub(r"\\[a-zA-Z]+", " ", title)
    t = t.replace("{", "").replace("}", "")
    t = re.sub(r"[^\w\s]", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def title_similarity(a: Optional[str], b: Optional[str]) -> float:
    na, nb = normalize_title(a), normalize_title(b)
    if not na or not nb:
        return 0.0
    return round(difflib.SequenceMatcher(None, na, nb).ratio(), 3)


#: "IX. On the problem ...": the number of a paper in an old volume.
_SERIES_NUMBER = re.compile(r"^\s*[IVXLC]+\.\s+(?=\S)")
_BOOKS = frozenset({"book", "mvbook", "inbook", "incollection", "booklet"})


def _resolved_titles(bib_title: Optional[str], resolved: ResolvedRef) -> List[str]:
    """The titles under which the resolved paper may stand in a bib file."""
    titles = [resolved.title or ""]
    if resolved.subtitle:
        titles.append(f"{resolved.title}: {resolved.subtitle}")
    if not _SERIES_NUMBER.match(bib_title or ""):
        titles = [_SERIES_NUMBER.sub("", title) for title in titles]
    return titles


def _year_differs(entry: dict, resolved: ResolvedRef) -> bool:
    lag = PUBLICATION_LAG_YEARS if resolved.source == "arxiv" else 1
    if not other_year(entry.get("year"), resolved.year, lag):
        return False
    # The DOI of a book is often that of an e-book issued long after it.
    is_book = str(entry.get("ENTRYTYPE") or "").lower() in _BOOKS
    return not (is_book and str(resolved.year) > str(entry["year"]).strip())


def _source_lacks_subtitle(
    entry: dict, resolved: ResolvedRef, titles: List[str]
) -> bool:
    """Whether the source has only the main title of the paper in the bib.

    Databases leave out many subtitles. The rest of the title is then not
    confirmed, so first author and year must both be known and agree.
    """
    authors = _authors_list(entry)
    if not (authors and resolved.authors and entry.get("year") and resolved.year):
        return False
    if other_first_author(authors, resolved.authors) or _year_differs(entry, resolved):
        return False
    return any(is_cut_title(title, entry.get("title")) for title in titles)


def _differences(entry: dict, resolved: ResolvedRef, sim: float) -> List[str]:
    """What speaks against the entry being the resolved paper, in words.

    One other word ("men" for "women", "Part I" for "Part II") makes another
    paper, while the letters stay nearly the same. The bib title may be cut
    short, and one of the two may lack the subtitle: then ``sim`` alone decides.
    """
    found = []
    title = entry.get("title")
    titles = _resolved_titles(title, resolved)
    cut = any(
        is_cut_short(title, full)
        or is_cut_title(title, full)
        or is_cut_title(full, title)
        for full in titles
    )
    others = min((other_words(title, full) for full in titles), key=len)
    # A scorer of the caller that calls the titles the same has the last word.
    if title and others and not cut and sim < 1.0:
        found.append(f"title words differ (bib / source): {others}")
    authors = _authors_list(entry)
    if other_first_author(authors, resolved.authors):
        found.append(f"first author differs: {authors[0]} / {resolved.authors[0]}")
    if _year_differs(entry, resolved):
        found.append(f"year differs: {entry['year']} / {resolved.year}")
    return found


def is_stub_entry(entry: dict) -> bool:
    """True if the bib entry is an auto-generated placeholder."""
    journal = (entry.get("journal") or "").lower()
    note = (entry.get("note") or "").lower()
    title = (entry.get("title") or "").lower()
    has_source = bool(
        (entry.get("doi") or "").strip()
        or (entry.get("url") or "").strip()
        or (entry.get("eprint") or "").strip()
    )
    if _STUB_JOURNAL in journal or _STUB_NOTE in note or title.startswith(_STUB_TITLE):
        return True
    # No title AND no resolvable identifier => nothing to verify against.
    if not (entry.get("title") or "").strip() and not has_source:
        return True
    return False


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def classify(
    key: str,
    entry: dict,
    resolved: Optional[ResolvedRef],
    *,
    min_confidence: float = 0.8,
    similarity: Optional[Callable[[Optional[str], Optional[str]], float]] = None,
) -> CiteStatus:
    """Assign a verification status to one cite key.

    ``similarity`` scores the bib title against the resolved one (default
    :func:`title_similarity`). A caller that owns a title normaliser shared
    with other checks (scitex-writer passes scitex-clew's) injects it here,
    so every check reads the same title the same way.

    - stub          : placeholder entry (no real metadata to check)
    - verified      : resolver hit, title matches >= min_confidence with the same
                      words, and first author and year do not contradict
    - unverified    : has an identifier but resolver missed / weak title match /
                      another word, first author or year (named in provenance)
    - hallucinated  : searched by title+author+year, nothing plausible found
    """
    bib_title = entry.get("title")
    if is_stub_entry(entry):
        return CiteStatus(
            key=key,
            status=STUB,
            doi=(entry.get("doi") or None),
            title_bib=bib_title,
            provenance="placeholder entry (pending/auto-generated stub)",
        )

    if resolved is not None:
        score = similarity or title_similarity
        titles = _resolved_titles(bib_title, resolved)
        sim = max(score(bib_title, title) for title in titles)
        if is_cut_title(bib_title, resolved.title):
            # OpenAlex keeps "Title: Subtitle" in one field.
            sim = max(sim, score(bib_title, main_title(resolved.title)))
        no_subtitle = _source_lacks_subtitle(entry, resolved, titles)
        if no_subtitle:
            sim = max(sim, *(score(main_title(bib_title), title) for title in titles))
        differences = _differences(entry, resolved, sim)
        if not resolved.identifier_based:
            # Title/author/year fuzzy search only (no doi/arxiv/corpus_id).
            # CrossRef/OpenAlex's title index is not stable across identical
            # queries, so a match here is never sufficient evidence for
            # VERIFIED no matter how high sim is -- caps at UNVERIFIED
            # (scitex-writer's "honest failure over lucky pass" request,
            # 2026-07-12).
            status = UNVERIFIED
            provenance = (
                f"{resolved.source} title-only match (sim={sim}) -- capped at "
                "unverified: no doi/arxiv/corpus_id identifier, title search "
                "alone is non-deterministic"
            )
        elif sim < min_confidence:
            status = UNVERIFIED
            provenance = f"{resolved.source} hit but weak title match (sim={sim} < {min_confidence})"
        elif differences:
            status = UNVERIFIED
            provenance = f"{resolved.source} hit but another paper (title_sim={sim})"
        else:
            status = VERIFIED
            provenance = f"{resolved.source} match (title_sim={sim})"
            if no_subtitle:
                provenance += f"; {resolved.source} does not give the subtitle"
        provenance = "; ".join([provenance, *differences])
        return CiteStatus(
            key=key,
            status=status,
            doi=(resolved.doi or entry.get("doi") or None),
            resolver_source=resolved.source,
            match_confidence=sim,
            title_bib=bib_title,
            title_resolver=resolved.title,
            resolved_at=_now(),
            provenance=provenance,
        )

    # Not resolved. If the entry carried an identifier, it's unverified
    # (identifier didn't resolve — could be transient / arXiv-not-in-crossref).
    # If it had ONLY title+author+year and nothing matched anywhere, it is a
    # candidate fabrication.
    has_id = bool(
        (entry.get("doi") or "").strip()
        or (entry.get("url") or "").strip()
        or (entry.get("eprint") or "").strip()
    )
    if has_id:
        return CiteStatus(
            key=key,
            status=UNVERIFIED,
            doi=(entry.get("doi") or None),
            title_bib=bib_title,
            resolved_at=_now(),
            provenance="identifier present but did not resolve (retry / alt resolver)",
        )
    return CiteStatus(
        key=key,
        status=HALLUCINATED,
        title_bib=bib_title,
        resolved_at=_now(),
        provenance="no identifier and no resolver match by title/author/year",
    )


def classify_lookup_failure(key: str, entry: dict, exc: LookupFailed) -> CiteStatus:
    """LOOKUP_FAILED for an entry no metadata service could be asked about.

    Not a verdict on the citation: neither "weak title match" nor
    "hallucinated" can be concluded when the lookup itself did not happen.
    """
    kind = "rate-limited" if exc.rate_limited else "failed"
    return CiteStatus(
        key=key,
        status=LOOKUP_FAILED,
        doi=(entry.get("doi") or None),
        resolver_source=exc.source,
        title_bib=entry.get("title"),
        resolved_at=_now(),
        provenance=(
            f"lookup {kind}: {exc} -- citation NOT checked (no verdict); "
            "re-run later"
        ),
    )


# EOF
