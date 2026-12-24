#!/usr/bin/env python3
"""Several records of one title: which is the work people mean?

A title is no identifier. Other authors use it again, and a work is registered
again years later under a new DOI. Shown first, such a record is cited by
mistake, which is worse than no hit. So records are first gathered into works
(shared authors), the works are ordered, and the first is called exact only
when nothing speaks against it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._title_match import (
    SAME_TITLE,
    may_be_title,
    rank_by_title,
    title_score,
    title_words,
)

__all__ = ["Namesakes", "distinct_papers", "family_names", "rank_papers"]

#: A journal or conference version follows its preprint within so many years.
#: A record that comes later is a new registration, not the publication.
PUBLICATION_LAG_YEARS = 3

#: With so many citations a work is known, also when only one source has it or
#: when nobody counted the citations of an earlier one.
WELL_CITED = 100


def family_names(authors: Optional[Iterable[Any]]) -> Set[str]:
    """Family names, from "Vaswani, A.", "Ashish Vaswani" or "Vaswani A"."""
    names = set()
    for author in authors or []:
        text = str(author).strip()
        if "," in text:
            family = text.split(",")[0]
        else:
            parts = [part for part in re.split(r"[\s.]+", text) if part]
            initials = len(parts) > 1 and parts[-1].isupper() and len(parts[-1]) <= 2
            family = (parts[0] if initials else parts[-1]) if parts else ""
        words = title_words(family)
        if words:
            names.add(words[-1])
    return names


def _same_authors(one: Paper, other: Paper) -> bool:
    """At least half of the shorter author list is on the other one, too."""
    a = family_names(one.metadata.basic.authors)
    b = family_names(other.metadata.basic.authors)
    return bool(a and b) and 2 * len(a & b) >= min(len(a), len(b))


def _citations(paper: Paper) -> int:
    return paper.metadata.citation_count.total or 0


def _year(paper: Paper) -> float:
    return paper.metadata.basic.year or float("inf")


def _identifiers(paper: Paper) -> Set[str]:
    ids = paper.metadata.id
    return {str(value).casefold() for value in (ids.doi, ids.arxiv_id) if value}


def _sources(paper: Paper) -> Set[str]:
    """Who has the record; a local copy counts as the database it copies."""
    ids = paper.metadata.id
    names = [*(ids.doi_engines or []), *(ids.arxiv_id_engines or [])]
    return {_origin(name) for name in names}


def _origin(name: Any) -> str:
    return re.sub(r"(Local|Engine)$", "", str(name)).casefold()


def distinct_papers(papers: Sequence[Paper]) -> List[Paper]:
    """``papers`` without repetitions, the first of each kept.

    The same DOI or arXiv number is the same paper. So is the same title of
    the same year, unless the authors are others. The same title with other
    authors or another year stays.
    """
    seen: Set[str] = set()
    by_title: Dict[str, List[Paper]] = {}
    kept = []
    for paper in papers:
        ids = _identifiers(paper)
        if ids & seen:
            continue
        title = " ".join(title_words(paper.metadata.basic.title))
        same = by_title.setdefault(title, []) if title else []
        if any(_repeats(paper, earlier) for earlier in same):
            continue
        seen |= ids
        same.append(paper)
        kept.append(paper)
    return kept


def _repeats(paper: Paper, earlier: Paper) -> bool:
    years = {paper.metadata.basic.year, earlier.metadata.basic.year} - {None}
    if len(years) > 1:
        return False
    unknown = not (paper.metadata.basic.authors and earlier.metadata.basic.authors)
    return unknown or _same_authors(paper, earlier)


@dataclass
class _Work:
    """The records of one title that share their authors."""

    records: List[Paper]

    @property
    def citations(self) -> int:
        return max(map(_citations, self.records))

    @property
    def year(self) -> float:
        return min(map(_year, self.records))

    @property
    def sources(self) -> Set[str]:
        return set().union(*map(_sources, self.records))

    @property
    def timely(self) -> List[Paper]:
        """The records of the years the work appeared in, the most cited first."""
        last = self.year + PUBLICATION_LAG_YEARS
        return sorted((r for r in self.records if _year(r) <= last), key=_standing)

    @property
    def lead(self) -> Paper:
        return self.timely[0]


def _standing(paper: Paper) -> Tuple[int, float]:
    return -_citations(paper), _year(paper)


def _works(papers: Iterable[Paper]) -> List[_Work]:
    """Works, the most cited first; without citations, the earliest first."""
    works: List[_Work] = []
    for paper in papers:
        for work in works:
            if any(_same_authors(paper, record) for record in work.records):
                work.records.append(paper)
                break
        else:
            works.append(_Work([paper]))
    return sorted(works, key=lambda work: (-work.citations, work.year))


@dataclass
class Namesakes:
    """All records of exactly the searched title.

    ``answered`` and ``unanswered`` are the databases asked for the title.
    """

    records: int = 0
    lead: Optional[Paper] = None
    doubt: str = ""
    works: List[_Work] = field(default_factory=list)

    @classmethod
    def of(
        cls,
        title: str,
        papers: Iterable[Paper],
        answered: Iterable[str] = (),
        unanswered: Iterable[str] = (),
    ) -> "Namesakes":
        same = [
            paper
            for paper in papers
            if title_score(title, paper.metadata.basic.title) == SAME_TITLE
        ]
        records: List[Paper] = []
        for paper in same:
            twin = next(
                (r for r in records if _identifiers(r) & _identifiers(paper)), None
            )
            if twin is None:
                records.append(paper)
            else:
                _complete(twin, paper)
        if not records:
            return cls()
        works = _works(records)
        return cls(
            len(records), works[0].lead, _doubt(works, answered, unanswered), works
        )

    def as_metadata(self) -> Dict[str, Any]:
        """What the search says about the title."""
        others = max(0, self.records - 1)
        verb = "record carries" if others == 1 else "records carry"
        return {
            "exact": self.records > 0 and not self.doubt,
            "doubt": self.doubt,
            "same_title_records": others,
            "message": f"{others} other {verb} the same title." if others else "",
        }

    def outside_limits(self, shown: Iterable[Paper]) -> None:
        """Note when the limits of the search left out the leading record."""
        if self.lead is None or any(paper is self.lead for paper in shown):
            return
        year = self.lead.metadata.basic.year or "unknown year"
        self.doubt = f"the leading paper of this title ({year}) is outside the limits"

    def mark(self, results: List[Dict[str, Any]], title: str) -> None:
        """Say beside each shown record of the title how many others there are."""
        for result in results:
            if self.records and title_score(title, result["title"]) == SAME_TITLE:
                result["same_title_records"] = self.records - 1


def _complete(kept: Paper, twin: Paper) -> None:
    """Give ``kept`` the citations, year and sources only ``twin`` knows."""
    kept.metadata.citation_count.total = (
        max(_citations(kept), _citations(twin)) or kept.metadata.citation_count.total
    )
    kept.metadata.basic.year = kept.metadata.basic.year or twin.metadata.basic.year
    for name in ("doi_engines", "arxiv_id_engines"):
        ours = list(getattr(kept.metadata.id, name) or [])
        theirs = getattr(twin.metadata.id, name) or []
        setattr(kept.metadata.id, name, ours + [n for n in theirs if n not in ours])


def _doubt(
    works: Sequence[_Work], answered: Iterable[str], unanswered: Iterable[str]
) -> str:
    """Why the first work may not be the one people mean; "" if nothing says so."""
    first = works[0]
    asked = {_origin(name) for name in answered}
    if not first.citations and len(first.sources) < 2:
        return "only one source has it, and no citations are known"
    if first.citations < WELL_CITED and any(
        not work.citations and work.year < first.year for work in works[1:]
    ):
        return "an earlier paper has the same title, and its citations are unknown"
    if unanswered:
        names = ", ".join(sorted(unanswered))
        return f"{names} did not answer and may have an earlier or better known one"
    if len(asked) < 2:
        return "only one source was asked; others may have a better known one"
    if first.citations < WELL_CITED and len(first.sources) < 2:
        return f"only one source has it, cited {first.citations} times there"
    return ""


def rank_papers(
    papers: List[Paper],
    query: str,
    namesakes: Optional[Namesakes] = None,
    is_title: bool = False,
) -> List[Paper]:
    """``papers`` with those first whose title is what was searched for.

    Of several with exactly that title the lead of the first work comes first,
    then the others by citations and year, and last the later registrations.
    """
    ranked = rank_by_title(
        papers,
        query,
        title_of=lambda paper: paper.metadata.basic.title,
        citations_of=_citations,
        is_title=is_title,
    )
    namesakes = namesakes or Namesakes.of(query, papers)
    if namesakes.works and (is_title or may_be_title(query)):
        first = namesakes.works[0].lead
        timely = [paper for work in namesakes.works for paper in work.timely]
        others = sorted((p for p in timely if p is not first), key=_standing)
        front = [first, *others]
        placed = {id(paper) for paper in front}
        ranked = front + [paper for paper in ranked if id(paper) not in placed]
    return ranked


# EOF
