#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parity tests for the Django port of the Scholar GUI.

Ports the intent of the Flask-era behaviour (no dedicated Flask test file
existed under tests/scitex_scholar/gui/ beyond a smoke-import mirror, so
this is new coverage written directly against the ported views):

  GET /               -> 200, title + favicon link present
  GET /api/health      -> JSON {"status": "ok", "version", "api_available"}
                          (state only -- the endpoint address is never served;
                          cf. test_health_endpoint_does_not_leak_api_url)
  GET /api/graph/network   -> 400 without ?doi=, 503 with no API configured
  GET /api/graph/related   -> 503 with no API configured
  GET /api/graph/paper     -> 503 with no API configured
  GET /api/graph/health    -> 200 capability report, never 5xx: unconfigured /
                                configured (no probe) / healthy / degraded /
                                unavailable from ?probe=1

Uses Django's `RequestFactory` directly against the view functions
(bypasses URL routing, same approach as scitex-writer's precedent at
scitex_writer/tests/_django/test_views.py) with a TEST-ONLY settings
bootstrap via conftest.py (bare `django.setup()`, no pytest-django dep).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
import scitex_sdk.ui
import tomllib
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from scitex_sdk.ui.project_scope import LocalProjectProvider

from scitex_scholar._django import views


def test_index_returns_200():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/")
    # Act
    resp = views.index(request)
    # Assert
    assert resp.status_code == 200


def test_index_body_contains_title():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/")
    resp = views.index(request)
    # Act
    body = resp.content.decode()
    # Assert
    assert "<title>Scholar</title>" in body


def test_index_body_leaks_no_django_template_comment_markers():
    """No `{#` / `#}` reaches the browser.

    REGRESSION. Django strips `{# ... #}` ONLY when it sits on ONE LINE. A
    multi-line one is emitted verbatim, and this template had a six-line
    explanatory `{# ... #}` above the stx-mount marker -- so a paragraph of
    internal commentary rendered as visible text across the top of the UI.

    The operator found it by looking at the running page. No test caught it,
    because the guards here assert that the RIGHT things are present (the
    marker, the tokens, the title) and nothing asserted the absence of
    WRONG things. Presence-only suites are blind to leakage by construction.
    """
    # Arrange
    rf = RequestFactory()
    request = rf.get("/")
    # Act
    body = views.index(request).content.decode()
    # Assert
    assert "{#" not in body and "#}" not in body


def test_index_body_leaks_no_unrendered_template_tags():
    """POSITIVE CONTROL for the test above.

    `{#` absence alone would also be satisfied by a template that failed to
    render at all, or by one whose comment syntax someone changed to `{%
    comment %}` while leaving other tags unrendered. Pin that the OTHER
    delimiter never survives either, so the pair fails on any raw template
    syntax reaching the page rather than on one spelling of it.
    """
    # Arrange
    rf = RequestFactory()
    request = rf.get("/")
    # Act
    body = views.index(request).content.decode()
    # Assert
    assert "{% comment %}" not in body


def test_index_body_uses_sdk_official_favicon():
    """The published SDK owns the official mark; no missing leaf override."""
    # Arrange
    request = RequestFactory().get("/")
    # Act
    body = views.index(request).content.decode()
    # Assert
    assert "scitex_sdk/ui/img/scitex-favicon.svg" in body


def test_index_does_not_shadow_shared_favicon_with_inline_icon():
    """Regression guard: a locally hand-rolled icon SHADOWS the shared mark.

    scitex-sdk's partial honours a `favicon_href` context var, so
    reintroducing a `data:` URI here would silently win and drift scholar's
    tab away from the rest of the fleet -- the exact bug this replaced.
    """
    # Arrange
    rf = RequestFactory()
    request = rf.get("/")
    resp = views.index(request)
    # Act
    body = resp.content.decode()
    # Assert
    assert 'rel="icon" href="data:' not in body


def test_health_returns_200():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/health")
    # Act
    resp = views.health(request)
    # Assert
    assert resp.status_code == 200


def test_health_response_shape():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/health")
    resp = views.health(request)
    # Act
    data = json.loads(resp.content)
    # Assert
    # EXACT set, not a subset, on purpose: this is the response CONTRACT, so an
    # accidentally-added field fails here rather than reaching callers. It did
    # its job on 2026-08-23 -- adding "version" broke this test before it broke
    # anyone else, which is the whole point of asserting equality.
    # 2026-10-12: "api_url" DELIBERATELY removed -- the raw endpoint address
    # is server infrastructure, not a client concern (same disclosure class
    # as the graph_health leak); api_available carries the state.
    assert set(data.keys()) == {"status", "version", "api_available"}


def test_graph_network_requires_doi_param():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/network")
    # Act
    resp = views.graph_network(request)
    # Assert
    assert resp.status_code == 400


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_graph_network_returns_503_with_no_api_configured():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/network?doi=10.1038/s41586-020-2008-3")
    # Act
    resp = views.graph_network(request)
    # Assert
    assert resp.status_code == 503


def test_graph_related_requires_doi_param():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/related")
    # Act
    resp = views.graph_related(request)
    # Assert
    assert resp.status_code == 400


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_graph_related_returns_503_with_no_api_configured():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/related?doi=10.1038/s41586-020-2008-3")
    # Act
    resp = views.graph_related(request)
    # Assert
    assert resp.status_code == 503


def test_graph_paper_requires_doi_param():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/paper")
    # Act
    resp = views.graph_paper(request)
    # Assert
    assert resp.status_code == 400


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_graph_paper_returns_503_with_no_api_configured():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/paper?doi=10.1038/s41586-020-2008-3")
    # Act
    resp = views.graph_paper(request)
    # Assert
    assert resp.status_code == 503


class _StubGraph:
    def to_dict(self):
        return {"nodes": [], "metadata": {}}


class _StubBuilder:
    def build(self, **kwargs):
        return _StubGraph()

    def get_paper_summary(self, doi):
        return {"doi": doi}


_GRAPH_ENDPOINT_ROWS = (
    (views.graph_network, "/api/graph/network"),
    (views.graph_related, "/api/graph/related"),
    (views.graph_paper, "/api/graph/paper"),
)


@pytest.mark.parametrize("endpoint,path", _GRAPH_ENDPOINT_ROWS)
def test_graph_endpoints_reject_overlong_doi_param(endpoint, path):
    # Arrange — the three graph endpoints never bound doi: a 100k doi
    # would sail past validation into the cache key, the builder, and
    # the error log. The 400 precedes any builder use, so no stub is
    # needed for this lane.
    # Act
    resp = endpoint(RequestFactory().get(path, {"doi": "10.1000/" + "x" * 100_000}))
    # Assert
    assert resp.status_code == 400


@pytest.mark.parametrize("endpoint,path", _GRAPH_ENDPOINT_ROWS)
def test_graph_endpoints_reach_builder_at_doi_cap(endpoint, path):
    # Arrange — a 500-char doi is the boundary: it must still reach the
    # builder (200 via the stub) rather than fail closed early.
    # Act
    at_limit = "10.1/" + "y" * (views._MAX_DOI_CHARS - len("10.1/"))
    resp = endpoint(
        RequestFactory().get(path, {"doi": at_limit}), _builder=_StubBuilder()
    )
    # Assert
    assert resp.status_code == 200


@pytest.mark.parametrize("endpoint,path", _GRAPH_ENDPOINT_ROWS)
def test_graph_endpoints_reject_doi_past_cap(endpoint, path):
    # Arrange — one char past the cap fails closed before any builder use.
    # Act
    over = "10.1/" + "y" * (views._MAX_DOI_CHARS - len("10.1/") + 1)
    resp = endpoint(RequestFactory().get(path, {"doi": over}))
    # Assert
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "endpoint,path,params",
    (
        (
            views.graph_network,
            "/api/graph/network",
            {"doi": "10.1038/x", "top_n": "n" * 100_000},
        ),
        (
            views.graph_network,
            "/api/graph/network",
            {"doi": "10.1038/x", "weight_coupling": "n" * 100_000},
        ),
        (
            views.graph_related,
            "/api/graph/related",
            {"doi": "10.1038/x", "limit": "n" * 100_000},
        ),
        (
            views.search,
            "/api/search",
            {"q": "hippocampus", "max_results": "n" * 100_000},
        ),
    ),
)
def test_numeric_param_errors_do_not_echo_the_value(endpoint, path, params):
    # Arrange — int()/float() ValueErrors embed the raw input
    # ("invalid literal ...: '<input>'"), so a garbage numeric param
    # would be echoed back whole in the 400 body. The parse happens
    # before any builder/engine use, so no stub is needed.
    # Act
    resp = endpoint(RequestFactory().get(path, params))
    # Assert
    garbage_key = next(k for k in params if k not in ("doi", "q"))
    assert (
        resp.status_code == 400
        and params[garbage_key][:100] not in resp.content.decode()
    )


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_graph_health_reports_unconfigured_without_a_5xx():
    """The initial-load path must never emit a same-origin 5xx (2026-09-17)."""
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/graph/health")
    # Act
    resp = views.graph_health(request)
    # Assert
    assert resp.status_code == 200


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_graph_health_unconfigured_body_still_carries_the_truth_and_the_fix():
    # Arrange
    request = RequestFactory().get("/api/graph/health")
    # Act
    body = json.loads(views.graph_health(request).content)
    # Assert
    assert (body["status"], body["probed"]) == ("unconfigured", False)


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://127.0.0.1:1")
def test_graph_health_initial_load_does_not_probe_the_backend():
    """Configured-but-unprobed is its own state, and the load path is cheap.

    The endpoint points at a CLOSED PORT, so if the default path probed the
    backend the status would be `unavailable`; `configured` proves no probe ran
    without needing a mock or a spy.
    """
    # Arrange
    request = RequestFactory().get("/api/graph/health")
    # Act
    body = json.loads(views.graph_health(request).content)
    # Assert
    assert (body["status"], body["probed"]) == ("configured", False)


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://127.0.0.1:1")
def test_graph_health_probe_reports_an_unreachable_backend_as_unavailable():
    """A genuine failure must not be masked: the probe says unavailable."""
    # Arrange
    request = RequestFactory().get("/api/graph/health", {"probe": "1"})
    # Act
    body = json.loads(views.graph_health(request).content)
    # Assert
    assert (body["status"], body["probed"]) == ("unavailable", True)


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://127.0.0.1:1")
def test_graph_health_probe_answers_200_even_when_the_backend_fails():
    """Not a failed request: the capability report itself always succeeds."""
    # Arrange
    request = RequestFactory().get("/api/graph/health", {"probe": "1"})
    # Act
    resp = views.graph_health(request)
    # Assert
    assert resp.status_code == 200


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_graph_health_unconfigured_paragraph_is_translated_in_japanese():
    """The Service Status sidebar paragraph must not stay English on a JA page.

    Operator screenshot 2026-10-16: error/detail/fix were hardcoded EN, so the
    JA page mixed languages. They now go through gettext.
    """
    # Arrange
    from django.utils import translation

    request = RequestFactory().get("/api/graph/health")
    # Act
    with translation.override("ja"):
        body = json.loads(views.graph_health(request).content)
    # Assert — the whole paragraph reads JA: error exact, detail/fix keyed
    # on their JA-only phrases so an EN fallback fails loudly.
    assert (
        body["error"],
        "citation-data" in body["detail"] and "エンドポイント" in body["detail"],
        "再起動してください" in body["fix"],
    ) == ("CrossRef API 未設定", True, True)


def test_graph_health_configured_paragraph_is_translated_in_japanese():
    # Arrange
    from django.utils import translation

    request = RequestFactory().get("/api/graph/health")
    # Act
    with (
        translation.override("ja"),
        override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://127.0.0.1:1"),
    ):
        body = json.loads(views.graph_health(request).content)
    # Assert — status envelope plus the JA paragraph in one comparison.
    assert (
        (body["status"], body["probed"]),
        body["error"],
        "引用グラフタブを開いて確認してください" in body["fix"],
    ) == (("configured", False), "引用グラフ：未確認", True)


def test_graph_health_degraded_paragraph_is_translated_in_japanese():
    # Arrange
    from django.utils import translation

    # Act
    with translation.override("ja"):
        body = views._degraded_payload()
    # Assert — error exact, detail/fix keyed on JA-only phrases.
    assert (
        body["error"],
        "サンプル論文" in body["detail"],
        "想定どおりのコーパス" in body["fix"],
    ) == ("引用グラフ：制限あり", True, True)


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://127.0.0.1:1")
def test_graph_health_unavailable_paragraph_is_translated_in_japanese():
    """A refused probe on a JA page reports the cause and the fix in JA."""
    # Arrange
    from django.utils import translation

    request = RequestFactory().get("/api/graph/health", {"probe": "1"})
    # Act
    with translation.override("ja"):
        body = json.loads(views.graph_health(request).content)
    # Assert — status envelope plus the JA paragraph in one comparison.
    assert (
        (body["status"], body["probed"]),
        body["error"],
        "到達できないため" in body["detail"],
        "再試行して" in body["fix"],
    ) == (("unavailable", True), "引用グラフ：利用不可", True, True)


def test_initial_load_checks_configuration_without_probing():
    """The initial-load path asks the server for CONFIGURATION only."""
    # Arrange
    script = (
        Path(views.__file__).parent
        / "static"
        / "scholar"
        / "js"
        / "graph"
        / "citation-graph.js"
    ).read_text()
    # Act
    initial = "this.checkServiceHealth(false);" in script
    # Assert
    assert initial


def test_live_probe_is_bound_to_opening_the_graph_tab():
    """The backend is asked when the feature is opened, not on every load."""
    # Arrange
    script = (
        Path(views.__file__).parent
        / "static"
        / "scholar"
        / "js"
        / "graph"
        / "citation-graph.js"
    ).read_text()
    # Act
    lazy = "bindLazyHealthProbe" in script and "?probe=1" in script
    # Assert
    assert lazy


def test_mobile_swipe_wires_tab_switching():
    """Phone users can swipe between Search/Library/Graph, like figrecipe panes.

    Operator request 2026-10-16: Scholar tabs are tap-only; figrecipe's phone
    panes switch by tap AND swipe (SDK Panes, opt-in swipeToSwitch). The tab
    manager must listen for touchstart/touchend and step the tab order.
    """
    # Arrange
    script = (
        Path(views.__file__).parent / "static" / "scholar" / "js" / "app.js"
    ).read_text()
    # Act
    wired = (
        "touchstart" in script,
        "touchend" in script,
        "stepTab" in script and "aria-controls" in script,
    )
    # Assert
    assert wired == (True, True, True)


def test_mobile_swipe_ignores_graph_and_form_gestures():
    """A swipe starting inside interactive content must not switch tabs.

    Mirrors the SDK Panes NO_SWIPE_SELECTOR contract (operator mobile ruling
    7724-7725): the citation-graph svg/canvas, form fields, and horizontal
    scrollers own their gestures; only swipes starting on plain panel
    content may change the active tab.
    """
    # Arrange
    script = (
        Path(views.__file__).parent / "static" / "scholar" / "js" / "app.js"
    ).read_text()
    # Act
    guarded = (
        "svg" in script and "canvas" in script,
        "input" in script and "textarea" in script,
        "scrollWidth" in script or "overflow" in script,
    )
    # Assert
    assert guarded == (True, True, True)


def test_mobile_swipe_needs_minimum_horizontal_travel():
    """Vertical scrolls and taps must not flip tabs: SDK thresholds apply.

    A minimum horizontal distance (60px) with a horizontal-over-vertical
    dominance ratio (1.5x), exactly the SDK Panes SWIPE_MIN_PX /
    SWIPE_AXIS_RATIO contract figrecipe inherits.
    """
    # Arrange
    script = (
        Path(views.__file__).parent / "static" / "scholar" / "js" / "app.js"
    ).read_text()
    # Act
    gated = ("60" in script, "1.5" in script, "changedTouches" in script)
    # Assert
    assert gated == (True, True, True)


def test_mobile_swipe_only_on_phone_layout():
    """Swipe switching applies at phone widths, never on desktop.

    The SDK Panes swipe runs only in single-pane (phone) mode so desktop
    horizontal gestures (table scroll, graph pan) never flip sections.
    Scholar gates on its own 768px mobile breakpoint (its stacked layout).
    """
    # Arrange
    script = (
        Path(views.__file__).parent / "static" / "scholar" / "js" / "app.js"
    ).read_text()
    # Act
    gated = ("matchMedia" in script, "768" in script)
    # Assert
    assert gated == (True, True)


def test_status_strip_sits_at_right_edge():
    """Service Status lives at the RIGHT edge; there is no left sidebar.

    Operator mandates 2026-10-16/17 + layout rule: status minutiae ALWAYS in
    the rightmost column AND collapsible. Operator redirect 2026-10-17 removed
    the left sidebar entirely (even the Graph Controls hint lives in the
    right-edge Details strip), so no tab ever renders an empty column.
    #serviceStatus (the JS health-render target) lives inside the right-edge
    strip placed after <main>.
    """
    # Arrange
    template = (
        Path(views.__file__).parent / "templates" / "scholar" / "workspace_content.html"
    ).read_text()
    # Act
    placed = (
        '<aside class="app-status-strip"' in template,
        template.index("app-status-strip") > template.index("</main>"),
        '<aside class="app-sidebar"' not in template,
    )
    # Assert
    assert placed == (True, True, True)


def test_status_strip_has_no_shared_expander():
    """No shared Service Status expander duplicates the per-tab status.

    Operator 2026-10-23: the shared <details class="status-expand"> (LED
    dots + CrossRef/Citation rows) duplicated what each tab's own Details
    section already shows. Each backend status lives in its tab's section:
    CrossRef in Search Advanced, the graph backend (same #serviceStatus id
    checkServiceHealth renders into) in the Graph section.
    """
    # Arrange
    template = (
        Path(views.__file__).parent / "templates" / "scholar" / "workspace_content.html"
    ).read_text()
    # Act
    per_tab = (
        "status-expand" not in template,
        "status-led" not in template,
        'id="serviceStatus"' in template,
    )
    # Assert
    assert per_tab == (True, True, True)


def test_status_strip_is_collapsible():
    """The right strip minimizes to a rail: template toggle + CSS + JS."""
    # Arrange
    base = Path(views.__file__).parent
    template = (base / "templates" / "scholar" / "workspace_content.html").read_text()
    css = (
        base / "static" / "scholar" / "css" / "_partials" / "_sidebar.css"
    ).read_text()
    script = (base / "static" / "scholar" / "js" / "app.js").read_text()
    # Act
    collapsible = (
        "status-strip-toggle" in template,
        "status-strip--collapsed" in css,
        "status-strip--collapsed" in script,
    )
    # Assert
    assert collapsible == (True, True, True)


def test_standalone_boots_light_by_default():
    """LIGHT mode delivered: standalone boots light unless stored otherwise.

    The SDK shell reads the visitor's stored preference first; the default
    (no preference) was dark. Scholar now declares light.
    """
    # Arrange
    rf = RequestFactory()
    request = rf.get("/")
    # Act
    html = views.index(request).content.decode()
    # Assert
    assert 'data-theme-default="light"' in html


def test_graph_marks_have_light_values():
    """No UNQUALIFIED dark-only literals left in graph marks.

    #fff (selected-node ring) survives only inside a [data-theme="dark"]
    block, with the light value reading through a theme token; the edge
    arrowhead's #3a3a3a literal is gone entirely (class + token rule).
    """
    # Arrange
    base = Path(views.__file__).parent / "static" / "scholar"
    graph_css = (base / "css" / "_partials" / "_graph.css").read_text()
    renderer = (base / "js" / "graph" / "GraphRenderer.js").read_text()
    # Act
    themed = (
        graph_css.count("#fff") == 1 and '[data-theme="dark"]' in graph_css,
        '"#3a3a3a"' not in renderer and "graph-arrowhead" in renderer,
    )
    # Assert
    assert themed == (True, True)


def test_header_links_sdk_ssot_stylesheet():
    """The header row is styled by the SDK SSoT sheet, as writer does.

    Operator mandate 2026-10-17 (element-debug proof): scholar header must
    use stx-app-header from scitex_sdk/ui/css/app/app-header.css — the leaf
    links the sheet exactly like writer/_app_header.html does.
    """
    # Arrange
    assets = (
        Path(views.__file__).parent / "templates" / "scholar" / "workspace_assets.html"
    ).read_text()
    # Act
    linked = "scitex_sdk/ui/css/app/app-header.css" in assets
    # Assert
    assert linked


def test_header_does_not_redefine_the_row():
    """The SDK owns the shared header appearance."""
    # Arrange
    layout = (
        Path(views.__file__).parent
        / "static"
        / "scholar"
        / "css"
        / "_partials"
        / "_layout.css"
    ).read_text()
    # Act -- a bare shared-sheet selector (not the scoped exception below).
    lines = [line for line in layout.splitlines() if ".scholar-app-header" not in line]
    redefined = re.search(r"\.stx-app-header[\w-]*\s*\{", "\n".join(lines))
    # Assert
    assert redefined is None


def test_header_shows_leaf_version_without_subtitle():
    """Title + leaf version via the shared AppHeader mount, no subtitle element."""
    # Arrange
    template = (
        Path(views.__file__).parent / "templates" / "scholar" / "workspace_content.html"
    ).read_text()
    # Act
    shaped = (
        "data-app-version" in template and "scholar_version" in template,
        "stx-app-header__subtitle" not in template,
    )
    # Assert
    assert shaped == (True, True)


def test_header_version_matches_installed_package():
    """The rendered header shows the leaf's OWN installed version, live."""
    # Arrange
    import importlib.metadata

    rf = RequestFactory()
    request = rf.get("/")
    # Act
    html = views.index(request).content.decode()
    # Assert — the badge renders client-side; the server contract is the attr.
    assert (
        'data-app-version="' + importlib.metadata.version("scitex-scholar") + '"'
    ) in html


def test_saved_graphs_roundtrip_through_list(tmp_path):
    """Old-direct parity slice 1: a saved graph persists and lists back.

    Hub scholar_app keeps SavedGraph rows (name + rebuild recipe); the leaf
    keeps the same shape file-based under the user root, mirroring the
    saved-searches pattern. Reload = GET api/graph/network?doi=<seed_doi>.
    """
    # Arrange
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        saved = views.graphs_save(
            rf.post(
                "/api/graphs/save",
                data=_json.dumps(
                    {"name": "g", "seed_doi": "10.1038/s41586-020-2008-3"}
                ),
                content_type="application/json",
            )
        )
        listed = _json.loads(views.graphs_list(rf.get("/api/graphs/list")).content)
    # Assert
    assert (saved.status_code, [g["name"] for g in listed["graphs"]]) == (200, ["g"])


def test_saved_graphs_delete_removes_the_row(tmp_path):
    # Arrange
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        row_id = _json.loads(
            views.graphs_save(
                rf.post(
                    "/api/graphs/save",
                    data=_json.dumps({"name": "g", "seed_doi": "10.1/a"}),
                    content_type="application/json",
                )
            ).content
        )["id"]
        deleted = views.graphs_delete(
            rf.post(
                "/api/graphs/delete",
                data=_json.dumps({"id": row_id}),
                content_type="application/json",
            )
        )
        listed = _json.loads(views.graphs_list(rf.get("/api/graphs/list")).content)
    # Assert
    assert (deleted.status_code, listed["graphs"]) == (200, [])


def test_saved_graphs_reject_overlong_name_and_doi(tmp_path):
    # Arrange — hub caps names at 200; DOIs reuse the leaf 500 bound.
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        long_name = views.graphs_save(
            rf.post(
                "/api/graphs/save",
                data=_json.dumps({"name": "n" * 201, "seed_doi": "10.1/a"}),
                content_type="application/json",
            )
        )
        long_doi = views.graphs_save(
            rf.post(
                "/api/graphs/save",
                data=_json.dumps({"name": "g", "seed_doi": "x" * 501}),
                content_type="application/json",
            )
        )
        listed = _json.loads(views.graphs_list(rf.get("/api/graphs/list")).content)
    # Assert
    assert (long_name.status_code, long_doi.status_code, listed["graphs"]) == (
        400,
        400,
        [],
    )


def test_saved_graphs_reject_missing_recipe(tmp_path):
    # Arrange — a nameless or seedless row cannot rebuild, so it is refused.
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        no_name = views.graphs_save(
            rf.post(
                "/api/graphs/save",
                data=_json.dumps({"seed_doi": "10.1/a"}),
                content_type="application/json",
            )
        )
        no_seed = views.graphs_save(
            rf.post(
                "/api/graphs/save",
                data=_json.dumps({"name": "g"}),
                content_type="application/json",
            )
        )
    # Assert
    assert (no_name.status_code, no_seed.status_code) == (400, 400)


def test_client_distinguishes_configured_from_ready():
    """`configured` must render as its own state, never as available."""
    # Arrange
    script = (
        Path(views.__file__).parent
        / "static"
        / "scholar"
        / "js"
        / "graph"
        / "citation-graph.js"
    ).read_text()
    # Act
    handled = 'data.status === "configured"' in script
    # Assert
    assert handled


def test_graph_client_escapes_third_party_fields_in_html_templates():
    """Every third-party field interpolated into an HTML template is escaped.

    Titles/authors come from the corpus (crossref-local/OpenAlex), not from
    us: an interpolated ``${...}`` that skips ``this.esc()`` is a stored-XSS
    channel served same-origin under the hub session. The audit pins the
    interpolation sites, so a future template edit that adds an unescaped
    field fails here instead of shipping silently.
    """
    # Arrange
    script = (
        Path(views.__file__).parent
        / "static"
        / "scholar"
        / "js"
        / "graph"
        / "citation-graph.js"
    ).read_text()
    # Act — ${...} interpolations inside the four innerHTML render sites
    # (status dot, tooltip, node-details panel, related-papers list) that
    # are NOT escaped. Safe without escaping: our own mount prefix and
    # numeric/pagination expressions (toFixed/ternary/Math.min/lengths),
    # encodeURIComponent() outputs (percent-encoding is not HTML-significant),
    # static entity/markup literals, and the loop index. Everything else --
    # corpus fields (node./p. titles, authors, years, ids/DOIs) and server
    # strings rendered as HTML (error/detail/fix) -- must go through
    # this.esc() (or land via textContent, which these four sites don't).
    import re

    safe_shape = re.compile(
        r"^(STX_MOUNT|topN|limit|i \+ 1|Math\..*|data\.nodes\.length|"
        r"data\.edges\.length|encodeURIComponent\(.*\)|"
        r"CSS\.escape\(.*\)|"
        r"[\d.\s()+\-*/]+|"
        r"'.*'|"
        r'".*"|'
        r"`.*`|"
        r".*\?.*|"
        r".*toFixed\(.*\)|"
        r"node\.similarity_score|p\.similarity_score)$"
    )
    unescaped = []
    for match in re.finditer(r"\$\{([^}]*)\}", script):
        expr = match.group(1).strip()
        if "this.esc(" in expr or safe_shape.fullmatch(expr):
            continue
        unescaped.append(expr)
    # Assert
    assert unescaped == [], unescaped


