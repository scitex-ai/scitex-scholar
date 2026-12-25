"""An import from Mendeley brings every document, and only what was asked for."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.integration.mendeley.importer import MendeleyImporter


class _Page:
    """A page as the mendeley package gives it: ``items``, ``count``, ``next_page``."""

    def __init__(self, found, size, start=0):
        self.items, self.count = found[start : start + size], len(found)
        after = start + size
        self.next_page = _Page(found, size, after) if after < len(found) else None


class _Resource:
    """``list`` takes ``page_size``, 20 if none is given, and nothing like a limit."""

    def __init__(self, found):
        self.found = found

    def list(self, page_size=None):
        return _Page(self.found, page_size or 20)

    def get(self, key):
        return next(item for item in self.found if item.id == key)


def _document(i):
    json = {"title": f"Paper {i}", "tags": ["odd"] if i % 2 else []}
    return SimpleNamespace(json=json, files=_Resource([]))


@pytest.fixture
def importer(tmp_path):
    config = ScholarConfig(scholar_dir=tmp_path)
    importer = MendeleyImporter(project="thesis", config=config)
    documents = [_document(i) for i in range(250)]
    folder = SimpleNamespace(id="F1", name="Sleep", documents=_Resource(documents[:30]))
    importer._client = SimpleNamespace(
        documents=_Resource(documents), folders=_Resource([folder])
    )
    return importer


@pytest.mark.parametrize(
    "asked, count",
    [
        ({}, 250),
        ({"limit": 130}, 130),
        ({"collection_name": "Sleep"}, 30),
        ({"collection_id": "F1"}, 30),
    ],
)
def test_all_documents_asked_for_arrive(importer, asked, count):
    # Arrange
    options = {"collection_id": None, **asked}
    # Act
    papers = importer.import_collection(**options)
    # Assert
    assert len(papers) == count


@pytest.mark.parametrize("limit, count", [(None, 125), (3, 3)])
def test_a_tag_is_looked_for_in_all_documents(importer, limit, count):
    # Arrange
    tags = ["odd"]
    # Act
    papers = importer.import_by_tags(tags, limit=limit)
    # Assert
    assert len(papers) == count


def test_a_misspelt_folder_does_not_import_the_whole_library(importer):
    # Arrange
    name = "Slepe"
    # Act
    act = pytest.raises(ValueError, match="Folder not found: Slepe")
    # Assert
    with act:
        importer.import_collection(collection_name=name)


def test_a_package_without_folders_is_told(importer):
    # Arrange
    del importer._client.folders
    # Act
    act = pytest.raises(NotImplementedError, match="cannot read folders")
    # Assert
    with act:
        importer.import_collection(collection_name="Sleep")


# EOF
