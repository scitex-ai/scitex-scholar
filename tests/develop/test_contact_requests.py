"""Inspect prepared requests with an in-process transport and no network."""

import os
from urllib.parse import parse_qs, urlsplit

import pytest
from requests import Response
from requests.adapters import BaseAdapter

from scitex_scholar.metadata_engines.ScholarEngine import ScholarEngine
from scitex_scholar.search_engines.individual.BioRxivSearchEngine import (
    BioRxivSearchEngine,
)
from scitex_scholar.search_engines.individual.DOAJSearchEngine import DOAJSearchEngine
from scitex_scholar.search_engines.individual.PLOSSearchEngine import PLOSSearchEngine

IDENTITY = "scitex-scholar (+https://github.com/scitex-ai/scitex-scholar)"
OWN_ADDRESS = "reader@example.org"


class RecordingTransport(BaseAdapter):
    """Keep the requests that would leave the process and return an empty result."""

    def __init__(self, session):
        self.requests = []
        session.mount("https://", self)
        session.mount("http://", self)

    def send(self, request, **kwargs):
        self.requests.append(request)
        response = Response()
        response.status_code = 200
        response.url = request.url
        response.request = request
        response._content = b"{}"
        return response

    def close(self):
        pass

    def summaries(self):
        summaries = []
        for request in self.requests:
            url = urlsplit(request.url)
            query = parse_qs(url.query, keep_blank_values=True)
            wire_text = str((request.url, dict(request.headers), request.body)).lower()
            retired = {
                name for name in ("scitex.io", "example.com") if name in wire_text
            }
            summaries.append(
                (
                    url.hostname,
                    request.headers["User-Agent"],
                    query.get("email", []) + query.get("mailto", []),
                    retired,
                )
            )
        return summaries


@pytest.fixture
def contact_unset():
    previous = os.environ.pop("SCHOLAR_EMAIL", None)
    try:
        yield
    finally:
        if previous is not None:
            os.environ["SCHOLAR_EMAIL"] = previous


@pytest.mark.parametrize(
    "engine_class,host",
    [
        (BioRxivSearchEngine, "api.biorxiv.org"),
        (DOAJSearchEngine, "doaj.org"),
        (PLOSSearchEngine, "api.plos.org"),
    ],
)
@pytest.mark.parametrize(
    "email,agent",
    [(None, IDENTITY), (OWN_ADDRESS, f"{IDENTITY} (mailto:{OWN_ADDRESS})")],
)
def test_keyword_search_contact_in_recorded_request(
    engine_class, host, email, agent, contact_unset
):
    # Arrange
    engine = engine_class(email=email)
    transport = RecordingTransport(engine.session)

    # Act
    engine.search_by_keywords("stellar mass", max_results=1)

    # Assert
    assert transport.summaries() == [(host, agent, [], set())]


@pytest.mark.parametrize(
    "name,host",
    [
        ("CrossRef", "api.crossref.org"),
        ("OpenAlex", "api.openalex.org"),
        ("PubMed", "eutils.ncbi.nlm.nih.gov"),
    ],
)
def test_bibtex_enrichment_default_contact_in_recorded_request(
    name, host, contact_unset
):
    # Arrange
    enrichment = ScholarEngine(use_cache=False)
    engine = enrichment._get_engine(name)
    transport = RecordingTransport(engine.session)

    # Act
    engine.search(title="stellar mass", max_results=1)

    # Assert
    assert transport.summaries() == [(host, IDENTITY, [], set())]