def test_not_checked_label_is_translatable():
    # Arrange
    keys = views._js_i18n_dict()
    # Act
    present = "Not checked yet" in keys
    # Assert
    assert present


def test_search_requires_q_param():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/search")
    # Act
    resp = views.search(request)
    # Assert
    assert resp.status_code == 400


def test_search_rejects_blank_q_param():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/search?q=%20%20")
    # Act
    resp = views.search(request)
    # Assert
    assert resp.status_code == 400


def test_search_rejects_non_integer_max_results():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/search?q=hippocampus&max_results=many")
    # Act
    resp = views.search(request)
    # Assert
    assert resp.status_code == 400


def test_search_clamps_max_results_to_1000():
    # Arrange — operator 2026-10-22 ("Results ... To unlimited"): the
    # leaf no longer caps at 500; the server-side safety bound is 1000
    # (per-engine fan-out stays bounded on throttled external APIs).
    seen = {}

    class _StubEngine:
        async def search(
            self,
            query,
            mode=None,
            max_results=20,
            sources=None,
            filters=None,
            on_progress=None,
        ):
            seen["max_results"] = max_results
            return {"results": [], "metadata": {}}

    request = RequestFactory().get(
        "/api/search?q=hippocampus&max_results=5000&no_cache=true"
    )
    # Act
    views.search(request, _engine=_StubEngine())
    # Assert
    assert seen["max_results"] == 1000


def test_search_rejects_unknown_mode():
    # Arrange
    rf = RequestFactory()
    request = rf.get("/api/search?q=hippocampus&mode=telepathy")
    # Act
    resp = views.search(request)
    # Assert
    assert resp.status_code == 400


def test_search_rejects_overlong_q_param():
    # Arrange — saved searches cap query at 2000 chars, but the live
    # endpoint never bounds q: a 100k query would sail past validation
    # into the engines and the cache key. The stub engine proves the
    # request reaches execution (200) instead of failing closed (400).
    class _StubEngine:
        async def search(
            self,
            query,
            mode=None,
            max_results=20,
            sources=None,
            filters=None,
            on_progress=None,
        ):
            return {"results": [], "metadata": {}}

    rf = RequestFactory()
    request = rf.get("/api/search?q=" + "x" * 100_000)
    # Act
    resp = views.search(request, _engine=_StubEngine())
    # Assert
    assert resp.status_code == 400


def test_search_strips_jats_markup_from_abstracts():
    # Arrange — EuropePMC/PMC abstracts arrive with raw JATS XML tags
    # (e.g. <jats:p>); the leaf must serve plain text (CCT 2759/2760).
    class _StubEngine:
        async def search(
            self,
            query,
            mode=None,
            max_results=20,
            sources=None,
            filters=None,
            on_progress=None,
        ):
            return {
                "results": [
                    {
                        "title": "Some paper",
                        "abstract": "<jats:p>Hippocampal <italic>replay</italic> &amp; memory.</jats:p>",
                    }
                ],
                "metadata": {},
            }

    request = RequestFactory().get("/api/search?q=hippocampus&no_cache=true")
    # Act
    body = json.loads(views.search(request, _engine=_StubEngine()).content)
    # Assert
    assert body["results"][0]["abstract"] == "Hippocampal replay & memory."


def test_search_serves_cached_result_without_calling_engine():
    # Arrange -- prime the cache so the engine is never constructed
    request = RequestFactory().get("/api/search?q=hippocampus")
    key = views._make_cache_key(
        "search",
        "hippocampus",
        views._cache_scope(request),
        mode="parallel",
        max_results=50,
        sources="",
        filters="",
    )
    views._cache_set(key, {"results": [{"title": "Cached paper"}], "metadata": {}})
    # Act
    resp = views.search(request)
    # Assert
    assert json.loads(resp.content)["results"][0]["title"] == "Cached paper"


def test_search_marks_cached_results_as_cached():
    # Arrange
    request = RequestFactory().get("/api/search?q=sharp%20wave")
    key = views._make_cache_key(
        "search",
        "sharp wave",
        views._cache_scope(request),
        mode="parallel",
        max_results=50,
        sources="",
        filters="",
    )
    views._cache_set(key, {"results": [], "metadata": {}})
    # Act
    resp = views.search(request)
    # Assert
    assert json.loads(resp.content)["metadata"]["cached"] is True


def _prime_search_cache_as_alice():
    # Arrange helper (not a test): prime the cache under alice's identity
    # so the isolation probes below have a cached payload to collide with.
    from types import SimpleNamespace

    views._cache.clear()
    views._cache_timestamps.clear()
    rf = RequestFactory()
    req_alice = rf.get("/api/search?q=shared-query&no_cache=true")
    req_alice.user = SimpleNamespace(username="alice", is_authenticated=True)

    class _UserEngine:
        async def search(
            self,
            query,
            mode=None,
            max_results=20,
            sources=None,
            filters=None,
            on_progress=None,
        ):
            return {"results": [], "metadata": {"served_user": "alice"}}

    body_alice = json.loads(views.search(req_alice, _engine=_UserEngine()).content)
    assert body_alice["metadata"]["served_user"] == "alice"
    return rf, _UserEngine


def test_search_cache_serves_owner_their_own_payload():
    # Arrange — the mounted per-user roots mean the SAME query from two
    # users must not share cached payloads: prime the cache under one
    # request, then ask the identical query as another user.
    # Act — alice re-asks her own query with cache enabled.
    from types import SimpleNamespace

    rf, engine = _prime_search_cache_as_alice()
    req_again = rf.get("/api/search?q=shared-query")
    req_again.user = SimpleNamespace(username="alice", is_authenticated=True)
    body_again = json.loads(views.search(req_again, _engine=engine()).content)
    # Assert
    assert (
        body_again["metadata"].get("served_user") == "alice"
        and body_again["metadata"].get("cached") is True
    )


def test_search_cache_does_not_serve_alice_payload_to_bob():
    # Arrange — prime the cache under alice's identity.
    # Act — bob asks the identical query with cache enabled.
    rf, engine = _prime_search_cache_as_alice()
    from types import SimpleNamespace

    req_bob = rf.get("/api/search?q=shared-query")
    req_bob.user = SimpleNamespace(username="bob", is_authenticated=True)
    body_bob = json.loads(views.search(req_bob, _engine=engine()).content)
    # Assert — bob is never served alice's cached payload.
    assert (
        body_bob["metadata"].get("served_user") != "alice"
        or body_bob["metadata"].get("cached") is not True
    )


def test_search_cache_does_not_serve_alice_payload_to_anonymous():
    # Arrange — prime the cache under alice's identity.
    # Act — an anonymous caller asks the identical query.
    rf, engine = _prime_search_cache_as_alice()

    class _Anon:
        is_authenticated = False
        is_anonymous = True

    req_anon = rf.get("/api/search?q=shared-query")
    req_anon.user = _Anon()
    body_anon = json.loads(views.search(req_anon, _engine=engine()).content)
    # Assert — anonymous is never served alice's cached payload.
    assert (
        body_anon["metadata"].get("served_user") != "alice"
        or body_anon["metadata"].get("cached") is not True
    )


def test_result_cache_stays_bounded():
    # Arrange — the cache is process-wide with a 1h TTL and no eviction:
    # distinct queries accumulate (measured: 3000 sets -> 3000 entries,
    # expired rows survive until re-accessed). A mounted hub serves many
    # users × queries per process, so growth must be capped.
    views._cache.clear()
    views._cache_timestamps.clear()
    # Act
    for i in range(1200):
        views._cache_set(f"cg:probe-{i}", {"results": [], "metadata": {}})
    # Assert — bounded well under the insertion count.
    assert len(views._cache) <= 500
    views._cache.clear()
    views._cache_timestamps.clear()


# --- source tiers (review blocker 1): the GUI must run local corpora first ---


def test_gui_search_engine_has_online_engines_only_as_fallback():
    # Arrange -- the engine /api/search is actually served by.
    engine = views._get_search_engine()
    # Act
    fallbacks = [sorted(p.fallback_engines) for p in _gui_pipelines(engine)]
    # Assert
    assert all("CrossRef" in names for names in fallbacks)


def _gui_pipelines(engine):
    """Both pipelines the GUI can select: parallel and the rate-limited single."""
    return (engine.parallel_pipeline, engine.single_pipeline)


def test_gui_search_engine_primary_tier_is_the_local_corpora():
    # Arrange
    engine = views._get_search_engine()
    # Act
    primaries = [sorted(p.primary_engines) for p in _gui_pipelines(engine)]
    # Assert -- BOTH modes: "single" is the rate-limited GUI option and its
    # pipeline used to be online-only as well.
    assert primaries == [["CrossRefLocal", "OpenAlexLocal"]] * 2


def test_gui_search_engine_local_tier_engines_are_corpus_adapters():
    # Arrange
    from scitex_scholar.search_engines._source_tiers import LocalCorpusSearchEngine

    engine = views._get_search_engine()
    # Act
    adapters = [
        isinstance(candidate, LocalCorpusSearchEngine)
        for pipeline in _gui_pipelines(engine)
        for candidate in pipeline.primary_engines.values()
    ]
    # Assert
    assert all(adapters)


def test_gui_search_response_carries_the_serving_tier():
    # Arrange -- a hand-rolled engine so the assertion is about the view's
    # pass-through, not about a live query (injected, not patched: PA-306).
    class _TieredEngine:
        async def search(
            self,
            query,
            mode=None,
            max_results=20,
            sources=None,
            filters=None,
            on_progress=None,
        ):
            return {
                "results": [],
                "metadata": {"source_tier": "primary", "source_tier_reason": ""},
            }

    request = RequestFactory().get("/api/search?q=tier-probe&no_cache=true")
    # Act
    body = json.loads(views.search(request, _engine=_TieredEngine()).content)
    # Assert -- the GUI can say which corpus answered.
    assert body["metadata"]["source_tier"] == "primary"


def test_search_stats_read_the_serving_tier_from_the_response():
    # Arrange -- the label the user reads, so a network fallback is visible
    # instead of looking identical to a local hit.
    script = (
        Path(views.__file__).parent / "static" / "scholar" / "js" / "search.js"
    ).read_text()
    # Act
    renders = "metadata.source_tier" in script
    # Assert
    assert renders


def test_search_stats_labels_both_tiers_in_the_ui():
    # Arrange
    script = (
        Path(views.__file__).parent / "static" / "scholar" / "js" / "search.js"
    ).read_text()
    # Act
    labels = (
        'scholarT("Local corpus (NAS)")' in script,
        'scholarT("Online fallback")' in script,
    )
    # Assert
    assert labels == (True, True)


# ---------------------------------------------------------------------------
# stx-mount marker (scitex-sdk mount-prefix contract)
#
# The SDK injects this marker only for shells served through
# `scitex_editor_page`. Scholar renders its own Django template, so nothing
# would inject it here -- these tests are the guard that scholar keeps
# supplying it itself. Without the marker the client falls back to "/", which
# is correct standalone and WRONG under any mount prefix, and it fails
# silently: the page renders, and only the API calls 404.
# ---------------------------------------------------------------------------

MOUNT_MARKER = re.compile(r'<meta name="stx-mount" content="([^"]*)"')


def _marker_for(path: str):
    """Render index at `path` and return the stx-mount value the browser sees."""
    response = views.index(RequestFactory().get(path))
    found = MOUNT_MARKER.search(response.content.decode())
    return found.group(1) if found else None


def test_index_emits_stx_mount_marker():
    """The marker must be present -- its absence is a silent prefix failure."""
    # Arrange
    path = "/"

    # Act
    marker = _marker_for(path)

    # Assert
    assert marker is not None


def test_stx_mount_is_empty_when_served_at_root():
    """Standalone root is "" -- NOT "/".

    This test previously asserted "/" and PASSED after the migration, because
    the template carried `|default:'/'` and Django's default filter fires on
    falsy. It was reporting the old value while the SDK returned the new one.
    """
    # Arrange
    path = "/"

    # Act
    marker = _marker_for(path)

    # Assert
    assert marker == ""


def test_stx_mount_reports_the_prefix_it_is_served_under():
    """Embedded: the marker is the real mount, not a guess or a default."""
    # Arrange
    path = "/apps/u/scholar/"

    # Act
    marker = _marker_for(path)

    # Assert
    assert marker == "/apps/u/scholar"


def test_stx_mount_never_ends_in_a_slash():
    """Inverted from the old contract, and the inversion is the point.

    The slash now lives on the ENDPOINT. A base ending in "/" plus an endpoint
    starting with "/" yields "//api/x", which a browser reads as
    protocol-relative and sends OFF-ORIGIN.
    """
    # Arrange
    path = "/apps/u/scholar/"

    # Act
    marker = _marker_for(path)

    # Assert
    assert not marker.endswith("/")


def test_stx_mount_strips_a_trailing_slash_without_losing_the_path():
    """Normalising must not lose the prefix -- that is the failure it prevents."""
    # Arrange
    path = "/apps/u/scholar/"

    # Act
    marker = _marker_for(path)

    # Assert
    assert marker == "/apps/u/scholar"


# ---------------------------------------------------------------------------
# Design-token dependency on scitex-ui (shell/theme.css)
#
# scholar DELETED seven token declarations (--accent, --text-primary,
# --text-secondary, --text-muted, --text-inverse, --border-default,
# --status-error) and now consumes scitex-ui's. That makes them an EXTERNAL
# dependency of scholar's stylesheet, and the failure mode is silent: an
# undefined CSS custom property resolves to nothing rather than erroring, so
# a missing token produces an unstyled page and a green test suite.
#
# Shape borrowed from scitex-ui via hub -- assert every REFERENCED property
# resolves to a declaration. Critically it asserts on the NO-FALLBACK subset
# only: `var(--x, fallback)` is a deliberate override hook, and flagging those
# makes the guard noisy enough to be switched off.
# ---------------------------------------------------------------------------

CSS_DIR = Path(views.__file__).parent / "static" / "scholar" / "css"

SHADOWED_TOKENS = [
    "--accent",
    "--text-primary",
    "--text-secondary",
    "--text-muted",
    "--text-inverse",
    "--border-default",
    "--status-error",
]


TEMPLATE = Path(views.__file__).parent / "templates" / "scholar" / "scholar.html"


CSS_ENTRY = CSS_DIR / "scholar.css"

_IMPORT_RE = re.compile(r"""@import\s+url\(\s*['"]?([^'")]+)['"]?\s*\)""")


def _resolve_css(entry: Path, _seen: set | None = None) -> str:
    """Read `entry` and every stylesheet it @imports, transitively.

    READS WHAT THE BROWSER READS, which is not the same question as "every
    .css file in the directory". scholar.css is a BARREL -- nine @imports and
    no rules of its own -- so a directory glob happened to agree with the
    import graph. Happened to: a partial moved out of this tree, or one left
    behind and no longer imported, makes them diverge, and the glob is wrong
    in both directions (missing a file the page loads, or counting one it
    does not).

    scitex-ui hit the missing-file half for real: 0.16.0 split colors.css
    into a barrel, and every single-file read of it silently went empty.
    """
    seen = _seen if _seen is not None else set()
    entry = entry.resolve()
    if entry in seen:
        return ""
    seen.add(entry)
    text = entry.read_text()
    parts = [text]
    for href in _IMPORT_RE.findall(text):
        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc:
            continue  # Remote fonts cannot declare this local page's theme tokens.
        parts.append(_resolve_css(entry.parent / unquote(parsed.path), seen))
    return "\n".join(parts)


def _scholar_template_source(template: Path) -> str:
    """Read the real wrapper, canonical workspace body and asset stages."""
    source = template.read_text()
    head_include = (
        '{% include "scholar/workspace_assets.html" with scholar_asset_stage="head" %}'
    )
    if head_include in source:
        assets = template.with_name("workspace_assets.html").read_text()
        head, scripts = assets.split('{% if scholar_asset_stage == "head" %}', 1)[
            1
        ].split('{% elif scholar_asset_stage == "scripts" %}', 1)
        scripts = scripts.split("{% endif %}", 1)[0]
        source = source.replace(head_include, head).replace(
            '{% include "scholar/workspace_assets.html" '
            'with scholar_asset_stage="scripts" %}',
            scripts,
        )
    return source.replace(
        '{% include "scholar/workspace_content.html" %}',
        template.with_name("workspace_content.html").read_text(),
    )


def _scholar_css() -> str:
    """Everything that can reference a token, as the browser would see it.

    INCLUDES THE TEMPLATE, and that is not incidental. scholar.html carries
    inline styles (it is marked `hook-bypass: inline-style`) with 11
    no-fallback `var()` uses. A scan of only stylesheets answers "do the
    STYLESHEETS resolve" while claiming to answer "does the PAGE resolve".
    """
    return _resolve_css(CSS_ENTRY) + "\n" + _scholar_template_source(TEMPLATE)


def _theme_css() -> str:
    """scitex-sdk's shell/theme.css, read from the INSTALLED package."""
    import scitex_sdk.ui

    path = (
        Path(scitex_sdk.ui.__file__).parent
        / "static"
        / "scitex_sdk"
        / "ui"
        / "css"
        / "shell"
        / "theme.css"
    )
    # Resolved, not read: theme.css is a leaf TODAY. colors.css was a leaf
    # too until 0.16.0 split it into a barrel, at which point every
    # single-file read of it returned almost nothing and looked like a lost
    # token. One release away, for any file.
    return _resolve_css(path)


def _referenced_without_fallback(css: str) -> set:
    """Tokens used as `var(--x)` with NO fallback -- the ones with no safety net."""
    return set(re.findall(r"var\(\s*(--[a-zA-Z0-9-]+)\s*\)", css))


def _declared(css: str) -> set:
    return set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", css))


def test_token_scan_actually_finds_references():
    """Positive control: an absence assertion below is vacuous without this."""
    # Arrange
    css = _scholar_css()

    # Act
    referenced = _referenced_without_fallback(css)

    # Assert
    assert referenced


def test_token_scan_covers_the_template_too():
    """Control for the template half -- a css-only scan would pass this file's
    other tests while missing every inline `var()` in the rendered page."""
    # Arrange
    template_only = _referenced_without_fallback(_scholar_template_source(TEMPLATE))

    # Act
    seen_by_scan = _referenced_without_fallback(_scholar_css())

    # Assert
    assert template_only <= seen_by_scan and template_only


def test_every_referenced_token_resolves():
    """No token may reference into nothing -- that renders unstyled, silently."""
    # Arrange
    available = _declared(_scholar_css()) | _declared(_theme_css())

    # Act
    dangling = sorted(_referenced_without_fallback(_scholar_css()) - available)

    # Assert
    assert not dangling, (
        f"referenced with no fallback and declared nowhere: {dangling}. "
        f"Either scholar deleted a token it still uses, or scitex-sdk dropped "
        f"one scholar depends on."
    )


@pytest.mark.parametrize("token", SHADOWED_TOKENS)
def test_shadowed_token_comes_from_scitex_sdk(token):
    """The seven deleted tokens must still be available -- from upstream."""
    # Arrange
    theme = _theme_css()

    # Act
    declared_upstream = token in _declared(theme)

    # Assert
    assert declared_upstream


@pytest.mark.parametrize("token", SHADOWED_TOKENS)
def test_scholar_does_not_redeclare_shadowed_token(token):
    """Re-adding one silently restores the load-order-dependent collision."""
    # Arrange
    scholar_css = _scholar_css()

    # Act
    redeclared = token in _declared(scholar_css)

    # Assert
    assert not redeclared, (
        f"{token} is declared in scholar's CSS again. It must come from "
        f"scitex-sdk's shell/theme.css; redeclaring it means whichever "
        f"stylesheet loads last wins."
    )


def test_template_links_scitex_sdk_theme():
    """The tokens are only available if the page actually links the file."""
    # Arrange
    response = views.index(RequestFactory().get("/"))

    # Act
    html = response.content.decode()

    # Assert
    assert "scitex_sdk/ui/css/shell/theme.css" in html


# ---------------------------------------------------------------------------
# @import resolution
#
# theme.css is a LEAF today, so the real files cannot demonstrate that the
# resolver follows anything -- a check that cannot exercise its own mechanism
# proves nothing about it. These use a synthetic barrel for the mechanism and
# the real scholar.css for the integration.
# ---------------------------------------------------------------------------


def test_resolver_follows_an_import(tmp_path):
    """The mechanism, on a fixture, because no shipped file exercises it."""
    # Arrange
    (tmp_path / "child.css").write_text(":root { --from-child: #123456; }")
    barrel = tmp_path / "barrel.css"
    barrel.write_text('@import url("child.css");')

    # Act
    resolved = _resolve_css(barrel)

    # Assert
    assert "--from-child" in resolved


def test_resolver_follows_imports_transitively(tmp_path):
    """A barrel of barrels -- 0.16.0's colors.css shape is one level; assume more."""
    # Arrange
    (tmp_path / "leaf.css").write_text(":root { --deep: #abcdef; }")
    (tmp_path / "mid.css").write_text('@import url("leaf.css");')
    root = tmp_path / "root.css"
    root.write_text('@import url("mid.css");')

    # Act
    resolved = _resolve_css(root)

    # Assert
    assert "--deep" in resolved


def test_resolver_survives_an_import_cycle(tmp_path):
    """A cycle must terminate rather than recurse until the stack dies."""
    # Arrange
    a = tmp_path / "a.css"
    b = tmp_path / "b.css"
    a.write_text('@import url("b.css");:root{--from-a:#111;}')
    b.write_text('@import url("a.css");:root{--from-b:#222;}')

    # Act
    resolved = _resolve_css(a)

    # Assert
    assert "--from-b" in resolved


def test_scholar_entry_point_reaches_a_partial_only_token():
    """Integration: scholar.css is a barrel, so this fails if following breaks.

    --bg-monaco is declared ONLY in _partials/_base.css and nowhere in
    scholar.css itself, so its presence proves the entry point was followed
    rather than merely read.
    """
    # Arrange
    entry_text = CSS_ENTRY.read_text()

    # Act
    resolved = _resolve_css(CSS_ENTRY)

    # Assert
    assert "--bg-monaco" in resolved and "--bg-monaco" not in entry_text


# EOF


# ---------------------------------------------------------------------------
# /api/health must report the package version.
#
# WHY THIS EXISTS: "is this deployment running what we shipped?" had no answer
# reachable over HTTP. On 2026-08-23 I tried to answer it by searching the
# rendered page for a version and got a FALSE POSITIVE -- the match was the
# substring inside a CDN url for `highlight.js/11.9.0`, not scholar's version at
# all. A version must be SERVED deliberately, not scraped.
# ---------------------------------------------------------------------------
def test_health_reports_the_package_version():
    # Arrange
    from scitex_scholar import __version__
    from scitex_scholar._django.views import health

    request = RequestFactory().get("/api/health")
    # Act
    payload = json.loads(health(request).content)
    # Assert
    assert payload["version"] == __version__


def test_health_version_is_not_a_placeholder():
    """Control: the field must carry a real version, not an empty string.

    `assert "version" in payload` would pass on `""` or `None`, and an empty
    version reads as "unknown deployment" exactly when someone is trying to
    establish which deployment they are looking at.
    """
    # Arrange
    from scitex_scholar._django.views import health

    request = RequestFactory().get("/api/health")
    # Act
    version = json.loads(health(request).content)["version"]
    # Assert
    assert version and version[0].isdigit(), f"unusable version field: {version!r}"


# --- refuse to serve without our app installed (hub prod 2026-09-05) ---------
#
# The guard runs at IMPORT of `views` against the REAL app registry, so each
# arm is a fresh interpreter that configures a genuine host project and
# imports the module -- no fixture patching, the same shape hub runs. The
# child gets the checkout PREPENDED to PYTHONPATH, so it exercises the same
# source the provenance guard in tests/conftest.py verified -- while still
# inheriting whatever else PYTHONPATH was carrying, which in some CI images
# is where the dependencies themselves live.

_HOST_TEMPLATE = """
import django
from django.conf import settings
settings.configure(
    SECRET_KEY="test-only",
    INSTALLED_APPS={installed_apps!r},
    TEMPLATES=[{{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}}],
    STATIC_URL="/static/",
)
if {setup!r}:
    django.setup()
import scitex_scholar._django.views as views
import os as _os
_marker = _os.environ.get("SCITEX_TEST_MARKER")
if _marker:
    __import__(_marker)
print("IMPORTED", views.APP_NAME)
"""

_HOST_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "scitex_sdk.ui",
]


