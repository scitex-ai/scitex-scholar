"""A stored record that cannot be read is no empty record."""

from contextlib import suppress

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.core import Paper
from scitex_scholar.storage import LibraryCacheManager, LibraryManager

DOI = "10.5/a"


def _add_to_paper(config):
    manager = LibraryManager(project="p1", config=config)
    manager.save_paper_incremental("ABCD1234", Paper())


def _add_doi(config):
    manager = LibraryManager(project="p1", config=config)
    manager.update_library_metadata("ABCD1234", "MASTER", DOI, {"title": "Sleep"})


def _save_entry(config):
    LibraryCacheManager("p1", config=config).save_entry("Sleep", DOI)


@pytest.mark.parametrize("save", [_add_to_paper, _add_doi, _save_entry])
def test_no_save_writes_over_an_unreadable_record(tmp_path, save):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path)
    folder, _, paper_id = config.path_manager.get_paper_storage_paths(
        doi=DOI, title="Sleep", project="MASTER"
    )
    records = [folder / "metadata.json", folder.parent / "ABCD1234" / "metadata.json"]
    for record in records:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text("{ half a rec")
    # Act
    with suppress(ValueError):
        save(config)
    # Assert
    assert [record.read_text() for record in records] == ["{ half a rec"] * 2
