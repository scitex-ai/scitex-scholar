"""How a paper becomes a Zotero item."""

from __future__ import annotations

import pytest

from scitex_scholar.core import Paper
from scitex_scholar.integration.zotero.mapper import ZoteroMapper


def _paper(*authors):
    paper = Paper()
    paper.metadata.basic.title = "Long ripples"
    paper.metadata.basic.authors = list(authors)
    return paper


@pytest.mark.parametrize(
    "author, item",
    [
        ("Smith, John", {"firstName": "John", "lastName": "Smith"}),
        ("John Smith", {"firstName": "John", "lastName": "Smith"}),
        ("Smith J", {"firstName": "J", "lastName": "Smith"}),
        ("Jan van der Berg", {"firstName": "Jan", "lastName": "van der Berg"}),
        ("山田 太郎", {"firstName": "太郎", "lastName": "山田"}),
        ("The Example Collaboration", {"name": "The Example Collaboration"}),
        ("Aristotle", {"name": "Aristotle"}),
    ],
)
def test_first_and_last_name_are_told_apart(author, item):
    # Arrange
    paper = _paper(author)
    # Act
    creators = ZoteroMapper().paper_to_zotero(paper)["creators"]
    # Assert
    assert creators == [{"creatorType": "author", **item}]


def test_an_unknown_field_is_not_in_the_item():
    # Arrange
    paper = _paper()
    # Act
    item = ZoteroMapper().paper_to_zotero(paper)
    # Assert
    assert item == {"itemType": "journalArticle", "title": "Long ripples"}


def test_a_group_comes_back_from_zotero_as_an_author():
    # Arrange
    creator = {"creatorType": "author", "name": "The Example Collaboration"}
    # Act
    paper = ZoteroMapper().zotero_to_paper({"data": {"creators": [creator]}})
    # Assert
    assert paper.metadata.basic.authors == ["The Example Collaboration"]