def _import_views_in_host(installed_apps, setup=True):
    """Run a throwaway host project that imports our views; return the result."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    import scitex_scholar

    src_dir = str(Path(scitex_scholar.__file__).resolve().parent.parent)
    # PREPEND, never REPLACE. Some environments deliver dependencies THROUGH
    # PYTHONPATH rather than installing them into the interpreter -- the
    # release job runs the suite inside an apptainer image whose deps are
    # "layered, not on the bare runner". Overwriting PYTHONPATH there deleted
    # django from the child, and these four tests failed with
    # ModuleNotFoundError while the parent process imported django fine.
    #
    # It passed locally and on every PR, because in those environments the
    # deps live in the venv and PYTHONPATH carries nothing -- so replacing it
    # cost nothing. The release gate was the only place the difference showed,
    # and it is the reason 1.11.0 halted before publishing rather than after.
    inherited = os.environ.get("PYTHONPATH", "")
    env = {
        **os.environ,
        "PYTHONPATH": f"{src_dir}{os.pathsep}{inherited}" if inherited else src_dir,
    }
    env.pop("DJANGO_SETTINGS_MODULE", None)
    code = _HOST_TEMPLATE.format(installed_apps=list(installed_apps), setup=setup)
    return subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_views_refuse_to_import_when_host_omits_our_app():
    """Negative arm: the host forgot ScholarEditorConfig -> named refusal."""
    # Arrange
    host_apps = _HOST_APPS
    # Act
    result = _import_views_in_host(host_apps)
    # Assert
    assert result.returncode != 0 and views.APP_CONFIG_PATH in result.stderr, (
        result.stderr[-800:]
    )


def test_views_refusal_names_installed_apps_as_the_place_to_fix():
    """The refusal must say WHERE to add the entry, not only that it is missing."""
    # Arrange
    host_apps = _HOST_APPS
    # Act
    result = _import_views_in_host(host_apps)
    # Assert
    assert "INSTALLED_APPS" in result.stderr, result.stderr[-800:]


def test_views_import_when_host_installs_our_app():
    """Positive control for the arms above: same host, app installed -> imports."""
    # Arrange
    host_apps = [*_HOST_APPS, views.APP_CONFIG_PATH]
    # Act
    result = _import_views_in_host(host_apps)
    # Assert
    assert result.returncode == 0 and "IMPORTED" in result.stdout, result.stderr[-800:]


def test_views_import_stays_silent_when_registry_is_not_ready():
    """Unknown is not "not installed": an importer that runs before django.setup() is not refused."""
    # Arrange
    host_apps = _HOST_APPS
    # Act
    result = _import_views_in_host(host_apps, setup=False)
    # Assert
    assert result.returncode == 0 and "IMPORTED" in result.stdout, result.stderr[-800:]


def test_app_guard_checks_the_app_name_the_config_declares():
    """The guard and apps.py must name the same app, or the guard lies."""
    # Arrange
    from scitex_scholar._django.apps import ScholarEditorConfig

    expected = (ScholarEditorConfig.name, ScholarEditorConfig.__name__)
    # Act
    actual = (views.APP_NAME, views.APP_CONFIG_PATH.rsplit(".", 1)[1])
    # Assert
    assert actual == expected


# --- the crossref endpoint setting is namespaced; bare name is a loud alias --
#
# A host (scitex-hub) defines this setting in ITS settings module, so the
# leaf's name must be namespaced. The bare spelling is honoured for one
# release and warns once per process. `override_settings` is Django's own
# test-time settings mechanism, not a mock: the view reads the real settings
# object, and each test restores it on exit.


def test_api_url_reads_the_namespaced_setting():
    """The documented name works on its own."""
    # Arrange
    from django.test import override_settings

    with override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://ns.example:3333"):
        # Act
        resolved = views._api_url()
    # Assert
    assert resolved == "http://ns.example:3333"


def test_api_url_honours_the_deprecated_bare_setting_for_one_release():
    """A host still on the pre-1.11 spelling keeps working during the window."""
    # Arrange
    from django.test import override_settings

    with override_settings(
        SCITEX_SCHOLAR_CROSSREF_API_URL=None,
        CROSSREF_API_URL="http://bare.example:3333",
    ):
        # Act
        resolved = views._api_url()
    # Assert
    assert resolved == "http://bare.example:3333"


def test_api_url_prefers_the_namespaced_setting_when_both_are_set():
    """Precedence: the documented name must be the one that wins."""
    # Arrange
    from django.test import override_settings

    with override_settings(
        SCITEX_SCHOLAR_CROSSREF_API_URL="http://ns.example:3333",
        CROSSREF_API_URL="http://bare.example:3333",
    ):
        # Act
        resolved = views._api_url()
    # Assert
    assert resolved == "http://ns.example:3333"


def test_api_url_warns_when_the_deprecated_bare_setting_is_used(caplog):
    """The alias is LOUD: one warning naming both spellings and the removal release."""
    # Arrange
    import logging

    from django.test import override_settings

    views._warned_deprecated_setting = False
    caplog.set_level(logging.WARNING, logger=views.__name__)
    with override_settings(
        SCITEX_SCHOLAR_CROSSREF_API_URL=None,
        CROSSREF_API_URL="http://bare.example:3333",
    ):
        # Act
        views._api_url()
    # Assert
    assert all(
        token in caplog.text
        for token in (
            "CROSSREF_API_URL",
            "SCITEX_SCHOLAR_CROSSREF_API_URL",
            "deprecated",
            views._CROSSREF_ALIAS_REMOVAL,
        )
    ), caplog.text


def test_standalone_settings_define_only_the_namespaced_name():
    """The leaf's own settings module must not keep the alias alive."""
    # Arrange
    from django.conf import settings

    # Act
    defined = (
        hasattr(settings, "SCITEX_SCHOLAR_CROSSREF_API_URL"),
        hasattr(settings, "CROSSREF_API_URL"),
    )
    # Assert
    assert defined == (True, False)


# --- the 503 body must carry the FIX, not only the symptom -------------------
#
# Measured 2026-09-02 as a standalone first-run blocker: the citation graph
# answers 503 and the old body said only "CrossRef API not configured", so a
# first-time user learned what broke and not what to do. The status was always
# right; the body was half an answer.

GRAPH_ROUTES_THAT_NEED_AN_ENDPOINT = (
    ("graph_network", "/api/graph/network", {"doi": "10.1000/x"}),
    ("graph_related", "/api/graph/related", {"doi": "10.1000/x"}),
    ("graph_paper", "/api/graph/paper", {"doi": "10.1000/x"}),
    ("graph_health", "/api/graph/health", {}),
)

# The three routes that BUILD a graph: user-initiated actions, whose failure is
# truthfully a 5xx. `graph_health` is deliberately NOT in this tuple -- it is on
# the normal initial-load path, and a capability report is not a failed request.
GRAPH_BUILD_ROUTES_THAT_NEED_AN_ENDPOINT = GRAPH_ROUTES_THAT_NEED_AN_ENDPOINT[:3]


def _unconfigured_response(view_name: str, path: str, params: dict):
    """Call one graph view with no endpoint configured; return its parsed body."""
    from django.test import override_settings

    with override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None, CROSSREF_API_URL=None):
        request = RequestFactory().get(path, params)
        response = getattr(views, view_name)(request)
    return response, json.loads(response.content)


@pytest.mark.parametrize("view_name,path,params", GRAPH_ROUTES_THAT_NEED_AN_ENDPOINT)
def test_unconfigured_graph_route_names_the_setting_to_set(view_name, path, params):
    """Every 503 must name the variable whose absence caused it."""
    # Arrange
    expected = views.CROSSREF_API_URL_SETTING
    # Act
    _, body = _unconfigured_response(view_name, path, params)
    # Assert
    assert expected in body.get("fix", ""), body


@pytest.mark.parametrize("view_name,path,params", GRAPH_ROUTES_THAT_NEED_AN_ENDPOINT)
def test_unconfigured_graph_route_says_what_to_do_next(view_name, path, params):
    """A 503 that only states the symptom is half-written (constitution §2)."""
    # Arrange
    required_keys = {"error", "detail", "fix", "setting"}
    # Act
    _, body = _unconfigured_response(view_name, path, params)
    # Assert
    assert required_keys <= set(body), body


@pytest.mark.parametrize(
    "view_name,path,params", GRAPH_BUILD_ROUTES_THAT_NEED_AN_ENDPOINT
)
def test_unconfigured_graph_route_still_answers_503(view_name, path, params):
    """A user-initiated BUILD action that cannot run is truthfully a 5xx.

    Only the three build routes: the health route is on the initial-load path
    and answers 200 with the same truth in its body.
    """
    # Arrange
    expected = 503
    # Act
    response, _ = _unconfigured_response(view_name, path, params)
    # Assert
    assert response.status_code == expected


def test_graph_health_keeps_its_status_field_alongside_the_fix():
    """graph_health's own shape survives: callers read `status`, not `error`."""
    # Arrange
    expected = "unconfigured"
    # Act
    _, body = _unconfigured_response("graph_health", "/api/graph/health", {})
    # Assert
    assert body.get("status") == expected


# --- item 150-152 (hub live audit 2026-09-14) ---------------------------------
#
# 3. The Advanced panel printed the raw crossref-local endpoint URL
#    (http://127.0.0.1:8000) to the user, and the health endpoint leaked
#    `api_url` in its body. Server infrastructure is not a user concern; the
#    UI must show state (Configured / Not configured) without the address.
# 2. "Service limited / Unknown" said WHAT was wrong and not WHAT TO DO.
#    Limited states now carry a label naming the capability, an explanation,
#    and a next step.
# ---------------------------------------------------------------------------


@override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL=None)
def test_template_does_not_render_the_crossref_endpoint_url():
    # Arrange — the not-configured render (default test settings) must show the
    # state label without the endpoint address or the old explanation line.
    # The None pin is load-bearing: settings resolve the endpoint once at
    # load, falling back to crossref_local's default when installed, so
    # without it this test renders "Configured" in [all]-installed
    # environments (incl. this container) instead of the state under test.
    body = _compass_index_body()
    # Act
    url_var_removed = "{{ api_url }}" not in body
    old_line_removed = "No crossref-local endpoint detected" not in body
    shows_state = "Not configured" in body
    # Assert
    assert shows_state and url_var_removed and old_line_removed


def test_configured_template_states_configured_without_leaking_the_url():
    # Arrange — a configured endpoint: the UI must say "Configured" but must
    # NOT print the address (item 3: server infrastructure is not user-facing).
    with override_settings(
        SCITEX_SCHOLAR_CROSSREF_API_URL="http://crossref-local.internal:3000"
    ):
        # Act
        configured_body = _compass_index_body()
    # Assert
    assert (
        "Configured" in configured_body
        and "crossref-local.internal" not in configured_body
    )


def test_graph_health_endpoint_does_not_leak_api_url():
    # Arrange — configured but unreachable (a closed port), so the except
    # branch runs and the old code would have put `api_url` in the body.
    with override_settings(SCITEX_SCHOLAR_CROSSREF_API_URL="http://127.0.0.1:1"):
        request = RequestFactory().get("/api/graph/health")
        response = views.graph_health(request)
    # Act
    body = json.loads(response.content)
    # Assert — no endpoint address anywhere in the limited-state body, and the
    # user-facing answer (label + explanation + next step) is present.
    no_leak = "api_url" not in body and "127.0.0.1:1" not in json.dumps(body)
    has_answer = all(k in body for k in ("error", "detail", "fix"))
    assert no_leak and has_answer, body


def test_graph_health_degraded_state_explains_and_does_not_leak():
    # Arrange — the view returns _degraded_payload() verbatim when a reachable
    # endpoint answers with no data for the canary DOI; test the pure payload
    # (no network mock) so the limited-state contract is pinned.
    # Act
    body = views._degraded_payload()
    # Assert — names the capability, explains the limit, gives a next step,
    # and carries no endpoint address.
    assert (
        body.get("status") == "degraded"
        and body.get("error", "").startswith("Citation Graph")
        and "detail" in body
        and "fix" in body
        and "api_url" not in body
        and not any("://" in str(v) for v in body.values())
    ), body


def test_health_endpoint_does_not_leak_api_url():
    # Arrange — a configured endpoint with a marker address: the old body
    # carried it back whole under `api_url` (same disclosure class as the
    # graph_health leak fixed above and the library_root list payload).
    # No JS or template reads this key (grep-verified); `api_available`
    # already answers the configured question without the address.
    with override_settings(
        SCITEX_SCHOLAR_CROSSREF_API_URL="http://crossref-local.internal:3000"
    ):
        request = RequestFactory().get("/api/health")
        response = views.health(request)
    # Act
    body = json.loads(response.content)
    # Assert — state without the address.
    no_leak = "api_url" not in body and "crossref-local.internal" not in json.dumps(
        body
    )
    keeps_state = body.get("status") == "ok" and body.get("api_available") is True
    assert no_leak and keeps_state, body


def test_the_four_routes_give_one_explanation_not_four():
    """One shared payload: four routes must not drift into four stories."""
    # Arrange
    bodies = [
        _unconfigured_response(name, path, params)[1]
        for name, path, params in GRAPH_ROUTES_THAT_NEED_AN_ENDPOINT
    ]
    # Act
    fixes = {body["fix"] for body in bodies}
    # Assert
    assert len(fixes) == 1, fixes


def test_the_503_docs_pointer_names_a_file_that_exists():
    """A pointer to documentation that is not there is the defect being fixed.

    The first draft of this payload cited a README anchor (`#citation-graph`)
    that no heading produced. Shipping it would have made the error message a
    third instance of the week's pattern: an explanation that sends the reader
    somewhere the thing is not.
    """
    # Arrange
    repo_root = next(
        p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file()
    )
    # Act
    referenced = repo_root / views._not_configured_payload()["docs"]
    # Assert
    assert referenced.is_file(), referenced


def test_host_subprocess_inherits_an_existing_pythonpath(tmp_path):
    """The child must KEEP what PYTHONPATH already carried, not just get src/.

    REGRESSION, and it cost a release. The helper above built the child's
    environment as {**os.environ, "PYTHONPATH": src_dir} -- a REPLACEMENT. In
    environments that deliver DEPENDENCIES through PYTHONPATH rather than
    installing them into the interpreter (the release job runs the suite in an
    apptainer image whose deps are "layered, not on the bare runner"), that
    deleted django from the child, and the four host-subprocess tests failed
    with ModuleNotFoundError while the parent imported django perfectly well.

    It passed locally and on every PR because in those environments PYTHONPATH
    is empty, so replacing it costs nothing -- the defect was invisible
    everywhere except the one environment that layers deps. This test makes it
    visible everywhere: it puts a marker module on PYTHONPATH, and the child
    script itself imports that marker (via SCITEX_TEST_MARKER), so the
    inheritance is asserted by the child, not inferred by the parent.

    The env var is set on the real environment and restored by hand (the
    idiom this repo's other env tests use), not via a patch fixture: the whole
    point of the test is that a REAL child process inherits a REAL value, and
    a patched view of it would be testing the patch, not the inheritance.
    """
    # Arrange
    (tmp_path / "pythonpath_marker.py").write_text("VALUE = 'inherited'\n")
    prior = os.environ.get("PYTHONPATH")
    # PREPEND the marker dir to whatever PYTHONPATH already carried. In the
    # release image the real deps (django included) are layered ONTO PYTHONPATH;
    # replacing it here would make THIS test commit the very clobbering bug under
    # test -- the child would lose django. Prepending keeps the layered deps and
    # adds the marker. The child then imports the marker (via SCITEX_TEST_MARKER),
    # so "the child sees what was already on PYTHONPATH" is asserted, not assumed.
    os.environ["PYTHONPATH"] = (
        f"{tmp_path}{os.pathsep}{prior}" if prior else str(tmp_path)
    )
    os.environ["SCITEX_TEST_MARKER"] = "pythonpath_marker"
    try:
        # Act
        result = _import_views_in_host([*_HOST_APPS, views.APP_CONFIG_PATH])
    finally:
        if prior is None:
            os.environ.pop("PYTHONPATH", None)
        else:
            os.environ["PYTHONPATH"] = prior
        os.environ.pop("SCITEX_TEST_MARKER", None)
    # Assert
    assert result.returncode == 0, result.stderr[-800:]


# ---------------------------------------------------------------------------
# Compass 2026-09-10, Scholar search-UX structure.
#
# Regression guards for the search-first rework of the standalone Django GUI
# (compass-impl-scitex-scholar-20260910). They assert STRUCTURE, not pixels:
# render the template via views.index or read the shipped CSS/JS directly and
# pin the DOM the page ships, so a future edit that reintroduces the old
# layout fails here. One assertion per test, AAA-marked, matching this file's
# convention (and the PA-307 §3 audit rule).
#
#   L303 Search is the primary, default tab; 44px touch target on the input.
#   L653 Advanced query syntax collapsed; cache + source + CrossRef status out
#        of the always-visible sidebar into a collapsed "Advanced" section.
#   L316 Placeholder tabs share the same container as content tabs (no jump).
#   L345 Each search result with a DOI offers "Build citation graph".
# ---------------------------------------------------------------------------

COMPASS_CSS_DIR = (
    Path(views.__file__).parent / "static" / "scholar" / "css" / "_partials"
)
COMPASS_SEARCH_JS = (
    Path(views.__file__).parent / "static" / "scholar" / "js" / "search.js"
)
COMPASS_TEMPLATE = TEMPLATE


def _compass_index_body() -> str:
    """Render the standalone index; the browser's HTML is the thing under test."""
    return views.index(RequestFactory().get("/")).content.decode()


def test_search_results_header_carries_pipeline_stepper():
    # Arrange -- old-direct parity slice 2: Ready -> Searching -> Done +
    # timer, ported from hub toolbar-status onto the leaf fetch lifecycle.
    body = _compass_index_body()
    # Act
    stepper = 'id="searchStepper"' in body
    phases = (
        'id="searchStep1"' in body,
        'id="searchStep2"' in body,
        'id="searchStep3"' in body,
    )
    timer = 'id="searchTimer"' in body
    # Assert
    assert (stepper, all(phases), timer) == (True, True, True)


def test_search_sources_grouped_in_old_direct_tiers():
    # Arrange -- old-direct parity slice 3: local unlimited tier +
    # external tier with per-source rate labels + email/rate notice.
    body = _compass_index_body()
    # Act
    tiers = ("Local (fast)" in body, "External APIs (slower, limited results)" in body)
    rates = ("3/s" in body, "50/s" in body, "10/s" in body)
    notice = "higher rate limits" in body
    # Assert
    assert (all(tiers), all(rates), notice) == (True, True, True)


def test_search_results_dropdown_offers_up_to_1000():
    # Arrange -- operator 2026-10-22 ("Results ... To unlimited"): the leaf
    # no longer caps at 500; the dropdown offers 10-1000 with 50 the
    # default, and the CUI backend clamps 1-1000 (views.search).
    body = _compass_index_body()
    # Act — scope to the RESULTS select: value="1000" also appears in the
    # unrelated AI auto-accept interval select, so a body-wide check is
    # vacuous for this option.
    select = body.split('id="searchMaxResults"')[1].split("</select>")[0]
    options = (
        'value="200"' in select,
        'value="500"' in select,
        'value="1000"' in select,
        'value="50" selected' in select,
    )
    js = COMPASS_SEARCH_JS.read_text()
    lifecycle = (
        "stepperSearching()" in js,
        "stepperDone(" in js,
        "stepperReset()" in js,
    )
    # Assert
    assert (all(options), all(lifecycle)) == (True, True)


def test_search_is_the_default_selected_tab():
    # Arrange
    body = _compass_index_body()
    # Act
    search_selected = 'aria-selected="true" aria-controls="tab-search"' in body
    search_panel_active = 'id="tab-search" class="tab-panel active"' in body
    # Assert
    assert search_selected and search_panel_active


def test_graph_tab_is_not_default_but_still_present():
    # Arrange
    body = _compass_index_body()
    # Act
    graph_present = 'aria-controls="tab-graph"' in body
    graph_not_default = 'aria-selected="true" aria-controls="tab-graph"' not in body
    graph_panel_not_active = 'id="tab-graph" class="tab-panel active"' not in body
    # Assert
    assert graph_present and graph_not_default and graph_panel_not_active


def test_advanced_section_is_flat_not_a_details_card():
    # Arrange -- operator 2026-10-24 (old-direct parity, flat Details):
    # the Advanced <details> card is deleted; sources + filters render
    # as flat rows directly under the one Search section.
    body = _compass_index_body()
    # Act
    rows_present = "search-advanced__row" in body
    no_details_card = '<details class="search-advanced">' not in body
    # Assert
    assert rows_present and no_details_card


def _query_syntax_controls():
    # Arrange -- the existing in-field help owns syntax, not duplicate prose
    # inside the Sources group. The endpoint's operator data has its own tests.
    from html.parser import HTMLParser

    class HelpControls(HTMLParser):
        def __init__(self):
            super().__init__()
            self.controls = {}

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if attrs.get("id") in {"searchSyntaxPanel", "searchSyntaxToggle"}:
                self.controls[attrs["id"]] = attrs

    body = _compass_index_body()
    # Act
    parser = HelpControls()
    parser.feed(body)
    panel = parser.controls["searchSyntaxPanel"]
    toggle = parser.controls["searchSyntaxToggle"]
    return panel, toggle


def test_query_syntax_panel_is_initially_hidden():
    # Arrange
    panel, toggle = _query_syntax_controls()
    # Act
    valid = "hidden" in panel
    # Assert
    assert valid


def test_query_syntax_toggle_is_initially_collapsed():
    # Arrange
    panel, toggle = _query_syntax_controls()
    # Act
    valid = toggle["aria-expanded"] == "false"
    # Assert
    assert valid


def test_query_syntax_toggle_targets_panel():
    # Arrange
    panel, toggle = _query_syntax_controls()
    # Act
    valid = toggle["aria-controls"] == panel["id"]
    # Assert
    assert valid


def test_ignore_cache_and_source_are_wired_to_the_api():
    # Arrange
    body = _compass_index_body()
    js = COMPASS_SEARCH_JS.read_text()
    # Act
    checkbox_present = 'id="searchNoCache"' in body
    forwards_no_cache = 'params.set("no_cache", "true")' in js
    forwards_mode = 'params.set("mode", modeSelect.value)' in js
    # Assert
    assert checkbox_present and forwards_no_cache and forwards_mode


def test_crossref_api_status_moved_out_of_the_sidebar():
    # Arrange
    body = _compass_index_body()
    # Act
    in_advanced = "search-advanced__api" in body
    not_a_sidebar_section = 'sidebar-section__title">CrossRef API</span>' not in body
    # Assert
    assert in_advanced and not_a_sidebar_section


def test_search_and_library_content_share_one_container_class():
    # Arrange
    # #101: "keep primary content/header geometry stable when moving between
    # Search and Library." The two tabs render different inner content (a
    # search form vs a centered placeholder), but they must be inset by the
    # SAME wrapper so their left edge, width and top origin match. That is what
    # the real browser measured (search card and library placeholder both at
    # x=256/w=1168 desktop, x=16/w=358 mobile) — both are children of a
    # .citation-graph-container. This pins that shared-wrapper contract for
    # BOTH tabs, not just the placeholder.
    tpl = _scholar_template_source(COMPASS_TEMPLATE)

    # Act
    def _panel_wraps_container(panel_id: str) -> bool:
        start = tpl.index(f'id="{panel_id}"')
        # next panel boundary (or end of file)
        nxt = [
            tpl.index(f'id="tab-{t}"')
            for t in ("search", "library", "graph")
            if f'id="tab-{t}"' != panel_id and tpl.find(f'id="tab-{t}"') > start
        ]
        end = min(nxt) if nxt else len(tpl)
        region = tpl[start:end]
        return "citation-graph-container" in region

    search_wraps = _panel_wraps_container("tab-search")
    library_wraps = _panel_wraps_container("tab-library")
    # Assert
    assert search_wraps and library_wraps


def test_search_results_offer_build_citation_graph():
    # Arrange
    js = COMPASS_SEARCH_JS.read_text()
    css = (COMPASS_CSS_DIR / "_search.css").read_text()
    # Act
    action_in_js = "Build citation graph" in js
    styled = ".search-result__graph-btn" in css
    # Assert
    assert action_in_js and styled


def test_search_input_uses_shared_two_line_height():
    # Arrange
    forms_css = (COMPASS_CSS_DIR / "_forms.css").read_text()
    base_css = (COMPASS_CSS_DIR / "_base.css").read_text()
    # Act
    # #93: the search input is sized via a scholar-owned token (declared in
    # _base.css, always linked) rather than a raw px or an unlinked scitex-ui
    # --input-height fallback. The token must be declared AND referenced.
    # Operator 2026-10-23: two-line activation height, shared across the
    # row's inputs, selects, and buttons (old-direct one-height parity).
    token_declared = "--scholar-search-height" in base_css
    token_referenced = "min-height: var(--scholar-search-height)" in forms_css
    no_raw_fallback = "var(--input-height, 44px)" not in forms_css
    shared_row_height = forms_css.count("min-height: var(--scholar-search-height)") >= 3
    # Assert
    assert (token_declared, token_referenced, no_raw_fallback, shared_row_height) == (
        True,
    ) * 4


# --- item 94: the search placeholder must tell the user WHAT to type --------
#
# "Enter keywords…" is generic — a researcher does not know whether to type a
# title, an author, a DOI, or a concept. The placeholder now leads with a
# concrete example ("e.g. <a real query>") that models the intended input,
# matching the in-repo convention already used by the DOI field
# ("e.g. 10.1038/s41586-020-2008-3"). Guard the clearer text so it cannot
# silently regress back to the generic label.
# ---------------------------------------------------------------------------


def test_search_placeholder_is_clear_and_example_driven():
    # Arrange
    body = _compass_index_body()
    # Act
    has_example = "e.g. hippocampus" in body
    no_generic = "Enter keywords" not in body
    # Assert -- the placeholder models a concrete query and the generic
    # "Enter keywords…" label is gone.
    assert has_example and no_generic


# --- operator 2026-10-26: tab + button read "Search" ---------------------------
#
# Operator feedback batch 2026-10-26 explicitly renames "Search databases" to
# "Search" (old-direct parity: hub tab short label + submit button both read
# "Search"). This SUPERSEDES the compass 2026-09-10 item 116/115/114 decision
# that introduced "Search databases" — the WHERE-clarity now lives in the
# description paragraph (external databases vs Library), not the labels.
# ---------------------------------------------------------------------------


def test_search_tab_and_button_are_labelled_search():
    # Arrange
    body = _compass_index_body()
    # Act
    tab_label = 'aria-controls="tab-search" tabindex="0">Search<' in body
    # #95: the search submit is the PRIMARY action, so it carries btn-primary
    # (NOT btn-build, which is the secondary Build Graph / per-row class).
    button_label = 'class="btn-primary btn-primary--query">Search<' in body
    # Assert
    assert tab_label and button_label


