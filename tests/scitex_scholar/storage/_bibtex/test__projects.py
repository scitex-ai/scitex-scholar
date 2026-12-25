"""The bibliography of a project: the files given, and its library."""

from __future__ import annotations

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.storage import BibTeXHandler, ScholarLibrary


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
