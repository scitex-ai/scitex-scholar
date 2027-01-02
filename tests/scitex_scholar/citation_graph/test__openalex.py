"""Build citation links from OpenAlex records."""

import pytest

from scitex_scholar.citation_graph import build_openalex_citation_graph
from scitex_scholar.citation_graph._openalex import _graph_from_works


def test_graph_from_records_keeps_observed_edges_between_known_dois():
    # Arrange
    seed = "10.1234/seed"
    citing = "10.1234/citer"
    records = {
        "W1": {"doi": seed, "referenced_works": []},
        "W2": {
            "doi": f"https://doi.org/{citing}",
            "referenced_works": ["https://openalex.org/W1", "https://openalex.org/W3"],
        },
        "W3": {"doi": None, "referenced_works": []},
    }

    # Act
    graph = _graph_from_works(records, {"W1": seed}, {"source": "OpenAlex"})

    # Assert
    assert (
        graph.seed_dois,
        [node.doi for node in graph.nodes],
        [(edge.source, edge.target) for edge in graph.edges],
    ) == ([seed], [seed, citing], [(citing, seed)])


def test_rejects_invalid_doi_before_fetch():
    # Arrange
    invalid_doi = "not-a-doi"

    # Act
    # Assert
    with pytest.raises(ValueError, match="^Supply at least one valid seed DOI[.]$"):
        build_openalex_citation_graph(invalid_doi)
