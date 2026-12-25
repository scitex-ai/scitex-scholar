"""A paper that the library has in full is processed without a browser."""

import json

import pytest

pytest.importorskip("playwright")

from scitex_scholar.config import ScholarConfig  # noqa: E402
from scitex_scholar.core import Scholar  # noqa: E402

DOI = "10.5000/ripples.2020"


@pytest.fixture
def scholar(tmp_path):
    """A library with one paper, stored under the id of an earlier version."""
    scholar = Scholar(config=ScholarConfig(scholar_dir=tmp_path), project="p1")
    folder = scholar.config.get_library_master_dir() / "ABCD1234"
    folder.mkdir(parents=True)
    metadata = {
        "id": {"doi": DOI},
        "basic": {"title": "Ripples", "authors": ["John Smith"], "year": 2020},
        "url": {"pdfs": [{"url": "http://127.0.0.1:9/paper.pdf", "source": "test"}]},
    }
    (folder / "metadata.json").write_text(json.dumps({"metadata": metadata}))
    (folder / "paper.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    return scholar


@pytest.mark.parametrize("doi", [DOI, DOI.upper()])
def test_a_stored_paper_is_found_by_its_doi(scholar, doi):
    # Arrange
    known = "Ripples"
    # Act
    paper = scholar.process_paper(doi=doi)
    # Assert
    assert paper.metadata.basic.title == known


def test_the_project_gets_a_link_to_the_stored_paper(scholar):
    # Arrange
    project = scholar.config.get_library_project_dir("p1")
    # Act
    scholar.process_paper(doi=DOI)
    # Assert
    assert [p.resolve().name for p in project.iterdir() if p.is_symlink()] == [
        "ABCD1234"
    ]
