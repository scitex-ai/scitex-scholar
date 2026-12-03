"""load -> enrich -> merge -> write keeps the user's BibTeX fields byte-identical.

A real ``bibtex import`` (offline harness, see ``conftest.offline_import``)
reads arXiv-, Crossref- and journal-shaped entries, enriches them from the
metadata engine, merges them into the project's ``combined.bib`` and writes
it. Every field the user wrote must come out exactly as written: accents,
``--`` page ranges, ``~`` ties, ``\\&``, inline math, case-protecting braces,
and URLs with ``%`` and ``_``. Enrichment may only ADD fields.
"""

from __future__ import annotations

import pytest
import scitex_io

ARXIV = r"""@misc{vaswani2017attention,
      title={Attention Is All You Need},
      author={Ashish Vaswani and Noam Shazeer and Niki Parmar and Jakob Uszkoreit and Llion Jones and Aidan N. Gomez and {\L}ukasz Kaiser and Illia Polosukhin},
      year={2017},
      eprint={1706.03762},
      archivePrefix={arXiv},
      primaryClass={cs.CL},
      url={https://arxiv.org/abs/1706.03762},
}
"""

CROSSREF = r"""@article{Garcia_2021,
  title={Bounds for $\ell_p$-regularised estimators in $O(n \log n)$ time},
  volume={12},
  ISSN={2041-1723},
  url={http://dx.doi.org/10.1038/s41467-021-23456-7},
  DOI={10.1038/s41467-021-23456-7},
  number={1},
  journal={Nature Communications},
  publisher={Springer Science and Business Media LLC},
  author={Garc{\'\i}a, Mar{\'\i}a and M{\"u}ller, J{\"o}rg and O'Brien, Se{\'a}n},
  year={2021},
  pages={1--10}
}
"""

JOURNAL = r"""@article{Smith2019,
  author = {Smith, John~R. and Nguy{\~{\^e}}n, Van~A.},
  title = {{DNA} Repair \& Replication: The {R}ole of {\em p53} in 50\% of Tumours},
  journal = {J.~Mol.~Biol.},
  volume = {431},
  number = {7},
  pages = {1234--1250},
  year = {2019},
  note = {Erratum in vol.~432, pp.~5--6},
  url = {https://example.org/papers/smith_2019%20final.pdf?id=a_b&v=2},
  doi = {10.1016/j.jmb.2019.01.001},
}
"""

SOURCE = "\n".join([ARXIV, CROSSREF, JOURNAL])
CROSSREF_DOI = "10.1038/s41467-021-23456-7"
JOURNAL_DOI = "10.1016/j.jmb.2019.01.001"
ENRICHED_ABSTRACT = "We bound the error & runtime of 50% faster estimators."


def _engine_record(doi, title, authors, journal, year):
    """What a metadata engine returns: plain text, no TeX markup."""
    return {
        "id": {"doi": doi, "doi_engines": ["CrossRef"]},
        "basic": {
            "title": title,
            "title_engines": ["CrossRef"],
            "authors": authors,
            "authors_engines": ["CrossRef"],
            "year": year,
            "year_engines": ["CrossRef"],
            "abstract": ENRICHED_ABSTRACT,
            "abstract_engines": ["CrossRef"],
        },
        "publication": {"journal": journal, "journal_engines": ["CrossRef"]},
    }


LOOKUPS = {
    ("doi", CROSSREF_DOI): _engine_record(
        CROSSREF_DOI,
        "Bounds for ℓp-regularised estimators in O(n log n) time",
        ["María García", "Jörg Müller", "Seán O'Brien"],
        "Nature Communications",
        2021,
    ),
    ("doi", JOURNAL_DOI): _engine_record(
        JOURNAL_DOI,
        "DNA Repair & Replication: The Role of p53 in 50% of Tumours",
        ["John R. Smith", "Van A. Nguyễn"],
        "Journal of Molecular Biology",
        2019,
    ),
    # arXiv preprint: the engine finds it but knows no DOI.
    ("title", "Attention Is All You Need"): {
        "id": {"doi": None, "arxiv_id": "1706.03762"},
        "basic": {"title": "Attention Is All You Need", "title_engines": ["arXiv"]},
    },
}


@pytest.fixture
def merged(offline_import, tmp_path):
    """The source entries and the entries read back from combined.bib."""
    run = offline_import(SOURCE, LOOKUPS)
    source = tmp_path / "source.bib"
    source.write_text(SOURCE, encoding="utf-8")
    by_key = {e["key"]: e["fields"] for e in scitex_io.load(str(source))}
    out = {e["key"]: e["fields"] for e in scitex_io.load(str(run.combined))}
    return by_key, out, run


def _source_fields():
    """(key, field) for every field the user wrote."""
    import re

    pairs = []
    for block in (ARXIV, CROSSREF, JOURNAL):
        key = re.match(r"@\w+\{([^,]+),", block).group(1)
        for name in re.findall(r"^\s*(\w+)\s*=", block, flags=re.M):
            pairs.append((key, name.lower()))
    return pairs


@pytest.mark.parametrize(("key", "name"), _source_fields())
def test_user_field_survives_byte_identical(merged, key, name):
    # Arrange
    source, out, _ = merged
    # Act
    written = out[key].get(name)
    # Assert
    assert written == source[key][name]


def test_every_entry_reaches_the_merged_copy(merged):
    # Arrange
    source, out, _ = merged
    # Act
    keys = sorted(out)
    # Assert
    assert keys == sorted(source)


def test_enrichment_adds_the_missing_abstract_escaped(merged):
    # Arrange
    _, out, _ = merged
    # Act
    abstract = out["Garcia_2021"].get("abstract")
    # Assert
    assert abstract == r"We bound the error \& runtime of 50\% faster estimators."


def test_merged_file_has_the_page_range_as_written(merged):
    # Arrange
    _, _, run = merged
    # Act
    text = run.combined.read_text(encoding="utf-8")
    # Assert
    assert "pages = {1--10}" in text


def test_merged_file_has_no_doubled_backslash(merged):
    # Arrange
    _, _, run = merged
    # Act
    text = run.combined.read_text(encoding="utf-8")
    # Assert
    assert "\\\\" not in text


# EOF
