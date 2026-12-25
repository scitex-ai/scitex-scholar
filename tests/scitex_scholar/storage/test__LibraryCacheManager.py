"""``save_entry`` adds to a record, and the library finds what it has stored."""

import json

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.storage import LibraryCacheManager

DOI = "10.5/a"


@pytest.fixture
def library(tmp_path):
    """A library with one full record in the form of earlier versions."""
    config = ScholarConfig(scholar_dir=tmp_path)
    folder = config.get_library_master_dir() / "ABCD1234"
    folder.mkdir(parents=True)
    record = {
        "doi": DOI,
        "title": "Sleep in mice",
        "year": 2020,
        "authors": ["John Smith"],
        "abstract": "We slept.",
        "journal": "Brain",
        "volume": "3",
    }
    (folder / "metadata.json").write_text(json.dumps(record))
    return LibraryCacheManager("p1", config=config)


@pytest.fixture
def filled(library):
    """The library with a record of today's form, in sections."""
    folder = library.config.get_library_master_dir() / "ABCD1234"
    metadata = {"id": {"doi": DOI}, "basic": {"title": "Sleep in mice", "year": 2020}}
    (folder / "metadata.json").write_text(json.dumps({"metadata": metadata}))
    return library


@pytest.fixture
def saved_again(library):
    """The same paper, saved again with less but for the issue."""
    library.save_entry("Sleep in mice", DOI, metadata={"issue": "4"})
    return library


@pytest.mark.parametrize(
    "section, field, value",
    [
        ("basic", "abstract", "We slept."),
        ("basic", "authors", ["John Smith"]),
        ("basic", "year", 2020),
        ("publication", "journal", "Brain"),
        ("publication", "volume", "3"),
        ("publication", "issue", "4"),
    ],
)
def test_an_entry_saved_again_adds_and_empties_nothing(saved_again, section, field, value):
    # Arrange
    master = saved_again.config.get_library_master_dir()
    # Act
    records = [json.loads(p.read_text()) for p in master.glob("*/metadata.json")]
    # Assert
    assert [r["metadata"][section][field] for r in records] == [value]


def test_the_record_has_no_second_set_of_fields(saved_again):
    # Arrange
    master = saved_again.config.get_library_master_dir()
    # Act
    records = [json.loads(p.read_text()) for p in master.glob("*/metadata.json")]
    # Assert
    assert [sorted(record) for record in records] == [["container", "metadata"]]


def test_the_doi_of_a_stored_paper_is_found(filled):
    # Arrange
    title = "sleep in mice"
    # Act
    found = filled.is_doi_stored(title, 2020)
    # Assert
    assert found == DOI


def test_a_stored_paper_with_a_doi_counts_as_resolved(filled):
    # Arrange
    names = ("resolved_papers", "unresolved_papers")
    # Act
    counts = filled.get_cache_statistics()
    # Assert
    assert [counts[name] for name in names] == [1, 0]


def test_a_file_that_is_no_record_does_not_end_the_search(filled):
    # Arrange
    master = filled.config.get_library_master_dir()
    for number in range(8):
        (master / f"AAAA000{number}").mkdir()
        (master / f"AAAA000{number}" / "metadata.json").write_text("[]")
    # Act
    found = filled.is_doi_stored("Sleep in mice")
    # Assert
    assert found == DOI


def test_a_file_at_the_place_of_a_link_to_a_paper_stays(library):
    # Arrange: both names that the link could get are taken
    project = library.config.path_manager.get_library_project_dir("p1")
    project.mkdir(parents=True, exist_ok=True)
    asked = {"title": "Sleep", "authors": ["John Smith"], "year": 2020, "journal": "Brain"}
    library._ensure_project_symlink(**asked, paper_id="ABCD1234")
    (link,) = [path for path in project.iterdir() if path.is_symlink()]
    link.unlink()
    mine = [link, link.with_name(f"{link.name}_ABCD1234")]
    for file in mine:
        file.write_text("my notes")
    # Act
    library._ensure_project_symlink(**asked, paper_id="ABCD1234")
    # Assert
    assert [file.read_text() for file in mine] == ["my notes", "my notes"]
