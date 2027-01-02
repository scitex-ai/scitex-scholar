"""A library that is named by its folder."""

from functools import partial

import pytest

from scitex_scholar.config import ScholarConfig
from scitex_scholar.core.Paper import Paper
from scitex_scholar.storage import ScholarLibrary

PAPER = {"metadata": {"basic": {"title": "Sleep"}, "id": {"doi": "10.5/a"}}}


def _saved_in(tmp_path, *named):
    """Save a paper into ``other`` by its folder; what then lies in both."""
    config = ScholarConfig(scholar_dir=tmp_path / "default")
    folder = tmp_path.joinpath("other", "library", *named)
    folder.mkdir(parents=True)
    ScholarLibrary(folder, config=config).save_paper(Paper.from_dict(PAPER))
    places = (tmp_path / "other" / "library", config.path_manager.library_dir)
    return [len(list(place.glob("MASTER/*/metadata.json"))) for place in places]


@pytest.mark.parametrize("named", [(), ("thesis",)], ids=["library", "project"])
def test_a_paper_is_saved_in_the_library_that_is_named(tmp_path, named):
    # Arrange
    in_other, in_default = 1, 0
    # Act
    saved = _saved_in(tmp_path, *named)
    # Assert
    assert saved == [in_other, in_default]


def test_the_settings_that_are_given_stay_as_they_are(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path / "default")
    before = config.path_manager.library_dir
    # Act
    ScholarLibrary(tmp_path / "other" / "library", config=config)
    # Assert
    assert config.path_manager.library_dir == before


def test_load_paper_reads_a_record_saved_in_the_named_library(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path / "default")
    library = ScholarLibrary(tmp_path / "other" / "library", config=config)
    library_id = library.save_paper(Paper.from_dict(PAPER))

    # Act
    record = library.load_paper(library_id)

    # Assert
    assert record["metadata"]["basic"]["title"] == "Sleep"


def test_load_paper_preserves_a_legacy_record(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path)
    library = ScholarLibrary(config=config)
    folder = config.path_manager.library_dir / "MASTER" / "DEADBEEF"
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text('{"title": "Sleep"}', encoding="utf-8")

    # Act
    record = library.load_paper("DEADBEEF")

    # Assert
    assert record == {"title": "Sleep"}


def test_load_paper_raises_when_the_record_is_missing(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path)
    library = ScholarLibrary(config=config)

    # Act
    load_missing = partial(library.load_paper, "DEADBEEF")

    # Assert
    with pytest.raises(FileNotFoundError):
        load_missing()


# EOF
