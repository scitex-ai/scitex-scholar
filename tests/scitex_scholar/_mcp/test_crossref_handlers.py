"""The MCP tools find the local crossref database when it is installed."""

import pytest


def test_the_installed_database_is_found():
    # Arrange
    pytest.importorskip("crossref_local")
    pytest.importorskip("openalex_local")
    from scitex_scholar._mcp.crossref_handlers import _ensure_crossref

    # Act
    module = _ensure_crossref()
    # Assert
    assert module.__name__ == "scitex_scholar.local_dbs.crossref_scitex"
