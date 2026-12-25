"""A paper is processed by its DOI, without a browser if the library has it in full."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("playwright")

from scitex_scholar.config import ScholarConfig  # noqa: E402
from scitex_scholar.core import Scholar  # noqa: E402

DOI = "10.5000/ripples.2020"


@pytest.fixture
def scholar(tmp_path):
    """A library with one paper, stored under the id of an earlier version."""
    scholar = Scholar(config=ScholarConfig(scholar_dir=tmp_path), project="p1")
    folder = scholar.config.get_library_master_dir() / "ABCD1234"
    folder.mkdir(parents=True)
    metadata = {
        "id": {"doi": DOI},
        "basic": {"title": "Ripples", "authors": ["John Smith"], "year": 2020},
        "url": {"pdfs": [{"url": "http://127.0.0.1:9/paper.pdf", "source": "test"}]},
    }
    (folder / "metadata.json").write_text(json.dumps({"metadata": metadata}))
    (folder / "paper.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    return scholar


@pytest.mark.parametrize("doi", [DOI, DOI.upper()])
def test_a_stored_paper_is_found_by_its_doi(scholar, doi):
    # Arrange
    known = "Ripples"
    # Act
    paper = scholar.process_paper(doi=doi)
    # Assert
    assert paper.metadata.basic.title == known


def test_the_project_gets_a_link_to_the_stored_paper(scholar):
    # Arrange
    project = scholar.config.get_library_project_dir("p1")
    # Act
    scholar.process_paper(doi=DOI)
    # Assert
    assert [p.resolve().name for p in project.iterdir() if p.is_symlink()] == [
        "ABCD1234"
    ]


# ----------------------------------------
# A PDF that is not in the library yet
# ----------------------------------------
PDF = b"%PDF-1.4\n%" + b"-" * 5_000 + b"\n%%EOF\n"


class _Press(BaseHTTPRequestHandler):
    def log_message(self, *arguments):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(PDF)))
        self.end_headers()
        self.wfile.write(PDF)


class _PlainBrowser:
    """Starts the Chrome of this machine, with no account and no profile."""

    def __init__(self, options):
        self.options = options

    async def get_authenticated_browser_and_context_async(self):
        from playwright.async_api import async_playwright

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(**self.options)
        return self.browser, await self.browser.new_context(accept_downloads=True)

    async def close(self):
        await self.browser.close()
        await self.playwright.stop()


@pytest.fixture
def address():
    """A PDF on a web server of this machine."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Press)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/paper.pdf"
    server.shutdown()
    server.server_close()


def test_a_downloaded_pdf_is_named_first_and_the_others_stay(scholar, address, chrome):
    # Arrange
    folder = scholar.config.get_library_master_dir() / "ABCD1234"
    (folder / "paper.pdf").unlink()
    record = json.loads((folder / "metadata.json").read_text())
    mine = "/moved/ABCD1234/mine.pdf"
    record["metadata"]["path"] = {"pdfs": [mine], "pdfs_engines": ["zotero"]}
    record["metadata"]["url"]["pdfs"][0]["url"] = address
    (folder / "metadata.json").write_text(json.dumps(record))

    class PlainScholar(Scholar):
        _browser_manager = _PlainBrowser(chrome)

    # Act
    PlainScholar(config=scholar.config, project="p1").process_paper(doi=DOI)
    # Assert
    named = json.loads((folder / "metadata.json").read_text())["metadata"]["path"]
    assert (named["pdfs"], named["pdfs_engines"]) == (
        [str(folder / "main.pdf"), mine],
        ["automated", "zotero"],
    )


def test_the_record_names_the_project_at_once(scholar):
    # Arrange
    record = scholar.config.get_library_master_dir() / "ABCD1234" / "metadata.json"
    # Act
    scholar.process_paper(doi=DOI)
    # Assert
    assert json.loads(record.read_text())["container"]["projects"] == ["p1"]
