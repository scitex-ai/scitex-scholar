"""An open-access PDF comes from a public address (scitex_web.public_fetch checks it)."""

from __future__ import annotations

import asyncio
import functools
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from scitex_web.public_fetch import fetch_public, public_addresses

from scitex_scholar.pdf_download.strategies.open_access_download import (
    try_download_open_access_async,
)

PDF = b"%PDF-1.4\n" + b"0" * 2000


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.asked.append(self.path)
        if self.path == "/inside":
            self.send_response(302)
            self.send_header("Location", "http://10.0.0.5/paper.pdf")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.end_headers()
        self.wfile.write(PDF if self.path == "/paper.pdf" else b"<html>" + b" " * 2000)

    def log_message(self, *_args):
        pass


@pytest.fixture
def server():
    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    running.asked = []
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield running
    running.shutdown()
    running.server_close()


def _look_up(host, port):
    """The site of the test is on this machine; every other host is checked."""
    if host == "papers.example":
        return [(socket.AF_INET, "127.0.0.1")]
    return public_addresses(host, port)


def _download(server, path, target, host="papers.example", **more):
    url = f"http://{host}:{server.server_port}{path}"
    return asyncio.run(try_download_open_access_async(url, target, timeout=10, **more))


FETCH = {"fetch": functools.partial(fetch_public, _resolver=_look_up)}


def test_the_pdf_of_a_public_address_is_saved(server, tmp_path):
    # Arrange
    target = tmp_path / "paper.pdf"
    # Act
    _download(server, "/paper.pdf", target, **FETCH)
    # Assert
    assert target.read_bytes() == PDF


@pytest.mark.parametrize("path", ["/inside", "/page"])
def test_nothing_is_saved_from_an_inner_address_or_a_page(server, tmp_path, path):
    # Arrange
    target = tmp_path / "paper.pdf"
    # Act
    result = _download(server, path, target, **FETCH)
    # Assert
    assert (result, target.exists()) == (None, False)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_the_open_access_download_does_not_ask_this_machine(server, tmp_path, host):
    # Arrange
    target = tmp_path / "paper.pdf"
    # Act
    result = _download(server, "/paper.pdf", target, host=host)
    # Assert
    assert (result, target.exists(), server.asked) == (None, False, [])


# EOF
