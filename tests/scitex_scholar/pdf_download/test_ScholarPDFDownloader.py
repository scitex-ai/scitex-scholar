"""A site that asks to sign in is told once and holds up no other paper."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

playwright = pytest.importorskip("playwright.async_api")

from scitex_scholar.config import ScholarConfig  # noqa: E402
from scitex_scholar.pdf_download.ScholarPDFDownloader import (  # noqa: E402
    ScholarPDFDownloader,
    logger,
)

PDF = b"%PDF-1.4\n%" + b"-" * 5_000 + b"\n%%EOF\n"
SIGN_IN = (
    b"<html><head><title>Sign in | Press</title></head><body><form>"
    b"<input name=u><input type=password name=p></form></body></html>"
)


_TYPES = b"<script>setTimeout(() => {location = '/login/done'}, 7000)</script>"


class _Press(BaseHTTPRequestHandler):
    """Gives /open.pdf; for every other PDF one must sign in below /login.

    Each paper has a sign-in page with a path of its own, as many publishers do.

    The page there signs in by itself when the server has a ``user``, as a person
    would after some seconds: over a step without any sign, back to the article.
    """

    def log_message(self, *arguments):
        pass

    def do_GET(self):
        body, kind = b"", "text/html"
        signed_in = "session=1" in (self.headers["Cookie"] or "")
        if self.path == "/open.pdf" or (signed_in and self.path.endswith(".pdf")):
            body, kind = PDF, "application/pdf"
        elif self.path == "/article":
            body = b"<html><head><title>Ripples</title></head><body>Text</body></html>"
        elif self.path == "/login/done":
            body = b"<html><script>location = '/article'</script></html>"
        elif self.path.startswith("/login"):
            body = SIGN_IN + (_TYPES if self.server.user else b"")
        self.send_response(200 if body else 302)
        if self.path == "/login/done":
            self.send_header("Set-Cookie", "session=1; Path=/")
        if not body:
            paper = self.path.strip("/").removesuffix(".pdf")
            self.send_header("Location", f"/login/{paper}?back={self.path}")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def press():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Press)
    server.user = False
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.address = f"http://127.0.0.1:{server.server_port}"
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def warned():
    """The warnings the user sees."""
    records = []

    class _Keep(logging.Handler):
        def emit(self, record):
            if record.levelno == logging.WARNING:
                records.append(record.getMessage())

    handler = _Keep()
    logger.addHandler(handler)
    yield records
    logger.removeHandler(handler)


@pytest.fixture
def run(chrome, press, warned, tmp_path):
    """Two papers behind the sign-in page and one that is open."""

    async def download(mode):
        async with playwright.async_playwright() as p:
            browser = await p.chromium.launch(**chrome)
            try:
                context = await browser.new_context(accept_downloads=True)
                context._scitex_browser_mode = mode
                downloader = ScholarPDFDownloader(
                    context, config=ScholarConfig(scholar_dir=tmp_path / "home")
                )
                downloader.sign_in_wait_s = 20
                for name in ("one", "two", "open"):
                    await downloader.download_from_url(
                        f"{press.address}/{name}.pdf", tmp_path / f"{name}.pdf"
                    )
            finally:
                await browser.close()

    def start(mode):
        begin = time.monotonic()
        asyncio.run(download(mode))
        stored = sorted(path.name for path in tmp_path.glob("*.pdf"))
        return stored, time.monotonic() - begin

    return start


def _count(warned, words):
    return sum(words in text for text in warned)


def test_an_unseen_browser_goes_on_with_the_next_paper_at_once(run, warned):
    # Arrange
    limit = 60
    # Act
    stored, seconds = run("stealth")
    # Assert
    assert (stored, seconds < limit, _count(warned, "asks you to sign in")) == (
        ["open.pdf"],
        True,
        1,
    )


def test_the_download_goes_on_when_the_user_has_signed_in(run, press, warned):
    # Arrange
    press.user = True
    # Act
    stored, _seconds = run("interactive")
    # Assert
    assert (stored, _count(warned, "Please sign in")) == (
        ["one.pdf", "open.pdf", "two.pdf"],
        1,
    )


def test_a_user_who_does_not_sign_in_is_waited_for_once_per_host(run, warned):
    # Arrange
    limits = (20, 45)
    # Act
    stored, seconds = run("interactive")
    # Assert
    told = [_count(warned, text) for text in ("Please sign in", "Going on without it")]
    assert (stored, told, limits[0] < seconds < limits[1]) == (["open.pdf"], [1, 1], True)
