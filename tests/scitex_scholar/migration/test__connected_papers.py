"""Smoke import mirror for scitex_scholar.migration._connected_papers.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

import re
from pathlib import Path

import pytest


def test_import__connected_papers_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.migration._connected_papers"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


def test_two_papers_of_one_author_and_year_are_exported_under_two_keys(tmp_path):
    # Arrange
    from scitex_scholar.citation_graph.models import CitationGraph, PaperNode
    from scitex_scholar.migration._connected_papers import to_connected_papers

    nodes = [
        PaperNode(f"10.5000/{title}", title, 2020, ["John Smith", "Jane Doe"])
        for title in ("Sleep", "Rest")
    ]
    # Act
    graph = CitationGraph("10.5000/Sleep", nodes=nodes)
    done = to_connected_papers(graph, output=tmp_path)
    # Assert
    bib = Path(done["bibtex_path"]).read_text()
    keys = re.findall(r"@article\{(.*),", bib)
    assert keys == ["smith2020sleep", "smith2020rest"]
