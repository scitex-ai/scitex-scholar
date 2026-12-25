"""Resolving the DOIs of a .bib file adds to the record of a paper, like Save."""

import asyncio
import json

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.storage import LibraryManager
from scitex_scholar.storage._library_annotations import (
    read_annotations,
    write_annotations,
)

DOI = "10.5/a"
ASKED = {"title": "Sleep in mice", "authors": ["Smith, John"], "year": 2020}
FOUND = {
    "doi": DOI,
    "source": "CrossRef",
    "metadata": {**ASKED, "journal": "Brain", "volume": "3", "publisher": "Oxford"},
}


class Answers:
    """The resolver that a caller of ``LibraryManager`` hands in: a small table."""

    def __init__(self, found):
        self.found = found

    async def metadata2doi_async(self, title, year=None, authors=None, sources=None):
        return self.found.get(title)


@pytest.fixture
def held():
    """What the library has of the paper: PDF, own key, own fields."""
    return {
        "metadata": {
            "id": {"doi": DOI},
            "basic": {**ASKED, "abstract": "My abstract", "keywords": ["sleep"]},
            "path": {"pdfs": ["main.pdf"]},
        },
        "container": {
            "projects": ["demo"],
            "bibtex": {"key": "mykey", "entry_type": "article", "fields": {}},
            "export_key": "John2020_ABCD1234",
            "created_at": "2024-01-01",
        },
        "my_field": {"kept": True},
    }


@pytest.fixture
def manager(tmp_path):
    return LibraryManager(
        project="thesis",
        single_doi_resolver=Answers({ASKED["title"]: FOUND}),
        config=ScholarConfig(scholar_dir=tmp_path),
    )


def _id_of_the_paper(manager):
    """The id that the resolution gives the paper."""
    paths = manager.config.path_manager.get_paper_storage_paths(
        doi=DOI, project="MASTER", journal="Brain", **ASKED
    )
    return paths[2]


def _put(manager, paper_id, record):
    folder = manager.config.path_manager.get_library_master_dir() / paper_id
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "metadata.json"
    file.write_text(json.dumps(record), encoding="utf-8")
    return file


def _resolve(manager, papers=(ASKED,)):
    work = manager.resolve_and_create_library_structure_async(list(papers), "thesis")
    return asyncio.run(work)


@pytest.fixture
def after(manager, held):
    """The record after the resolution of a .bib that has the paper."""
    file = _put(manager, _id_of_the_paper(manager), held)
    _resolve(manager)
    return json.loads(file.read_text(encoding="utf-8"))


def test_a_field_of_the_person_stays(after, held):
    # Arrange
    before = held["my_field"]
    # Act
    now = after.get("my_field")
    # Assert
    assert now == before


@pytest.mark.parametrize("name", ["bibtex", "export_key", "created_at"])
def test_the_keys_and_the_day_of_the_paper_stay(after, held, name):
    # Arrange
    before = held["container"][name]
    # Act
    now = (after.get("container") or {}).get(name)
    # Assert
    assert now == before


def test_the_keywords_stay(after, held):
    # Arrange
    before = held["metadata"]["basic"]["keywords"]
    # Act
    now = ((after.get("metadata") or {}).get("basic") or {}).get("keywords")
    # Assert
    assert now == before


def test_the_notes_of_the_page_stay(manager, held):
    # Arrange
    file = _put(manager, _id_of_the_paper(manager), held)
    notes = {"notes": "Read twice", "tags": ["core"], "importance": 3}
    write_annotations(file.parent, notes)
    # Act
    _resolve(manager)
    # Assert
    now = read_annotations(file.parent)
    assert {name: now.get(name) for name in notes} == notes


def test_the_list_of_pdfs_stays(after):
    # Arrange
    pdfs = ["main.pdf"]
    # Act
    now = ((after.get("metadata") or {}).get("path") or {}).get("pdfs")
    # Assert
    assert now == pdfs


def test_the_paper_stays_in_its_project(after):
    # Arrange
    project = "demo"
    # Act
    now = (after.get("container") or {}).get("projects") or []
    # Assert
    assert project in now


def test_an_empty_field_is_filled(after):
    # Arrange
    found = ("Brain", "3", "Oxford")
    # Act
    part = (after.get("metadata") or {}).get("publication") or {}
    # Assert
    assert (part.get("journal"), part.get("volume"), part.get("publisher")) == found


def test_a_paper_that_has_another_id_gets_no_second_record(manager, held):
    # Arrange
    file = _put(manager, "ABCD1234", held)
    # Act
    _resolve(manager)
    # Assert
    records = file.parent.parent.glob("*/metadata.json")
    assert [record.parent.name for record in records] == ["ABCD1234"]


def test_the_answer_names_the_record_and_the_link(manager, held):
    # Arrange
    file = _put(manager, "ABCD1234", held)
    # Act
    answer = _resolve(manager)[ASKED["title"]]
    # Assert
    linked = json.loads(
        (manager.config.path_manager.library_dir / answer["project_symlink_path"])
        .joinpath("metadata.json")
        .read_text(encoding="utf-8")
    )
    assert (answer["metadata_file"], linked["my_field"]) == (str(file), {"kept": True})


@pytest.mark.parametrize("known", [True, False], ids=["with-doi", "without-doi"])
def test_a_new_paper_is_saved_with_what_is_known(tmp_path, known):
    # Arrange
    manager = LibraryManager(
        project="thesis",
        single_doi_resolver=Answers({ASKED["title"]: FOUND} if known else {}),
        config=ScholarConfig(scholar_dir=tmp_path),
    )
    # Act
    answer = _resolve(manager)[ASKED["title"]]
    # Assert
    with open(answer["metadata_file"], encoding="utf-8") as file:
        metadata = json.load(file)["metadata"]
    found = (metadata["basic"]["title"], metadata["id"]["doi"])
    assert found == (ASKED["title"], {True: DOI, False: None}[known])


# ----- resolve_and_update_library: papers whose id is known ---------------


@pytest.fixture
def updated(manager):
    """A record in the form of earlier versions, after its DOI was found."""
    folder = manager.config.path_manager.library_dir / "thesis" / "ABCD1234"
    folder.mkdir(parents=True)
    record = {**ASKED, "journal": "My journal", "notes": "Read twice"}
    (folder / "metadata.json").write_text(json.dumps(record), encoding="utf-8")
    asked = {"paper_id": "ABCD1234", "title": ASKED["title"]}
    answer = manager.resolve_and_update_library([asked], "thesis")
    text = (folder / "metadata.json").read_text(encoding="utf-8")
    return answer, json.loads(text)


def test_a_missing_value_erases_nothing_in_a_record_of_known_id(updated):
    # Arrange
    _, record = updated
    # Act
    metadata = record.get("metadata") or {"basic": record, "publication": record}
    basic, journal = metadata["basic"], metadata["publication"]["journal"]
    # Assert
    assert (basic["authors"], basic["year"], journal, record["notes"]) == (
        ASKED["authors"],
        2020,
        "My journal",
        "Read twice",
    )


def test_the_doi_is_added_to_a_record_of_known_id(updated):
    # Arrange
    answer, record = updated
    # Act
    held = (record.get("metadata") or {"id": record})["id"]["doi"]
    # Assert
    assert (answer, held) == ({"ABCD1234": DOI}, DOI)


# EOF
