"""Which paper the first pages of a PDF belong to."""

from __future__ import annotations

import pytest

from scitex_scholar.core import Paper
from scitex_scholar.pipelines._pdf_identity import shows_paper

DOI = "10.5000/ripples.2020"
TITLE = "Long-duration hippocampal ripples in sleep: a study"


@pytest.mark.parametrize(
    "text, own",
    [
        (f"Journal of Tests\nhttps://doi.org/{DOI}\nAbstract", True),
        ("doi: 10.5000/ripp\nles.2020 Received 5 May", True),
        ("LONG-DURATION HIPPOCAMPAL\nRIPPLES IN SLEEP\nJ. Smith", True),
        ("doi:10.5000/other\nWe repeat the work of doi:10.5000/ripples.2020", False),
        (f"doi:10.5000/comment\nComment on: {TITLE}", False),
        (f"Supplement to it, doi:{DOI}.s001", False),
        ("Cooking with gas\nA. Alpha", False),
        ("", False),
    ],
    ids=[
        "own-doi",
        "doi-over-two-lines",
        "own-title",
        "cites-it",
        "comments-on-it",
        "supplement",
        "another",
        "scan-without-text",
    ],
)
def test_the_first_pages_tell_the_paper(text, own):
    # Arrange
    paper = Paper()
    paper.metadata.id.doi = DOI
    paper.metadata.basic.title = TITLE
    # Act
    answer = shows_paper(text, paper)
    # Assert
    assert answer is own


def test_a_short_title_alone_tells_nothing():
    # Arrange
    paper = Paper()
    paper.metadata.basic.title = "Sleep"
    # Act
    answer = shows_paper("Cooking and sleep\nA. Alpha", paper)
    # Assert
    assert answer is False
