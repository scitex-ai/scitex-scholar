"""Smoke import mirror for scitex_scholar.cli.handlers.bibtex_handler.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

import asyncio
from argparse import Namespace

import pytest


def test_import_bibtex_handler_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.cli.handlers.bibtex_handler"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


OWN = "@article{mine, title = {My own list}}\n"


def _save_into_demo(tmp_path):
    """``--bibtex references.bib --project demo``, without a look-up in the network."""
    from scitex_scholar import Scholar
    from scitex_scholar.cli.handlers.bibtex_handler import handle_bibtex_operations
    from scitex_scholar.config import ScholarConfig

    source = tmp_path / "references.bib"
    source.write_text("@article{Lee20, title = {Sleep}, author = {Lee, Ann}, year = {2020}}\n")
    names = "enrich download download_force output year_min year_max min_citations "
    names += "min_impact_factor has_pdf"
    args = Namespace(bibtex=source, project="demo", **dict.fromkeys(names.split()))
    scholar = Scholar(project="demo", config=ScholarConfig(scholar_dir=tmp_path / "s"))
    asyncio.run(handle_bibtex_operations(args, scholar))
    return scholar.config.path_manager.library_dir / "demo" / "bibliography.bib"


def test_a_project_gets_a_link_to_its_bibliography(tmp_path):
    # Arrange
    (tmp_path / "s").mkdir()
    # Act
    link = _save_into_demo(tmp_path)
    # Assert
    assert link.is_symlink() and "Sleep" in link.read_text()


def test_the_bibliography_of_the_person_stays(tmp_path):
    # Arrange
    link = _save_into_demo(tmp_path)
    link.unlink()
    link.write_text(OWN)
    # Act
    _save_into_demo(tmp_path)
    # Assert
    assert link.read_text() == OWN
