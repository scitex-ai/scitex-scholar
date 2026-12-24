#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_scholar/verify_cites/_classify.py
# ----------------------------------------
"""Stub detection, title similarity, and status classification."""
from __future__ import annotations

import datetime as _dt
import difflib
import re
from typing import Callable, Optional

from ._model import (
    HALLUCINATED,
    LOOKUP_FAILED,
    STUB,
    UNVERIFIED,
    VERIFIED,
    CiteStatus,
)
from ._resolve import LookupFailed, ResolvedRef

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


def _is_main_title(bib_title: Optional[str], resolved_title: Optional[str]) -> bool:
    """True if the bib title is exactly the part before "``: subtitle``"."""
    main, colon, _ = (resolved_title or "").partition(": ")
    return bool(colon and normalize_title(main)) and normalize_title(
        bib_title
    ) == normalize_title(main)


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
    - verified      : resolver hit AND title matches >= min_confidence
    - unverified    : has an identifier but resolver missed / weak title match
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
        sim = score(bib_title, resolved.title)
        if resolved.subtitle:
            full = f"{resolved.title}: {resolved.subtitle}"
            sim = max(sim, score(bib_title, full))
        if _is_main_title(bib_title, resolved.title):
            # OpenAlex keeps "Title: Subtitle" in one field.
            sim = max(sim, score(bib_title, resolved.title.partition(": ")[0]))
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
        else:
            status = VERIFIED if sim >= min_confidence else UNVERIFIED
            provenance = (
                f"{resolved.source} match (title_sim={sim})"
                if status == VERIFIED
                else f"{resolved.source} hit but weak title match (sim={sim} < {min_confidence})"
            )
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
