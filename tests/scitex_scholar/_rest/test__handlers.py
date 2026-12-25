#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_scholar/_rest/test__handlers.py

"""The handlers through the SDK executor, as a local MCP caller (no web host).

The input checks run before any network access, so they are deterministic.
The live search reaches public literature APIs and is marked ``integration``; it
accepts an empty answer. The enrichment asks a service on this machine.
"""

from __future__ import annotations

import http.server
import json
import os
import threading

import pytest

pytest.importorskip("scitex_sdk.app.api_mcp")

from scitex_scholar._rest import PLUGIN  # noqa: E402
from scitex_sdk.app.api_exec import ApiCaller, ApiProblem, execute  # noqa: E402
from scitex_sdk.app.api_mcp import call_tool, local_caller, tool_specs  # noqa: E402
from scitex_sdk.app.api_ops import operations  # noqa: E402

OPS = {op.mcp_name: op for op in operations(PLUGIN)}
SPECS = {spec.name: spec for spec in tool_specs(PLUGIN)}

ENTRY = """@article{vaswani2017attention,
  title = {Attention is all you need},
  author = {Vaswani, Ashish and Shazeer, Noam},
  year = {2017},
}
"""


def _enrich(bibtex, caller=None):
    return execute(
        OPS["scholar_bibtex_entries_enrich"],
        caller or local_caller(),
        {"bibtex": bibtex},
    )


def test_a_search_without_a_query_is_a_400_problem():
    # Arrange
    op = OPS["scholar_papers_list"]
    # Act
    result = execute(op, local_caller(), {})
    # Assert
    assert result.status == 400


def test_a_blank_query_is_refused_before_any_search():
    # Arrange
    op = OPS["scholar_papers_list"]
    # Act
    result = execute(op, local_caller(), {"q": "   "})
    # Assert
    assert (result.status, result.body["code"]) == (400, "scholar.invalid_query")


def test_text_without_an_entry_is_not_bibtex():
    # Arrange
    text = "just some words"
    # Act
    result = _enrich(text)
    # Assert
    assert (result.status, result.body["code"]) == (400, "scholar.invalid_bibtex")


def test_a_server_path_is_never_read_as_the_bibtex_input():
    # Arrange: a short path-like value must not be opened on the host
    text = "/etc/hostname"
    # Act
    result = _enrich(text)
    # Assert
    assert (result.status, result.body["code"]) == (400, "scholar.invalid_bibtex")


def test_an_oversized_bibtex_is_a_413_problem():
    # Arrange
    from scitex_scholar._operations import MAX_BIBTEX_BYTES

    text = ENTRY + "%" * MAX_BIBTEX_BYTES
    # Act
    result = _enrich(text)
    # Assert
    assert (result.status, result.body["code"]) == (413, "scholar.bibtex_too_large")


def test_too_many_entries_is_a_413_problem():
    # Arrange
    from scitex_scholar._operations import MAX_BIBTEX_ENTRIES

    text = "".join(
        ENTRY.replace("vaswani2017attention", f"k{i}")
        for i in range(MAX_BIBTEX_ENTRIES + 1)
    )
    # Act
    result = _enrich(text)
    # Assert
    assert (result.status, result.body["code"]) == (413, "scholar.too_many_entries")


def test_a_read_only_caller_cannot_enrich():
    # Arrange
    caller = ApiCaller(user=None, scopes=("scholar:*:read",), via="local")
    # Act
    result = _enrich(ENTRY, caller)
    # Assert
    assert result.body["code"] == "api.insufficient_scope"


def test_an_entry_past_the_deadline_comes_back_unchanged_with_its_key():
    # Arrange
    from scitex_scholar import bibtex_entries_enrich

    # Act
    out = bibtex_entries_enrich(ENTRY, timeout=0)
    # Assert
    assert (
        "@article{vaswani2017attention," in out["bibtex"],
        out["entries"],
        out["timed_out"],
    ) == (True, 1, 1)


def test_an_entry_without_a_title_comes_back():
    # Arrange
    from scitex_scholar import bibtex_entries_enrich

    text = ENTRY + "@misc{notitle,\n  year = {2020},\n}\n"
    # Act
    out = bibtex_entries_enrich(text, timeout=0)
    # Assert
    assert (out["entries"], out["skipped"], "@misc{notitle," in out["bibtex"]) == (
        2,
        0,
        True,
    )


@pytest.fixture
def live_answer():
    """The answer of the public search services; skipped while they do not answer.

    They may refuse the machine that runs the tests (429) until the search is out
    of time. That says nothing about this package, so no release waits for it.
    """
    arguments = {"q": "hippocampal sharp wave ripples", "limit": 3}
    try:
        return call_tool(SPECS["scholar_papers_list"], arguments)
    except ApiProblem as problem:
        if "did not finish within" not in str(problem):
            raise
        pytest.skip(f"the public search services do not answer: {problem}")


@pytest.mark.integration
def test_a_live_search_answers_papers_in_the_v1_envelope(live_answer):
    # Arrange
    body = live_answer
    # Act
    # Assert
    assert (len(body["data"]) <= 3, all(p["title"] for p in body["data"])) == (
        True,
        True,
    )


WORK = {
    "DOI": "10.5555/3295222.3295349",
    "title": ["Attention is all you need"],
    "author": [{"given": "Ashish", "family": "Vaswani"}],
    "published-print": {"date-parts": [[2017]]},
}


@pytest.fixture
def literature_service(tmp_path):
    """A literature service on this machine that knows one work.

    A public service may refuse the machine that runs the tests (429), which
    says nothing about this package, so no release waits for its answer.
    """

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (stdlib hook name)
            body = json.dumps(WORK).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    here = f"http://127.0.0.1:{server.server_address[1]}"
    settings = {
        "SCITEX_DIR": str(tmp_path),  # no answers kept from earlier searches
        "SCITEX_SCHOLAR_CROSSREF_API_URL": here,
        # Every public service refuses: this server opens no way to them.
        "HTTPS_PROXY": here,
        "https_proxy": here,
        "NO_PROXY": "127.0.0.1",
        "no_proxy": "127.0.0.1",
    }
    before = {name: os.environ.get(name) for name in settings}
    os.environ.update(settings)
    yield
    for name, value in before.items():
        if value is None:
            os.environ.pop(name)
        else:
            os.environ[name] = value
    server.shutdown()
    server.server_close()


def test_an_enrichment_adds_the_doi_one_service_knows(literature_service):
    # Arrange
    arguments = {"bibtex": ENTRY}
    # Act
    body = call_tool(SPECS["scholar_bibtex_entries_enrich"], arguments)
    # Assert
    assert "doi = {10.5555/3295222.3295349}" in body["data"]["bibtex"]


# EOF
