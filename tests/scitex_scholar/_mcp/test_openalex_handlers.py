"""The MCP tools find the local openalex database when it is installed."""

import pytest


def test_the_installed_database_is_found():
    # Arrange
    pytest.importorskip("crossref_local")
    pytest.importorskip("openalex_local")
    from scitex_scholar._mcp.openalex_handlers import _ensure_openalex

    # Act
    module = _ensure_openalex()
    # Assert
    assert module.__name__ == "scitex_scholar.local_dbs.openalex_scitex"
