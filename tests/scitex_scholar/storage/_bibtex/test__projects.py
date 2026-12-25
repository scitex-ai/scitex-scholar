"""The bibliography of a project: the files given, and its library."""

from __future__ import annotations

import re

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.storage import BibTeXHandler, ScholarLibrary


def _handler(tmp_path):
    config = ScholarConfig(scholar_dir=tmp_path / "scholar")
    return BibTeXHandler(project="thesis", config=config)


def _files(tmp_path, *names):
    """One file for each name, each in its own folder and with one entry."""
    paths = []
    for number, name in enumerate(names):
        paths.append(tmp_path / f"part{number}" / name)
        paths[-1].parent.mkdir()
        paths[-1].write_text(
            f"@article{{key{number}, title = {{Paper {number} on mice}}, year = {{2020}}}}\n"
        )
    return paths


@pytest.mark.parametrize(
    "names",
    [
        ("references.bib", "references.bib", "references.bib"),
        ("combined.bib", "merged.bib", "library_export.bib"),
    ],
)
def test_files_of_one_name_are_all_in_the_bibliography(tmp_path, names):
    # Arrange
    files = _files(tmp_path, *names)
    # Act
    combined = _handler(tmp_path).setup_project_bibliography("thesis", files)
    # Assert
    assert set(re.findall(r"@article\{(\w+),", combined.read_text())) == {
        "key0",
        "key1",
        "key2",
    }


def test_the_file_of_the_author_is_not_written_over(tmp_path):
    # Arrange
    files = _files(tmp_path, "combined.bib", "references.bib")
    before = files[0].read_text()
    # Act
    _handler(tmp_path).setup_project_bibliography("thesis", files)
    # Assert
    assert files[0].read_text() == before


def test_two_papers_of_the_library_are_exported_under_two_keys(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path / "scholar")
    library = ScholarLibrary(project="thesis", config=config)
    for doi, title in (("10.5/a", "Sleep"), ("10.5/b", "Rest")):
        entry = f"@article{{Roe, title = {{{title}}}, year = {{2020}}, doi = {{{doi}}}}}"
        library.save_paper(library.papers_from_bibtex(entry)[0])
    handler = BibTeXHandler(project="thesis", config=config)
    # Act
    exported = handler.export_project_bibliography("thesis")
    # Assert
    assert set(re.findall(r"@article\{(\w+),", exported.read_text())) == {
        "Roesleep",
        "Roerest",
    }


def test_a_file_given_again_is_linked_once(tmp_path):
    # Arrange
    files = _files(tmp_path, "references.bib")
    handler = _handler(tmp_path)
    handler.setup_project_bibliography("thesis", files)
    # Act
    combined = handler.setup_project_bibliography("thesis", files)
    # Assert
    assert [p.name for p in combined.parent.glob("ref*.bib")] == ["references.bib"]


@pytest.mark.parametrize("line", ["@article{Roe2020,", "title = {Sleep in mice},"])
def test_the_export_of_a_project_holds_its_papers(tmp_path, line):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path / "scholar")
    library = ScholarLibrary(project="thesis", config=config)
    entry = "@article{Roe2020, title = {Sleep in mice}, year = {2020}, doi = {10.5/a}}"
    library.save_paper(library.papers_from_bibtex(entry)[0])
    handler = BibTeXHandler(project="thesis", config=config)
    # Act
    exported = handler.export_project_bibliography("thesis")
    # Assert
    assert line in exported.read_text(encoding="utf-8")


OWN = "@article{mine, title = {My own list}}\n"


def _own_file(place):
    place.write_text(OWN)


def _own_link(place):
    (place.parent / "mine.bib").write_text(OWN)
    place.symlink_to("mine.bib")


@pytest.mark.parametrize("put", [_own_file, _own_link])
def test_a_bibliography_of_the_person_stays(tmp_path, put):
    # Arrange
    handler = _handler(tmp_path)
    info = handler.config.path_manager.get_library_project_dir("thesis") / "info"
    info.mkdir(parents=True)
    put(info / "thesis.bib")
    # Act
    handler.setup_project_bibliography("thesis", _files(tmp_path, "references.bib"))
    # Assert
    assert (info / "thesis.bib").read_text() == OWN


MINE = "\n@article{added, title = {Added by me}}\n"


@pytest.fixture
def edited(tmp_path):
    """info/thesis.bib is a copy of what Scholar wrote, with an entry added."""
    handler = _handler(tmp_path)
    files = _files(tmp_path, "references.bib")
    combined = handler.setup_project_bibliography("thesis", files)
    place = combined.parent.parent / "thesis.bib"
    place.unlink()
    place.write_text(combined.read_text() + MINE)
    return place, lambda: handler.setup_project_bibliography("thesis", files)


def test_an_entry_that_was_added_to_our_file_stays_on_disk(edited):
    # Arrange
    place, run = edited
    before = place.read_text()
    # Act
    run()
    # Assert
    kept = place.parent.glob("thesis.replaced-*.bib")
    assert [file.read_text() for file in kept] == [before]


def test_the_link_is_made_where_our_file_was(edited):
    # Arrange
    place, run = edited
    # Act
    run()
    # Assert
    assert place.is_symlink() and place.resolve().name == "combined.bib"


def test_a_file_kept_earlier_is_not_written_over(edited):
    # Arrange
    place, run = edited
    before = place.read_text()
    run()
    place.unlink()
    place.write_text(before + "% second")
    # Act
    run()
    # Assert
    kept = sorted(file.read_text() for file in place.parent.glob("thesis.replaced-*"))
    assert kept == [before, before + "% second"]

