"""What a browser downloads is stored as the PDF only when it is one."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path

import pytest

from scitex_scholar.pdf_download.strategies import _saved_pdf
from scitex_scholar.pdf_download.strategies._saved_pdf import save_download_if_pdf

PDF = b"%PDF-1.7 a paper"


class _Download:
    """A finished download of the browser; it writes its bytes where it is told."""

    def __init__(self, content: bytes):
        self.content = content

    async def save_as(self, path):
        Path(path).write_bytes(self.content)


@pytest.mark.parametrize(
    "content, stored",
    [
        (PDF, [("paper.pdf", PDF)]),
        (b"\n\n" + PDF, [("paper.pdf", b"\n\n" + PDF)]),
        (b"PK\x03\x04 an archive", []),
        (b"<html>Please sign in</html>", []),
        (b"", []),
    ],
    ids=["pdf", "pdf-after-blank-lines", "archive", "web-page", "empty"],
)
def test_only_a_pdf_is_stored(tmp_path, content, stored):
    # Arrange
    download = _Download(content)
    # Act
    asyncio.run(save_download_if_pdf(download, tmp_path / "paper.pdf"))
    # Assert
    assert [(p.name, p.read_bytes()) for p in tmp_path.iterdir()] == stored


def test_a_wrong_file_does_not_replace_the_pdf_that_is_there(tmp_path):
    # Arrange
    (tmp_path / "paper.pdf").write_bytes(PDF)
    # Act
    taken = asyncio.run(save_download_if_pdf(_Download(b"PK"), tmp_path / "paper.pdf"))
    # Assert
    assert (taken, (tmp_path / "paper.pdf").read_bytes()) == (False, PDF)


class _BrokenDownload(_Download):
    """The connection ends after a part of the file."""

    async def save_as(self, path):
        await super().save_as(path)
        raise ConnectionError("the browser has gone")


def test_a_download_that_breaks_off_leaves_nothing(tmp_path):
    # Arrange
    download = _BrokenDownload(PDF)
    # Act
    with suppress(ConnectionError):
        asyncio.run(save_download_if_pdf(download, tmp_path / "paper.pdf"))
    # Assert
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "message, download",
    [
        ("Page.goto: net::ERR_ABORTED at http://127.0.0.1/a.pdf", True),
        ("Page.goto: Download is starting", True),
        ("Page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1/a.pdf", False),
    ],
)
def test_the_browser_tells_that_an_address_is_a_download(message, download):
    # Arrange
    error = RuntimeError(message)
    # Act
    told = _saved_pdf.tells_of_download(error)
    # Assert
    assert told is download
