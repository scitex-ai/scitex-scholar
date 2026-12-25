"""A real browser fetches PDFs from a web server of this machine."""

from __future__ import annotations

import asyncio
import glob
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

playwright = pytest.importorskip("playwright.async_api")

from scitex_scholar.pdf_download.strategies import (  # noqa: E402
    try_download_direct_async,
)

PDF = b"%PDF-1.4\n%" + b"-" * 200_000 + b"\n%%EOF\n"
SIGN_IN = b"<html><body><form>Please sign in<input name=user></form></body></html>"
PARTS = 8


class _Site(BaseHTTPRequestHandler):
    """``/<how>.pdf``: the address says how the PDF is served."""

    def log_message(self, *arguments):
        pass

    def do_GET(self):
        how = self.path.strip("/").split(".")[0]
        if how in ("sign-in", "frame"):
            frame = b"<html><body><iframe src='/viewer.pdf'></iframe></body></html>"
            return self._send(SIGN_IN if how == "sign-in" else frame, "text/html")
        if how == "session" and "user=me" not in (self.headers["Cookie"] or ""):
            return self._send(SIGN_IN, "text/html")
        self._send(PDF, "application/pdf", how)

    def _send(self, content, kind, how=""):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        if how in ("file", "slow", "stuck"):
            self.send_header("Content-Disposition", "attachment; filename=p.pdf")
        self.end_headers()
        size = len(content) // PARTS + 1
        for start in range(0, len(content), size):
            self.wfile.write(content[start : start + size])
            self.wfile.flush()
            if how.startswith("slow"):
                time.sleep(1.5)
            if how == "stuck" and start:
                self.server.ended.wait(30)
                return


@pytest.fixture
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    server.ended = threading.Event()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.ended.set()
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def chrome():
    """How to start the Chrome or Chromium of this machine, with its PDF viewer."""
    found = [
        *glob.glob(
            os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")
        ),
        *filter(os.path.exists, ("/usr/bin/google-chrome", "/usr/bin/chromium")),
    ]
    if not found and os.environ.get("GITHUB_ACTIONS"):
        pytest.fail(
            "These tests must run on GitHub, but this machine has no Chrome. Install "
            "one before the tests: python -m playwright install chromium"
        )
    if not found:
        pytest.skip("no Chrome on this machine")
    return {
        "executable_path": found[0],
        "ignore_default_args": ["--headless"],
        "args": ["--headless=new", "--no-sandbox", "--disable-gpu"],
    }


def _fetch(chrome, address, path, **limits):
    async def run():
        async with playwright.async_playwright() as p:
            browser = await p.chromium.launch(**chrome)
            try:
                context = await browser.new_context(accept_downloads=True)
                site = address.rsplit("/", 1)[0]
                await context.add_cookies([{"name": "user", "value": "me", "url": site}])
                return await try_download_direct_async(context, address, path, **limits)
            finally:
                await browser.close()

    return asyncio.run(run())


@pytest.mark.parametrize("how", ["file", "viewer", "frame", "session"])
def test_the_pdf_is_stored_however_the_browser_takes_it(chrome, site, tmp_path, how):
    # Arrange
    path = tmp_path / "paper.pdf"
    # Act
    _fetch(chrome, f"{site}/{how}.pdf", path)
    # Assert
    assert [(p.name, p.read_bytes() == PDF) for p in tmp_path.iterdir()] == [
        ("paper.pdf", True)
    ]


@pytest.mark.parametrize("how", ["slow", "slow-viewer"])
def test_a_slow_download_that_goes_on_is_waited_for(chrome, site, tmp_path, how):
    # Arrange
    path = tmp_path / "paper.pdf"
    # Act
    _fetch(chrome, f"{site}/{how}.pdf", path, no_progress_s=4)
    # Assert
    assert path.is_file() and path.read_bytes() == PDF


@pytest.mark.parametrize("how", ["sign-in", "stuck"])
def test_nothing_is_stored_without_a_whole_pdf(chrome, site, tmp_path, how):
    # Arrange
    path = tmp_path / "paper.pdf"
    # Act
    got = _fetch(chrome, f"{site}/{how}.pdf", path, no_progress_s=3)
    # Assert
    assert (got, list(tmp_path.iterdir())) == (None, [])
