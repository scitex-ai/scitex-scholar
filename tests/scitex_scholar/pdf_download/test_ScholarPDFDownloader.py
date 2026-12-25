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


class _Press(BaseHTTPRequestHandler):
    """Gives /open.pdf; for every other PDF one must sign in at /login."""

    def log_message(self, *arguments):
        pass

    def do_GET(self):
        body, kind = b"", "text/html"
        if self.path == "/open.pdf":
            body, kind = PDF, "application/pdf"
        elif self.path.startswith("/login"):
            body = SIGN_IN
        self.send_response(200 if body else 302)
        if not body:
            self.send_header("Location", f"/login?back={self.path}")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def press():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Press)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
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

    async def download():
        async with playwright.async_playwright() as p:
            browser = await p.chromium.launch(**chrome)
            try:
                downloader = ScholarPDFDownloader(
                    await browser.new_context(accept_downloads=True),
                    config=ScholarConfig(scholar_dir=tmp_path / "home"),
                )
                return [
                    await downloader.download_from_url(
                        f"{press}/{name}.pdf", tmp_path / f"{name}.pdf"
                    )
                    for name in ("one", "two", "open")
                ]
            finally:
                await browser.close()

    start = time.monotonic()
    got = asyncio.run(download())
    return got, warned, time.monotonic() - start


def test_the_next_paper_is_stored(run, tmp_path):
    # Arrange
    got, _warned, _seconds = run
    # Act
    stored = [path.name for path in tmp_path.glob("*.pdf")]
    # Assert
    assert (got, stored) == ([None, None, tmp_path / "open.pdf"], ["open.pdf"])


def test_the_sign_in_page_is_named_once_and_in_time(run, press):
    # Arrange
    _got, warned, seconds = run
    # Act
    told = [text.split(": ")[-1] for text in warned if "asks you to sign in" in text]
    # Assert
    assert (told, seconds < 60) == ([f"{press}/login"], True)
