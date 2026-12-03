"""BibTeX import when the institutional SSO session needs a login.

Reproduces the reported failure: a researcher imports arXiv BibTeX entries
while their university OpenAthens session has expired (their password has
expired, so a login cannot succeed). The import must skip only the
SSO-dependent steps, warn once, never attempt a login or touch credentials,
and finish with the metadata it has. Runs offline through the real code path
(see ``conftest.offline_import``); no unit under test is mocked.

The second half checks load -> enrich -> merge -> write: every field the
user wrote in arXiv-, Crossref- and journal-shaped entries reaches the
project's combined.bib byte-identical (accents, ``--`` ranges, ``~``,
``\\&``, inline math, URLs with ``%`` and ``_``); enrichment only adds.
"""

from __future__ import annotations

import logging

import pytest
import scitex_io

ARXIV_BIB = r"""@misc{lu2024aiscientist,
      title={The {AI} {Scientist}: Towards Fully Automated Open-Ended Scientific Discovery},
      author={Chris Lu and Cong Lu and Robert Tjarko Lange and Jakob Foerster and Jeff Clune and David Ha},
      year={2024},
      eprint={2408.06292},
      archivePrefix={arXiv},
      primaryClass={cs.AI},
      doi={10.48550/arXiv.2408.06292},
}

@misc{doe2025xscientist,
      title={{XScientist}: Agentic {DNA} Design with Protected {RNA} Acronyms},
      author={Jane Doe and Ren{\'e} M{\"u}ller},
      year={2025},
      eprint={2501.01234},
      archivePrefix={arXiv},
      primaryClass={q-bio.BM},
}
"""

AI_SCIENTIST_DOI = "10.48550/arXiv.2408.06292"
XSCIENTIST_TITLE = "{XScientist}: Agentic {DNA} Design with Protected {RNA} Acronyms"
ABSTRACT = "One of the grand challenges of artificial general intelligence."


@pytest.fixture
def sso_expired_import(offline_import):
    """Run one BibTeX import with an expired OpenAthens session."""
    lookups = {
        ("doi", AI_SCIENTIST_DOI): {
            "id": {
                "doi": AI_SCIENTIST_DOI,
                "doi_engines": ["arXiv"],
                "arxiv_id": "2408.06292",
                "arxiv_id_engines": ["arXiv"],
            },
            "basic": {
                "title": "The AI Scientist: Towards Fully Automated Open-Ended "
                "Scientific Discovery",
                "title_engines": ["arXiv"],
                "authors": ["Chris Lu", "Cong Lu", "Robert Tjarko Lange"],
                "authors_engines": ["arXiv"],
                "year": 2024,
                "year_engines": ["arXiv"],
                "abstract": ABSTRACT,
                "abstract_engines": ["arXiv"],
            },
        },
        # A preprint the DOI registries do not know: found, but without a DOI.
        ("title", XSCIENTIST_TITLE): {
            "id": {
                "doi": None,
                "arxiv_id": "2501.01234",
                "arxiv_id_engines": ["arXiv"],
            },
            "basic": {"title": XSCIENTIST_TITLE, "title_engines": ["arXiv"]},
        },
    }
    run = offline_import(ARXIV_BIB, lookups)
    return {
        "papers": run.papers,
        "records": run.records,
        "output": run.output,
        "combined": run.combined,
        "scitex_dir": run.scitex_dir,
        "auth_cache": run.auth_cache,
        "canaries": run.canaries,
    }


def _messages(records, level=logging.DEBUG):
    return [r.getMessage() for r in records if r.levelno >= level]


def test_import_finishes_with_every_entry(sso_expired_import):
    # Arrange
    papers = sso_expired_import["papers"]
    # Act
    n_papers = len(papers)
    # Assert
    assert n_papers == 2


def test_sso_login_required_is_warned_exactly_once(sso_expired_import):
    # Arrange
    warnings = _messages(sso_expired_import["records"], logging.WARNING)
    # Act
    sso_warnings = [m for m in warnings if "SSO login required" in m]
    # Assert
    assert len(sso_warnings) == 1


def test_no_login_or_browser_step_runs(sso_expired_import):
    # Arrange
    prefixes = (
        "scitex_scholar.browser",
        "scitex_scholar.auth.sso",
        "scitex_scholar.auth.core",
    )
    # Act: constructing the provider logs DEBUG lookups only; any INFO or
    # louder record from these modules means a browser or login step ran.
    login_records = [
        r.getMessage()
        for r in sso_expired_import["records"]
        if r.name.startswith(prefixes) and r.levelno >= logging.INFO
    ]
    # Assert
    assert login_records == []


def test_credentials_never_reach_the_logs(sso_expired_import):
    # Arrange
    text = "\n".join(_messages(sso_expired_import["records"]))
    # Act
    leaked = [c for c in sso_expired_import["canaries"] if c in text]
    # Assert
    assert leaked == []


def test_credentials_never_reach_files_written_by_the_import(sso_expired_import):
    # Arrange
    written = [
        p
        for p in sso_expired_import["scitex_dir"].rglob("*")
        if p.is_file() and p != sso_expired_import["auth_cache"]
    ]
    written.append(sso_expired_import["output"])
    # Act
    leaked = [
        str(p)
        for p in written
        if any(
            c in p.read_text(errors="ignore") for c in sso_expired_import["canaries"]
        )
    ]
    # Assert
    assert leaked == []


def test_metadata_enrichment_still_runs(sso_expired_import):
    # Arrange
    output = sso_expired_import["output"].read_text(encoding="utf-8")
    # Act
    has_abstract = f"abstract = {{{ABSTRACT}}}" in output
    # Assert
    assert has_abstract


def test_enriched_entry_keeps_its_citation_key(sso_expired_import):
    # Arrange
    output = sso_expired_import["output"].read_text(encoding="utf-8")
    # Act
    kept = "@misc{lu2024aiscientist," in output
    # Assert
    assert kept


def test_enriched_entry_keeps_input_title_braces(sso_expired_import):
    # Arrange
    output = sso_expired_import["output"].read_text(encoding="utf-8")
    # Act
    kept = "title = {The {AI} {Scientist}: Towards Fully Automated" in output
    # Assert
    assert kept


def test_unenriched_entry_keeps_input_title_braces(sso_expired_import):
    # Arrange
    output = sso_expired_import["output"].read_text(encoding="utf-8")
    # Act
    kept = f"title = {{{XSCIENTIST_TITLE}}}," in output
    # Assert
    assert kept


def test_project_merged_copy_keeps_protective_braces(sso_expired_import):
    # Arrange
    combined = sso_expired_import["combined"].read_text(encoding="utf-8")
    # Act
    escaped = r"\{XScientist\}" in combined
    # Assert
    assert not escaped


# --------------------------------------------------------------------
# Round trip: load -> enrich -> merge -> write
# --------------------------------------------------------------------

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
