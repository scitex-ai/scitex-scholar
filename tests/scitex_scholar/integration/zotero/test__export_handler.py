"""The package for Zotero holds the PDF of every paper."""

from __future__ import annotations

import json

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.integration.zotero._export_handler import ZoteroExportHandler
from scitex_scholar.storage import LibraryManager


@pytest.fixture
def exported(tmp_path):
    """Two papers of one author, year and journal; the second has a supplement."""
    config = ScholarConfig(scholar_dir=tmp_path)
    master = config.path_manager.get_library_master_dir()
    files = {"AAAA1111": ["main"], "BBBB2222": ["main", "supplement"]}
    for (paper_id, pdfs), title in zip(files.items(), ("Sleep in mice", "Sleep: men")):
        (master / paper_id).mkdir()
        record = {
            "basic": {"title": title, "authors": ["John Smith"], "year": 2020},
            "publication": {"journal": "Brain"},
        }
        text = json.dumps({"metadata": record})
        (master / paper_id / "metadata.json").write_text(text)
        for name in pdfs:
            (master / paper_id / f"{name}.pdf").write_text(f"{paper_id} {name}")
    manager = LibraryManager(project="thesis", config=config)
    handler = ZoteroExportHandler(manager, "thesis")
    return handler.export_for_import(output_dir=tmp_path / "package")


def test_every_pdf_is_in_the_package(exported):
    # Arrange
    folder = exported.pdf_dir
    # Act
    contents = sorted(p.read_text() for p in folder.iterdir())
    # Assert
    assert contents == ["AAAA1111 main", "BBBB2222 main", "BBBB2222 supplement"]


def test_the_name_of_a_pdf_tells_its_paper(exported):
    # Arrange
    folder = exported.pdf_dir
    # Act
    names = sorted(p.name for p in folder.iterdir())
    # Assert
    assert names[0] == "John Smith-2020-Brain-Sleep in mice_AAAA1111.pdf"
