"""The package for Zotero holds the PDF of every paper."""

from __future__ import annotations

import json
import os

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.core import Paper
from scitex_scholar.integration.zotero._export_handler import (
    ZoteroExportHandler,
    _scholar_pdf_name,
)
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


LONG = "睡眠と記憶の固定化に関する縦断的研究" * 4


@pytest.mark.parametrize(
    "author, title",
    [("山田太郎", LONG), ("The Study Group of " + LONG, LONG), ("Smith, J", "a\u0301" * 90)],
    ids=["japanese", "study-group", "accents"],
)
def test_the_files_of_a_paper_with_a_long_name_are_all_written(tmp_path, author, title):
    # Arrange
    paper = Paper()
    paper.metadata.basic.title, paper.metadata.basic.authors = title, [author]
    paper.metadata.publication.journal = "日本睡眠学会雑誌" * 9
    stems = ["main", "補足資料" * 20 + "1", "補足資料" * 20 + "2"]
    # Act
    for stem in stems:
        (tmp_path / _scholar_pdf_name(paper, f"AAAA1111-{stem}")).write_text(stem)
    names = os.listdir(tmp_path)
    # Assert
    assert (
        len(names),
        all("_AAAA1111-" in name and name.endswith(".pdf") for name in names),
    ) == (3, True)


def test_the_package_uses_the_key_that_the_library_keeps(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path / "scholar")
    paper = config.path_manager.get_library_master_dir() / "AAAA1111"
    paper.mkdir()
    record = {
        "metadata": {"basic": {"title": "Sleep", "authors": ["Ann Roe"], "year": 2020}},
        "container": {"cite_key": "MyKey:99"},
    }
    (paper / "metadata.json").write_text(json.dumps(record))
    handler = ZoteroExportHandler(LibraryManager(project="p", config=config), "p")
    # Act
    package = handler.export_for_import(output_dir=tmp_path / "package")
    # Assert
    assert "{MyKey:99," in package.bibtex_path.read_text()
