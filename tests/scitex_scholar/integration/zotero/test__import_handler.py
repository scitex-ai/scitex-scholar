"""An import from Zotero replaces no PDF of the library."""

from scitex_scholar.config import ScholarConfig
from scitex_scholar.integration.zotero._attachment_resolver import ResolvedAttachment
from scitex_scholar.integration.zotero._import_handler import ZoteroImportHandler
from scitex_scholar.storage import LibraryManager


def _folder_after_import(tmp_path, **held):
    """What the folder of a paper has after a.pdf came from Zotero."""
    given = tmp_path / "zotero.pdf"
    given.write_bytes(b"%PDF")
    pdf = ResolvedAttachment(given, "a.pdf", "application/pdf", True, 0, "K", 4)
    config = ScholarConfig(scholar_dir=tmp_path)
    folder = config.path_manager.library_dir / "MASTER" / "ABCD1234"
    folder.mkdir(parents=True)
    for name, content in held.items():
        (folder / f"{name}.pdf").write_bytes(content)
    manager = LibraryManager(project="thesis", config=config)
    ZoteroImportHandler(None, None, manager, "thesis")._copy_pdfs([pdf], "ABCD1234")
    return {file.name: file.read_bytes() for file in folder.iterdir()}


def test_a_pdf_of_the_library_is_not_replaced(tmp_path):
    # Arrange
    mine = b"%PDF mine"
    # Act
    files = _folder_after_import(tmp_path, a=mine)
    # Assert
    assert files == {"a.pdf": mine}


def test_a_pdf_that_the_library_lacks_is_copied(tmp_path):
    # Arrange
    other = b"%PDF other"
    # Act
    files = _folder_after_import(tmp_path, b=other)
    # Assert
    assert files == {"a.pdf": b"%PDF", "b.pdf": other}
