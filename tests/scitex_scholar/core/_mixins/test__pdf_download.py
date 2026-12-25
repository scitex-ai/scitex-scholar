"""PDFs downloaded by DOI are stored with the paper that has this DOI."""

import asyncio
import json
import threading
from contextlib import suppress
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

pytest.importorskip("playwright")

from scitex_scholar.config import ScholarConfig  # noqa: E402
from scitex_scholar.core import Scholar  # noqa: E402

DOI = "10.5000/ripples.2020"
RECORD = {
    "metadata": {
        "id": {"doi": DOI},
        "basic": {"title": "Ripples", "authors": ["John Smith"], "year": 2020},
        "publication": {"journal": "Brain"},
    }
}
FLAT = {"doi": DOI, "title": "Ripples", "authors": ["John Smith"], "year": 2020}
PDF = b"%PDF-1.4\n%%EOF\n"


class PlainDownloader:
    """Fetches an address with no browser."""

    async def download_from_url(self, pdf_url, output_path, doi=None):
        try:
            Path(output_path).write_bytes(urlopen(pdf_url, timeout=5).read())
        except HTTPError:
            return None
        return output_path


@pytest.fixture
def server(tmp_path):
    """A web server of this machine with one PDF."""
    site = tmp_path / "site"
    site.mkdir()
    (site / "paper.pdf").write_bytes(PDF)
    handler = partial(SimpleHTTPRequestHandler, directory=str(site))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def scholar(tmp_path):
    return Scholar(config=ScholarConfig(scholar_dir=tmp_path / "home"), project="p1")


def _store(scholar, record, paper_id="ABCD1234"):
    """A paper stored under an id that an earlier version gave it."""
    folder = scholar.config.get_library_master_dir() / paper_id
    folder.mkdir(parents=True)
    text = record if isinstance(record, str) else json.dumps(record)
    (folder / "metadata.json").write_text(text)
    return folder


def _download(scholar, *urls):
    return asyncio.run(
        scholar._download_into_library(DOI.upper(), list(urls), PlainDownloader())
    )


@pytest.mark.parametrize("record", [RECORD, FLAT], ids=["record", "early-record"])
def test_the_pdf_lies_beside_the_record_of_its_paper(scholar, server, record):
    # Arrange
    folder = _store(scholar, record)
    # Act
    _download(scholar, {"url": f"{server}/missing.pdf"}, {"url": f"{server}/paper.pdf"})
    # Assert
    assert [path.read_bytes() for path in folder.glob("*.pdf")] == [PDF]


@pytest.mark.parametrize("record", [RECORD, FLAT], ids=["record", "early-record"])
def test_the_record_names_the_pdf_and_keeps_the_rest(scholar, server, record):
    # Arrange
    folder = _store(scholar, record)
    # Act
    stored = _download(scholar, f"{server}/paper.pdf")
    # Assert
    kept = json.loads((folder / "metadata.json").read_text())["metadata"]
    found = (kept["path"]["pdfs"], kept["basic"]["authors"], kept["basic"]["title"])
    assert found == ([str(stored)], ["John Smith"], "Ripples")


def test_a_pdf_that_may_be_of_another_paper_replaces_none(scholar, server):
    # Arrange
    folder = _store(scholar, RECORD)
    (folder / "DOI_10.5000_ripples.2020.pdf").write_bytes(b"%PDF-1.4 of this paper")
    # Act
    stored = _download(scholar, f"{server}/paper.pdf")
    # Assert
    assert (stored, [p.read_bytes() for p in folder.glob("*.pdf")]) == (
        None,
        [b"%PDF-1.4 of this paper"],
    )


@pytest.mark.parametrize("engines", [["automated", "manual_import"], []])
def test_a_pdf_the_record_names_already_stays_named(scholar, server, engines):
    # Arrange
    old = ["/moved/ABCD1234/DOI_10.5000_ripples.2020.pdf", "/moved/ABCD1234/mine.pdf"]
    path = {"pdfs": old, "pdfs_engines": engines}
    folder = _store(scholar, {"metadata": {**RECORD["metadata"], "path": path}})
    # Act
    stored = _download(scholar, f"{server}/paper.pdf")
    # Assert
    named = json.loads((folder / "metadata.json").read_text())["metadata"]["path"]
    assert (named["pdfs"], named["pdfs_engines"]) == (
        [str(stored), "/moved/ABCD1234/mine.pdf"],
        ["automated", *(engines[1:] or ["unknown"])],
    )


def test_no_paper_is_made_when_nothing_could_be_downloaded(scholar, server):
    # Arrange
    master = scholar.config.get_library_master_dir()
    # Act
    _download(scholar, f"{server}/missing.pdf")
    # Assert
    assert list(master.glob("*")) == []


def test_a_pdf_leaves_a_record_that_cannot_be_read_as_it_is(scholar, server):
    # Arrange
    paper_id = scholar.config.path_manager.get_paper_storage_paths(doi=DOI)[2]
    scholar.config.get_library_master_dir().joinpath(paper_id).rmdir()
    folder = _store(scholar, "{ half a rec", paper_id)
    # Act
    with suppress(ValueError):
        _download(scholar, f"{server}/paper.pdf")
    # Assert
    assert {path.name: path.read_text() for path in folder.iterdir()} == {
        "metadata.json": "{ half a rec"
    }
