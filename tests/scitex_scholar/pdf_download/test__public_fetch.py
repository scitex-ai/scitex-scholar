"""Fetching from public addresses only: real requests to a real local server."""

from __future__ import annotations

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scitex_scholar.pdf_download._public_fetch import (
    AddressRefused,
    fetch_public,
    is_public,
)
from scitex_scholar.pdf_download.strategies.open_access_download import (
    try_download_open_access_async,
)

PDF = b"%PDF-1.4\n" + b"0" * 2000


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.asked.append(self.path)
        if self.path.startswith("/to/"):
            self.send_response(302)
            self.send_header("Location", self.server.targets[self.path])
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.end_headers()
        self.wfile.write(PDF)

    def log_message(self, *_args):
        pass


@pytest.fixture
def server():
    running = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    running.asked, running.targets = [], {}
    running.url = f"http://127.0.0.1:{running.server_port}"
    thread = threading.Thread(target=running.serve_forever, daemon=True)
    thread.start()
    yield running
    running.shutdown()
    running.server_close()


def anywhere(_address):
    return True


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1%eth0",
        "fd00::1",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
    ],
)
def test_an_address_of_a_private_network_is_not_public(address):
    # Arrange
    # Act
    public = is_public(address)
    # Assert
    assert public is False


@pytest.mark.parametrize("address", ["1.1.1.1", "2606:4700:4700::1111"])
def test_an_address_of_the_internet_is_public(address):
    # Arrange
    # Act
    public = is_public(address)
    # Assert
    assert public is True


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_a_server_on_this_machine_is_not_asked(server, host):
    # Arrange
    url = f"http://{host}:{server.server_port}/paper.pdf"
    # Act
    try:
        asyncio.run(fetch_public(url))
    except AddressRefused:
        pass
    # Assert
    assert server.asked == []


@pytest.mark.parametrize("url", ["file:///etc/hostname", "ftp://example.org/a", "x"])
def test_only_web_addresses_are_fetched(url):
    # Arrange
    # Act
    # Assert
    with pytest.raises(AddressRefused):
        asyncio.run(fetch_public(url))


def test_a_redirect_is_followed_to_an_allowed_address(server):
    # Arrange
    server.targets["/to/paper"] = "/paper.pdf"
    # Act
    fetched = asyncio.run(fetch_public(server.url + "/to/paper", allowed=anywhere))
    # Assert
    assert (fetched.status, fetched.body) == (200, PDF)


def test_a_redirect_to_a_refused_address_is_not_followed(server):
    # Arrange
    second = f"http://localhost:{server.server_port}/paper.pdf"
    server.targets["/to/second"] = second
    looked_at = []

    def only_the_first(address):
        looked_at.append(address)
        return len(looked_at) == 1

    # Act
    try:
        asyncio.run(fetch_public(server.url + "/to/second", allowed=only_the_first))
    except AddressRefused:
        pass
    # Assert
    assert server.asked == ["/to/second"]


def test_redirects_without_an_end_are_refused(server):
    # Arrange
    server.targets["/to/itself"] = "/to/itself"
    # Act
    # Assert
    with pytest.raises(AddressRefused):
        asyncio.run(fetch_public(server.url + "/to/itself", allowed=anywhere))


def test_a_file_over_the_limit_is_refused(server):
    # Arrange
    url = server.url + "/paper.pdf"
    # Act
    # Assert
    with pytest.raises(AddressRefused):
        asyncio.run(fetch_public(url, allowed=anywhere, max_bytes=100))


def test_the_open_access_download_does_not_ask_this_machine(server, tmp_path):
    # Arrange
    target = tmp_path / "paper.pdf"
    url = server.url + "/paper.pdf"
    # Act
    result = asyncio.run(try_download_open_access_async(url, target))
    # Assert
    assert (result, target.exists(), server.asked) == (None, False, [])


# EOF
