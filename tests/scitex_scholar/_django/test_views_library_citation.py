"""Slice 8 (old-direct unification): single-paper citation endpoint.

Old-direct parity gap, measured 2026-10-19: hub's export ``get_citation``
serves one paper's formatted citation (?paper_id + format) while the leaf
only exports the whole library (or builds BibTeX client-side for search
rows). This slice adds ``GET /api/library/citation`` (?library_id=,
?format= over the library export formats incl. csv): the formatted
citation string for copy-paste, 404 for unknown papers. Library roots bind
via ``request.scholar_library_root``.

House rule STX-TQ007: one assertion per pin -- multi-part outcomes ride
a single tuple comparison.
"""

import csv
import io
import json
from pathlib import Path

from django.test import RequestFactory

from scitex_scholar._django import views


def _make_paper(root: Path, paper_id: str = "CIT00001") -> None:
    paper_dir = root / "MASTER" / paper_id
    paper_dir.mkdir(parents=True, exist_ok=True)
    (paper_dir / "metadata.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "id": {"doi": "10.1/cite"},
                    "basic": {
                        "title": "Cited Paper",
                        "authors": ["C. Itation"],
                        "year": 2022,
                        "abstract": "An abstract.",
                    },
                    "publication": {"journal": "J. Cite"},
                }
            }
        )
    )


def _req(root: Path, params: dict):
    req = RequestFactory().get("/api/library/citation", params)
    req.scholar_library_root = str(root)
    return req


def test_citation_bibtex_carries_title_and_doi(tmp_path):
    # Arrange
    _make_paper(tmp_path)
    # Act
    resp = views.library_citation(
        _req(tmp_path, {"library_id": "CIT00001", "format": "bibtex"})
    )
    # Assert
    body = json.loads(resp.content)
    assert (
        resp.status_code,
        "Cited Paper" in body["citation"],
        "10.1/cite" in body["citation"],
        body["format"],
    ) == (200, True, True, "bibtex")


def test_citation_csv_returns_header_and_row(tmp_path):
    # Arrange
    _make_paper(tmp_path)
    # Act
    resp = views.library_citation(
        _req(tmp_path, {"library_id": "CIT00001", "format": "csv"})
    )
    # Assert
    rows = list(csv.DictReader(io.StringIO(json.loads(resp.content)["citation"])))
    assert [r["Title"] for r in rows] == ["Cited Paper"]


def test_citation_rejects_unsupported_format(tmp_path):
    # Arrange
    _make_paper(tmp_path)
    # Act
    resp = views.library_citation(
        _req(tmp_path, {"library_id": "CIT00001", "format": "csljson"})
    )
    # Assert
    assert resp.status_code == 400


def test_citation_unknown_paper_is_404(tmp_path):
    # Arrange
    _make_paper(tmp_path)
    # Act
    resp = views.library_citation(
        _req(tmp_path, {"library_id": "NOPE1234", "format": "bibtex"})
    )
    # Assert
    assert resp.status_code == 404


def test_citation_refuses_path_traversal_ids(tmp_path):
    # Arrange
    _make_paper(tmp_path)
    # Act
    resp = views.library_citation(
        _req(tmp_path, {"library_id": "../OUTSIDE", "format": "bibtex"})
    )
    # Assert
    assert resp.status_code == 400


def test_a_paper_has_the_same_key_alone_and_in_the_export_of_all(tmp_path):
    # Arrange
    ids = ["CIT00001", "CIT00002", "CIT00003"]
    for number, paper_id in enumerate(ids):
        _make_paper(tmp_path, paper_id)
        record = tmp_path / "MASTER" / paper_id / "metadata.json"
        text = record.read_text().replace("10.1/cite", f"10.1/cite{number}")
        record.write_text(text.replace("Cited Paper", f"Paper {'ABC'[number]}"))
    export = views.library_export(_req(tmp_path, {})).content.decode()
    # Act
    alone = [
        json.loads(
            views.library_citation(_req(tmp_path, {"library_id": paper_id})).content
        )["citation"]
        for paper_id in ids
    ]
    # Assert
    heads = [text.lstrip().split("\n")[0] for text in alone]
    assert [export.count(head) for head in heads] == [1, 1, 1]


def test_a_paper_alone_names_the_former_key_it_had_in_the_export_of_all(tmp_path):
    # Arrange: both papers were doe2022, so each had a word of its title
    ids = ["CIT00001", "CIT00002"]
    for paper_id, title, authors in zip(
        ids, ["Sleep", "Rest"], [["John Smith", "Jane Doe"], ["Jane Doe"]]
    ):
        _make_paper(tmp_path, paper_id)
        record = tmp_path / "MASTER" / paper_id / "metadata.json"
        data = json.loads(record.read_text())["metadata"]
        data["id"]["doi"] = f"10.1/{title}"
        data["basic"].update(title=title, authors=authors)
        record.write_text(json.dumps({"metadata": data}))
    # Act
    response = views.library_citation(_req(tmp_path, {"library_id": ids[0]}))
    # Assert
    lines = json.loads(response.content)["citation"].splitlines()
    assert (lines[0].split()[-1], lines[1]) == ("doe2022sleep", "@article{smith2022,")
