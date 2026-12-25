"""A small real corpus: an SQLite full-text index as the local servers use one.

It answers in the order of its rows, not by relevance, and refuses what is no
full-text expression -- like the local CrossRef and OpenAlex databases.
"""

import glob
import os
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

TITLE = "Attention Is All You Need"


def _rows():
    """Many papers with the words of a title, and behind them that paper."""
    for n in range(40):
        yield (
            f"10.1/other-{n}",
            f"All patients need attention, part {n}",
            "Jones, A.",
            2000 + n % 20,
            "is what you read here",
            n,
        )
    yield "10.1/survey", f"{TITLE}: A Survey", "Smith, B.", 2023, "", 900
    yield "10.1/copy", TITLE, "Smith, B.", 2024, "", 1
    yield "10.1/original", TITLE, "Vaswani, A.", 2017, "", 6000
    yield "10.1/undated", "Attention without a year", "Smith, B.", None, "", 5
    yield "10.1/about-smith", "Attention after Smith", "Jones, A.", 2020, "", 5
    yield "10.1/other-ripples", "Long ripples", "Jones, A.", 2020, "", 5
    yield "10.1/gene", "What is a gene?", "Gerstein, M.", 2007, "", 50
    yield "10.1/disease", "Alzheimer's disease", "Alois, A.", 2010, "", 50
    yield "10.1/ripples", "Long-duration ripples", "Smith, C.", 2019, "", 50
    yield "10.1/seizure", "Long-duration seizure", "Smith, C.", 2019, "", 50


@pytest.fixture
def small_corpus(tmp_path):
    """``corpus.search(query, limit, sources)`` over a real full-text index."""
    path = tmp_path / "works.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE VIRTUAL TABLE works USING fts5"
            "(doi UNINDEXED, title, authors, year UNINDEXED, abstract, n UNINDEXED)"
        )
        db.executemany("INSERT INTO works VALUES (?, ?, ?, ?, ?, ?)", _rows())
    queries = []

    def search(query, limit=50, sources=None):
        queries.append(query)
        with closing(sqlite3.connect(path)) as connection:
            found = connection.execute(
                "SELECT doi, title, authors, year, abstract, n FROM works "
                "WHERE works MATCH ? LIMIT ?",
                (query, limit),
            ).fetchall()
        works = [
            SimpleNamespace(
                doi=doi,
                title=title,
                authors=[authors],
                year=year,
                journal="Journal of Tests",
                abstract=abstract,
                citation_count=n,
                is_open_access=False,
                oa_url=None,
            )
            for doi, title, authors, year, abstract, n in found
        ]
        return SimpleNamespace(works=works)

    yield SimpleNamespace(search=search, queries=queries)


@pytest.fixture
def local_engine(small_corpus):
    """The adapter of the local CrossRef database, over ``small_corpus``."""
    from scitex_scholar.search_engines._source_tiers import LocalCorpusSearchEngine

    return LocalCorpusSearchEngine(
        "CrossRefLocal",
        ("crossref",),
        available=lambda: {"crossref"},
        search=small_corpus.search,
    )


@pytest.fixture
def local_search(local_engine):
    """``ScholarSearchEngine`` whose only source is ``small_corpus``."""
    from scitex_scholar.pipelines.ScholarPipelineSearchParallel import (
        ScholarPipelineSearchParallel,
    )
    from scitex_scholar.pipelines.ScholarPipelineSearchSingle import (
        ScholarPipelineSearchSingle,
    )
    from scitex_scholar.search_engines.ScholarSearchEngine import ScholarSearchEngine

    given = {
        "engines": {"CrossRefLocal": local_engine},
        "source_tiers": {"primary": ["CrossRefLocal"], "online_fallback": []},
    }
    engine = ScholarSearchEngine()
    engine.parallel_pipeline = ScholarPipelineSearchParallel(**given)
    engine.single_pipeline = ScholarPipelineSearchSingle(**given)
    return engine


@pytest.fixture(scope="session")
def chrome():
    """How to start the Chrome or Chromium of this machine, with its PDF viewer."""
    found = [
        *glob.glob(
            os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")
        ),
        *filter(os.path.exists, ("/usr/bin/google-chrome", "/usr/bin/chromium")),
    ]
    if not found and os.environ.get("GITHUB_ACTIONS"):
        pytest.fail(
            "These tests must run on GitHub, but this machine has no Chrome. Install "
            "one before the tests: python -m playwright install chromium"
        )
    if not found:
        pytest.skip("no Chrome on this machine")
    return {
        "executable_path": found[0],
        "ignore_default_args": ["--headless"],
        "args": ["--headless=new", "--no-sandbox", "--disable-gpu"],
    }
