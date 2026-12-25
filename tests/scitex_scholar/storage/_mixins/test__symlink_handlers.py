"""Behavioral tests for scitex_scholar.storage._mixins._symlink_handlers."""

import pytest


def test_import__symlink_handlers_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.storage._mixins._symlink_handlers"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


from scitex_scholar.storage._mixins._symlink_handlers import SymlinkHandlersMixin


class _FakeConfig:
    """Real (non-mock) stand-in exposing the single attribute the mixin reads."""

    def __init__(self, path_manager):
        self.path_manager = path_manager


class _Host(SymlinkHandlersMixin):
    """Minimal real host combining the mixin with the config surface it needs."""

    def __init__(self, path_manager):
        self.config = _FakeConfig(path_manager)


class TestGenerateReadableNameJournalSanitization:
    """Regression: journal-name sanitization must not crash (#scholar-ai-for-science).

    ``_generate_readable_name`` previously called
    ``path_manager._sanitize_filename(...)`` as if it were a bound method;
    ``_sanitize_filename`` is only ever a module-level helper in
    ``_path_helpers.py``, so every symlink update with a non-empty journal
    name raised ``AttributeError`` and silently skipped the project link.
    """

    def test_generate_readable_name_with_journal_does_not_raise(self, tmp_path):
        # Arrange
        from scitex_scholar.config.core._PathManager import PathManager

        host = _Host(PathManager(scholar_dir=tmp_path))
        # Act
        name = host._generate_readable_name(
            comprehensive_metadata={},
            master_storage_path=tmp_path,
            authors=["Jane Doe"],
            year=2026,
            journal="Front. Neurosci",
        )
        # Assert
        assert "Front-Neurosci" in name

    def test_generate_readable_name_sanitizes_dots_and_spaces_in_journal(
        self, tmp_path
    ):
        # Arrange
        from scitex_scholar.config.core._PathManager import PathManager

        host = _Host(PathManager(scholar_dir=tmp_path))
        # Act
        name = host._generate_readable_name(
            comprehensive_metadata={},
            master_storage_path=tmp_path,
            authors=["Jane Doe"],
            year=2026,
            journal="IEEE J. Biomed. Health Inform",
        )
        # Assert
        assert "IEEE-J-Biomed-Health-Inform" in name

    def test_generate_readable_name_falls_back_to_unknown_without_journal(
        self, tmp_path
    ):
        # Arrange
        from scitex_scholar.config.core._PathManager import PathManager

        host = _Host(PathManager(scholar_dir=tmp_path))
        # Act
        name = host._generate_readable_name(
            comprehensive_metadata={},
            master_storage_path=tmp_path,
            authors=["Jane Doe"],
            year=2026,
            journal=None,
        )
        # Assert
        assert "Unknown" in name


TWO_SMITHS = [
    ("Sleep and memory in mice", "10.5/a", ["John Smith"]),
    ("Kidney stones in cats", "10.5/b", ["Smith, Anna"]),
]


def _linked_papers(root, save, times=1):
    """The papers that the links of the project lead to."""
    for _ in range(times):
        for title, doi, authors in TWO_SMITHS:
            save(title=title, doi=doi, authors=authors, year=2020)
    links = [p for p in (root / "scholar" / "library" / "thesis").iterdir() if p.is_symlink()]
    records = [(link / "metadata.json").read_text() for link in links]
    return sorted(t for t, _, _ in TWO_SMITHS for r in records if f'"{t}"' in r)


@pytest.mark.parametrize("manager", ["LibraryManager", "LibraryCacheManager"])
@pytest.mark.parametrize("times", [1, 2])
def test_two_papers_of_one_name_and_year_are_both_in_the_project(
    tmp_path, manager, times
):
    # Arrange
    storage = pytest.importorskip("scitex_scholar.storage")
    config_class = pytest.importorskip("scitex_scholar.config").ScholarConfig
    config = config_class(scholar_dir=tmp_path)
    library = getattr(storage, manager)(project="thesis", config=config)
    save = getattr(library, "save_resolved_paper", None) or library.save_entry
    # Act
    papers = _linked_papers(tmp_path, save, times)
    # Assert
    assert papers == sorted(title for title, _, _ in TWO_SMITHS)


@pytest.mark.parametrize("place", ["library", "code project"])
def test_a_paper_on_another_disk_has_one_link_in_a_project(tmp_path, place):
    # Arrange
    from scitex_scholar.config.core._PathManager import PathManager

    host = _Host(PathManager(scholar_dir=tmp_path))
    host.project, host.project_dir = "thesis", tmp_path / "code"
    paper = host.config.path_manager.library_dir / "MASTER" / "ABCD1234"
    paper.parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "other-disk").mkdir()
    paper.symlink_to(tmp_path / "other-disk")
    # Act
    for name in ["PDF-0p_Smith", "PDF-3s_Smith", "PDF-3s_Smith"]:
        if place == "library":
            last = host._create_project_symlink(paper, "thesis", name)
        else:
            last = host._create_project_local_symlink(paper, name)
    # Assert
    assert [link.name for link in last.parent.iterdir()] == ["PDF-3s_Smith"]


def test_the_link_carries_the_family_name(tmp_path):
    # Arrange
    from scitex_scholar.config.core._PathManager import PathManager

    host = _Host(PathManager(scholar_dir=tmp_path))
    # Act
    name = host._generate_readable_name({}, tmp_path, authors=["Name0, Ann"], year=2020)
    # Assert
    assert name.endswith("_2020_Name0_Unknown")


@pytest.mark.parametrize("resolved", [True, False])
def test_a_project_is_in_the_library_when_master_is_on_another_disk(tmp_path, resolved):
    # Arrange
    from scitex_scholar.config.core._PathManager import PathManager

    paper = tmp_path / "other-disk" / "papers" / "ABCD1234"
    paper.mkdir(parents=True)
    (paper / "metadata.json").write_text('{"container": {}, "metadata": {}}')
    host = _Host(PathManager(scholar_dir=tmp_path / "scholar"))
    library = host.config.path_manager.library_dir
    (library / "MASTER").symlink_to(paper.parent)
    given = paper if resolved else library / "MASTER" / "ABCD1234"
    # Act
    host._create_project_symlink(given, "thesis", "PDF-0p_Smith")
    # Assert
    links = [link.resolve() for link in (library / "thesis").iterdir()]
    beside = [entry.name for entry in (tmp_path / "other-disk").iterdir()]
    assert (links, beside) == ([paper], ["papers"])


def test_a_paper_outside_a_library_makes_no_project_beside_it(tmp_path):
    # Arrange
    from scitex_scholar.config.core._PathManager import PathManager

    paper = tmp_path / "elsewhere" / "ABCD1234"
    paper.mkdir(parents=True)
    host = _Host(PathManager(scholar_dir=tmp_path / "scholar"))
    # Act
    link = host._create_project_symlink(paper, "thesis", "PDF-0p_Smith")
    # Assert
    assert (link, (tmp_path / "thesis").exists()) == (None, False)


# EOF
