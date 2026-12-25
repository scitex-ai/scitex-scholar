"""An import from Zotero brings every paper, not only the first page."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.integration.zotero.importer import ZoteroImporter


def _entry(key, item_type, parent=None, **data):
    return {"key": key, "parent": parent, "data": {"itemType": item_type, **data}}


class _Library:
    """A Zotero library in memory that answers as the service does.

    At most 100 entries come in one answer, ``follow`` gives the next ones, and
    the header ``Total-Results`` tells how many there are.
    """

    def __init__(self, papers=250):
        self.entries = [
            _entry(
                f"P{i}",
                "journalArticle",
                title=f"Paper {i}",
                tags=[{"tag": "odd"}] if i % 2 else [{"tag": "even"}],
            )
            for i in range(papers)
        ]
        self.entries.append(_entry("PDF", "attachment", "P0", contentType="application/pdf"))
        self.entries += [
            _entry(f"H{i}", "annotation", "PDF", annotationText=f"Highlight {i}")
            for i in range(120)
        ]
        self.request = SimpleNamespace(headers={})
        self._rest = []

    def _answer(self, found, limit):
        self.request.headers = {"Total-Results": str(len(found))}
        self._size = min(limit, 100)
        self._rest = found
        return self.follow() or []

    def follow(self):
        page, self._rest = self._rest[: self._size], self._rest[self._size :]
        return page or None

    def top(self, limit=100, tag=None):
        asked = [] if tag is None else tag if isinstance(tag, list) else tag.split(" || ")
        found = []
        for entry in self.entries:
            tags = {t["tag"] for t in entry["data"].get("tags", [])}
            fits = tags.issuperset(asked) if isinstance(tag, list) else tags & set(asked)
            if entry["parent"] is None and (tag is None or fits):
                found.append(entry)
        return self._answer(found, limit)

    def collections(self, limit=100):
        found = [{"key": f"C{i}", "data": {"name": f"Folder {i}"}} for i in range(130)]
        return self._answer(found, limit)

    def collection_items_top(self, key, limit=100):
        return self.top(limit=limit)

    def children(self, key, limit=100):
        found = [entry for entry in self.entries if entry["parent"] == key]
        return self._answer(found, limit)


@pytest.fixture
def importer(tmp_path):
    config = ScholarConfig(scholar_dir=tmp_path)
    importer = ZoteroImporter("1", api_key="unused", project="thesis", config=config)
    importer._zot = _Library()
    return importer


@pytest.mark.parametrize("limit, count", [(None, 250), (130, 130), (3, 3)])
def test_all_papers_up_to_the_limit_arrive(importer, limit, count):
    # Arrange
    asked = {"limit": limit}
    # Act
    papers = importer.import_all(**asked)
    # Assert
    assert len(papers) == count


def test_a_folder_is_found_beyond_the_first_page(importer):
    # Arrange
    name = "Folder 120"
    # Act
    papers = importer.import_collection(collection_name=name)
    # Assert
    assert len(papers) == 250


@pytest.mark.parametrize(
    "tags, match_all, count",
    [(["odd"], False, 125), (["odd", "even"], False, 250), (["odd", "even"], True, 0)],
)
def test_a_tag_finds_all_its_papers(importer, tags, match_all, count):
    # Arrange
    asked = {"tags": tags, "match_all": match_all}
    # Act
    papers = importer.import_by_tags(**asked)
    # Assert
    assert len(papers) == count


def test_highlights_are_read_from_below_the_pdf(importer):
    # Arrange
    limit = 1
    # Act
    paper = importer.import_all(limit=limit)[0]
    # Assert
    assert len(getattr(paper, "_zotero_annotations", [])) == 120


@pytest.mark.parametrize("kind", ["user", "group"])
def test_the_address_of_a_pdf_names_the_kind_of_library(importer, kind):
    # Arrange
    importer.library_type = kind
    # Act
    paper = importer.import_all(limit=1)[0]
    # Assert
    assert paper.metadata.url.pdfs[0]["url"] == (
        f"https://api.zotero.org/{kind}s/1/items/PDF/file"
    )


@pytest.mark.parametrize(
    "limit, words", [(100, "left out 150 of 250"), (None, "Imported 250 papers")]
)
def test_the_message_names_what_was_left_out(importer, caplog, limit, words):
    # Arrange
    importer.import_all(limit=limit)
    # Act
    told = caplog.text
    # Assert
    assert words in told


# EOF
