"""An export into a Zotero library that already holds the paper."""

from __future__ import annotations

import copy

import pytest

from scitex_scholar.core import Paper
from scitex_scholar.integration.zotero.exporter import ZoteroExporter

DOI = "10.5/right"


class _Library:
    """A library in memory. It answers and changes items as Zotero does.

    ``items`` returns what resembles the words asked for; ``update_item`` wants
    the key and the version, and changes the fields it is sent.
    """

    def __init__(self, *items):
        self.stored = {data["key"]: data for data in items}

    def items(self, q, **_):
        return [
            {"key": key, "version": data["version"], "data": copy.deepcopy(data)}
            for key, data in self.stored.items()
        ]

    def item(self, key):
        return {"key": key, "version": self.stored[key]["version"]}

    def collections(self):
        return [{"key": "NEW", "data": {"name": "From SciTeX"}}]

    def update_item(self, payload, last_modified=None):
        # An update without the key goes to the item named last, as it did.
        self.stored[payload.get("key", last_modified)].update(payload)

    def create_items(self, items):
        key = f"K{len(self.stored) + 1}"
        self.stored[key] = {"key": key, "version": 1, **items[0]}
        return {"successful": {"0": {"key": key}}}


def _item(**fields):
    item = {
        "key": "MINE",
        "version": 7,
        "itemType": "journalArticle",
        "title": "Long ripples",
        "creators": [
            {"creatorType": "author", "firstName": "John", "lastName": "Smith"},
            {"creatorType": "author", "firstName": "Jane", "lastName": "Doe"},
        ],
        "abstractNote": "Mine.",
        "publicationTitle": "",
        "volume": "12",
        "pages": "1-9",
        "date": "2020-05-17",
        "DOI": DOI,
        "tags": [{"tag": "to-read"}, {"tag": "thesis-ch3"}],
        "collections": ["OLD"],
        "extra": "my note\nCitation-Count: 3",
    }
    return {**item, **fields}


def _export(library, doi=DOI, collection=None):
    paper = Paper()
    paper.metadata.basic.title = "Long ripples"
    paper.metadata.basic.authors = ["John Smith"]
    paper.metadata.basic.year = 2020
    paper.metadata.basic.keywords = ["To-Read", "ripples"]
    paper.metadata.publication.journal = "Journal of Tests"
    paper.metadata.citation_count.total = 5
    if doi:
        paper.metadata.id.doi = doi
    exporter = ZoteroExporter(library_id="1", api_key="unused")
    exporter._zot = library
    exporter.export_papers([paper], collection_name=collection)
    return library.stored


@pytest.mark.parametrize(
    "field, value",
    [
        ("tags", ["to-read", "thesis-ch3", "ripples"]),
        ("abstractNote", "Mine."),
        ("volume", "12"),
        ("pages", "1-9"),
        ("date", "2020-05-17"),
        ("creators", ["Smith", "Doe"]),
        ("collections", ["OLD"]),
        ("extra", "my note\nCitation-Count: 5"),
        ("publicationTitle", "Journal of Tests"),
    ],
)
def test_an_export_adds_and_takes_nothing_away(field, value):
    # Arrange
    library = _Library(_item())
    # Act
    stored = _export(library)["MINE"][field]
    names = {"tags": "tag", "creators": "lastName"}
    shown = [entry[names[field]] for entry in stored] if field in names else stored
    # Assert
    assert shown == value


def test_an_item_joins_the_collection_asked_for():
    # Arrange
    library = _Library(_item())
    # Act
    stored = _export(library, collection="From SciTeX")
    # Assert
    assert stored["MINE"]["collections"] == ["OLD", "NEW"]


@pytest.mark.parametrize(
    "fields, doi",
    [
        ({"DOI": "10.5/other"}, DOI),
        ({"DOI": "", "date": "1999"}, DOI),
        ({"creators": [{"creatorType": "author", "name": "Roe"}]}, None),
    ],
    ids=["another-doi", "another-year", "another-author"],
)
def test_another_paper_is_left_alone(fields, doi):
    # Arrange
    other = _item(**fields)
    library = _Library(copy.deepcopy(other))
    # Act
    stored = _export(library, doi=doi)
    # Assert
    assert stored["MINE"] == other


def test_a_doi_is_the_same_in_upper_case():
    # Arrange
    library = _Library(_item(DOI="https://doi.org/10.5/RIGHT"))
    # Act
    stored = _export(library)
    # Assert
    assert list(stored) == ["MINE"]
