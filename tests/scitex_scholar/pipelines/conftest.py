"""Offline harness for running a real ``bibtex import`` in tests.

``offline_import`` runs ``ScholarPipelineBibTeX.process_bibtex_file_async``
through the package's real code path with no network and no mocks:

* ``SCITEX_DIR`` points at a temporary directory;
* the institutional OpenAthens session is written EXPIRED with the real
  ``AuthCacheManager`` (the operator's situation: a login would be needed),
  so the import skips the browser/PDF steps and only enriches metadata;
* metadata lookups are answered by the real ``ScholarEngine`` result cache,
  seeded with the records the caller supplies;
* every proxy variable points at a closed local port, so any stray network
  call fails instead of reaching the internet.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pytest

PROJECT = "clew_refs"
OPENATHENS_EMAIL = "researcher@uni.example.edu"
CANARY_PASSWORD = "canary-expired-password-7f3a"
CANARY_COOKIE = "canary-session-cookie-91bd"
_PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")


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


def _seed_expired_openathens_session():
    from scitex_scholar.auth.session.AuthCacheManager import AuthCacheManager
    from scitex_scholar.auth.session.SessionManager import SessionManager
    from scitex_scholar.config import ScholarConfig

    session = SessionManager()
    cookie = {"name": "oatoken", "value": CANARY_COOKIE, "domain": ".openathens.net"}
    session.set_session_data(
        {"oatoken": CANARY_COOKIE}, [cookie], datetime.now() - timedelta(days=2)
    )
    manager = AuthCacheManager("openathens", ScholarConfig(), OPENATHENS_EMAIL)
    asyncio.run(manager.save_session_async(session))
    return Path(manager.get_cache_file())


def _seed_metadata_cache(lookups):
    """Store ``{("doi"|"title", query): metadata}`` in the engine's cache."""
    from scitex_scholar.metadata_engines.ScholarEngine import ScholarEngine

    engine = ScholarEngine()
    for (kind, query), metadata in lookups.items():
        engine._cache[engine._get_cache_key(**{kind: query})] = metadata
    engine._save_cache()


@dataclass
class ImportRun:
    papers: list
    records: list
    output: Path
    combined: Path
    scitex_dir: Path
    auth_cache: Path
    # Credential values the harness planted; none may reach logs or files.
    canaries: tuple = (CANARY_PASSWORD, CANARY_COOKIE)


@pytest.fixture
def offline_import(tmp_path):
    """Return ``run(bib_text, lookups) -> ImportRun`` for one offline import."""

    def run(bib_text, lookups):
        from scitex_scholar.pipelines.ScholarPipelineBibTeX import (
            ScholarPipelineBibTeX,
        )

        scitex_dir = tmp_path / "scitex"
        source = tmp_path / "refs.bib"
        source.write_text(bib_text, encoding="utf-8")
        output = tmp_path / "refs_processed.bib"
        handler = _Records()
        scholar_logger = logging.getLogger("scitex_scholar")
        previous_level = scholar_logger.level
        environment = {
            "SCITEX_DIR": str(scitex_dir),
            "SCITEX_SCHOLAR_OPENATHENS_EMAIL": OPENATHENS_EMAIL,
            "SCITEX_SCHOLAR_EZPROXY_EMAIL": None,
            "SCITEX_SCHOLAR_SHIBBOLETH_EMAIL": None,
            "SCITEX_SCHOLAR_SSO_USERNAME": "researcher",
            "SCITEX_SCHOLAR_SSO_PASSWORD": CANARY_PASSWORD,
            "SCITEX_SCHOLAR_UNIMELB_SSO_PASSWORD": CANARY_PASSWORD,
            "NO_PROXY": "",
            "no_proxy": "",
        }
        for name in _PROXY_VARS:
            environment[name] = environment[name.lower()] = "http://127.0.0.1:9"

        with _process_environment(environment):
            auth_cache = _seed_expired_openathens_session()
            _seed_metadata_cache(lookups)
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

        library = scitex_dir / "scholar" / "library" / PROJECT
        return ImportRun(
            papers=papers,
            records=handler.records,
            output=output,
            combined=library / "info" / "bibliography" / "combined.bib",
            scitex_dir=scitex_dir,
            auth_cache=auth_cache,
        )

    return run


# EOF
