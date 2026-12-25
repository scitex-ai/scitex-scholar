#!/usr/bin/env python3
"""``bibtex list-changed-keys`` lists the keys that an export changed."""

import json

import pytest
from click.testing import CliRunner

from scitex_scholar._cli_main import cli
from scitex_scholar.formatting import papers_to_format

LIST = "doe2020\tsmith2020\nlee2021\troe2021\n"


@pytest.fixture
def bib(tmp_path):
    """The export of three papers, two of which had another key before."""
    papers = [
        {"title": "Sleep", "authors_str": "John Smith and Jane Doe", "year": 2020},
        {"title": "Rest", "authors_str": "Eva Kim", "year": 2020},
        {"title": "Dreams", "authors_str": "Ann Roe and Jo Lee", "year": 2021},
    ]
    path = tmp_path / "library.bib"
    path.write_text(papers_to_format(papers, "bibtex"), encoding="utf-8")
    return path


def _run(*arguments):
    argv = ["bibtex", "list-changed-keys", *map(str, arguments)]
    return CliRunner().invoke(cli, argv, prog_name="scitex-scholar")


def test_each_changed_key_is_one_line(bib):
    # Arrange
    # Act
    result = _run(bib)
    # Assert
    assert result.stdout == LIST


def test_the_list_as_json(bib):
    # Arrange
    # Act
    result = _run(bib, "--json")
    # Assert
    assert json.loads(result.stdout) == {"doe2020": "smith2020", "lee2021": "roe2021"}


def test_a_file_that_is_not_there_is_an_error(tmp_path):
    # Arrange
    missing = tmp_path / "none.bib"
    # Act
    result = _run(missing)
    # Assert
    assert (result.exit_code, "not found" in result.output) == (1, True)