# --- #95: Search submit is visually PRIMARY, distinct from Build Graph -------
#
# The rendered Search button shared class="btn-build" with "Build Graph"
# (scholar.html:159 and :336 pre-fix), so the primary action had no visual
# distinction. #95 gives the Search submit its own .btn-primary (scitex-ui
# --accent token, 44px touch minimum, distinct from secondary .btn-build).
# Negative control: on the pre-change template the Search submit is
# btn-build, so test_search_primary_distinct_from_build_graph fails.
# ---------------------------------------------------------------------------


def test_search_primary_distinct_from_build_graph():
    # Arrange
    body = _compass_index_body()
    # Act
    # The Search submit is btn-primary; the Build Graph submit stays btn-build.
    # (Matched by id-then-label, not by the full tag: the button carries an
    # id + disabled attribute for the empty-DOI arming behavior.)
    search_is_primary = 'class="btn-primary btn-primary--query">Search<' in body
    build_graph_stays_secondary = 'id="graphBuildBtn"' not in body
    # Negative control: the search button is NOT also btn-build (that was the
    # pre-fix state — a single shared class with no visual distinction).
    search_not_btn_build = 'class="btn-build">Search<' not in body
    # Assert
    assert search_is_primary and build_graph_stays_secondary and search_not_btn_build


def test_btn_primary_uses_accent_token_and_shared_height():
    # Arrange
    forms_css = (COMPASS_CSS_DIR / "_forms.css").read_text()
    # Act
    # .btn-primary must be present and use the shared scitex-ui --accent token
    # (theme-aware: light + dark both resolve from theme.css). Operator
    # 2026-10-23: its height is the shared two-line token, not a raw px, so
    # the primary button aligns exactly with its input row (old-direct
    # one-height parity) while staying above the 44px touch minimum.
    has_btn_primary = ".btn-primary {" in forms_css
    uses_accent = "background: var(--accent)" in forms_css
    shared_height = "min-height: var(--scholar-search-height)" in forms_css
    no_raw_height = "min-height: 44px" not in forms_css
    # Assert
    assert (has_btn_primary, uses_accent, shared_height, no_raw_height) == (True,) * 4


def test_search_description_clarifies_external_databases_not_library():
    # Arrange
    body = _compass_index_body()
    # Act
    # The description must both name the external databases and contrast them
    # with the Library so the two surfaces are not confused.
    names_external = "external databases" in body
    contrasts_library = "not your Library" in body
    # Assert
    assert names_external and contrasts_library


# --- TODO 105 / L337: Metadata Enrichment is no longer a top-level tab -------
#
# Small operations must not be promoted to top-level navigation; enrichment
# moves inside the Library surface (TODO 106, a separate, Library-dependent
# build). This pins the absence so a future edit that re-adds the tab fails
# here rather than silently regressing.
# ---------------------------------------------------------------------------


def test_enrichment_is_not_a_top_level_tab():
    # Arrange
    body = _compass_index_body()
    # Act
    no_button = 'aria-controls="tab-enrichment"' not in body
    no_panel = 'id="tab-enrichment"' not in body
    no_placeholder_heading = "Metadata Enrichment" not in body
    # Assert
    assert no_button and no_panel and no_placeholder_heading


def test_scholar_tab_bar_has_exactly_three_tabs():
    # Arrange
    body = _compass_index_body()
    # Act
    tab_count = body.count('stx-content-tabs__tab" role="tab"')
    # Assert
    assert tab_count == 3


def test_tabs_link_sdk_ssot_stylesheet():
    """The tab bar is styled by the SDK SSoT sheet, as the header is.

    Operator UI standard (card scholar-ui-standard-tabs-colors-20261016):
    scholar tabs must use stx-content-tabs from
    scitex_sdk/ui/css/app/content-tabs.css — the leaf links the sheet exactly
    like it already does for app-header.css (test_header_links_sdk_ssot_stylesheet).
    """
    # Arrange
    assets = (
        Path(views.__file__).parent / "templates" / "scholar" / "workspace_assets.html"
    ).read_text()
    # Act
    linked = "scitex_sdk/ui/css/app/content-tabs.css" in assets
    # Assert
    assert linked


def test_tabs_sdk_stylesheet_exists_in_installed_package():
    """The linked SDK sheet resolves to a real installed file with selected-state.

    Regression guard for the 0.3.6 hold: the template linked
    scitex_sdk/ui/css/app/content-tabs.css while no PyPI release carried it,
    so the URL 404'd and tabs shipped unstyled. Linking the path is not
    enough — the file must exist in the installed scitex-sdk (floor >=0.3.9)
    and carry the selected-state rule the contract depends on: underline-only
    (transparent border/background, accent underline -- SDK #60), never the
    pre-#60 boxed + brand-blue look the operator vetoed.
    """
    # Arrange
    import scitex_sdk.ui

    sheet = (
        Path(scitex_sdk.ui.__file__).parent
        / "static"
        / "scitex_sdk"
        / "ui"
        / "css"
        / "app"
        / "content-tabs.css"
    )
    # Act
    text = sheet.read_text()
    # Assert -- one tuple compare: the contract selector exists AND the
    # selected state is underline-only (transparent box), never the
    # vetoed boxed + brand-blue language.
    selected = re.search(
        r'\.stx-content-tabs__tab\[aria-selected="true"\]\s*\{(.*?)\}',
        text,
        re.S,
    )
    body = selected.group(1) if selected else ""
    assert (
        selected is not None,
        "border-color: transparent" in body,
        "background: transparent" in body,
        "--accent" in body,
    ) == (True, True, True, True)


def test_tabs_do_not_redefine_the_bar():
    """Scholar carries no .tab-nav/.tab-btn rules: the shared sheet owns the bar."""
    # Arrange
    layout = (
        Path(views.__file__).parent
        / "static"
        / "scholar"
        / "css"
        / "_partials"
        / "_layout.css"
    ).read_text()
    # Act — a RULE (selector + block), not a prose mention in a comment.
    redefined = re.search(r"\.tab-(nav|btn)[\w-]*\s*\{", layout)
    # Assert
    assert redefined is None


def test_tablist_matches_the_sdk_markup_contract():
    """The tablist emits the content-tabs MARKUP CONTRACT: role=tablist/tab,
    one aria-selected=true, tab→panel wiring via aria-controls, and roving
    tabindex (Search 0, the rest -1). The shared sheet reads aria-selected
    only, so this markup is what keeps the selected look unforked."""
    # Arrange
    body = _compass_index_body()
    # Act
    contracted = (
        'class="stx-content-tabs" role="tablist"' in body,
        body.count('aria-selected="true"') == 1,
        all(f'aria-controls="tab-{t}"' in body for t in ("search", "library", "graph")),
        'aria-controls="tab-search" tabindex="0"' in body,
        'aria-controls="tab-library" tabindex="-1"' in body,
        'aria-controls="tab-graph" tabindex="-1"' in body,
    )
    # Assert
    assert contracted == (True, True, True, True, True, True)


def test_panels_reference_their_tabs():
    """Each panel points back at its tab (aria-labelledby): the
    aria-controls wiring is bidirectional, so assistive tech can travel
    tab→panel→tab without leaf-owned keys."""
    # Arrange
    body = _compass_index_body()
    # Act
    labelled = all(
        f'aria-labelledby="scholar-tab-{t}"' in body
        for t in ("search", "library", "graph")
    )
    # Assert
    assert labelled


def test_tab_producer_drives_selection_through_aria():
    """app.js is the contract's producer: it queries the shared tab class,
    writes aria-selected + roving tabindex, and handles ArrowLeft/Right.
    No .tab-btn/.active class logic may remain — the selected look lives in
    the shared sheet, never in leaf classes."""
    # Arrange
    app_js = (COMPASS_SEARCH_JS.parent / "app.js").read_text()
    # Act
    produces = (
        ".stx-content-tabs__tab" in app_js and "aria-selected" in app_js,
        "ArrowRight" in app_js and "ArrowLeft" in app_js,
    )
    forked = ".tab-btn" in app_js or "dataset.tab" in app_js
    # Assert
    assert produces == (True, True) and not forked


# --- responsive fix (MONITOR-1731): shell side panes + mobile collapse -------
#
# The scitex-ui workspace shell renders Console/Files/Viewer side panes around
# the app content. Scholar has no content for them; leaving them enabled
# produced the empty desktop left gutter and the broken mobile reflow (the
# shell reflows its panes, which then collide with scholar's own two-column
# .app-container). The fix has two halves: declare the panes unused in
# views.index, and collapse scholar's .app-container to one column below 768px.
# ---------------------------------------------------------------------------


def test_index_declares_shell_side_panes_unused():
    # Arrange
    from scitex_scholar._django.views import index

    # Act
    rendered = index(RequestFactory().get("/")).content.decode()
    # The unused panes carry the shell's `ws-pane-unused` class; all three
    # (AI/Console, Files, Viewer) must be present so the shell hides them.
    declares_unused = rendered.count("ws-pane-unused") >= 3
    # Assert
    assert declares_unused


def test_layout_css_collapses_to_one_column_on_mobile():
    # Arrange
    layout_css = (COMPASS_CSS_DIR / "_layout.css").read_text()
    # Act
    has_breakpoint = "@media (max-width: 768px)" in layout_css
    stacks_container = (
        ".app-container" in layout_css and "flex-direction: column" in layout_css
    )
    hides_sidebar = ".app-sidebar" in layout_css and "display: none" in layout_css
    # Assert
    assert has_breakpoint and stacks_container and hides_sidebar


def test_search_form_row_stacks_on_mobile():
    # Arrange
    # #93: a larger search input makes the input + button + results row overflow
    # a 390px viewport, so the row must stack vertically below the breakpoint.
    layout_css = (COMPASS_CSS_DIR / "_layout.css").read_text()
    # Act
    in_mobile_block = "@media (max-width: 768px)" in layout_css
    stacks_form_row = (
        ".form-row" in layout_css and "flex-direction: column" in layout_css
    )
    input_can_shrink = "min-width: 0" in layout_css
    # Assert
    assert in_mobile_block and stacks_form_row and input_can_shrink


def test_search_input_button_stack_vertically_on_mobile():
    # Arrange
    # The input + "Search" button share a flex ROW inside
    # .input-wrapper. On a 390px viewport that row leaves the input only
    # ~182px wide with its placeholder truncated. Below the breakpoint the
    # wrapper must stack vertically (input full-width, button full-width under
    # it) so the placeholder reads and the button stays tappable.
    layout_css = (COMPASS_CSS_DIR / "_layout.css").read_text()
    # Act
    # Isolate the @media (max-width: 768px) block and assert the wrapper rule
    # and the button rule both live INSIDE it (not just anywhere in the file).
    media = layout_css.split("@media (max-width: 768px)", 1)
    in_mobile = len(media) == 2
    block = media[1] if in_mobile else ""
    # The .input-wrapper rule must set flex-direction: column inside the block.
    wrapper_rule = re.search(
        r"\.input-wrapper\s*{[^}]*flex-direction:\s*column[^}]*}", block
    )
    # The .btn-build (and, post-#95, .btn-primary) inside the wrapper must
    # go full-width inside the block.
    button_rule = re.search(
        r"\.input-wrapper\s+\.btn-build(?:\s*,\s*\.input-wrapper\s+\.btn-primary)?\s*{[^}]*width:\s*100%[^}]*}",
        block,
    )
    # Assert
    assert in_mobile and wrapper_rule and button_rule


def test_containers_are_square_only_buttons_badges_textareas_rounded():
    # Arrange -- operator color discipline (no rounded items other than
    # textarea, button, badge): cards, rows, bars, and strips must not
    # declare a radius. Buttons keep theirs; badges/chips keep theirs;
    # the stepper/queue dots and spinner stay circular (functional).
    import re

    css = "".join(
        (COMPASS_CSS_DIR / name).read_text()
        for name in ("_library.css", "_search.css", "_graph.css", "_cards.css")
    )
    # Act
    square = [
        ".library-item",
        ".library-io",
        ".library-filter",
        ".library-item__details",
        ".library-import-preview",
        ".library-ext",
        ".search-stepper",
        ".search-queue",
        ".graph-library-seed__item",
    ]
    rounded = [
        re.search(re.escape(sel) + r"\s*\{[^}]*border-radius", css) for sel in square
    ]
    # Assert
    assert (all(r is None for r in rounded), ".graph-saved-list__item" not in css) == (
        True,
        True,
    )


def test_mobile_form_row_stretches_groups_full_width():
    # Arrange
    # Root cause of the 182px-truncated-placeholder defect: `_forms.css` loads
    # AFTER `_layout.css` in scholar.css's @import chain, so the desktop rule
    # `.graph-form .form-row { align-items: flex-end }` (specificity 0,2,0)
    # overrode `_layout.css`'s mobile `.form-row { align-items: stretch }`
    # (specificity 0,1,0). Stacked form-groups then right-aligned at intrinsic
    # width (~207px), and the input inherited that. The guard requires a
    # matching-specificity mobile override in _forms.css that stretches the
    # row and the groups to full width.
    forms_css = (COMPASS_CSS_DIR / "_forms.css").read_text()
    # Act
    media = forms_css.split("@media (max-width: 768px)", 1)
    in_mobile = len(media) == 2
    block = media[1] if in_mobile else ""
    stretch = re.search(
        r"\.graph-form\s+\.form-row\s*{[^}]*align-items:\s*stretch[^}]*}", block
    )
    full_width_groups = re.search(
        r"\.graph-form\s+\.form-row\s+\.form-group--query\s*,?\s*\n?\s*"
        r"\.graph-form\s+\.form-row\s+\.form-group--options\s*{[^}]*width:\s*100%[^}]*}",
        block,
    )
    # Assert
    assert in_mobile and stretch and full_width_groups


# ---------------------------------------------------------------------------
# #106: metadata enrichment as a contextual Library operation.
#
# Enrichment is an action ON a library item (a per-row button in the Library
# tab), NOT a top-level tab (#105 kept it off the nav). The two API routes are
# thin adapters over the package's own storage + enrichment layer; the tests
# below exercise them end-to-end against a temporary, user-scoped library with
# a deterministic offline enrichment fake (PA-306: the pipeline is a
# parameter, not a monkeypatch; the env var is set/restored by hand, not via
# the monkeypatch fixture). No network, no user data.
# ---------------------------------------------------------------------------

import json as _json


@contextlib.contextmanager
def _library_env(root: Path):
    """Point the view's library (and its backing store) at a temp root,
    restoring both on exit. The sanctioned env-var yield pattern, not
    monkeypatch."""
    old_dir = os.environ.get("SCITEX_DIR")
    old_root = os.environ.get("SCITEX_SCHOLAR_LIBRARY_ROOT")
    os.environ["SCITEX_DIR"] = str(root / ".scitex")
    os.environ["SCITEX_SCHOLAR_LIBRARY_ROOT"] = str(root)
    try:
        yield
    finally:
        if old_dir is None:
            os.environ.pop("SCITEX_DIR", None)
        else:
            os.environ["SCITEX_DIR"] = old_dir
        if old_root is None:
            os.environ.pop("SCITEX_SCHOLAR_LIBRARY_ROOT", None)
        else:
            os.environ["SCITEX_SCHOLAR_LIBRARY_ROOT"] = old_root


def _seed_library(
    root: Path,
    paper_id: str = "PID1",
    doi: str = "10.1/example",
    title: str = "A paper",
    year: int = 2024,
    abstract: str = None,
    authors: list = None,
) -> Path:
    """Create one master entry; return its metadata.json path."""
    entry = root / "MASTER" / paper_id
    entry.mkdir(parents=True, exist_ok=True)
    basic = {"title": title, "year": year}
    if abstract is not None:
        basic["abstract"] = abstract
    if authors is not None:
        basic["authors"] = authors
    meta = {"metadata": {"id": {"doi": doi}, "basic": basic}}
    path = entry / "metadata.json"
    path.write_text(_json.dumps(meta))
    return path


class _OfflineEnrich:
    """Deterministic offline enrichment fake (hand-rolled, no network).

    Sets a fixed abstract + citation count so the persistence assertion is
    exact. Stands in for ScholarPipelineMetadataSingle via the view's
    `_pipeline` injection seam."""

    async def enrich_paper_async(self, paper, force: bool = False):
        paper.metadata.basic.abstract = "OFFLINE FAKE ABSTRACT"
        paper.metadata.citation_count.total = 7
        return paper


def test_library_list_returns_user_papers(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        meta = _seed_library(tmp_path, abstract=None)
        rf = RequestFactory()
        # Act
        resp = views.library_list(rf.get("/api/library"))
        data = _json.loads(resp.content)
        # Assert
        listed = data["papers"]
        assert (
            data["count"] == 1
            and listed[0]["paper_id"] == "PID1"
            and listed[0]["doi"] == "10.1/example"
            and listed[0]["title"] == "A paper"
            and meta.is_file()
        )


def test_library_list_empty_when_no_master(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        data = _json.loads(views.library_list(rf.get("/api/library")).content)
        # Assert
        assert data["papers"] == [] and data["count"] == 0


def test_library_enrich_persists_metadata(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        meta_path = _seed_library(tmp_path, abstract=None)
        rf = RequestFactory()
        req = rf.post("/api/library/enrich", {"paper_id": "PID1"})
        # Act — inject the deterministic offline pipeline (no network).
        resp = views.library_enrich(req, _pipeline=_OfflineEnrich())
        data = _json.loads(resp.content)
        reloaded = _json.loads(meta_path.read_text())["metadata"]["basic"]
        # Assert — the enriched metadata is written back to the SAME user-scope
        # master record (abstract now present, citation count persisted).
        assert (
            data["ok"] is True
            and data["abstract_chars"] == len("OFFLINE FAKE ABSTRACT")
            and reloaded["abstract"] == "OFFLINE FAKE ABSTRACT"
        )


def test_library_enrich_requires_paper_id(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        resp = views.library_enrich(rf.post("/api/library/enrich", {}))
        # Assert
        assert resp.status_code == 400


def test_library_enrich_404_for_unknown_paper(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="KNOWN")
        rf = RequestFactory()
        # Act
        resp = views.library_enrich(
            rf.post("/api/library/enrich", {"paper_id": "MISSING"})
        )
        # Assert
        assert resp.status_code == 404


_TRAVERSAL_IDS = ("../OUTSIDE", "..", ".", "a/b", "a\\b", "/etc/hostname")


@pytest.mark.parametrize("evil", _TRAVERSAL_IDS)
def test_library_enrich_400_for_traversal_paper_id(tmp_path, evil):
    # Arrange — paper_id is a body-key path sink
    # (MASTER/<paper_id>/metadata.json). A traversal or absolute id must
    # fail closed (400), never escape the user root.
    # Act
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        resp = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": evil}),
            _pipeline=_OfflineEnrich(),
        )
    # Assert
    assert resp.status_code == 400


def test_library_enrich_traversal_leaves_planted_record_untouched(tmp_path):
    # Arrange — plant a valid record OUTSIDE the MASTER tree; a traversal
    # id naming it must fail closed and leave the record untouched.
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        outside = tmp_path / "OUTSIDE"
        outside.mkdir()
        planted = outside / "metadata.json"
        planted.write_text(
            _json.dumps(
                {
                    "metadata": {
                        "id": {"doi": "10.9/outside"},
                        "basic": {"title": "Outside", "year": 2024},
                    }
                }
            )
        )
        before = planted.read_text()
        # Act
        resp = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": "../OUTSIDE"}),
            _pipeline=_OfflineEnrich(),
        )
    # Assert
    assert resp.status_code == 400 and planted.read_text() == before


def test_library_enrich_rejects_overlong_paper_id(tmp_path):
    # Arrange — a library_id is a single path component under MASTER/, so it
    # can never exceed the filesystem's 255-byte NAME_MAX. An unbounded id
    # sails past validation into the stat call and crashes it (OSError: File
    # name too long), and the 400/404 bodies echo the value back whole.
    # Act — a 100k id fails closed before any filesystem touch.
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        resp = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": "P" * 100_000})
        )
    # Assert — fail closed without echoing the value back.
    assert resp.status_code == 400 and "P" * 100 not in resp.content.decode()


def test_library_enrich_accepts_cap_length_paper_id(tmp_path):
    # Arrange — 255 chars is the boundary: it passes validation (then 404s
    # naming no record) rather than failing closed as overlong.
    # Act
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        edge_ok = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": "P" * 255})
        )
    # Assert
    assert edge_ok.status_code == 404


def test_library_enrich_rejects_one_past_cap_paper_id(tmp_path):
    # Arrange — 256 chars is one past the single-component bound.
    # Act
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        edge_over = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": "P" * 256})
        )
    # Assert
    assert edge_over.status_code == 400


def test_library_enrich_invalid_id_error_does_not_echo_paper_id(tmp_path):
    # Arrange — the invalid-id 400 used to interpolate the raw paper_id
    # back whole, so a probing value sailed back to the client.
    # Act
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        bad = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": "../OUTSIDE"}),
            _pipeline=_OfflineEnrich(),
        )
    # Assert — fail closed, without carrying the value back.
    assert bad.status_code == 400 and "OUTSIDE" not in bad.content.decode()


def test_library_enrich_unknown_id_error_does_not_echo_paper_id(tmp_path):
    # Arrange — the unknown-id 404 used to interpolate the raw paper_id
    # back whole (same echo class as the invalid-id 400 above).
    # Act
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="PID1")
        missing = views.library_enrich(
            RequestFactory().post("/api/library/enrich", {"paper_id": "MISSING9Z"})
        )
    # Assert — 404, without carrying the value back.
    assert missing.status_code == 404 and "MISSING9Z" not in missing.content.decode()


def test_library_enrich_success_does_not_echo_paper_id(tmp_path):
    # Arrange — same reflection class as the save path leak (slice 27),
    # the list query echo (slice 28), and the import paper_ids echo
    # (slice 29): the enrich 200 body carries the caller-supplied
    # paper_id back whole under the paper_id key. The only client
    # (library.js) posts the id from its own row state and reads
    # abstract_chars, citation_count, and title from the response --
    # nothing reads the paper_id key, so the echo is pure round-trip.
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="ENRICH7")
        rf = RequestFactory()
        # Act
        resp = views.library_enrich(
            rf.post("/api/library/enrich", {"paper_id": "ENRICH7"}),
            _pipeline=_OfflineEnrich(),
        )
        data = _json.loads(resp.content)
    # Assert — state + server-computed enrichment only; the caller-known
    # handle stays client-side.
    assert (
        resp.status_code == 200
        and "paper_id" not in data
        and "ENRICH7" not in resp.content.decode()
        and data["ok"] is True
        and data["title"] == "A paper"
    )


@pytest.mark.parametrize("evil", ("../escape", "a/b", "..", "."))
def test_load_library_paper_refuses_unsafe_id(tmp_path, evil):
    # Arrange — the loader is the choke point every paper_id flows through;
    # it must refuse non-component ids itself, not rely on each caller.
    # Act — invoke the loader with a non-component id.
    # Assert — it refuses with ValueError.
    with pytest.raises(ValueError):
        views._load_library_paper(tmp_path, evil)


def test_enrichment_is_a_contextual_library_action_not_a_tab():
    # Arrange
    # #106 + #105: enrichment is a per-row action inside the Library tab, never
    # a top-level tab. The tab bar is unchanged (3 tabs), the Library panel
    # carries the list + Enrich wiring, and the JS posts to the enrich route.
    body = _compass_index_body()
    tpl = _scholar_template_source(COMPASS_TEMPLATE)
    js = (COMPASS_SEARCH_JS.parent / "library.js").read_text()
    # Act
    no_enrich_tab = 'aria-controls="tab-enrichment"' not in body
    library_has_list = 'id="libraryList"' in tpl and 'class="library-list"' in tpl
    js_wires_enrich = "api/library/enrich" in js and 'method: "POST"' in js
    # Assert
    assert no_enrich_tab and library_has_list and js_wires_enrich


def test_library_api_routes_are_registered():
    # Arrange
    from django.urls import resolve

    # Act
    listed = resolve("/api/library").func.__name__
    enriched = resolve("/api/library/enrich").func.__name__
    exported = resolve("/api/library/export").func.__name__
    imported = resolve("/api/library/import").func.__name__
    # Assert
    assert (
        listed == "library_list"
        and enriched == "library_enrich"
        and exported == "library_export"
        and imported == "library_import"
    )


# --- #106 / L327: Library Import / Export -----------------------------------
#
# Thin adapters over the package's own BibTeX handler + formatter. Export
# serializes the user's local library (bibtex/ris/endnote); import parses
# BibTeX and persists it to the same MASTER/<id>/metadata.json the list route
# reads. Offline: no network, user-scoped via the env-seam temp root.
# ---------------------------------------------------------------------------


_SAMPLE_BIB = (
    "@article{imp1,\n"
    " title = {Imported Paper Title},\n"
    " author = {Jane Importer and John Second},\n"
    " year = {2022},\n"
    " journal = {Journal of Imports},\n"
    " doi = {10.9/imported}\n"
    "}\n"
)


