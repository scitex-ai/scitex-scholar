#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_scholar/_rest/test___init__.py

"""The scholar API declaration follows the normalised grammar, by derivation."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("scitex_sdk.app.api_ops")

from scitex_scholar._rest import PLUGIN  # noqa: E402
from scitex_sdk.app.api_ops import operations  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]

EXPECTED = [
    ("GET", "/api/v1/scholar/papers", "scholar:papers:read"),
    (
        "POST",
        "/api/v1/scholar/bibtex-entries/enrich",
        "scholar:bibtex-entries:write",
    ),
]


def test_every_operation_has_the_derived_url_and_scope():
    # Arrange
    plugin = PLUGIN
    # Act
    derived = [(op.method, op.url, op.scope) for op in operations(plugin)]
    # Assert
    assert derived == EXPECTED


def test_the_mcp_tool_names_follow_package_resource_verb():
    # Arrange
    plugin = PLUGIN
    # Act
    names = [op.mcp_name for op in operations(plugin)]
    # Assert
    assert names == ["scholar_papers_list", "scholar_bibtex_entries_enrich"]


def test_the_search_answers_at_the_legacy_endpoints_announced_successor():
    # Arrange: the legacy /api/v1/scholar/search/ names this successor
    successor = "/api/v1/scholar/papers"
    # Act
    search = next(op for op in operations(PLUGIN) if op.verb == "list")
    # Assert
    assert (search.url, search.paginated) == (successor, True)


def test_search_may_be_opened_to_anonymous_callers_by_the_host():
    # Arrange
    search = next(op for op in operations(PLUGIN) if op.verb == "list")
    # Act
    exposure = search.exposure
    # Assert
    assert exposure == "public_eligible"


def test_enrich_is_a_member_write_that_needs_an_idempotency_key():
    # Arrange
    enrich = next(op for op in operations(PLUGIN) if op.verb == "enrich")
    # Act
    observed = (enrich.exposure, enrich.access, enrich.route().idempotency.required)
    # Assert
    assert observed == ("member", "write", True)


def test_the_plugin_is_published_under_the_scitex_apis_entry_point():
    # Arrange
    try:
        import tomllib
    except ImportError:  # pragma: no cover - Python < 3.11
        import tomli as tomllib
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    # Act
    declared = project["project"]["entry-points"]["scitex.apis"]
    # Assert
    assert declared == {"scholar": "scitex_scholar._rest:PLUGIN"}


def test_every_action_verb_is_canonical_or_justified():
    # Arrange
    from scitex_sdk.app.api_verbs import read_verb_exceptions, verb_violations

    exceptions = read_verb_exceptions(ROOT / ".scitex/dev/cli-audit-dict.yaml")
    # Act
    found = verb_violations(operations(PLUGIN), exceptions)
    # Assert
    assert found == []


def test_every_python_api_function_exists_for_an_operation():
    # Arrange
    import scitex_scholar

    names = [op.mcp_name.removeprefix("scholar_") for op in operations(PLUGIN)]
    # Act
    missing = [n for n in names if not callable(getattr(scitex_scholar, n, None))]
    # Assert
    assert missing == []


def test_the_scholar_declaration_passes_the_static_api_contract():
    # Arrange
    from scitex_sdk.testing.api_contract import check_plugin

    plugin = PLUGIN
    # Act
    found = [str(v) for v in check_plugin(plugin)]
    # Assert
    assert found == []


def test_every_scholar_operation_answers_the_api_contract_envelope():
    # Arrange
    from scitex_sdk.testing.api_contract import run_contract_suite

    target = "scitex_scholar._rest:PLUGIN"
    # Act
    found = [str(v) for v in run_contract_suite(PLUGIN, target=target)]
    # Assert
    assert found == []


# EOF
