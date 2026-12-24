"""Smoke import mirror for scitex_scholar.search_engines.individual.ArXivSearchEngine.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

import threading
import time
from types import SimpleNamespace

import pytest


def test_import_ArXivSearchEngine_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.search_engines.individual.ArXivSearchEngine"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


def _gate(**seconds):
    from scitex_scholar.search_engines.individual.ArXivSearchEngine import RequestGate

    return RequestGate(**seconds)


def _answer(status=200):
    return SimpleNamespace(status_code=status, raise_for_status=lambda: None)


def test_requests_go_one_at_a_time_with_a_pause_between_them():
    # Arrange
    gate, spans = _gate(seconds=0.2), []

    def send():
        start = time.monotonic()
        time.sleep(0.05)
        spans.append((start, time.monotonic()))
        return _answer()

    threads = [
        threading.Thread(target=gate.request, args=(send,), daemon=True)
        for _ in range(3)
    ]
    # Act
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
    # Assert
    assert [b[0] - a[1] >= 0.19 for a, b in zip(spans, spans[1:])] == [True, True]


@pytest.mark.parametrize("status", [403, 429, 503])
def test_after_a_refusal_no_further_request_is_sent(status):
    # Arrange
    gate, sent = _gate(seconds=0.0), []

    def send():
        sent.append(status)
        return _answer(status)

    gate.request(send)
    # Act
    try:
        gate.request(send)
    except ConnectionRefusedError:
        sent.append("closed")
    # Assert
    assert sent == [status, "closed"]


def test_the_user_agent_holds_no_mail_address():
    # Arrange
    from scitex_scholar.search_engines.individual.ArXivSearchEngine import (
        ArXivSearchEngine,
    )

    engine = ArXivSearchEngine(email="somebody@example.org")
    # Act
    agent = engine.session.headers["User-Agent"]
    # Assert
    assert agent == "scitex-scholar"