def test_library_export_bibtex_round_trips_the_library(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(
            tmp_path,
            paper_id="XP1",
            doi="10.2/exported",
            title="Exported Paper Title",
            year=2021,
        )
        rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_export(rf.get("/api/library/export", {"format": "bibtex"}))
        body = resp.content.decode()
    # Assert
    assert (
        resp.status_code == 200
        and "Exported Paper Title" in body
        and "10.2/exported" in body
    )


def test_library_export_ris_format(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(
            tmp_path, paper_id="XR1", doi="10.3/ris", title="RIS Paper Title", year=2020
        )
        rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_export(rf.get("/api/library/export", {"format": "ris"}))
        body = resp.content.decode()
    # Assert
    assert resp.status_code == 200 and "RIS Paper Title" in body


def test_library_export_rejects_unsupported_format(tmp_path):
    # Arrange
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_export(
            rf.get("/api/library/export", {"format": "csljson"})
        )
    # Assert
    assert resp.status_code == 400


def test_library_import_bibtex_makes_paper_visible(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act — import a BibTeX entry, then list the library.
        imported = _json.loads(
            views.library_import(
                rf.post(
                    "/api/library/import", {"format": "bibtex", "bibtex": _SAMPLE_BIB}
                )
            ).content
        )
        listed = _json.loads(views.library_list(rf.get("/api/library")).content)
        titles = [p.get("title") for p in listed["papers"]]
    # Assert — the imported paper is parsed, persisted, and listed.
    assert (
        imported["ok"] is True
        and imported["imported"] == 1
        and "Imported Paper Title" in titles
    )


def test_library_import_success_does_not_echo_paper_ids(tmp_path):
    # Arrange — paper_ids are derived from caller-supplied BibTeX content
    # via _derived_library_id (same reflection class as the save-bulk
    # failed[].library_id echo and the saved-searches save/delete echoes).
    # The only client reads data.imported for its toast and refreshes via
    # loadLibrary(true), so the ids are unread in static/ + templates/.
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        body = _json.loads(
            views.library_import(
                rf.post(
                    "/api/library/import", {"format": "bibtex", "bibtex": _SAMPLE_BIB}
                )
            ).content
        )
    # Assert — state only: the count stays (toast needs it), the ids go.
    assert (
        body.get("ok") is True and body.get("imported") == 1 and "paper_ids" not in body
    )


def test_library_import_rejects_oversized_batch(tmp_path):
    # Arrange — one entry past the bulk cap; each parsed entry costs one
    # file write, so an unbounded import is write amplification per request.
    big_bib = "".join(
        f"@article{{bulk{i},\n title = {{Bulk Paper {i}}},\n year = {{2024}}\n}}\n"
        for i in range(views._MAX_BULK_ITEMS + 1)
    )
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_import(
            rf.post("/api/library/import", {"format": "bibtex", "bibtex": big_bib})
        )
    # Assert — fail closed before any write.
    assert resp.status_code == 400


def test_library_import_requires_bibtex_body(tmp_path):
    # Arrange
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_import(
            rf.post("/api/library/import", {"format": "bibtex"})
        )
    # Assert
    assert resp.status_code == 400


def test_library_import_rejects_unsupported_format(tmp_path):
    # Arrange
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_import(
            rf.post("/api/library/import", {"format": "ris", "bibtex": _SAMPLE_BIB})
        )
    # Assert
    assert resp.status_code == 400


def test_library_import_rejects_oversized_bibtex_text(tmp_path):
    # Arrange — one giant entry: the slice-13 entry-count cap never engages
    # (a single entry parses whole), so raw text size is the remaining sink.
    giant_bib = (
        "@article{giant,\n title = {"
        + "A" * (views._MAX_IMPORT_TEXT_CHARS + 1)
        + "},\n year = {2024}\n}\n"
    )
    rf = RequestFactory()
    # Act
    with _library_env(tmp_path):
        resp = views.library_import(
            rf.post("/api/library/import", {"format": "bibtex", "bibtex": giant_bib})
        )
        master = tmp_path / "MASTER"
        writes = list(master.rglob("metadata.json")) if master.exists() else []
    # Assert — fail closed before any parse or write.
    assert resp.status_code == 413 and writes == []


def test_library_import_format_error_does_not_echo_the_value(tmp_path):
    # Arrange — the 400 body must name the problem, not the raw input.
    # (Lowercase: the view lowercases fmt before interpolating it, so an
    # uppercase probe would miss the echo.)
    rf = RequestFactory()
    garbage = "x" * 100000
    # Act
    with _library_env(tmp_path):
        resp = views.library_import(
            rf.post("/api/library/import", {"format": garbage, "bibtex": _SAMPLE_BIB})
        )
        body = resp.content.decode()
    # Assert
    assert resp.status_code == 400 and garbage[:100] not in body


def test_library_export_format_error_does_not_echo_the_value(tmp_path):
    # Arrange — the 400 body must name the problem, not the raw input.
    # (Lowercase: the view lowercases fmt before interpolating it, so an
    # uppercase probe would miss the echo — same trap as the import side,
    # slice 19. The export ?format= travels by GET, so no body cap applies
    # and the raw value sailed back whole.)
    rf = RequestFactory()
    garbage = "x" * 100000
    # Act
    with _library_env(tmp_path):
        resp = views.library_export(rf.get("/api/library/export", {"format": garbage}))
        body = resp.content.decode()
    # Assert
    assert resp.status_code == 400 and garbage[:100] not in body


def test_library_template_has_import_export_controls():
    # Arrange
    tpl = _scholar_template_source(COMPASS_TEMPLATE)
    js = (COMPASS_SEARCH_JS.parent / "library.js").read_text()
    # Act
    has_controls = (
        'id="libraryExportBtn"' in tpl
        and 'id="libraryImportBtn"' in tpl
        and 'id="libraryExportFormat"' in tpl
    )
    js_wires_both = "api/library/export" in js and "api/library/import" in js
    # Assert
    assert has_controls and js_wires_both


# --- #162 review fixes: author fidelity, import path-safety, user isolation --

_AUTHORS = ["Jane Importer", "John Second"]


def test_library_export_carries_authors_in_every_format(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(
            tmp_path,
            paper_id="AUTH1",
            doi="10.4/authors",
            title="Authored Paper",
            year=2022,
            authors=list(_AUTHORS),
        )
        rf = RequestFactory()
    # Act
    out = {}
    with _library_env(tmp_path):
        for fmt in ("bibtex", "ris", "endnote"):
            resp = views.library_export(rf.get("/api/library/export", {"format": fmt}))
            out[fmt] = resp.content.decode()
    # Assert -- the exact author names must appear in EVERY supported format
    # (BibTeX joins with " and "; RIS/EndNote split it into separate lines, so
    # each name is present verbatim in all three).
    assert all("Jane Importer" in b and "John Second" in b for b in out.values()), out


def test_library_import_parses_payloads_as_content_not_paths(tmp_path):
    # Arrange
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-FILE-CONTENT-MUST-NOT-APPEAR")
    # Payloads that papers_from_bibtex's auto-detection would misread as paths
    # (a slash, a backslash, a path-like token) but are valid BibTeX content.
    payloads = [
        "@article{a,\n title={S1},\n url={http://x/y/z}\n}\n",
        "@article{b,\n title={B1},\n doi={10.9/back\\\\slash}\n}\n",
        "@article{c,\n title={P1},\n doi={10.9/./rel}\n}\n",
    ]
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        results = []
        for bib in payloads:
            resp = views.library_import(
                rf.post("/api/library/import", {"format": "bibtex", "bibtex": bib})
            )
            results.append(_json.loads(resp.content))
        blob = _json.dumps(
            _json.loads(views.library_list(rf.get("/api/library")).content)
        )
    # Assert -- all three parsed as content, 3 papers total, and the secret
    # server file was never read into the import.
    assert (
        all(r["imported"] == 1 for r in results)
        and sum(r["imported"] for r in results) == 3
        and "TOP-SECRET-FILE-CONTENT-MUST-NOT-APPEAR" not in blob
        and str(secret) not in blob
    ), results


def test_library_isolated_between_two_mounted_users(tmp_path):
    # Arrange
    root_a, root_b = tmp_path / "user_a", tmp_path / "user_b"
    rf = RequestFactory()

    class _User:
        def __init__(self, name):
            self.username = name
            self.is_authenticated = True
            # Plain bool, matching a real Django user model (AbstractBaseUser
            # exposes is_anonymous as a bool property, NOT a method). The old
            # `lambda: False` mock made it callable and masked the live 500.
            self.is_anonymous = False

    def _req(path, data=None, user_root=None):
        # POST when a body is supplied, otherwise GET.
        r = rf.post(path, data or {}) if data else rf.get(path)
        if user_root is not None:
            r.user = _User(user_root.name)
            r.scholar_library_root = str(user_root)
        return r

    # Act
    a_root = views._library_root_for(_req("/api/library", user_root=root_a))
    b_root = views._library_root_for(_req("/api/library", user_root=root_b))
    # Bound roots drive both save (PaperIO at root/MASTER) and read (collect_rows),
    # so no global env is needed -- this is the real mounted-user flow.
    views.library_import(
        _req(
            "/api/library/import",
            {
                "format": "bibtex",
                "bibtex": "@article{aa,\n title={A only},\n doi={10.a/1}\n}\n",
            },
            user_root=root_a,
        )
    )
    a_papers = _json.loads(
        views.library_list(_req("/api/library", user_root=root_a)).content
    )["papers"]
    a_exp = views.library_export(
        _req("/api/library/export?format=bibtex", user_root=root_a)
    ).content.decode()
    b_papers = _json.loads(
        views.library_list(_req("/api/library", user_root=root_b)).content
    )["papers"]
    b_exp = views.library_export(
        _req("/api/library/export?format=bibtex", user_root=root_b)
    ).content.decode()
    # Assert -- user A's paper is invisible to user B (list + export isolation).
    a_has = any(p["title"] == "A only" for p in a_papers)
    b_has = any(p["title"] == "A only" for p in b_papers)
    assert (
        a_root != b_root
        and a_root.name == "user_a"
        and b_root.name == "user_b"
        and a_has
        and not b_has
        and "A only" in a_exp
        and "A only" not in b_exp
    ), (a_root, b_root, a_papers, b_papers)


def test_assert_safe_library_id_rejects_unsafe_components():
    # Arrange
    bad = ["../escape", "a/b", "a\\b", "a\x00b", "..", ".", ""]

    def _rejects(x):
        try:
            views._assert_safe_library_id(x)
            return False
        except ValueError:
            return True

    # Act
    rejected = [x for x in bad if _rejects(x)]
    accepted = views._assert_safe_library_id("AB12CD34")
    # Assert
    assert rejected == bad and accepted == "AB12CD34"


def test_library_import_view_is_not_csrf_exempt():
    # Arrange
    # Act
    exempt = getattr(views.library_import, "csrf_exempt", False)
    # Assert -- the view must NOT opt out of CSRF (that would weaken the
    # mounted route); protection comes from the host's CsrfViewMiddleware.
    assert exempt is False


def test_library_import_is_csrf_protected_but_token_path_works(tmp_path):
    # Arrange
    # Model the mounted Hub: add CsrfViewMiddleware (the standalone settings
    # carry none, so a token-less POST would otherwise pass) and use a Client
    # that enforces CSRF. Render the index to obtain the csrftoken cookie --
    # the {% csrf_token %} tag in scholar.html now pulls it, which is exactly
    # the value the Library Import JS will send back as X-CSRFToken.
    from django.conf import settings as _s
    from django.test import Client

    mw = list(_s.MIDDLEWARE)
    if "django.middleware.csrf.CsrfViewMiddleware" not in mw:
        if "django.middleware.security.SecurityMiddleware" in mw:
            mw.insert(
                mw.index("django.middleware.security.SecurityMiddleware") + 1,
                "django.middleware.csrf.CsrfViewMiddleware",
            )
        else:
            mw.insert(0, "django.middleware.csrf.CsrfViewMiddleware")

    with _library_env(tmp_path / "user"), override_settings(MIDDLEWARE=mw):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.get("/")  # index renders {% csrf_token %} -> sets cookie
        cookie = csrf_client.cookies.get("csrftoken")
        token = cookie.value if cookie else ""
        bibtex = "@article{c,\n title={CSRF Test},\n doi={10.5/csrf}\n}\n"
        # Act
        no_token = csrf_client.post(
            "/api/library/import", {"format": "bibtex", "bibtex": bibtex}
        )
        with_token = csrf_client.post(
            "/api/library/import",
            {"format": "bibtex", "bibtex": bibtex},
            HTTP_X_CSRFTOKEN=token,
        )
    # Assert -- cookie set, token-less POST rejected (CSRF intact), token POST
    # succeeds and imports the paper.
    assert (
        bool(cookie)
        and no_token.status_code == 403
        and with_token.status_code == 200
        and _json.loads(with_token.content)["imported"] == 1
    ), (no_token.status_code, with_token.status_code, with_token.content)


# --- #163 live regression: is_anonymous is a BOOL on a real Django user -------
#
# The merged #163 _library_root_for did `getattr(user, 'is_anonymous',
# lambda: True)()` -- CALLING is_anonymous. On a real Django user model that is
# a bool PROPERTY, so every authenticated /v2/ user raised
# TypeError: 'bool' object is not callable -> 500 on all three library
# endpoints. The earlier isolation test masked this by mocking
# `is_anonymous = lambda: False` (callable) AND binding seam-1, so seam-2 never
# ran against a genuine user. This test exercises seam-2 (authenticated user,
# NO request.scholar_library_root) with a real-shape user (bool is_anonymous)
# so the class of defect is caught in CI.
# ---------------------------------------------------------------------------


def test_library_root_for_authenticated_user_with_bool_is_anonymous(tmp_path):
    # Arrange
    # A real-shape user: is_anonymous is a plain bool (AbstractBaseUser),
    # is_authenticated True, NO callable. Seam-2: no scholar_library_root set.
    class _RealUser:
        username = "alice"
        is_authenticated = True
        is_anonymous = False

    rf = RequestFactory()
    req = rf.get("/api/library")
    req.user = _RealUser()
    # Act
    with _library_env(tmp_path):
        root = views._library_root_for(req)
        home = views._library_root()
    # Assert: seam-2 must produce a per-user mounted root (named after the
    # user), not the standalone home.
    assert root != home and root.name == _RealUser.username


def test_library_root_for_anonymous_user_uses_standalone(tmp_path):
    # Arrange
    # Anonymous user (bool is_anonymous True) must fall through to the
    # standalone home library, not the mounted per-user root.
    class _Anon:
        username = None
        is_authenticated = False
        is_anonymous = True

    rf = RequestFactory()
    req = rf.get("/api/library")
    req.user = _Anon()
    # Act
    with _library_env(tmp_path):
        root = views._library_root_for(req)
        home = views._library_root()
    # Assert: anonymous user falls through to the standalone home library
    # (same root the env override defines), not a per-user mounted root.
    assert root == home


# --- UI226: scholar surface tokens must follow the light/dark theme ----------
#
# The six --bg-* / --accent-hover / --edge-color surfaces are scholar-owned but
# MUST be theme-aware: pinned to dark literals in :root alone, they render
# dark-on-dark in light mode (the approved dark screenshot was fine; the light
# one was broken). theme.css flips its own tokens via [data-theme="dark"], so
# scholar mirrors that: light values in :root, dark values under
# [data-theme="dark"]. These guards pin both states so the regression cannot
# return silently.
# ---------------------------------------------------------------------------


def test_base_css_declares_light_surfaces_in_root():
    # Arrange
    base = (COMPASS_CSS_DIR / "_base.css").read_text()
    # Act
    has_root_block = ":root {" in base
    light_bg_primary = "--bg-primary: #f5f4f2" in base  # shell light surface
    # Assert -- :root (the light default) carries light, not dark, surfaces.
    assert has_root_block and light_bg_primary


def test_base_css_declares_dark_surfaces_under_data_theme_dark():
    # Arrange
    base = (COMPASS_CSS_DIR / "_base.css").read_text()
    # Act
    has_dark_block = '[data-theme="dark"] {' in base
    dark_bg_primary = "--bg-primary: #0d0d0d" in base  # scholar's original dark
    # Assert -- a [data-theme="dark"] override restores the approved dark
    # surfaces, so dark mode is unchanged while light mode is fixed.
    assert has_dark_block and dark_bg_primary


def test_base_css_light_and_dark_surfaces_differ():
    # Arrange
    base = (COMPASS_CSS_DIR / "_base.css").read_text()
    # Act
    # Both a light and a dark value for --bg-primary must be present, and they
    # must be different tokens (a single pinned value is the original bug).
    has_light = "--bg-primary: #f5f4f2" in base
    has_dark = "--bg-primary: #0d0d0d" in base
    # Assert
    assert has_light and has_dark


# --- PWA: the standalone app must be installable -----------------------------
#
# No shared-shell change: every leaf declares its own name/icons, so Scholar's
# own template + static carries the manifest, theme-color, and iOS icon. A
# service worker is deliberately omitted (stateless app; offline caching is a
# separate product decision).
# ---------------------------------------------------------------------------

COMPASS_PWA_DIR = Path(views.__file__).parent / "static" / "scholar" / "pwa"


def test_pwa_manifest_present_and_valid():
    # Arrange
    manifest_path = COMPASS_PWA_DIR / "manifest.json"
    # Act -- parse the manifest; the single assertion below checks every field
    # Chrome's installability requires in one semantically-precise expression
    # (STX-TQ007: one assertion per test).
    exists = manifest_path.exists()
    data = _json.loads(manifest_path.read_text()) if exists else {}
    icons = data.get("icons") or []
    has_192 = any("192" in (i.get("sizes") or "") for i in icons)
    has_512 = any("512" in (i.get("sizes") or "") for i in icons)
    # Assert -- present, and every installability field is correct.
    assert (
        exists
        and data.get("name")
        and data.get("short_name")
        and data.get("start_url")
        and data.get("scope")
        and data.get("display") in ("standalone", "fullscreen", "minimal-ui")
        and has_192
        and has_512
    )


def test_pwa_manifest_icons_exist_on_disk():
    # Arrange
    manifest = _json.loads((COMPASS_PWA_DIR / "manifest.json").read_text())
    # Act -- every icon src named in the manifest must exist on disk, plus the
    # iOS apple-touch-icon; one combined assertion (STX-TQ007).
    missing = [
        i["src"]
        for i in manifest.get("icons", [])
        if not (COMPASS_PWA_DIR / i["src"]).exists()
    ]
    apple_ok = (COMPASS_PWA_DIR / "apple-touch-icon.png").exists()
    # Assert -- no missing manifest icons AND the apple-touch-icon is present.
    assert not missing and apple_ok


def test_template_declares_pwa_head_meta():
    # Arrange
    body = _compass_index_body()
    # Act
    has_manifest_link = 'rel="manifest"' in body and "scholar/pwa/manifest.json" in body
    has_theme_color = 'name="theme-color"' in body
    has_apple_icon = 'rel="apple-touch-icon"' in body and "apple-touch-icon.png" in body
    # Assert
    assert has_manifest_link and has_theme_color and has_apple_icon


# --- i18n (operator directive 2026-09-14): EN default + full JA translation ---
#
# Contract: EN default, full JA, no mixed EN/JA on a page. The whole page
# flips via LocaleMiddleware; these tests render the main page in each
# language and assert the JA render is a genuine translation (not byte-
# identical to EN, not an English leak) and that every msgid in the catalog
# has a non-empty, non-source JA msgstr (no untranslated labels).
# ---------------------------------------------------------------------------


def _render_index_in(lang: str) -> str:
    from django.utils import translation

    translation.activate(lang)
    body = _compass_index_body()
    translation.activate("en")
    return body


def test_main_page_renders_in_english_by_default():
    # Arrange
    # Act
    en = _render_index_in("en")
    # Assert -- the EN default carries the English header and the i18n JS dict.
    assert "Scholar" in en and "SCHOLAR_I18N" in en


def _i18n_script_body(page: str) -> str:
    # A real HTML parser: the template's own HTML comment also mentions the tag.
    from html.parser import HTMLParser

    class ScriptBodyReader(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.inside = False
            self.body = None

        def handle_starttag(self, tag, attrs):
            self.inside = tag == "script" and ("id", "SCHOLAR_I18N") in attrs

        def handle_endtag(self, tag):
            self.inside = False

        def handle_data(self, data):
            if self.inside:
                self.body = data

    reader = ScriptBodyReader()
    reader.feed(page)
    return reader.body


def test_i18n_script_body_is_not_html_escaped():
    # Regression (site-audit D1): &quot; broke JSON.parse on every Search/Library render.
    # Arrange
    page = _render_index_in("en")
    # Act
    body = _i18n_script_body(page)
    # Assert
    assert "&quot;" not in body


def test_i18n_script_body_parses_as_the_js_string_dict():
    # Arrange
    page = _render_index_in("en")
    # Act
    parsed = json.loads(_i18n_script_body(page))
    # Assert
    assert parsed == views._js_i18n_dict()


def test_i18n_script_body_parses_in_japanese():
    # Arrange
    page = _render_index_in("ja")
    # Act
    parsed = json.loads(_i18n_script_body(page))
    # Assert
    assert parsed["Untitled"] != "Untitled"


def test_main_page_ja_render_is_not_byte_identical_to_en():
    # Arrange
    # Act
    en = _render_index_in("en")
    ja = _render_index_in("ja")
    # Assert -- the hub's measured defect was byte-identity; a real
    # translation changes the output.
    assert en != ja


def test_main_page_ja_render_has_no_untranslated_labels():
    # Arrange
    # Act
    ja = _render_index_in("ja")
    # Assert -- the EN source of a header label is absent (replaced by JA) and
    # the JA catalog produced Japanese text on the page. Operator 2026-10-23
    # deleted the shared Service Status expander, so the probe label is the
    # Graph tab's own backend-status label (per-tab status, no duplication).
    assert "Citation Graph" not in ja and "引用グラフ" in ja


def test_ja_catalog_translates_every_msgid():
    # Arrange
    # The catalog lives at the APP path's locale dir (src/scitex_scholar/_django/
    # locale/...), which is where Django discovers it for every installed app —
    # hub AND standalone, no LOCALE_PATHS. views.__file__ is _django/views.py,
    # so Path(...).parent is the _django app dir.
    app_locale = Path(views.__file__).parent / "locale" / "ja" / "LC_MESSAGES"
    po_path = app_locale / "django.po"
    mo_path = app_locale / "django.mo"
    # Proper nouns / format labels that stay in Latin in Japanese UI (translating
    # them would be wrong, not a missed translation).
    proper_nouns = {
        "Scholar",
        "SciTeX Scholar",
        "DOI",
        "CrossRef API",
        "BibTeX (.bib)",
        "RIS (.ris)",
        "EndNote (.enw)",
        "CSV (.csv)",
        "Zotero",
        "Connected Papers",
    }
    # Act
    po = po_path.read_text(encoding="utf-8")
    pairs = re.findall(
        r'^msgid "((?:[^"\\]|\\.)*)"\nmsgstr "((?:[^"\\]|\\.)*)"', po, re.M
    )
    untranslated = [
        (i, m)
        for i, m in pairs
        if i != "" and i not in proper_nouns and (m == "" or m == i)
    ]
    # Assert -- at least one msgid (the Details strip title, known JA) and zero
    # untranslated (proper nouns excluded by the explicit list above).
    assert any("詳細" in m for _, m in pairs) and not untranslated


def test_ja_compiled_mo_exists_at_app_locale_path():
    # Arrange
    # The hub mounts ScholarEditorConfig (app path .../_django) and Django only
    # discovers <app path>/locale — so the COMPILED catalog must exist there,
    # not one level up. Without the .mo the page silently renders EN on the
    # mount (the defect hub measured: gettext("Search databases") -> unchanged).
    mo_path = (
        Path(views.__file__).parent / "locale" / "ja" / "LC_MESSAGES" / "django.mo"
    )
    # Act
    exists = mo_path.exists()
    size_ok = exists and mo_path.stat().st_size > 0
    # Assert
    assert size_ok


# --- first leaf-migration slice: canonical app header + project picker -------

_PROJECT_SELECTOR_CSS = (
    Path(scitex_sdk.ui.__file__).parent
    / "static"
    / "scitex_sdk"
    / "ui"
    / "css"
    / "app"
    / "project-selector.css"
)


@contextlib.contextmanager
def _project_root_env(root: Path):
    old = os.environ.get("SCITEX_SCHOLAR_PROJECTS_DIR")
    os.environ["SCITEX_SCHOLAR_PROJECTS_DIR"] = str(root)
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("SCITEX_SCHOLAR_PROJECTS_DIR", None)
        else:
            os.environ["SCITEX_SCHOLAR_PROJECTS_DIR"] = old


def test_standalone_uses_scitex_sdk_local_project_provider(tmp_path):
    # Arrange
    request = RequestFactory().get("/")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        provider = views._project_provider(request)
    # Assert -- still scitex-sdk's provider (Scholar adds only the reserved-dir
    # filter below); the picker's id/state contract stays scitex-sdk's.
    assert isinstance(provider, LocalProjectProvider)


def test_standalone_project_endpoint_lists_local_projects(tmp_path):
    # Arrange
    (tmp_path / "Alpha").mkdir()
    (tmp_path / "Beta").mkdir()
    request = RequestFactory().get("/api/projects")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert
    assert [project["id"] for project in payload["projects"]] == ["Alpha", "Beta"]


def test_standalone_provider_hides_reserved_library_dirs_from_the_picker(tmp_path):
    # Arrange -- the real library root: the deduplicated store and the PDF
    # staging area live beside the projects, and neither is selectable.
    for name in ("MASTER", "MASTER_quarantine", "downloads", "Alpha"):
        (tmp_path / name).mkdir()
    request = RequestFactory().get("/api/projects")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert -- MASTER exposed as a project was the review defect.
    assert [project["id"] for project in payload["projects"]] == ["Alpha"]


def test_standalone_provider_reserved_filter_is_case_insensitive(tmp_path):
    # Arrange -- a case-insensitive filesystem cannot host both "MASTER" and
    # "master"; either spelling is the same internal store.
    (tmp_path / "master").mkdir()
    (tmp_path / "Alpha").mkdir()
    request = RequestFactory().get("/api/projects")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert
    assert [project["id"] for project in payload["projects"]] == ["Alpha"]


def test_standalone_provider_hides_symlinked_entries(tmp_path):
    # Arrange -- a project's paper symlinks point INTO MASTER; a symlinked
    # directory at the root is storage plumbing, not a project (the same rule
    # storage._project_reconcile applies when it enumerates projects).
    (tmp_path / "MASTER" / "AECB5227").mkdir(parents=True)
    (tmp_path / "Alpha").mkdir()
    (tmp_path / "not-a-project").symlink_to(tmp_path / "MASTER")
    request = RequestFactory().get("/api/projects")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert
    assert [project["id"] for project in payload["projects"]] == ["Alpha"]


def test_scoped_view_standalone_get_keeps_legacy_keys(tmp_path):
    # Arrange -- SDK 0.3.16 scoped view on an unscoped local provider must
    # answer the legacy byte-compatible shape (PR #90 host adoption).
    (tmp_path / "Alpha").mkdir()
    request = RequestFactory().get("/api/projects")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert
    assert set(payload) == {"projects", "current", "allow_user_scope"}


def test_scoped_view_standalone_get_disallows_user_scope(tmp_path):
    # Arrange -- the standalone local provider offers no tagged scope.
    (tmp_path / "Alpha").mkdir()
    request = RequestFactory().get("/api/projects")
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert
    assert payload["allow_user_scope"] is False


def test_scoped_view_legacy_post_id_still_remembers(tmp_path):
    # Arrange -- legacy POST {id} keeps working under the scoped view.
    (tmp_path / "Alpha").mkdir()
    request = RequestFactory().post(
        "/api/projects",
        data=json.dumps({"id": "Alpha"}),
        content_type="application/json",
    )
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        response = views.project_scope(request)
    # Assert
    assert (response.status_code, json.loads(response.content)) == (
        200,
        {"current": "Alpha"},
    )


def test_scoped_view_tagged_user_scope_refused_standalone(tmp_path):
    # Arrange -- an unscoped provider must refuse the tagged All selection.
    (tmp_path / "Alpha").mkdir()
    request = RequestFactory().post(
        "/api/projects",
        data=json.dumps({"scope": "user", "id": None}),
        content_type="application/json",
    )
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        response = views.project_scope(request)
    # Assert
    assert response.status_code == 403


def test_local_provider_keeps_user_scope_available(tmp_path):
    # Arrange -- Scholar never disables All; the hook stays dormant
    # standalone and the host provider owns it when mounted.
    # Act
    with _project_root_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        reason = views.ScholarLocalProjectProvider(tmp_path).user_scope_disabled_reason(
            RequestFactory().get("/api/projects")
        )
    # Assert
    assert reason is None


@contextlib.contextmanager
def _scitex_dir_env(root: Path):
    """Point SCITEX_DIR at a temp root and clear the Scholar overrides.

    The sanctioned env-var yield pattern (not monkeypatch): PA-306 forbids
    patching, and this is the documented replacement for environment state.
    """
    keys = (
        "SCITEX_DIR",
        "SCITEX_SCHOLAR_PROJECTS_DIR",
        "SCITEX_SCHOLAR_LIBRARY_ROOT",
    )
    previous = {key: os.environ.get(key) for key in keys}
    os.environ["SCITEX_DIR"] = str(root)
    for key in keys[1:]:
        os.environ.pop(key, None)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_default_storage_root_is_the_filtered_root(tmp_path):
    # Arrange -- no env overrides at all: the standalone root is the library
    # root derived from SCITEX_DIR, and the filter must apply THERE too (the
    # defect was measured on the default root, not on a test seam).
    library = tmp_path / "scholar" / "library"
    (library / "MASTER").mkdir(parents=True)
    (library / "Alpha").mkdir()
    request = RequestFactory().get("/api/projects")
    # Act
    with _scitex_dir_env(tmp_path), override_settings(SCITEX_PROJECT_PROVIDER=""):
        payload = json.loads(views.project_scope(request).content)
    # Assert
    assert [project["id"] for project in payload["projects"]] == ["Alpha"]


def test_reserved_picker_filter_uses_the_storage_contract_set():
    # Arrange -- one reserved-name list, not two: the picker filter and the
    # library reconciler must not be able to disagree.
    from scitex_scholar.storage._project_reconcile import RESERVED_LIBRARY_DIRS

    source = (Path(views.__file__)).read_text()
    # Act
    used = "RESERVED_LIBRARY_DIRS" in source
    # Assert
    assert used and {"MASTER", "MASTER_quarantine", "downloads"} <= set(
        RESERVED_LIBRARY_DIRS
    )


@pytest.fixture(params=["", "?project=Alpha"], ids=["default", "explicit-project"])
def _rendered_user_scope_header(request, tmp_path):
    # Arrange -- Scholar is user-scoped. The genuine shared picker still renders
    # once when the same header is explicitly rendered for project scope.
    (tmp_path / "Alpha").mkdir()
    manifest = json.loads((Path(views.__file__).parent / "manifest.json").read_text())
    http_request = RequestFactory().get(f"/{request.param}")
    settings_override = override_settings(
        SCITEX_PROJECT_PROVIDER="", SCITEX_PROJECT_PROVIDER_URL="/api/projects"
    )
    # Act
    with _project_root_env(tmp_path), settings_override:
        response = views.index(http_request)
        html = response.content.decode()
        project_html = render_to_string(
            "scholar/scholar.html",
            {
                "app_scope": "project",
                "current_project": "Alpha",
                "current_scope": "project",
            },
            request=http_request,
        )
    return {
        "response": response,
        "manifest": manifest,
        "html": html,
        "project_html": project_html,
    }


def test_index_user_scope_returns_200(_rendered_user_scope_header):
    # Arrange
    # The fixture supplies the response from a genuine index request.
    # Act
    # Read that response's status.
    # Assert
    assert _rendered_user_scope_header["response"].status_code == 200


def test_index_user_scope_agrees_with_manifest(_rendered_user_scope_header):
    # Arrange
    # The fixture supplies the owning manifest and genuine rendered index.
    # Act
    # Read the manifest's declared scope.
    # Assert
    assert _rendered_user_scope_header["manifest"]["scope"] == "user"


def test_index_user_scope_keeps_canonical_identity(_rendered_user_scope_header):
    # Arrange — the app row is the shared primitive mount, not hand-rolled markup.
    # Act
    html = _rendered_user_scope_header["html"]
    # Assert
    assert html.count("<div data-stx-app-header") == 1


def test_index_user_scope_keeps_canonical_picker_slot(_rendered_user_scope_header):
    # Arrange — the slot is created client-side by the primitive; the server
    # contract is the picker partial feeding it.
    # Act
    html = _rendered_user_scope_header["html"]
    source = (
        Path(views.__file__).parent / "templates" / "scholar" / "workspace_content.html"
    ).read_text()
    # Assert
    assert "_project_picker.html" in source


def test_index_user_scope_carries_picker_with_user_scope(_rendered_user_scope_header):
    # Arrange
    # Operator 2026-10-23: user scope opts into the header picker, so the
    # user-level index carries exactly one picker with the explicit user
    # state (the "No project selected" choice), not a suppressed slot.
    # Act
    # Read the actual index markup supplied by the fixture.
    # Assert
    html = _rendered_user_scope_header["html"]
    # The default param selects nothing (explicit user scope); the
    # explicit-project param resolves Alpha (explicit project scope).
    # Either way the picker is present exactly once with an explicit state.
    assert (html.count("data-stx-project-picker"), "data-current-scope=" in html) == (
        1,
        True,
    )


def test_project_header_renders_one_picker(_rendered_user_scope_header):
    # Arrange
    # Positive control: the same template consumes the declared project scope.
    # Act
    project_html = _rendered_user_scope_header["project_html"]
    # Assert
    assert project_html.count("data-stx-project-picker") == 1


@pytest.fixture
def _rendered_project_query_header(tmp_path):
    # Arrange -- preserve the shared primitive's navigation assertion as a
    # project-scope control, rather than requiring a picker on Scholar's index.
    (tmp_path / "Alpha").mkdir()
    request = RequestFactory().get("/?project=Alpha")
    settings_override = override_settings(
        SCITEX_PROJECT_PROVIDER="", SCITEX_PROJECT_PROVIDER_URL="/api/projects"
    )
    # Act
    with _project_root_env(tmp_path), settings_override:
        html = views.index(request).content.decode()
        project_html = render_to_string(
            "scholar/scholar.html",
            {
                "app_scope": "project",
                "current_project": "Alpha",
                "current_scope": "project",
            },
            request=request,
        )
    return {"html": html, "project_html": project_html}


def test_user_index_picker_carries_resolved_project_navigation(
    _rendered_project_query_header,
):
    # Arrange
    # Operator 2026-10-23: the header picker is the scope indicator, so a
    # resolved ?project= selection surfaces its navigation contract on the
    # user-level index (the picker shows the project; it does not imply a
    # project-scoped page).
    # Act
    html = _rendered_project_query_header["html"]
    # Assert
    assert 'data-current="Alpha" data-navigate="?project={id}"' in html


def test_project_header_keeps_project_navigation(_rendered_project_query_header):
    # Arrange
    # Act
    project_html = _rendered_project_query_header["project_html"]
    # Assert
    assert 'data-current="Alpha" data-navigate="?project={id}"' in project_html


@pytest.fixture
def _rendered_host_scope_header(tmp_path):
    # Arrange -- the host URL remains authoritative whenever the shared
    # project-scoped header is rendered; user scope does not render that picker.
    request = RequestFactory().get("/")
    settings_override = override_settings(
        SCITEX_PROJECT_PROVIDER="",
        SCITEX_PROJECT_PROVIDER_URL="/host/api/project-scope/",
    )
    # Act
    with _project_root_env(tmp_path), settings_override:
        html = views.index(request).content.decode()
        project_html = render_to_string(
            "scholar/scholar.html",
            {"app_scope": "project", "current_scope": "project"},
            request=request,
        )
    return {"html": html, "project_html": project_html}


def test_user_index_picker_uses_host_provider_url(_rendered_host_scope_header):
    # Arrange
    # Operator 2026-10-23: user scope opts into the header picker, so the
    # user-level index carries it against the host URL when the host
    # registers a provider (the picker lists host projects; the leaf holds
    # no Hub model or authorization logic).
    # Act
    html = _rendered_host_scope_header["html"]
    # Assert
    assert 'data-provider-url="/host/api/project-scope/"' in html


def test_project_header_keeps_host_provider_url(_rendered_host_scope_header):
    # Arrange
    # Act
    project_html = _rendered_host_scope_header["project_html"]
    # Assert
    assert 'data-provider-url="/host/api/project-scope/"' in project_html


def test_header_source_places_picker_after_identity_before_content():
    # Arrange
    source = _scholar_template_source(TEMPLATE)
    # Act
    positions = [
        source.index("data-stx-app-header"),
        source.index("_project_picker.html"),
        source.index('class="app-container"'),
    ]
    # Assert
    assert positions == sorted(positions)


def test_manifest_declares_user_scope():
    # Arrange
    manifest_path = Path(views.__file__).parent / "manifest.json"
    # Act
    manifest = json.loads(manifest_path.read_text())
    # Assert
    assert manifest["scope"] == "user"


@pytest.fixture(
    params=[("", None), ("?project=Alpha", "Alpha")],
    ids=["default", "explicit-project"],
)
def _user_scope_library_outcomes(request, tmp_path):
    # Arrange -- real unsaved Django users and genuine temporary primary files.
    # Explicit project selection retains its provider behavior but cannot
    # redirect either user's request-bound library root.
    from django.conf import settings

    project_query, expected_current = request.param
    installed_apps = [*settings.INSTALLED_APPS, "django.contrib.auth"]
    projects = tmp_path / "projects"
    (projects / "Alpha").mkdir(parents=True)
    root_a = tmp_path / "alice"
    root_b = tmp_path / "bob"
    _seed_library(root_a, doi="10.9/alice", title="Alice's paper")
    _seed_library(root_b, doi="10.9/bob", title="Bob's paper")
    # Each user filed their paper under Alpha, so the explicit-project
    # listing (which shows only filed papers, issue #312) still proves
    # each user is served from their own bound root.
    for root in (root_a, root_b):
        (root / "Alpha").mkdir()
        (root / "Alpha" / "PID1").symlink_to("../MASTER/PID1")
    settings_override = override_settings(
        INSTALLED_APPS=installed_apps,
        SCITEX_PROJECT_PROVIDER="",
        SCITEX_PROJECT_PROVIDER_URL="/api/projects",
    )
    with _project_root_env(projects), settings_override:
        from django.contrib.auth import get_user_model

        alice = get_user_model()(username="alice")
        bob = get_user_model()(username="bob")
        results = []
        # Act
        for user, root in ((alice, root_a), (bob, root_b)):
            index_request = RequestFactory().get(f"/{project_query}")
            index_request.user = user
            index_request.scholar_library_root = root
            library_request = RequestFactory().get(f"/api/library{project_query}")
            library_request.user = user
            library_request.scholar_library_root = root
            response = views.index(index_request)
            results.append(
                {
                    "status": response.status_code,
                    "html": response.content.decode(),
                    "root": views._library_root_for(index_request),
                    "library": json.loads(views.library_list(library_request).content),
                }
            )
        project_payload = json.loads(
            views.project_scope(RequestFactory().get("/api/projects")).content
        )
    return {
        "results": results,
        "root_a": root_a,
        "root_b": root_b,
        "project_payload": project_payload,
        "expected_current": expected_current,
    }


def test_user_index_keeps_request_bound_library_roots(_user_scope_library_outcomes):
    # Arrange
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert
    assert [result["root"] for result in results] == [
        _user_scope_library_outcomes["root_a"].resolve(),
        _user_scope_library_outcomes["root_b"].resolve(),
    ]


def test_user_index_hides_reported_library_roots(_user_scope_library_outcomes):
    # Arrange — server-side scoping still holds (bound roots differ; pinned
    # by test_user_index_keeps_request_bound_library_roots above); the
    # PAYLOAD must not carry the filesystem path (see
    # test_library_list_hides_server_filesystem_path).
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert
    assert all("library_root" not in result["library"] for result in results)


def test_user_index_keeps_library_papers_isolated(_user_scope_library_outcomes):
    # Arrange
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert
    assert [result["library"]["papers"][0]["doi"] for result in results] == [
        "10.9/alice",
        "10.9/bob",
    ]


def test_library_list_hides_server_filesystem_path(_user_scope_library_outcomes):
    # Arrange — each bound user gets a payload carrying THEIR OWN papers.
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert — no payload discloses the server-side library root (a mounted
    # hub path names the service account + jail layout; the client never
    # needs it — paper rows carry paper_id/doi/title already).
    for result in results:
        assert "library_root" not in result["library"]


def test_user_index_keeps_accessible_project_listing(_user_scope_library_outcomes):
    # Arrange
    # Act
    project_payload = _user_scope_library_outcomes["project_payload"]
    # Assert
    assert [project["id"] for project in project_payload["projects"]] == ["Alpha"]


def test_user_index_keeps_explicit_project_resolution(_user_scope_library_outcomes):
    # Arrange
    # Act
    project_payload = _user_scope_library_outcomes["project_payload"]
    # Assert
    assert (
        project_payload["current"] == _user_scope_library_outcomes["expected_current"]
    )


def test_user_index_returns_200_for_each_bound_user(_user_scope_library_outcomes):
    # Arrange
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert
    assert all(result["status"] == 200 for result in results)


def test_user_index_carries_picker_for_each_bound_user(_user_scope_library_outcomes):
    # Arrange
    # Operator 2026-10-23: every bound user gets the header picker (user
    # scope opts in); the picker lists their projects, the roots stay
    # request-bound (pinned by test_user_index_keeps_request_bound...).
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert
    assert all(
        result["html"].count("data-stx-project-picker") == 1 for result in results
    )


def test_user_index_lists_one_paper_for_each_bound_user(_user_scope_library_outcomes):
    # Arrange
    # Act
    results = _user_scope_library_outcomes["results"]
    # Assert
    assert all(result["library"]["count"] == 1 for result in results)


def test_all_extra_requires_header_slot_capable_scitex_sdk():
    # Arrange — per-feature extras are retired (PS-225): the GUI/server
    # stack comes from its canonical SDK owner in `[all]`.
    repo_root = next(
        p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file()
    )
    # Act
    requirements = tomllib.loads((repo_root / "pyproject.toml").read_text())["project"][
        "optional-dependencies"
    ]["all"]
    # Assert
    assert (
        "scitex-sdk>=0.5.34" in requirements,
        any(r.startswith(("scitex-app", "scitex-ui")) for r in requirements),
    ) == (True, False)


def test_390px_header_wraps_picker_without_horizontal_overflow():
    # Arrange
    # The SHARED sheet owns the phone behaviour now (operator header mandate
    # 2026-10-17): read what the browser reads, resolved off the installed
    # SDK exactly as the template's {% static %} link does.
    from scitex_sdk import ui

    shared = (
        Path(ui.__file__).parent
        / "static"
        / "scitex_sdk"
        / "ui"
        / "css"
        / "app"
        / "app-header.css"
    ).read_text()
    # Act — the phone rule that keeps the picker on screen (the slot's own
    # geometry is the picker primitive's contract, pinned elsewhere). Two SDK
    # layouts satisfy it: up to 0.5.x the header WRAPS (picker on its own
    # row); from scitex-sdk 0.5.22 it stays ONE row (`nowrap`) with the
    # title capped so it cannot crowd the picker out.
    mobile = shared.split("@media (max-width: 600px)", 1)[1]
    wraps = re.search(r"\.stx-app-header\s*\{[^}]*flex-wrap:\s*wrap", mobile)
    one_row = re.search(
        r"\.stx-app-header\s*\{[^}]*flex-wrap:\s*nowrap", mobile
    ) and re.search(r"\.stx-app-header__title\s*\{[^}]*max-width:", mobile)
    # Assert
    assert bool(wraps or one_row)


def test_shared_desktop_slot_pins_picker_left_before_actions():
    # Arrange
    css = _PROJECT_SELECTOR_CSS.read_text()
    # Act
    slot = re.search(
        r"\.stx-app-header__slot--project-selector\s*\{[^}]*order:\s*1[^}]*margin-left:\s*0[^}]*margin-right:\s*auto",
        css,
    )
    # Assert
    assert slot is not None


def test_shared_picker_has_44px_390px_touch_target():
    # Arrange
    css = _PROJECT_SELECTOR_CSS.read_text()
    # Act
    mobile = css.split("@media (max-width: 600px), (pointer: coarse)", 1)[1]
    target = re.search(
        r"\.stx-app-project-selector__trigger[^}]*height:\s*44px", mobile
    )
    # Assert
    assert target is not None


# --- Library empty / filtered states (review blocker 2) ----------------------
#
# The previous coverage asserted the strings existed in library.js -- which
# says nothing about whether the ACTIONS they name exist, whether the filtered
# state is reachable, or whether the strings are translatable. These tests
# assert the rendered contract instead.

_JS_DIR = Path(views.__file__).parent / "static" / "scholar" / "js"


def _library_js() -> str:
    return (_JS_DIR / "library.js").read_text()


def _library_panel_html() -> str:
    """The Library tab's rendered markup (the filter box must be IN the panel)."""
    page = views.index(RequestFactory().get("/")).content.decode()
    return page.split('id="tab-library"', 1)[1].split('id="tab-graph"', 1)[0]


def test_library_empty_state_names_no_action_that_does_not_exist():
    # Arrange -- "save a paper from Search" was the review's example: Search
    # has no save action and /api/search has no save endpoint, so the copy
    # promised something the user could not do.
    script = _library_js()
    # Act
    claims_removed = "save a paper from Search" not in script
    promises_import = "Import a BibTeX file" in script
    # Assert
    assert claims_removed and promises_import


def test_library_empty_state_actions_are_real_controls():
    # Arrange -- each action the empty state renders must hit a control or
    # endpoint that exists: Import -> the Details strip's library-section
    # import button (operator 2026-10-22: library ops live in the Details
    # space; POST /api/library/import), Clear -> the filter input beside
    # the list, which stays in the Library tab's main area.
    script = _library_js()
    panel = _library_panel_html()
    page = views.index(RequestFactory().get("/")).content.decode()
    strip_library = page.split(
        '<div class="sidebar-section hidden" data-library-hint>', 1
    )[1].split(
        '<div class="sidebar-section graph-controls-hint hidden" data-graph-hint>', 1
    )[0]
    # Act
    imports_existing_button = (
        'document.getElementById("libraryImportBtn")' in script
        and 'id="libraryImportBtn"' in strip_library
    )
    clears_existing_filter = (
        'document.getElementById("libraryFilter")' in script
        and 'id="libraryFilter"' in panel
    )
    # Assert
    assert imports_existing_button and clears_existing_filter


def test_library_filter_control_is_rendered_in_the_library_panel():
    # Arrange -- without a filter control the filtered-empty branch is dead
    # code no user can reach, which is what the review measured.
    panel = _library_panel_html()
    # Act
    has_input = 'id="libraryFilter"' in panel
    has_clear = 'id="libraryFilterClear"' in panel
    # Assert
    assert has_input and has_clear and "Clear filters" in panel


def test_library_list_reports_unfiltered_state(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="P1", title="First Paper")
        _seed_library(tmp_path, paper_id="P2", doi="10.1/other", title="Second Paper")
        # Act
        data = _json.loads(
            views.library_list(RequestFactory().get("/api/library")).content
        )
        # Assert -- an unfiltered list is the whole library.
        assert data["count"] == 2 and data["total"] == 2 and data["filtered"] is False


def test_library_list_filter_narrows_rows_and_says_so(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="P1", title="Hippocampal Ripples")
        _seed_library(
            tmp_path, paper_id="P2", doi="10.1/other", title="Unrelated Topic"
        )
        # Act -- what the filter box sends.
        data = _json.loads(
            views.library_list(
                RequestFactory().get("/api/library", {"q": "hippocampal"})
            ).content
        )
        # Assert -- narrowed rows, and the client is TOLD it is a filtered view
        # via the flag; the raw filter value is never echoed back (the
        # client already holds it in its own input box).
        assert (
            [p["title"] for p in data["papers"]] == ["Hippocampal Ripples"]
            and data["count"] == 1
            and data["total"] == 2
            and data["filtered"] is True
            and "query" not in data
        )


def test_library_list_success_does_not_echo_q_param(tmp_path):
    # Arrange -- the filter value is caller input: the success body must
    # carry server-computed result only (papers/count/total + the
    # filtered flag), never the raw q back whole. The client already
    # holds the filter text in its own input box; zero JS/template
    # consumers read a `query` key on this payload (grep-verified).
    marker = "hippocampal-marker-xyz"
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="P1", title="Hippocampal Ripples")
        # Act
        resp = views.library_list(RequestFactory().get("/api/library", {"q": marker}))
        data = _json.loads(resp.content)
        # Assert -- narrowed rows, state flag kept, raw value absent.
        assert (
            resp.status_code == 200
            and data["filtered"] is True
            and marker not in _json.dumps(data)
            and set(data) == {"papers", "count", "total", "filtered"}
        )


def test_library_list_filter_matches_authors(tmp_path):
    # Arrange -- the placeholder the UI shows ("Title, author, or DOI") must be
    # true for authors too, which the MASTER record stores as a list.
    with _library_env(tmp_path):
        _seed_library(
            tmp_path,
            paper_id="P1",
            title="A paper",
            authors=["Jane Watanabe", "John Second"],
        )
        _seed_library(
            tmp_path, paper_id="P2", doi="10.5/unique-doi", title="Another paper"
        )
        # Act
        data = _json.loads(
            views.library_list(
                RequestFactory().get("/api/library", {"q": "watanabe"})
            ).content
        )
        # Assert
        assert [p["paper_id"] for p in data["papers"]] == ["P1"]


def test_library_list_filter_matches_dois(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="P1", title="A paper")
        _seed_library(
            tmp_path, paper_id="P2", doi="10.5/unique-doi", title="Another paper"
        )
        # Act
        data = _json.loads(
            views.library_list(
                RequestFactory().get("/api/library", {"q": "10.5/unique"})
            ).content
        )
        # Assert
        assert [p["paper_id"] for p in data["papers"]] == ["P2"]


def test_library_list_rejects_overlong_q_param(tmp_path):
    # Arrange -- live search q and saved-search queries cap at 2000 chars,
    # but the library filter never bounds q: a 100k filter would fan out
    # to a per-row casefold over the whole library and echo back in the
    # `query` payload field. The seeded library proves the request reaches
    # execution (200) instead of failing closed (400).
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="P1", title="A paper")
        # Act
        resp = views.library_list(
            RequestFactory().get("/api/library", {"q": "x" * 100_000})
        )
        # Assert
        assert resp.status_code == 400


def test_library_filtered_empty_state_is_reachable(tmp_path):
    # Arrange -- a non-empty library plus a filter that matches nothing: the
    # state the old copy described but nothing could produce.
    with _library_env(tmp_path):
        _seed_library(tmp_path, paper_id="P1", title="A paper")
        # Act
        data = _json.loads(
            views.library_list(
                RequestFactory().get("/api/library", {"q": "zzz-nothing"})
            ).content
        )
        # Assert
        assert (
            data["papers"] == []
            and data["count"] == 0
            and data["total"] == 1
            and data["filtered"] is True
        )


def test_library_js_sends_the_filter_and_branches_on_the_flag():
    # Arrange -- the two halves of the contract: the client asks for ?q= and
    # distinguishes "empty library" from "filter matched none" via the flag.
    script = _library_js()
    # Act
    sends_query = "/api/library?q=" in script
    branches_on_flag = "data.filtered" in script
    # Assert
    assert sends_query and branches_on_flag


def test_every_scholarT_key_is_translatable():
    # Arrange -- review blocker 2: new strings were missing from
    # _js_i18n_dict, so a JA page fell back to the English literal. Every
    # scholarT("...") literal in the shipped JS must be a dict key.
    keys = set(views._js_i18n_dict())
    # Act
    literals = set()
    for path in sorted(_JS_DIR.rglob("*.js")):
        for match in re.finditer(r'scholarT\(\s*"((?:[^"\\]|\\.)*)"', path.read_text()):
            literals.add(match.group(1))
    missing = sorted(literals - keys)
    # Assert
    assert literals and not missing


def test_no_scholarT_call_interpolates_before_lookup():
    # Arrange -- scholarT looks the string up VERBATIM, so a template literal
    # with ${} can never match a catalog entry (the Library import status did
    # exactly this and stayed English on a JA page).
    # Act
    offenders = [
        str(path)
        for path in sorted(_JS_DIR.rglob("*.js"))
        if re.search(r"scholarT\(\s*`", path.read_text())
    ]
    # Assert
    assert offenders == []


def test_library_filtered_empty_copy_is_translated_in_japanese():
    # Arrange -- the JS dict the JA page ships (json_script escapes non-ASCII,
    # so the body is PARSED rather than substring-matched).
    ja_dict = json.loads(_i18n_script_body(_render_index_in("ja")))
    # Act
    rendered = ja_dict["No papers match the current filters."]
    # Assert
    assert rendered == "現在の絞り込み条件に一致する論文はありません。"


def test_library_empty_copy_is_translated_in_japanese():
    # Arrange
    english = "Your library is empty. Import a BibTeX file to add papers."
    ja_dict = json.loads(_i18n_script_body(_render_index_in("ja")))
    # Act
    rendered = ja_dict[english]
    # Assert -- a JA page must not fall back to the English literal.
    assert rendered != english


def test_library_clear_filters_label_is_translated_in_japanese():
    # Arrange
    ja_dict = json.loads(_i18n_script_body(_render_index_in("ja")))
    # Act
    rendered = ja_dict["Clear filters"]
    # Assert
    assert rendered == "絞り込みを解除"


def test_library_filter_field_label_is_translated_in_japanese():
    # Arrange
    ja_page = _render_index_in("ja")
    # Act -- the rendered filter field, not the JS dict.
    rendered = "ライブラリを絞り込む" in ja_page
    # Assert
    assert rendered


def test_graph_initial_state_explains_seed_and_library_workflow():
    # Arrange
    html = views.index(RequestFactory().get("/")).content.decode()
    # Act -- operator 2026-10-23 seed-only: no DOI typing, no max-papers.
    expected = [
        "Seed from work(s) selected in",
        'data-scholar-seed-tab="search"',
        'data-scholar-seed-tab="library"',
    ]
    dropped = ["Start with a DOI", "Max papers in graph", 'id="doiInput"']
    # Assert
    assert all(text in html for text in expected) and all(
        text not in html for text in dropped
    )


def test_graph_tab_uses_search_library_selection_without_a_duplicate_seed_list():
    # Arrange -- operator 2026-10-23 seed-only: DOI input deleted.
    html = views.index(RequestFactory().get("/")).content.decode()
    # Act
    seed_only = (
        'id="graphSeedGuidance"' in html,
        'id="graphLibrarySeed"' not in html,
        'id="doiInput"' not in html,
    )
    # Assert
    assert seed_only == (True, True, True)


def test_graph_width_is_a_fixed_constant():
    # Arrange -- operator 2026-10-23 seed-only: no topN select.
    from pathlib import Path as _Path

    leaf_js = (
        _Path(views.__file__).parent
        / "static"
        / "scholar"
        / "js"
        / "graph"
        / "citation-graph.js"
    ).read_text()
    # Act
    fixed = ("DEFAULT_TOP_N" in leaf_js, 'id="topN"' not in leaf_js)
    # Assert
    assert fixed == (True, True)


def _save_payload(paper_id="PID9", doi="10.9/example", title="Saved paper"):
    return {
        "metadata": {"id": {"doi": doi}, "basic": {"title": title, "year": 2025}},
        "container": {"library_id": paper_id},
    }


def test_library_save_returns_saved_true(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        req = rf.post(
            "/api/library/save",
            data=_json.dumps(_save_payload()),
            content_type="application/json",
        )
        # Act
        resp = views.library_save(req)
        # Assert
        assert resp.status_code == 200


def test_library_save_returns_library_id(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        req = rf.post(
            "/api/library/save",
            data=_json.dumps(_save_payload()),
            content_type="application/json",
        )
        # Act
        data = _json.loads(views.library_save(req).content)
        # Assert
        assert data["library_id"] == "A8C5002A"


def test_library_save_lists_back(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        req = rf.post(
            "/api/library/save",
            data=_json.dumps(_save_payload()),
            content_type="application/json",
        )
        # Act
        views.library_save(req)
        listed = _json.loads(views.library_list(rf.get("/api/library")).content)
        # Assert
        assert listed["papers"][0]["doi"] == "10.9/example"


def test_library_save_derives_id_without_library_id(tmp_path):
    # Arrange — same DOI twice must not create duplicates.
    with _library_env(tmp_path):
        rf = RequestFactory()
        payload = _save_payload()
        del payload["container"]
        body = _json.dumps(payload)
        # Act
        first = _json.loads(
            views.library_save(
                rf.post("/api/library/save", data=body, content_type="application/json")
            ).content
        )
        second = _json.loads(
            views.library_save(
                rf.post("/api/library/save", data=body, content_type="application/json")
            ).content
        )
        # Assert
        assert first["library_id"] == second["library_id"]


def test_library_save_rejects_invalid_json(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        resp = views.library_save(
            rf.post("/api/library/save", data="{bad", content_type="application/json")
        )
        # Assert
        assert resp.status_code == 400


def test_library_save_bulk_saves_good_row(tmp_path):
    # Arrange — one good row, one invalid row.
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"papers": [_save_payload("PID1"), "NOT-A-DICT"]})
        # Act
        data = _json.loads(
            views.library_save_bulk(
                rf.post(
                    "/api/library/save-bulk", data=body, content_type="application/json"
                )
            ).content
        )
        # Assert
        assert len(data["saved"]) == 1


def test_library_save_bulk_reports_bad_row(tmp_path):
    # Arrange — one good row, one invalid row.
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"papers": [_save_payload("PID1"), "NOT-A-DICT"]})
        # Act
        data = _json.loads(
            views.library_save_bulk(
                rf.post(
                    "/api/library/save-bulk", data=body, content_type="application/json"
                )
            ).content
        )
        # Assert — the bad row cannot fail the batch.
        assert data["failed"][0]["index"] == 1


def test_library_save_is_user_scoped(tmp_path):
    # Arrange — user A saves; user B lists a different root.
    # Cross-user isolation: B must never see A's rows.
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()
    rf = RequestFactory()
    save_req = rf.post(
        "/api/library/save",
        data=_json.dumps(_save_payload()),
        content_type="application/json",
    )
    save_req.scholar_library_root = root_a
    list_req = rf.get("/api/library")
    list_req.scholar_library_root = root_b
    # Act
    saved = _json.loads(views.library_save(save_req).content)
    listed_b = _json.loads(views.library_list(list_req).content)
    # Assert
    assert saved["saved"] is True and listed_b["papers"] == []


def _library_save_request(endpoint, payload, root, user=None):
    """A real JSON request with a server-bound, temporary library root."""
    body = {"papers": [payload]} if endpoint == "save-bulk" else payload
    request = RequestFactory().post(
        f"/api/library/{endpoint}",
        data=_json.dumps(body),
        content_type="application/json",
    )
    request.scholar_library_root = root
    if user is not None:
        request.user = user
    return request


def _library_list_request(root, user=None):
    request = RequestFactory().get("/api/library")
    request.scholar_library_root = root
    if user is not None:
        request.user = user
    return request


@pytest.mark.parametrize("endpoint", ["save", "save-bulk"])
def test_library_save_round_trips_actual_flat_library_row(tmp_path, endpoint):
    # Arrange -- seed through the real save, then use the actual list response.
    source, target = tmp_path / "source", tmp_path / "target"
    payload = _save_payload("ROW1", "10.9/row", "Listed paper")
    payload["metadata"]["basic"].update(
        {"authors": ["Jane Author", "John Author"], "abstract": "Full abstract"}
    )
    payload["metadata"]["publication"] = {"journal": "Example Journal"}
    payload["metadata"]["citation_count"] = {"total": 17}
    views.library_save(_library_save_request("save", payload, source))
    row = _json.loads(views.library_list(_library_list_request(source)).content)[
        "papers"
    ][0]
    save_view = (
        views.library_save_bulk if endpoint == "save-bulk" else views.library_save
    )
    # Act
    response = save_view(_library_save_request(endpoint, row, target))
    listed = _json.loads(views.library_list(_library_list_request(target)).content)
    # Assert -- every field and the existing paper ID survive the HTTP round trip.
    assert (response.status_code, listed["papers"]) == (200, [row])


@pytest.mark.parametrize("endpoint", ["save", "save-bulk"])
def test_library_save_preserves_full_nested_paper(tmp_path, endpoint):
    # Arrange -- nested source/provenance fields must not pass through a flat map.
    from scitex_scholar.core.Paper import Paper

    payload = _save_payload("NESTED1", "10.9/nested", "Nested paper")
    payload["metadata"]["id"].update(
        {"arxiv_id": "2501.00001", "doi_engines": ["CrossRef"]}
    )
    payload["metadata"]["basic"].update(
        {"authors": ["Jane Author"], "title_engines": ["CrossRef"]}
    )
    payload["metadata"]["publication"] = {
        "journal": "Journal",
        "volume": "3",
        "journal_engines": ["CrossRef"],
    }
    payload["metadata"]["citation_count"] = {"total": 17, "2025": 4}
    payload["metadata"]["access"] = {"is_open_access": True, "license": "CC-BY"}
    payload["container"].update({"created_by": "untrusted", "projects": ["Alpha"]})
    expected = Paper.from_dict(payload).to_dict()
    expected["container"]["created_by"] = "user"
    expected["container"]["library_id"] = "8D5B8D49"  # from the DOI
    save_view = (
        views.library_save_bulk if endpoint == "save-bulk" else views.library_save
    )
    # Act
    response = save_view(_library_save_request(endpoint, payload, tmp_path))
    persisted = _json.loads(
        (tmp_path / "MASTER" / "8D5B8D49" / "metadata.json").read_text()
    )
    # Assert -- the whole validated Paper survives, with the request's creator stamp.
    assert (response.status_code, persisted) == (200, expected)


_FLAT_SAVE_IDENTITY_ROWS = [
    pytest.param(
        {"title": "First paper", "year": 2025, "doi": "10.9/first"},
        {"title": "Second paper", "year": 2025, "doi": "10.9/second"},
        id="doi",
    ),
    pytest.param(
        {"title": "First paper", "year": 2025},
        {"title": "Second paper", "year": 2025},
        id="title",
    ),
]


@pytest.mark.parametrize("first,second", _FLAT_SAVE_IDENTITY_ROWS)
def test_library_save_flat_rows_keep_distinct_ids_and_deduplicate(
    tmp_path, first, second
):
    # Arrange -- repeated identity deduplicates; a second identity stays distinct.
    rows = [first, first, second]
    # Act
    saved = [
        _json.loads(
            views.library_save(_library_save_request("save", row, tmp_path)).content
        )
        for row in rows
    ]
    ids = [entry["library_id"] for entry in saved]
    listed = _json.loads(views.library_list(_library_list_request(tmp_path)).content)
    # Assert -- verify actual persistence, not just two matching response hashes.
    assert (
        ids[0] == ids[1]
        and ids[0] != ids[2]
        and {paper["title"] for paper in listed["papers"]}
        == {"First paper", "Second paper"}
        and listed["total"] == 2
    )


@pytest.mark.parametrize("first,second", _FLAT_SAVE_IDENTITY_ROWS)
def test_library_save_bulk_flat_rows_keep_distinct_ids_and_deduplicate(
    tmp_path, first, second
):
    # Arrange -- the same identities are submitted in one genuine bulk request.
    rows = [first, first, second]
    request = RequestFactory().post(
        "/api/library/save-bulk",
        data=_json.dumps({"papers": rows}),
        content_type="application/json",
    )
    request.scholar_library_root = tmp_path
    # Act
    saved = _json.loads(views.library_save_bulk(request).content)["saved"]
    ids = [entry["library_id"] for entry in saved]
    listed = _json.loads(views.library_list(_library_list_request(tmp_path)).content)
    # Assert -- verify actual persistence, not just two matching response hashes.
    assert (
        ids[0] == ids[1]
        and ids[0] != ids[2]
        and {paper["title"] for paper in listed["papers"]}
        == {"First paper", "Second paper"}
        and listed["total"] == 2
    )


@pytest.mark.parametrize(
    "payload",
    [None, [], "not an object", 7, True, {}, {"papers": None}, {"papers": {}}],
)
def test_library_save_bulk_rejects_malformed_envelope_before_writing(tmp_path, payload):
    # Arrange
    root = tmp_path / "library"
    request = RequestFactory().post(
        "/api/library/save-bulk",
        data=_json.dumps(payload),
        content_type="application/json",
    )
    request.scholar_library_root = root
    # Act
    response = views.library_save_bulk(request)
    # Assert -- nonobject JSON is a client error and creates no library tree.
    assert (response.status_code, root.exists()) == (400, False)


@pytest.mark.parametrize("endpoint", ["save", "save-bulk"])
def test_library_save_rejects_oversized_body(tmp_path, endpoint):
    # Arrange — request bodies are parsed whole before any check; a 500k
    # abstract sailed through (measured: 200 on both endpoints). One paper
    # with a realistic abstract is bytes-to-low-kb; 256k per body is far
    # past any legitimate save while keeping bulk usable (100+ papers).
    root = tmp_path / "library"
    big = {"paper_id": "P1", "doi": "10.9/x", "title": "T", "abstract": "a" * 300000}
    body = _json.dumps(big if endpoint == "save" else {"papers": [big]})
    request = RequestFactory().post(
        f"/api/library/{endpoint}",
        data=body,
        content_type="application/json",
    )
    request.scholar_library_root = root
    view = views.library_save if endpoint == "save" else views.library_save_bulk
    # Act
    response = view(request)
    # Assert — client error, and nothing persisted.
    assert (response.status_code, root.exists()) == (413, False)


def test_library_save_bulk_keeps_flat_nested_and_bad_rows_separate(tmp_path):
    # Arrange -- author objects are one supported library-row author shape.
    rows = [
        {
            "paper_id": "FLAT1",
            "doi": "10.9/flat",
            "title": "Flat paper",
            "authors": ["Jane Author", {"name": "John Author"}],
        },
        _save_payload("NESTED1", "10.9/nested", "Nested paper"),
        "not an object",
        {"paper_id": "BAD1", "title": "Invalid year", "year": 900},
        {"paper_id": "../escape", "title": "Unsafe ID"},
    ]
    request = RequestFactory().post(
        "/api/library/save-bulk",
        data=_json.dumps({"papers": rows}),
        content_type="application/json",
    )
    request.scholar_library_root = tmp_path / "library"
    # Act
    response = views.library_save_bulk(request)
    result = _json.loads(response.content)
    listed = _json.loads(
        views.library_list(_library_list_request(request.scholar_library_root)).content
    )
    by_id = {paper["paper_id"]: paper for paper in listed["papers"]}
    # Assert -- valid rows retain data; each invalid row reports its original index.
    assert (
        response.status_code == 200
        and [entry["library_id"] for entry in result["saved"]] == ["7333A260", "8D5B8D49"]
        and [entry["index"] for entry in result["failed"]] == [2, 3, 4]
        and set(by_id) == {"7333A260", "8D5B8D49"}
        and by_id["7333A260"]["authors"] == ["Jane Author", "John Author"]
        and by_id["8D5B8D49"]["doi"] == "10.9/nested"
        and not (tmp_path / "library" / "escape").exists()
    )


def test_library_save_flat_row_rejects_unsafe_id_before_writing(tmp_path):
    # Arrange
    root = tmp_path / "library"
    payload = {"paper_id": "../escape", "doi": "10.9/unsafe", "title": "Unsafe ID"}
    # Act
    response = views.library_save(_library_save_request("save", payload, root))
    rejected = response.status_code == 400
    # Assert -- no primary tree is created, inside or outside the bound root.
    assert rejected and not root.exists() and not (tmp_path / "escape").exists()


def test_library_save_bulk_flat_row_rejects_unsafe_id_before_writing(tmp_path):
    # Arrange
    root = tmp_path / "library"
    payload = {"paper_id": "../escape", "doi": "10.9/unsafe", "title": "Unsafe ID"}
    # Act
    response = views.library_save_bulk(
        _library_save_request("save-bulk", payload, root)
    )
    result = _json.loads(response.content)
    rejected = result["saved"] == [] and result["failed"][0]["index"] == 0
    # Assert -- no primary tree is created, inside or outside the bound root.
    assert rejected and not root.exists() and not (tmp_path / "escape").exists()


@pytest.mark.parametrize("endpoint", ["save", "save-bulk"])
def test_library_save_flat_row_uses_real_request_user_and_bound_root(
    tmp_path, endpoint
):
    # Arrange -- real unsaved Django users require no account or database writes.
    from django.conf import settings

    installed_apps = [*settings.INSTALLED_APPS, "django.contrib.auth"]
    root_a = tmp_path / "alice"
    root_b = tmp_path / "bob"
    payload_root = tmp_path / "input"
    payload = {
        "paper_id": "USER1",
        "doi": "10.9/user",
        "title": "Alice's paper",
        "created_by": "untrusted",
        "library_root": str(payload_root),
        "scholar_library_root": str(payload_root),
        "path": str(payload_root),
    }
    save_view = (
        views.library_save_bulk if endpoint == "save-bulk" else views.library_save
    )
    with override_settings(INSTALLED_APPS=installed_apps):
        from django.contrib.auth import get_user_model

        alice = get_user_model()(username="alice")
        bob = get_user_model()(username="bob")
        # Act
        response = save_view(_library_save_request(endpoint, payload, root_a, alice))
        stored = _json.loads(
            (root_a / "MASTER" / "5807A836" / "metadata.json").read_text()
        )
        alice_rows = _json.loads(
            views.library_list(_library_list_request(root_a, alice)).content
        )["papers"]
        bob_rows = _json.loads(
            views.library_list(_library_list_request(root_b, bob)).content
        )["papers"]
    # Assert -- requester stamps ownership; payload cannot choose a different root.
    assert (
        response.status_code == 200
        and stored["container"]["created_by"] == "alice"
        and alice_rows[0]["doi"] == "10.9/user"
        and bob_rows == []
        and not payload_root.exists()
    )


def test_searches_save_returns_id(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"name": "ml", "query": "graph nets"})
        # Act
        data = _json.loads(
            views.searches_save(
                rf.post(
                    "/api/searches/save", data=body, content_type="application/json"
                )
            ).content
        )
        # Assert
        assert data["saved"] is True


def test_searches_save_lists_back(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"name": "ml", "query": "graph nets"})
        # Act
        views.searches_save(
            rf.post("/api/searches/save", data=body, content_type="application/json")
        )
        listed = _json.loads(views.searches_list(rf.get("/api/searches")).content)
        # Assert
        assert listed["searches"][0]["query"] == "graph nets"


def test_searches_save_requires_name_and_query(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"name": "", "query": ""})
        # Act
        resp = views.searches_save(
            rf.post("/api/searches/save", data=body, content_type="application/json")
        )
        # Assert
        assert resp.status_code == 400


def test_searches_delete_removes_row(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"name": "ml", "query": "graph nets"})
        saved = _json.loads(
            views.searches_save(
                rf.post(
                    "/api/searches/save", data=body, content_type="application/json"
                )
            ).content
        )
        # Act
        views.searches_delete(
            rf.post(
                "/api/searches/delete",
                data=_json.dumps({"id": saved["id"]}),
                content_type="application/json",
            )
        )
        listed = _json.loads(views.searches_list(rf.get("/api/searches")).content)
        # Assert
        assert listed["searches"] == []


