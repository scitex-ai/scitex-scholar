"""BibTeX import when the institutional SSO session needs a login.

Reproduces the reported failure: a researcher imports arXiv BibTeX entries
while their university OpenAthens session has expired (their password has
expired, so a login cannot succeed). The import must skip only the
SSO-dependent steps, warn once, never attempt a login or touch credentials,
and finish with the metadata it has. Runs offline through the real code path
(see ``conftest.offline_import``); no unit under test is mocked.
"""

from __future__ import annotations

import logging

import pytest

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


# EOF
