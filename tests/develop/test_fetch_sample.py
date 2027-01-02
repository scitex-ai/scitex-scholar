"""Exercise sample downloads through a recording transport without network."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from click.testing import CliRunner
from requests import Response, Session
from requests.adapters import BaseAdapter

from scitex_scholar._cli_main import cli
from scitex_scholar._sample import (
    _digest,
    _fetch_sample,
    _sample_graph,
    load_sample,
    sample_citation_graph,
)

SEED = "10.1234/catalog"
DISCOVERY = "10.1234/discovery"
SOURCE = "https://api.openalex.org/works"
WORKS = [
    {
        "id": "https://openalex.org/W1",
        "doi": SEED,
        "title": "Star catalogue",
        "publication_year": 2023,
        "referenced_works": [],
        "primary_location": {
            "source": {"type": "journal", "display_name": "Star Research"}
        },
        "abstract_inverted_index": {"A": [0], "catalogue": [1]},
    },
    {
        "id": "https://openalex.org/W2",
        "doi": DISCOVERY,
        "title": "Black hole discovery",
        "publication_year": 2024,
        "referenced_works": ["https://openalex.org/W1"],
        "primary_location": {
            "source": {"type": "journal", "display_name": "Star Research"}
        },
        "abstract_inverted_index": {"Dormant": [0], "companion": [1]},
    },
]


def manifest():
    data = {
        "date": "2027-01-02",
        "seed": SEED,
        "dois": [SEED, DISCOVERY],
        "expected_papers": 2,
        "source": SOURCE,
    }
    return {**data, "baseline_sha256": _digest(_sample_graph(data, WORKS))}


class SampleTransport(BaseAdapter):
    def __init__(self, session, works):
        self.url = None
        self.headers = {}
        self.works = works
        session.mount("https://", self)

    def send(self, request, **kwargs):
        self.url, self.headers = request.url, request.headers
        response = Response()
        response.status_code = 200
        response._content = json.dumps({"results": self.works}).encode()
        response._content_consumed = True
        return response

    def close(self):
        pass


def test_fetch_sample_dry_run_has_no_output_files(tmp_path):
    # Arrange
    folder = tmp_path / "preview"

    # Act
    result = CliRunner().invoke(cli, ["fetch-sample", "--to", str(folder), "--dry-run"])

    # Assert
    assert (result.exit_code, "CC0 1.0" in result.output, folder.exists()) == (
        0,
        True,
        False,
    )


def test_fetch_sample_asks_once_before_creating_files(tmp_path):
    # Arrange
    folder = tmp_path / "declined"

    # Act
    result = CliRunner().invoke(cli, ["fetch-sample", "--to", str(folder)], input="n\n")

    # Assert
    assert (
        result.output.count("Download the sample?"),
        result.exit_code,
        folder.exists(),
    ) == (
        1,
        1,
        False,
    )


def test_sample_prepared_request_is_anonymous(tmp_path):
    # Arrange
    with Session() as session:
        transport = SampleTransport(session, WORKS)

        # Act
        _fetch_sample(tmp_path / "sample", manifest(), session)

    # Assert
    query = parse_qs(urlsplit(transport.url).query)
    assert (set(query), query["filter"], transport.headers["User-Agent"]) == (
        {"filter", "per-page", "select"},
        [f"doi:{SEED}|{DISCOVERY}"],
        "scitex-scholar (+https://github.com/scitex-ai/scitex-scholar)",
    )


def test_saved_sample_search_finds_paper_offline(tmp_path):
    # Arrange
    with Session() as session:
        SampleTransport(session, WORKS)
        folder = _fetch_sample(tmp_path, manifest(), session)

    # Act
    result = CliRunner().invoke(
        cli, ["search", "dormant companion year:2024-2024", "--sample", str(folder)]
    )

    # Assert
    assert (result.exit_code, result.output.splitlines()[0]) == (
        0,
        f"1. Black hole discovery (2024) {DISCOVERY}",
    )


def test_saved_map_preserves_citation_direction(tmp_path):
    # Arrange
    with Session() as session:
        SampleTransport(session, WORKS)
        folder = _fetch_sample(tmp_path, manifest(), session)

    # Act
    graph = sample_citation_graph(folder)

    # Assert
    assert [(edge.source, edge.target) for edge in graph.edges] == [(DISCOVERY, SEED)]


def test_changed_records_warn_and_are_saved(tmp_path, capsys):
    # Arrange
    new_works = [WORKS[0], {**WORKS[1], "title": "Updated discovery"}]

    # Act
    with Session() as session:
        SampleTransport(session, new_works)
        folder = _fetch_sample(tmp_path / "sample", manifest(), session)

    # Assert
    assert (
        capsys.readouterr().err.splitlines(),
        sample_citation_graph(folder).nodes[1].title,
    ) == (
        ["OpenAlex records changed since the sample date. Using the current records."],
        "Updated discovery",
    )


def test_sample_stops_if_a_doi_disappears(tmp_path):
    # Arrange
    folder = tmp_path / "sample"
    with Session() as session:
        SampleTransport(session, WORKS[:1])

        # Act
        # Assert
        with pytest.raises(RuntimeError, match=DISCOVERY):
            _fetch_sample(folder, manifest(), session)


@pytest.mark.parametrize(
    "field",
    ["title", "publication_year", "primary_location", "abstract_inverted_index"],
)
def test_sample_stops_if_required_metadata_disappears(tmp_path, field):
    # Arrange
    partial = {**WORKS[1], field: None}
    with Session() as session:
        SampleTransport(session, [WORKS[0], partial])

        # Act
        # Assert
        with pytest.raises(RuntimeError, match=f"abstract: {DISCOVERY}"):
            _fetch_sample(tmp_path / "sample", manifest(), session)


def test_sample_refuses_an_existing_database(tmp_path):
    # Arrange
    existing = tmp_path / "my-papers.sqlite"
    existing.write_bytes(b"existing library")
    # Act
    result = CliRunner().invoke(cli, ["fetch-sample", "--yes", "--to", str(tmp_path)])

    # Assert
    assert (
        existing.read_bytes(),
        result.exit_code,
        "empty folder" in result.output,
    ) == (
        b"existing library",
        1,
        True,
    )


def test_sample_rejects_a_checksum_mismatch(tmp_path):
    # Arrange
    with Session() as session:
        SampleTransport(session, WORKS)
        folder = _fetch_sample(tmp_path / "sample", manifest(), session)
    path = folder / "openalex-sample.json"
    path.write_text(path.read_text().replace("Star catalogue", "Star search"))

    # Act
    # Assert
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_sample(folder)