def test_searches_delete_unknown_id_404(tmp_path):
    # Arrange
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        resp = views.searches_delete(
            rf.post(
                "/api/searches/delete",
                data=_json.dumps({"id": "nope"}),
                content_type="application/json",
            )
        )
        # Assert
        assert resp.status_code == 404


def test_searches_delete_success_does_not_echo_id(tmp_path):
    # Arrange — seed one row, then delete it by its server-issued id. The
    # success body must not round-trip the caller-supplied id whole: same
    # reflection class as the save-bulk failed[].library_id echo (slice 23)
    # and the enrich 404 paper_id echo (slice 21). No client reads the key
    # (grep-verified: zero references in static/ + templates/).
    with _library_env(tmp_path):
        rf = RequestFactory()
        saved = _json.loads(
            views.searches_save(
                rf.post(
                    "/api/searches/save",
                    data=_json.dumps({"name": "ml", "query": "graph nets"}),
                    content_type="application/json",
                )
            ).content
        )
        # Act
        resp = views.searches_delete(
            rf.post(
                "/api/searches/delete",
                data=_json.dumps({"id": saved["id"]}),
                content_type="application/json",
            )
        )
        # Assert — deleted, and the body carries state only.
        body = _json.loads(resp.content)
        assert resp.status_code == 200 and body == {"deleted": True}


