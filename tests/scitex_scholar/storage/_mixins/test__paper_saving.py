"""Saving a paper adds to the record in the library and erases nothing."""

from __future__ import annotations

import json
import signal
import subprocess
import sys
from contextlib import suppress
from functools import partial

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.core import Paper
from scitex_scholar.storage import LibraryManager, ScholarLibrary

DOI = "10.5/a"
ENTRY = r"""@article{Smith2020,
  title = {Sleep in {REM} mice}, author = {Smith, John}, year = {2020},
  journal = {Brain}, volume = {3}, number = {4}, pages = {101--110}, doi = {10.5/a},
  pmid = {123}, eprint = {2001.00001}, keywords = {sleep, mice},
  url = {https://example.org/sleep}, note = {My note}, isbn = {978-1},
}
"""


def _record(root):
    files = list(root.glob("scholar/library/MASTER/*/metadata.json"))
    return json.loads(files[0].read_text(encoding="utf-8"))


def _full_paper():
    paper = Paper()
    paper.metadata.set_doi(DOI)
    basic, publication = paper.metadata.basic, paper.metadata.publication
    basic.title, basic.authors, basic.year = "Sleep in mice", ["John Smith"], 2020
    basic.abstract, basic.keywords = "We slept.", ["sleep"]
    publication.journal, publication.volume = "Brain", "3"
    publication.pages = "101-110"
    paper.metadata.citation_count.total = 55
    paper.metadata.path.pdfs = ["paper.pdf"]
    return paper


def _save_twice(root):
    config = ScholarConfig(scholar_dir=root)
    LibraryManager(project="p1", config=config).save_resolved_paper(_full_paper())
    poor = Paper()
    poor.metadata.set_doi(DOI)
    poor.metadata.basic.title = "Sleep in mice"
    poor.metadata.basic.keywords = ["to-read"]
    poor.metadata.publication.issue = "4"
    LibraryManager(project="p2", config=config).save_resolved_paper(poor)
    return _record(root)


@pytest.mark.parametrize(
    "section, field, value",
    [
        ("basic", "abstract", "We slept."),
        ("basic", "authors", ["John Smith"]),
        ("basic", "keywords", ["sleep", "to-read"]),
        ("publication", "journal", "Brain"),
        ("publication", "volume", "3"),
        ("publication", "issue", "4"),
        ("publication", "pages", "101-110"),
        ("citation_count", "total", 55),
        ("path", "pdfs", ["paper.pdf"]),
    ],
)
def test_a_second_save_keeps_and_adds(tmp_path, section, field, value):
    # Arrange
    root = tmp_path
    # Act
    record = _save_twice(root)
    # Assert
    assert record["metadata"][section][field] == value


def test_the_paper_stays_in_its_first_project(tmp_path):
    # Arrange
    root = tmp_path
    # Act
    record = _save_twice(root)
    # Assert
    assert record["container"]["projects"] == ["p1", "p2"]


def test_the_link_of_a_second_save_is_named_after_the_stored_paper(tmp_path):
    # Arrange
    _save_twice(tmp_path)
    # Act
    names = [link.name for link in (tmp_path / "scholar" / "library" / "p2").iterdir()]
    # Assert
    assert names == ["PDF-00_CC-000055_IF-000_2020_Smith_Brain"]


def test_a_given_value_replaces_the_stored_one(tmp_path):
    # Arrange
    manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=tmp_path))
    manager.save_resolved_paper(_full_paper())
    # Act
    manager.save_resolved_paper(title="Sleep in mice", doi=DOI, year=2021)
    # Assert
    assert _record(tmp_path)["metadata"]["basic"]["year"] == 2021


def test_a_record_of_an_earlier_version_is_kept(tmp_path):
    # Arrange
    manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=tmp_path))
    paper_id = manager.save_resolved_paper(title="Sleep in mice", doi=DOI)
    record = tmp_path / "scholar" / "library" / "MASTER" / paper_id / "metadata.json"
    record.write_text(json.dumps({"doi": DOI, "abstract": "Old.", "projects": ["p0"]}))
    # Act
    manager.save_resolved_paper(title="Sleep in mice", doi=DOI)
    saved = _record(tmp_path)
    # Assert
    assert (saved["metadata"]["basic"]["abstract"], saved["container"]["projects"]) == (
        "Old.",
        ["p0", "p1"],
    )


def _with_broken_record(root):
    manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=root))
    paper_id = manager.save_resolved_paper(title="Sleep in mice", doi=DOI)
    record = root / "scholar" / "library" / "MASTER" / paper_id / "metadata.json"
    record.write_text("{ half a rec")
    return manager, record


def test_saving_over_an_unreadable_record_says_so(tmp_path):
    # Arrange
    manager, _ = _with_broken_record(tmp_path)
    # Act
    again = partial(manager.save_resolved_paper, title="Sleep in mice", doi=DOI)
    # Assert
    with pytest.raises(ValueError, match="cannot be read"):
        again()


def test_an_unreadable_record_is_not_written_over(tmp_path):
    # Arrange
    manager, record = _with_broken_record(tmp_path)
    # Act
    with suppress(ValueError):
        manager.save_resolved_paper(title="Sleep in mice", doi=DOI)
    # Assert
    assert record.read_text() == "{ half a rec"


