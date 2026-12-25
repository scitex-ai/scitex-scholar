"""`library export --format bibtex` writes stored markup once, never doubled.

Titles and authors in metadata.json keep their BibTeX markup (they were read
from .bib files): `{DNA}`, `{\\'e}`, `\\&`, `--`. The exporter used to double
every backslash, turning `{\\'e}` into a TeX line break plus `'e`.
"""

from __future__ import annotations

import json

import pytest
import scitex_io

from scitex_scholar._cli._library_export import _export_bibtex, _metadata_to_bibtex

TITLE = r"{DNA} Repair \& Replication in Ren{\'e}'s Cells, pp.~1--10"
AUTHORS = [r"Ren{\'e} M{\"u}ller", {"family": "O'Brien", "given": "Se{\\'a}n"}]


def _library(tmp_path):
    root = tmp_path / "library"
    paper = root / "MASTER" / "ABCD1234"
    paper.mkdir(parents=True)
    record = {
        "metadata": {
            "basic": {"title": TITLE, "authors": AUTHORS, "year": 2020},
            "publication": {"journal": "J.~Mol.~Biol.", "pages": "1--10"},
            "id": {"doi": "10.1016/j.jmb.2020.01_001"},
        },
        "container": {"projects": ["clew_refs"]},
    }
    (paper / "metadata.json").write_text(json.dumps(record), encoding="utf-8")
    return root


def _exported_fields(tmp_path):
    out = tmp_path / "export.bib"
    _export_bibtex(_library(tmp_path), "clew_refs", out)
    return scitex_io.load(str(out))[0]["fields"], out.read_text(encoding="utf-8")


def test_stored_title_markup_is_written_once(tmp_path):
    # Arrange
    expected = TITLE
    # Act
    fields, _ = _exported_fields(tmp_path)
    # Assert
    assert fields["title"] == expected


def test_dict_and_string_authors_are_both_exported(tmp_path):
    # Arrange
    expected = r"Ren{\'e} M{\"u}ller and O'Brien, Se{\'a}n"
    # Act
    fields, _ = _exported_fields(tmp_path)
    # Assert
    assert fields["author"] == expected


def test_no_backslash_is_doubled(tmp_path):
    # Arrange
    doubled = "\\\\"
    # Act
    _, text = _exported_fields(tmp_path)
    # Assert
    assert doubled not in text


def test_doi_is_written_verbatim(tmp_path):
    # Arrange
    expected = "10.1016/j.jmb.2020.01_001"
    # Act
    fields, _ = _exported_fields(tmp_path)
    # Assert
    assert fields["doi"] == expected


def _entry_of(author):
    basic = {"title": "T", "authors": [author], "year": 2020}
    return _metadata_to_bibtex("ABCD1234", {"metadata": {"basic": basic}})


@pytest.mark.parametrize(
    "author,key",
    [
        ("Smith, John", "Smith2020_ABCD1234"),
        ("John Smith", "Smith2020_ABCD1234"),
        ({"family": "van Dyck", "given": "Ann"}, "vanDyck2020_ABCD1234"),
        ("The {EEG} Group", "Group2020_ABCD1234"),
        (" ", "Unknown2020_ABCD1234"),
    ],
)
def test_the_key_has_the_family_name_of_the_first_author(author, key):
    # Arrange
    start = f"@article{{{key},"
    # Act
    entry = _entry_of(author)
    # Assert
    assert entry.splitlines()[0] == start


def test_a_key_that_changed_still_leads_to_the_entry():
    # Arrange
    old = "John2020_ABCD1234"
    # Act
    lines = _entry_of("Smith, John").splitlines()
    # Assert
    assert [line for line in lines if "ids" in line and old in line]


# EOF