def test_searches_save_success_does_not_echo_name(tmp_path):
    # Arrange — the save-success body round-trips the caller-supplied name
    # verbatim alongside the server-issued id. Same reflection class as the
    # delete-id echo above: the 200 body must not carry untrusted input
    # back whole. The server-generated id stays (it is the delete handle
    # existing tests drive); no client reads the name key.
    with _library_env(tmp_path):
        rf = RequestFactory()
        # Act
        resp = views.searches_save(
            rf.post(
                "/api/searches/save",
                data=_json.dumps({"name": "ml-marker", "query": "graph nets"}),
                content_type="application/json",
            )
        )
        # Assert
        body = _json.loads(resp.content)
        assert (
            resp.status_code == 200
            and body["saved"] is True
            and "ml-marker" not in _json.dumps(body)
            and set(body) == {"saved", "id"}
        )


def test_searches_are_user_scoped(tmp_path):
    # Arrange — user A saves; user B lists a different root.
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    root_a.mkdir()
    root_b.mkdir()
    rf = RequestFactory()
    save_req = rf.post(
        "/api/searches/save",
        data=_json.dumps({"name": "ml", "query": "graph nets"}),
        content_type="application/json",
    )
    save_req.scholar_library_root = root_a
    list_req = rf.get("/api/searches")
    list_req.scholar_library_root = root_b
    # Act
    views.searches_save(save_req)
    listed_b = _json.loads(views.searches_list(list_req).content)
    # Assert — B never sees A's rows.
    assert listed_b["searches"] == []


@pytest.mark.parametrize(
    "oversized",
    (
        _json.dumps({"name": "n" * 2001, "query": "q"}),
        _json.dumps({"name": "n", "query": "q" * 2001}),
        _json.dumps({"name": "n", "query": "q", "params": {"blob": "x" * 9000}}),
    ),
)
def test_searches_save_rejects_oversized_name_query_and_params(tmp_path, oversized):
    # Arrange — the rows file is read whole per request; unbounded values
    # let one caller bloat every future list call for that user (and the
    # stored file). Cap the scalar fields AND the serialized params mapping
    # at generous-but-finite bounds: 2k chars per name/query, 8k serialized
    # params (no client sends params at all today -- the UI posts name +
    # query only -- so anything past that is abuse, not a feature).
    # Act — an oversized name, query, or params fails closed.
    with _library_env(tmp_path):
        rf = RequestFactory()
        resp = views.searches_save(
            rf.post(
                "/api/searches/save", data=oversized, content_type="application/json"
            )
        )
    # Assert
    assert resp.status_code == 400


def test_searches_save_rejected_oversized_stores_nothing(tmp_path):
    # Arrange — a rejected oversized save must not append a row.
    # Act
    with _library_env(tmp_path):
        rf = RequestFactory()
        views.searches_save(
            rf.post(
                "/api/searches/save",
                data=_json.dumps({"name": "n" * 2001, "query": "q"}),
                content_type="application/json",
            )
        )
        listed = _json.loads(views.searches_list(rf.get("/api/searches")).content)
    # Assert
    assert listed["searches"] == []


def test_searches_endpoints_reject_oversized_body(tmp_path):
    # Arrange — save + delete parse the whole body before any check; a
    # 300k-padded body sailed through parsing (measured: save 200 +
    # stored, delete 404). Same 256k-per-body bound as the library save
    # endpoints: far past any legitimate saved-search payload.
    with _library_env(tmp_path):
        rf = RequestFactory()
        padded_save = _json.dumps({"name": "n", "query": "q", "pad": "x" * 300000})
        padded_delete = _json.dumps({"id": "nope", "pad": "x" * 300000})
        # Act
        save_resp = views.searches_save(
            rf.post(
                "/api/searches/save", data=padded_save, content_type="application/json"
            )
        )
        delete_resp = views.searches_delete(
            rf.post(
                "/api/searches/delete",
                data=padded_delete,
                content_type="application/json",
            )
        )
        listed = _json.loads(views.searches_list(rf.get("/api/searches")).content)
        # Assert — refused before parsing, and nothing persisted.
        assert (save_resp.status_code, delete_resp.status_code) == (
            413,
            413,
        ) and listed["searches"] == []


def test_searches_save_rejects_overflowing_row_count(tmp_path):
    # Arrange — per-row values are capped (name/query 2k, params 8k) but the
    # ROW COUNT is not: one scripted caller can append unlimited rows, and
    # the rows file is re-read whole per list call, so every future list
    # call for that user pays for the bloat. Cap stored rows at a
    # generous-but-finite 500: far past any curated set of saved searches.
    with _library_env(tmp_path):
        rf = RequestFactory()
        views._write_saved_searches(
            tmp_path,
            [
                {
                    "id": f"seed{i:04d}",
                    "name": f"n{i}",
                    "query": f"q{i}",
                    "params": {},
                    "created_by": "user",
                    "created_at": "t",
                }
                for i in range(views._MAX_SAVED_SEARCHES)
            ],
        )
        # Act
        resp = views.searches_save(
            rf.post(
                "/api/searches/save",
                data=_json.dumps({"name": "one-more", "query": "q"}),
                content_type="application/json",
            )
        )
        listed = _json.loads(views.searches_list(rf.get("/api/searches")).content)
        # Assert — fails closed and stores nothing.
        assert (
            resp.status_code == 400
            and len(listed["searches"]) == views._MAX_SAVED_SEARCHES
        )


def test_server_error_bodies_hide_internal_detail():
    # Arrange — every 5xx site must answer a fixed message: raw exception
    # strings name internal hosts/paths (measured: search 500 echoed a db
    # host:port + secret path; enrich 500 echoed /var/scitex/secrets/key),
    # and the clients render data.error as-is (textContent, but readable).
    # The full traceback stays in the server log via logger.exception.
    import inspect

    # Act
    leaks = [
        line.strip()
        for line in inspect.getsource(views).splitlines()
        if "status=500" in line
        and ("{e}" in line or "{exc}" in line or "str(e)" in line)
    ]
    # Assert
    assert leaks == [], leaks


