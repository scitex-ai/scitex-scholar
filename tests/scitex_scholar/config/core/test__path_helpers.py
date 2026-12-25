"""One DOI is one paper in the library, however it is written."""

from __future__ import annotations

import hashlib

import pytest

from scitex_scholar.config.core._path_helpers import (
    generate_paper_id,
    stored_paper_id,
)


@pytest.mark.parametrize(
    "doi",
    [
        "10.1002/EPI.70076",
        "https://doi.org/10.1002/epi.70076",
        "http://dx.doi.org/10.1002/Epi.70076",
        "doi:10.1002/epi.70076",
    ],
)
def test_a_doi_gives_one_id_in_every_spelling(doi):
    # Arrange
    plain = generate_paper_id(doi="10.1002/epi.70076")
    # Act
    paper_id = generate_paper_id(doi=doi)
    # Assert
    assert paper_id == plain


def test_a_paper_stored_by_an_earlier_version_keeps_its_id(tmp_path):
    # Arrange
    earlier = hashlib.md5(b"DOI:10.1002/EPI.70076").hexdigest()[:8].upper()
    (tmp_path / earlier).mkdir()
    (tmp_path / earlier / "metadata.json").write_text("{}")
    # Act
    paper_id = stored_paper_id("10.1002/EPI.70076", tmp_path)
    # Assert
    assert paper_id == earlier
