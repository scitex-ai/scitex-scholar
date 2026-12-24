"""OpenAlex lookups by DOI, against a local HTTP server."""

from __future__ import annotations

import http.server
import json
import threading

import pytest

from scitex_scholar.metadata_engines.individual.OpenAlexEngine import OpenAlexEngine

DOI = "10.1038/sdata.2016.18"
# Shape of https://api.openalex.org/works/doi:10.1038/sdata.2016.18
WORK = {
    "doi": f"https://doi.org/{DOI}",
    "title": "The FAIR Guiding Principles",
    "publication_year": 2016,
    "primary_location": {
        "landing_page_url": f"https://doi.org/{DOI}",
        "pdf_url": "https://www.nature.com/articles/sdata201618.pdf",
        "source": {
            "display_name": "Scientific Data",
            "issn_l": "2052-4463",
            "host_organization_name": "Nature Portfolio",
        },
    },
}


@pytest.fixture
def engine():
    """An engine whose service knows one work under two DOIs."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (stdlib hook name)
            known = self.path.lower() in (
                f"/works/doi:{DOI}",
                "/works/doi:10.1/other",
            )
            body = json.dumps(WORK if known else {}).encode()
            self.send_response(200 if known else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    engine = OpenAlexEngine()
    engine.base_url = f"http://127.0.0.1:{server.server_address[1]}/works"
    yield engine
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize(
    "field, value",
    [
        ("journal", "Scientific Data"),
        ("issn", "2052-4463"),
        ("publisher", "Nature Portfolio"),
    ],
)
def test_the_venue_of_the_work_is_read(engine, field, value):
    # Arrange
    doi = DOI
    # Act
    record = engine.search(doi=doi)
    # Assert
    assert record["publication"][field] == value


def test_a_doi_is_matched_without_regard_to_case(engine):
    # Arrange
    doi = "10.1038/SDATA.2016.18"
    # Act
    record = engine.search(doi=doi)
    # Assert
    assert record["basic"]["title"] == "The FAIR Guiding Principles"


def test_a_record_of_another_doi_is_not_an_answer(engine):
    # Arrange
    doi = "10.1/other"
    # Act
    record = engine.search(doi=doi)
    # Assert
    assert record["basic"]["title"] is None