def test_library_save_bulk_rejects_oversized_batch(tmp_path):
    # Arrange — save-bulk loops one file write per item with no count bound;
    # the 256k body cap alone still admits ~1000 tiny papers (measured: 600
    # minimal rows sail through parsing into 600 writes). One request must
    # not amplify into hundreds of writes. Cap the batch at a generous-but-
    # finite 500 items: far past the documented 100+ legitimate bulk use.
    with _library_env(tmp_path):
        rf = RequestFactory()
        papers = [
            {"paper_id": f"B{i:04d}", "doi": f"10.9/b{i}", "title": f"Bulk {i}"}
            for i in range(600)
        ]
        # Act
        resp = views.library_save_bulk(
            rf.post(
                "/api/library/save-bulk",
                data=_json.dumps({"papers": papers}),
                content_type="application/json",
            )
        )
        # Assert — fails closed before any write.
        assert resp.status_code == 400 and not (tmp_path / "MASTER").exists()


def test_library_save_rejects_overlong_paper_id(tmp_path):
    # Arrange — the save path validates the id's SHAPE (no separators) but
    # never its LENGTH: a 300-char paper_id sails past validation into the
    # MASTER/<id> write and crashes it (measured: save answers 500, a client
    # error reported as a server error). A library_id is a single path
    # component (NAME_MAX 255), so anything longer can never name a record.
    # Act
    with _library_env(tmp_path):
        rf = RequestFactory()
        long_id = "A" * 300
        save_resp = views.library_save(
            rf.post(
                "/api/library/save",
                data=_json.dumps({"paper_id": long_id, "title": "t"}),
                content_type="application/json",
            )
        )
    # Assert — fail closed before any write, without echoing the value.
    assert (
        save_resp.status_code == 400
        and "A" * 100 not in save_resp.content.decode()
        and not (tmp_path / "MASTER").exists()
    )


def test_library_save_bulk_rejects_overlong_paper_id(tmp_path):
    # Arrange — the save-bulk path carries the same unvalidated LENGTH into
    # its per-item write (measured: 200 carrying the raw OSError -- Errno 36
    # plus the server filesystem path -- in failed[].error).
    # Act
    with _library_env(tmp_path):
        rf = RequestFactory()
        long_id = "A" * 300
        bulk_resp = views.library_save_bulk(
            rf.post(
                "/api/library/save-bulk",
                data=_json.dumps({"papers": [{"paper_id": long_id, "title": "t"}]}),
                content_type="application/json",
            )
        )
        bulk_body = _json.loads(bulk_resp.content)
    # Assert — fail closed without echoing the value or the server path.
    assert (
        len(bulk_body["failed"]) == 1
        and "Errno" not in bulk_body["failed"][0]["error"]
        and "A" * 100 not in bulk_body["failed"][0]["error"]
        and str(tmp_path) not in bulk_resp.content.decode()
        and not (tmp_path / "MASTER").exists()
    )


def test_library_save_bulk_failure_does_not_echo_library_id(tmp_path):
    # Arrange — a bulk row whose library_id fails shape validation. The
    # per-item failure object must identify the row by index only: echoing
    # the raw caller-supplied library_id back whole is the same reflection
    # class as the enrich 400/404 paper_id echoes (slices 19/21), and the
    # bulk 200 status means the value would otherwise round-trip verbatim.
    with _library_env(tmp_path):
        rf = RequestFactory()
        raw_id = "../OUTSIDE-" + "x" * 200
        item = {
            "metadata": {"id": {}, "basic": {"title": "t"}},
            "container": {"library_id": raw_id},
        }
        # Act
        resp = views.library_save_bulk(
            rf.post(
                "/api/library/save-bulk",
                data=_json.dumps({"papers": [item]}),
                content_type="application/json",
            )
        )
        body = _json.loads(resp.content)
        # Assert — RED: fails while the view echoes failed[].library_id.
        assert (
            resp.status_code == 200
            and len(body["failed"]) == 1
            and body["failed"][0]["index"] == 0
            and raw_id not in resp.content.decode()
            and not (tmp_path / "MASTER").exists()
        )


def test_graph_related_success_does_not_echo_doi():
    # Arrange — the related-success body round-trips the caller-supplied
    # doi verbatim under "doi". Same reflection class as the saved-searches
    # save/delete echoes (slice 25) and the save-bulk failed[].library_id
    # echo (slice 23): a 200 body must not carry untrusted input back
    # whole. The only client (citation-graph.js) reads data.related; the
    # doi key is unconsumed (grep-verified: zero .doi reads on the related
    # payload in static/ + templates/).
    class _RelatedStubGraph:
        def to_dict(self):
            return {
                "nodes": [
                    {"id": "10.9/other", "similarity_score": 0.9},
                    {"id": "10.9/unrelated", "similarity_score": 0.1},
                ]
            }

    class _RelatedStubBuilder:
        def build(self, **kwargs):
            return _RelatedStubGraph()

    rf = RequestFactory()
    marker = "10.9/seed-marker"
    # Act
    resp = views.graph_related(
        rf.get("/api/graph/related", {"doi": marker}),
        _builder=_RelatedStubBuilder(),
    )
    # Assert — RED: fails while the view echoes {"doi": <raw input>}.
    body = _json.loads(resp.content)
    assert (
        resp.status_code == 200
        and marker not in resp.content.decode()
        and set(body) == {"related", "count"}
    )


def test_library_save_success_does_not_leak_server_path(tmp_path):
    # Arrange — the save-success body carries str(path), an absolute server
    # filesystem path under the user root. Same disclosure class as the
    # library_root list payload (slice 3) and the api_url health/graph lanes
    # (slice 24): it names the service account + jail layout, and no
    # JS/template consumer reads the key (grep-verified: zero .path reads
    # on save responses in static/ + templates/).
    with _library_env(tmp_path):
        rf = RequestFactory()
        req = rf.post(
            "/api/library/save",
            data=_json.dumps(_save_payload()),
            content_type="application/json",
        )
        # Act
        resp = views.library_save(req)
        # Assert — RED: fails while the body carries {"path": <server path>}.
        body = _json.loads(resp.content)
        assert (
            resp.status_code == 200
            and "path" not in body
            and str(tmp_path) not in resp.content.decode()
        )


def test_library_save_bulk_saved_entries_do_not_leak_server_path(tmp_path):
    # Arrange — same disclosure class as the single-save lane above: each
    # saved[] entry carries str(path) under the user root.
    with _library_env(tmp_path):
        rf = RequestFactory()
        body = _json.dumps({"papers": [_save_payload("PID1")]})
        # Act
        resp = views.library_save_bulk(
            rf.post(
                "/api/library/save-bulk", data=body, content_type="application/json"
            )
        )
        # Assert — RED: fails while saved[] entries carry "path".
        data = _json.loads(resp.content)
        assert (
            resp.status_code == 200
            and len(data["saved"]) == 1
            and "path" not in data["saved"][0]
            and str(tmp_path) not in resp.content.decode()
        )


# EOF


# EOF


# New Library command controls; all existing source above is retained exactly.
from django.contrib.auth import get_user_model

from tests.scitex_scholar._django.test_views_shell_context import (
    _private_context as _private_context,
)


def _command_library_request(root, user, query="", **query_hints):
    request = RequestFactory().get("/api/library", {"q": query, **query_hints})
    request.user = user
    request.scholar_library_root = root
    return request


@pytest.fixture
def _command_library(_private_context):
    from scitex_scholar.core.Paper import Paper
    from scitex_scholar.storage.PaperIO import PaperIO

    root = _private_context["temp_root"] / "command-library" / "alice"
    user = get_user_model()(username="alice")
    specs = [
        (
            "ALPHA",
            "Sharp wave hippocampus",
            2020,
            0,
            "Brain Science",
            ["Alice Jones", "Bob Smith"],
        ),
        ("BETA", "Slow wave cortex", 2024, 50, "Neuro Reports", ["Bob Smith"]),
        (
            "GAMMA",
            "Hippocampus after seizure",
            2019,
            100,
            "Brain Science",
            ["Carol Ng"],
        ),
        ("NULLS", None, None, None, None, []),
        ("MISSING", None, None, None, None, []),
        ("DELTA", "Sharp cortex", 2022, 25, "Brain Science", ["Ada Lovelace"]),
    ]
    files = []
    for paper_id, title, year, citations, journal, authors in specs:
        paper = Paper.from_dict(
            {
                "metadata": {
                    "id": {"doi": f"10.9999/commands-{paper_id.lower()}"},
                    "basic": {"title": title, "year": year, "authors": authors},
                    "publication": {"journal": journal},
                    "citation_count": {"total": citations},
                },
                "container": {"library_id": paper_id, "created_by": "alice"},
            }
        )
        path = PaperIO(paper, base_dir=root / "MASTER").save_metadata()
        record = json.loads(path.read_text())
        if paper_id == "ALPHA":
            record["metadata"]["basic"]["authors"] = [
                "Alice Jones",
                {"name": "Bob Smith"},
                {"name": None},
                None,
            ]
        if paper_id == "NULLS":
            record["metadata"]["basic"]["authors"] = [None, {"name": None}]
        if paper_id == "MISSING":
            for key in ("title", "year", "authors"):
                record["metadata"]["basic"].pop(key, None)
            record["metadata"].pop("citation_count", None)
            record["metadata"].pop("publication", None)
        path.write_text(json.dumps(record))
        files.append(path)
    response = views.library_list(_command_library_request(root, user))
    return {
        "root": root,
        "user": user,
        "rows": json.loads(response.content)["papers"],
        "files": files,
        "before": [path.read_bytes() for path in files],
        "private": _private_context,
    }


class TestLibraryCommandQuery:
    @pytest.mark.parametrize(
        "query,selected",
        [
            ("-t Sharp", ["ALPHA", "DELTA"]),
            ("--title Sharp", ["ALPHA", "DELTA"]),
            ("-t -Sharp", ["BETA", "GAMMA", "NULLS", "MISSING"]),
            ("--title -Sharp", ["BETA", "GAMMA", "NULLS", "MISSING"]),
            ("-a Bob", ["ALPHA", "BETA"]),
            ("--author Bob", ["ALPHA", "BETA"]),
            ("-a -Bob", ["GAMMA", "NULLS", "MISSING", "DELTA"]),
            ("--author -Bob", ["GAMMA", "NULLS", "MISSING", "DELTA"]),
            ("-j Brain", ["ALPHA", "GAMMA", "DELTA"]),
            ("--journal Brain", ["ALPHA", "GAMMA", "DELTA"]),
            ("-j -Brain", ["BETA", "NULLS", "MISSING"]),
            ("--journal -Brain", ["BETA", "NULLS", "MISSING"]),
        ],
    )
    def test_short_and_long_text_commands_keep_original_rows(
        self,
        _command_library,
        query,
        selected,
    ):
        # Arrange
        fixture = _command_library
        expected = [row for row in fixture["rows"] if row["paper_id"] in selected]
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        result = json.loads(response.content)
        # Assert
        # Hardened envelope: no `query` echo (pure reflection surface) and
        # no `library_root` (server-side path stays server-side).
        assert (response.status_code, result) == (
            200,
            {
                "papers": expected,
                "count": len(selected),
                "total": 6,
                "filtered": True,
            },
        )

    @pytest.mark.parametrize(
        "query,selected",
        [
            ('-t "Sharp wave"', ["ALPHA"]),
            ("--title 'Sharp wave'", ["ALPHA"]),
            ('-a "Alice Jones"', ["ALPHA"]),
            ("--author 'Alice Jones'", ["ALPHA"]),
            ('-j "Neuro Reports"', ["BETA"]),
            ("--journal -'Brain Science'", ["BETA", "NULLS", "MISSING"]),
        ],
    )
    def test_quoted_multiword_commands_keep_values_and_original_rows(
        self,
        _command_library,
        query,
        selected,
    ):
        # Arrange
        fixture = _command_library
        expected = [row for row in fixture["rows"] if row["paper_id"] in selected]
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        result = json.loads(response.content)
        # Assert
        assert (
            response.status_code,
            result["papers"],
            result["count"],
            result["total"],
        ) == (
            200,
            expected,
            len(selected),
            6,
        )

    @pytest.mark.parametrize(
        "query,selected",
        [
            ("-ymin 2020", ["ALPHA", "BETA", "DELTA"]),
            ("--year-min 2020", ["ALPHA", "BETA", "DELTA"]),
            ("-ymax 2020", ["ALPHA", "GAMMA"]),
            ("--year-max 2020", ["ALPHA", "GAMMA"]),
            ("-ymin 0000", ["ALPHA", "BETA", "GAMMA", "DELTA"]),
            ("year:2020-2024", ["ALPHA", "BETA", "DELTA"]),
            ("-cmin 0", ["ALPHA", "BETA", "GAMMA", "DELTA"]),
            ("--citations-min 50", ["BETA", "GAMMA"]),
            ("-cmax 0", ["ALPHA"]),
            ("--citations-max 0", ["ALPHA"]),
            ("citations:>50", ["BETA", "GAMMA"]),
            ("-ymin 2020 -ymax 2022 -cmin 0 -cmax 25", ["ALPHA", "DELTA"]),
        ],
    )
    def test_year_and_citation_bounds_preserve_zero_and_missing_values(
        self,
        _command_library,
        query,
        selected,
    ):
        # Arrange
        fixture = _command_library
        expected = [row for row in fixture["rows"] if row["paper_id"] in selected]
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        result = json.loads(response.content)
        # Assert
        assert (
            response.status_code,
            result["papers"],
            result["count"],
            result["total"],
        ) == (
            200,
            expected,
            len(selected),
            6,
        )

    @pytest.mark.parametrize(
        "query,selected",
        [
            ("", ["ALPHA", "BETA", "GAMMA", "NULLS", "MISSING", "DELTA"]),
            ("   ", ["ALPHA", "BETA", "GAMMA", "NULLS", "MISSING", "DELTA"]),
            ("sHaRp", ["ALPHA", "DELTA"]),
            ("sharp cortex", ["DELTA"]),
            ("cortex sharp", []),
            ("Bob", ["ALPHA", "BETA"]),
        ],
    )
    def test_plain_and_empty_queries_keep_existing_substring_and_envelope(
        self,
        _command_library,
        query,
        selected,
    ):
        # Arrange
        fixture = _command_library
        query = query.strip()
        expected = [row for row in fixture["rows"] if row["paper_id"] in selected]
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        result = json.loads(response.content)
        # Assert
        # Hardened envelope: no `query` echo (pure reflection surface) and
        # no `library_root` (server-side path stays server-side).
        assert (response.status_code, result) == (
            200,
            {
                "papers": expected,
                "count": len(selected),
                "total": 6,
                "filtered": bool(query),
            },
        )

    @pytest.mark.parametrize(
        "query",
        [
            "-ymin nope",
            "-cmin -3",
            "--author",
            "--foo bar",
            "-cmin 3.5",
            "--citations-max 2.1",
            "-ymin 20202",
            "--year-max 20202",
        ],
    )
    def test_malformed_commands_return_400_without_primary_writes(
        self,
        _command_library,
        query,
    ):
        # Arrange
        fixture = _command_library
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        after = [path.read_bytes() for path in fixture["files"]]
        # Assert
        assert (response.status_code, json.loads(response.content), after) == (
            400,
            {"error": "Invalid Library command option or value"},
            fixture["before"],
        )

    @pytest.mark.parametrize(
        "query",
        [
            "-ifmin 5",
            "--if-max 10",
            "if:>5",
            "impact_factor:>5",
            "oa:true",
            "open_access:false",
            "type:review",
            "oa:false",
            "open_access:0",
            "if:0",
            "-ifmin 0",
        ],
    )
    def test_unavailable_row_filters_return_honest_400(
        self,
        _command_library,
        query,
    ):
        # Arrange
        fixture = _command_library
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        # Assert
        assert (response.status_code, json.loads(response.content)) == (
            400,
            {"error": "Library command filters do not support IF, OA or type"},
        )

    @pytest.mark.parametrize(
        "query,selected",
        [
            ("hippocampus -seizure -ymax 2020", ["ALPHA"]),
            ("cortex -Slow --year-min 2020", ["DELTA"]),
            ("unknownword --author Bob", []),
        ],
    )
    def test_residual_keywords_and_negatives_are_applied_before_field_filters(
        self,
        _command_library,
        query,
        selected,
    ):
        # Arrange
        fixture = _command_library
        expected = [row for row in fixture["rows"] if row["paper_id"] in selected]
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                query,
            )
        )
        result = json.loads(response.content)
        # Assert
        assert (
            response.status_code,
            result["papers"],
            result["count"],
            result["total"],
        ) == (
            200,
            expected,
            len(selected),
            6,
        )

    @pytest.mark.parametrize("query", ["oa:false", "-ifmin 0"])
    def test_unsupported_commands_fail_before_missing_primary_collection(
        self,
        _private_context,
        query,
    ):
        # Arrange
        root = _private_context["temp_root"] / "absent-command-library"
        user = get_user_model()(username="alice")
        # Act
        response = views.library_list(_command_library_request(root, user, query))
        # Assert
        assert (response.status_code, json.loads(response.content), root.exists()) == (
            400,
            {"error": "Library command filters do not support IF, OA or type"},
            False,
        )

    def _isolation_probe(self, _command_library):
        fixture = _command_library
        other_root = fixture["private"]["temp_root"] / "command-library" / "bob"
        bob = get_user_model()(username="bob")
        # ALPHA is filed under Foreign in alice's bound root: a project
        # filter lists only filed papers (issue #312).
        foreign = fixture["root"] / "Foreign"
        foreign.mkdir(exist_ok=True)
        if not (foreign / "ALPHA").is_symlink():
            (foreign / "ALPHA").symlink_to("../MASTER/ALPHA")
        expected = [
            {**row, "projects": ["Foreign"]}
            for row in fixture["rows"]
            if row["paper_id"] == "ALPHA"
        ]
        alice_response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                "-t Sharp -cmax 0",
                project="Foreign",
                library_root=str(other_root),
                path=str(other_root),
            )
        )
        bob_response = views.library_list(
            _command_library_request(other_root, bob, "-t Sharp")
        )
        return (
            alice_response,
            json.loads(alice_response.content),
            bob_response,
            json.loads(bob_response.content),
            other_root,
            expected,
        )

    def test_queries_preserve_bound_root_and_other_user_isolation(
        self, _command_library
    ):
        # Arrange
        # Act
        alice_response, alice_data, bob_response, bob_data, other_root, expected = (
            self._isolation_probe(_command_library)
        )
        # Assert
        # Isolation rides on the bound root: alice asked with other_root hints
        # yet is served the fixture root's ALPHA, bob's absent root stays
        # uncreated. The hardened envelope carries no server-side path and no
        # caller-input echo, so the proof reads papers, not keys.
        assert (
            alice_response.status_code,
            alice_data["papers"],
            bob_response.status_code,
            bob_data["papers"],
            other_root.exists(),
        ) == (
            200,
            expected,
            200,
            [],
            False,
        )

    def test_isolation_envelope_hides_library_root_from_alice(self, _command_library):
        # Arrange
        # Act
        _, alice_data, _, _, _, _ = self._isolation_probe(_command_library)
        # Assert
        assert "library_root" not in alice_data

    def test_isolation_envelope_hides_library_root_from_bob(self, _command_library):
        # Arrange
        # Act
        _, _, _, bob_data, _, _ = self._isolation_probe(_command_library)
        # Assert
        assert "library_root" not in bob_data

    def test_isolation_envelope_hides_query_echo(self, _command_library):
        # Arrange
        # Act
        _, alice_data, _, _, _, _ = self._isolation_probe(_command_library)
        # Assert
        assert "query" not in alice_data

    def test_queries_leave_primary_files_and_project_links_untouched(
        self, _command_library
    ):
        # Arrange
        fixture = _command_library
        project = fixture["private"]["paths"]["SCITEX_SCHOLAR_PROJECTS_DIR"] / "Alpha"
        link = project / "ALPHA"
        link.symlink_to(fixture["root"] / "MASTER" / "ALPHA", target_is_directory=True)
        target = link.readlink()
        # Act
        response = views.library_list(
            _command_library_request(
                fixture["root"],
                fixture["user"],
                "--author Bob",
                project="Alpha",
            )
        )
        after = [path.read_bytes() for path in fixture["files"]]
        # Assert
        assert (response.status_code, after, link.is_symlink(), link.readlink()) == (
            200,
            fixture["before"],
            True,
            target,
        )

    @pytest.mark.parametrize("count", [0, 17, None])
    def test_real_paperio_canonical_citations_are_listed(self, _private_context, count):
        # Arrange
        from scitex_scholar.core.Paper import Paper
        from scitex_scholar.storage.PaperIO import PaperIO

        root = _private_context["temp_root"] / "canonical-citation-library"
        paper = Paper.from_dict(
            {
                "metadata": {
                    "basic": {"title": "Real saved paper"},
                    "citation_count": {"total": count},
                },
                "container": {"library_id": "REALCOUNT", "created_by": "alice"},
            }
        )
        path = PaperIO(paper, base_dir=root / "MASTER").save_metadata()
        before = path.read_bytes()
        user = get_user_model()(username="alice")
        # Act
        response = views.library_list(_command_library_request(root, user))
        data = json.loads(response.content)
        stored = json.loads(path.read_text())
        # Assert
        assert (
            response.status_code,
            data["papers"][0]["citation_count"],
            stored["metadata"]["citation_count"]["total"],
            path.read_bytes(),
        ) == (
            200,
            count,
            count,
            before,
        )

    @pytest.mark.parametrize(
        "canonical_metadata,legacy,expected",
        [
            ({}, 17, 17),
            ({"citation_count": {"total": None}}, 17, 17),
            ({"citation_count": {"total": 0}}, 17, 0),
            ({"citation_count": {"total": 17}}, 99, 17),
        ],
    )
    def test_legacy_citation_fallback_preserves_canonical_zero(
        self,
        _private_context,
        canonical_metadata,
        legacy,
        expected,
    ):
        # Arrange
        root = _private_context["temp_root"] / "legacy-citation-library"
        path = _seed_library(root, paper_id="LEGACY", title="Legacy primary paper")
        stored = json.loads(path.read_text())
        stored["metadata"]["citation"] = {"count": legacy}
        stored["metadata"].update(canonical_metadata)
        path.write_text(json.dumps(stored))
        before = path.read_bytes()
        user = get_user_model()(username="alice")
        # Act
        response = views.library_list(_command_library_request(root, user))
        data = json.loads(response.content)
        # Assert
        assert (
            response.status_code,
            data["papers"][0]["citation_count"],
            path.read_bytes(),
        ) == (
            200,
            expected,
            before,
        )


class TestLibraryCanonicalCommandParser:
    @pytest.mark.parametrize(
        "query,field,value",
        [
            ('-t "Sharp wave"', "title_includes", "Sharp wave"),
            ("--title 'Sharp wave'", "title_includes", "Sharp wave"),
            ('-t -"Sharp wave"', "title_excludes", "Sharp wave"),
            ('-a "Alice Jones"', "author_includes", "Alice Jones"),
            ("--author 'Alice Jones'", "author_includes", "Alice Jones"),
            ('--author -"Alice Jones"', "author_excludes", "Alice Jones"),
            ('-j "Brain Science"', "journal_includes", "Brain Science"),
            ("--journal -'Brain Science'", "journal_excludes", "Brain Science"),
        ],
    )
    def test_quoted_selector_is_one_value(self, _private_context, query, field, value):
        # Arrange
        from scitex_scholar.pipelines.SearchQueryParser import SearchQueryParser

        # Act
        parsed = SearchQueryParser.from_shell_syntax(query).get_filters()
        # Assert
        assert parsed == {field: [value]}

    @pytest.mark.parametrize(
        "query",
        [
            "-ymin 20202",
            "--year-max 20202",
            "-cmin 3.5",
            "--citations-max 2.1",
        ],
    )
    def test_numeric_suffix_is_not_partially_consumed(self, _private_context, query):
        # Arrange
        from scitex_scholar.pipelines.SearchQueryParser import SearchQueryParser

        # Act
        parsed = SearchQueryParser.from_shell_syntax(query).get_filters()
        # Assert
        assert parsed == {"positive_keywords": query.split()}


def test_search_empty_state_visible_before_first_search():
    # Arrange
    body = _compass_index_body()
    # Act
    present = 'id="searchEmptyState"' in body and "Run a search to see results" in body
    hidden_on_submit = (
        "hide(emptyState)"
        in (
            Path(views.__file__).parent / "static" / "scholar" / "js" / "search.js"
        ).read_text()
    )
    # Assert
    assert present and hidden_on_submit


def test_compact_rows_share_one_44px_control_height():
    # Arrange -- brief-04 follow-up: every control OUTSIDE the tall query
    # row (search toolbar, library filter, 208px Details strip) shares the
    # compact 44px floor so rows align old-direct style.
    search_css = (COMPASS_CSS_DIR / "_search.css").read_text()
    sidebar_css = (COMPASS_CSS_DIR / "_sidebar.css").read_text()
    # Act
    scoped = (
        ".search-toolbar-row .form-select" in search_css,
        ".search-toolbar-row .btn-control-library" in search_css,
        ".library-filter .form-select" in search_css,
        ".status-strip__body .form-select" in sidebar_css,
        ".status-strip__body .form-input" in sidebar_css,
    )
    floors = (
        search_css.count("min-height: 44px"),
        sidebar_css.count("min-height: 44px"),
    )
    # Assert
    assert scoped == (True,) * 5 and floors[0] >= 2 and floors[1] >= 1


def test_details_strip_wrapped_rows_stay_legible():
    # Arrange -- brief-05 Details polish: the 208px strip forces wraps;
    # checkboxes pin to the first line, rates sit in a fixed right lane.
    sidebar_css = (COMPASS_CSS_DIR / "_sidebar.css").read_text()
    # Act
    pinned = (
        ".status-strip__body .search-advanced__check" in sidebar_css
        and "align-items: flex-start" in sidebar_css,
        ".status-strip__body .source-rate" in sidebar_css
        and "min-width: 36px" in sidebar_css,
    )
    # Assert
    assert pinned == (True, True)