def _saved_from_bib(root, *entries):
    config = ScholarConfig(scholar_dir=root)
    library = ScholarLibrary(project="thesis", config=config)
    for entry in entries:
        library.save_paper(library.papers_from_bibtex(entry)[0])
    return library


@pytest.mark.parametrize(
    "section, field, value",
    [
        ("publication", "volume", "3"),
        ("publication", "pages", "101--110"),
        ("publication", "first_page", "101"),
        ("publication", "last_page", "110"),
        ("id", "pmid", "123"),
        ("id", "arxiv_id", "2001.00001"),
        ("basic", "keywords", ["sleep", "mice"]),
        ("url", "publisher", "https://example.org/sleep"),
    ],
)
def test_a_paper_read_from_a_bib_file_is_stored_whole(tmp_path, section, field, value):
    # Arrange
    root = tmp_path
    # Act
    _saved_from_bib(root, ENTRY)
    # Assert
    assert _record(root)["metadata"][section][field] == value


@pytest.mark.parametrize(
    "words",
    [
        "@article{Smith2020,",
        "title = {Sleep in {REM} mice},",
        "note = {My note},",
        "isbn = {978-1},",
        "pages = {101--110},",
        "url = {https://example.org/sleep},",
        "ids = {rem20},",
    ],
)
def test_the_library_gives_the_entry_back(tmp_path, words):
    # Arrange
    library = _saved_from_bib(tmp_path, ENTRY, ENTRY.replace("Smith2020", "rem20"))
    # Act
    exported = library.bibtex_handler.export_project_bibliography("thesis")
    # Assert
    assert words in exported.read_text(encoding="utf-8")


# EOF


_SAVE_UNTIL_KILLED = """
import resource, signal, sys
from scitex_scholar.config import ScholarConfig
from scitex_scholar.storage import LibraryManager

manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=sys.argv[1]))
# The system ends the program when a file it writes grows beyond the limit
signal.signal(signal.SIGXFSZ, signal.SIG_DFL)
resource.setrlimit(resource.RLIMIT_FSIZE, (50_000_000, 50_000_000))
manager.save_resolved_paper(title="Sleep", doi="10.5/a", abstract="z" * 60_000_000)
"""


def test_a_save_that_is_killed_leaves_the_record_as_it_was(tmp_path):
    # Arrange
    manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=tmp_path))
    manager.save_resolved_paper(title="Sleep", doi=DOI, abstract="We slept.")
    command = [sys.executable, "-c", _SAVE_UNTIL_KILLED, str(tmp_path)]
    # Act
    ended = subprocess.run(command, capture_output=True).returncode
    abstract = _record(tmp_path)["metadata"]["basic"]["abstract"]
    # Assert
    assert (ended, abstract) == (-signal.SIGXFSZ, "We slept.")


@pytest.mark.parametrize("again", ["10.5/A", "https://doi.org/10.5/a"])
def test_one_doi_in_two_spellings_is_one_paper(tmp_path, again):
    # Arrange
    manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=tmp_path))
    first = manager.save_resolved_paper(title="Sleep in mice", doi="10.5/a")
    # Act
    second = manager.save_resolved_paper(title="Sleep in mice", doi=again)
    # Assert
    assert second == first


def test_a_paper_stored_under_a_doi_in_capitals_is_found(tmp_path):
    # Arrange
    manager = LibraryManager(project="p1", config=ScholarConfig(scholar_dir=tmp_path))
    paper_id = manager.save_resolved_paper(title="Sleep in mice", doi="10.5/A")
    master = tmp_path / "scholar" / "library" / "MASTER"
    (master / paper_id).rename(master / "OLDID123")  # as an earlier version named it
    # Act
    again = manager.save_resolved_paper(title="Sleep in mice", doi="10.5/a")
    # Assert
    assert again == "OLDID123"


def _edited(root):
    """The library with ENTRY, to which a person added; and its record."""
    library = _saved_from_bib(root, ENTRY)
    path = next(root.glob("scholar/library/MASTER/*/metadata.json"))
    data = json.loads(path.read_text(encoding="utf-8"))
    data["metadata"]["basic"]["year"] = 2019
    data["metadata"]["path"]["pdfs"] = ["main.pdf"]
    data["metadata"]["basic"]["rating"] = 5
    path.write_text(json.dumps(data), encoding="utf-8")
    return library, data


def test_a_bib_file_imported_again_leaves_the_record_as_it_is(tmp_path):
    # Arrange
    library, before = _edited(tmp_path)
    # Act
    library.save_paper(library.papers_from_bibtex(ENTRY)[0])
    # Assert
    assert _record(tmp_path) == before


def test_an_import_says_what_the_library_has_differently(tmp_path, caplog):
    # Arrange
    library, _ = _edited(tmp_path)
    # Act
    library.save_paper(library.papers_from_bibtex(ENTRY)[0])
    # Assert
    assert "with another year" in caplog.text


@pytest.mark.parametrize("source", ["the library", "a .bib file, with force"])
def test_a_changed_paper_is_saved(tmp_path, source):
    # Arrange
    library, before = _edited(tmp_path)
    force = source != "the library"
    paper = library.papers_from_bibtex(ENTRY)[0] if force else Paper.from_dict(before)
    paper.metadata.basic.year = 2022
    # Act
    library.save_paper(paper, force=force)
    # Assert
    basic = _record(tmp_path)["metadata"]["basic"]
    assert (basic["year"], basic["rating"]) == (2022, 5)
