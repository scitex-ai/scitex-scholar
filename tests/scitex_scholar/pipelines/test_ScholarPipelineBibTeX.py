"""BibTeX import when the institutional SSO session needs a login.

Reproduces the reported failure: a researcher imports arXiv BibTeX entries
while their university OpenAthens session has expired (their password has
expired, so a login cannot succeed). The import must skip only the
SSO-dependent steps, warn once, never attempt a login or touch credentials,
and finish with the metadata it has.

Everything runs through the package's real code path, offline:
  * the expired session is written with the real ``AuthCacheManager``;
  * metadata lookups are answered by the real ``ScholarEngine`` result cache
    under a temporary ``SCITEX_DIR`` (the store the engine consults before
    any network call);
  * every proxy variable points at a closed local port, so a stray network
    call fails instead of reaching the internet.
No unit under test is mocked.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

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
PROJECT = "clew_refs"
CANARY_PASSWORD = "canary-expired-password-7f3a"
CANARY_COOKIE = "canary-session-cookie-91bd"
PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")


class _Records(logging.Handler):
    """Collect every log record emitted during the import."""

    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)


@contextmanager
def _process_environment(values):
    """Set real process environment variables (None unsets), then restore."""
    saved = {name: os.environ.get(name) for name in values}

    def apply(mapping):
        for name, value in mapping.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    apply(values)
    try:
        yield
    finally:
        apply(saved)


def _seed_expired_openathens_session(email):
    from scitex_scholar.auth.session.AuthCacheManager import AuthCacheManager
    from scitex_scholar.auth.session.SessionManager import SessionManager
    from scitex_scholar.config import ScholarConfig

    session = SessionManager()
    cookie = {"name": "oatoken", "value": CANARY_COOKIE, "domain": ".openathens.net"}
    session.set_session_data(
        {"oatoken": CANARY_COOKIE},
        [cookie],
        datetime.now() - timedelta(days=2),
    )
    manager = AuthCacheManager("openathens", ScholarConfig(), email)
    asyncio.run(manager.save_session_async(session))
    return manager.get_cache_file()


def _seed_metadata_cache():
    """Answer the two lookups the import makes, as earlier runs cached them."""
    from scitex_scholar.metadata_engines.ScholarEngine import ScholarEngine

    engine = ScholarEngine()
    engine._cache[engine._get_cache_key(doi=AI_SCIENTIST_DOI)] = {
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
    }
    # A preprint the DOI registries do not know: found, but without a DOI.
    engine._cache[engine._get_cache_key(title=XSCIENTIST_TITLE)] = {
        "id": {"doi": None, "arxiv_id": "2501.01234", "arxiv_id_engines": ["arXiv"]},
        "basic": {"title": XSCIENTIST_TITLE, "title_engines": ["arXiv"]},
    }
    engine._save_cache()


@pytest.fixture
def sso_expired_import(tmp_path):
    """Run one BibTeX import with an expired OpenAthens session."""
    from scitex_scholar.pipelines.ScholarPipelineBibTeX import ScholarPipelineBibTeX

    root = tmp_path
    scitex_dir = root / "scitex"
    source = root / "refs.bib"
    source.write_text(ARXIV_BIB, encoding="utf-8")
    output = root / "refs_processed.bib"
    handler = _Records()
    scholar_logger = logging.getLogger("scitex_scholar")
    previous_level = scholar_logger.level

    environment = {
        "SCITEX_DIR": str(scitex_dir),
        "SCITEX_SCHOLAR_OPENATHENS_EMAIL": "researcher@uni.example.edu",
        "SCITEX_SCHOLAR_EZPROXY_EMAIL": None,
        "SCITEX_SCHOLAR_SHIBBOLETH_EMAIL": None,
        "SCITEX_SCHOLAR_SSO_USERNAME": "researcher",
        "SCITEX_SCHOLAR_SSO_PASSWORD": CANARY_PASSWORD,
        "SCITEX_SCHOLAR_UNIMELB_SSO_PASSWORD": CANARY_PASSWORD,
        "NO_PROXY": "",
        "no_proxy": "",
    }
    for name in PROXY_VARS:
        environment[name] = environment[name.lower()] = "http://127.0.0.1:9"

    with _process_environment(environment):
        auth_cache = _seed_expired_openathens_session("researcher@uni.example.edu")
        _seed_metadata_cache()

        scholar_logger.addHandler(handler)
        scholar_logger.setLevel(logging.DEBUG)
        try:
            papers = asyncio.run(
                ScholarPipelineBibTeX(num_workers=2).process_bibtex_file_async(
                    bibtex_path=source, project=PROJECT, output_bibtex_path=output
                )
            )
        finally:
            scholar_logger.removeHandler(handler)
            scholar_logger.setLevel(previous_level)

    combined = (
        scitex_dir / "scholar" / "library" / PROJECT / "info" / "bibliography"
    ) / "combined.bib"
    return {
        "papers": papers,
        "records": handler.records,
        "output": output,
        "combined": combined,
        "scitex_dir": scitex_dir,
        "auth_cache": Path(auth_cache),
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
    leaked = [c for c in (CANARY_PASSWORD, CANARY_COOKIE) if c in text]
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
            c in p.read_text(errors="ignore") for c in (CANARY_PASSWORD, CANARY_COOKIE)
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
