"""Smoke import mirror for scitex_scholar.url_finder.ScholarURLFinder.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

import asyncio
from dataclasses import dataclass

import pytest


def test_import_ScholarURLFinder_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.url_finder.ScholarURLFinder"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


@pytest.mark.parametrize(
    "url",
    [
        "https://ask.bibsys.no/ask/action",
        "https://catalogue.banq.qc.ca/article/example",
        "https://pistard.banq.qc.ca/article/example",
        "https://www.beznen.ru/article/example",
        "https://www.biorxiv.org/content/example",
        "https://invented.blogspot.com/article/example",
        "https://bofip.impots.gouv.fr/bofip/example",
        "https://www.canada.com/article/example",
        "https://ccfr.bnf.fr/portailccfr/search.jsp",
        "https://common-place.org/article/example",
        "https://common-place-archives.org/article/example",
        "https://eco.canadiana.ca/article/example",
        "https://www.law.cornell.edu/supct/html/example",
        "https://link.library.utoronto.ca/article/example",
        "https://www.medrxiv.org/search/example",
        "https://oai.dtic.mil/oai/example",
        "https://www.science-direct.com/article/example",
        "https://www.sciencedirect.com/science/article/pii/INVENTED",
        "https://www.sciencedirect.com/references/invented.pdf",
    ],
)
def test_registry_does_not_match_removed_publishers(url):
    # Arrange
    from scitex_scholar.url_finder.translators import TranslatorRegistry

    # Act
    translator = TranslatorRegistry.get_translator_for_url(url)

    # Assert
    assert translator is None


@pytest.mark.parametrize(
    "url",
    [
        "https://arxiv.org/abs/example",
        "https://academic.oup.com/article/biorxiv.org",
        "https://zbmath.org/example",
    ],
)
def test_registry_preserves_supported_translators(url):
    # Arrange
    from scitex_scholar.url_finder.translators import TranslatorRegistry

    # Act
    translator = TranslatorRegistry.get_translator_for_url(url)

    # Assert
    assert translator is not None


def test_removed_publisher_url_reports_unsupported(tmp_path, caplog):
    # Arrange
    from scitex_scholar.config import ScholarConfig
    from scitex_scholar.url_finder.ScholarURLFinder import ScholarURLFinder

    finder = ScholarURLFinder(None, ScholarConfig(scholar_dir=tmp_path))

    # Act
    asyncio.run(finder.find_pdf_urls("https://www.canada.com/article/example"))

    # Assert
    assert "this publisher is not supported at present (www.canada.com)" in caplog.text


@dataclass
class _HTMLPage:
    """An in-memory HTML document with the page interface used by direct search."""

    url: str
    html: str

    async def content(self) -> str:
        return self.html


@pytest.mark.parametrize(
    "origin, article_path, own_pdf, reference_pdf, fallback_pdf",
    [
        (
            "https://www.biorxiv.org",
            "/content/10.1101/2000.01.01.123451v1.full",
            "/content/10.1101/2000.01.01.123451v1.full.pdf",
            "/content/10.1101/2000.01.01.1234512v1.full.pdf",
            "/content/10.1101/2000.01.01.123451v1.full.pdf",
        ),
        (
            "https://www.biorxiv.org",
            "/content/10.64898/2000.01.01.123453v1",
            "/content/10.64898/2000.01.01.123453v1.full.pdf",
            "/content/10.64898/2000.01.01.1234532v1.full.pdf",
            "/content/10.64898/2000.01.01.123453v1.full.pdf",
        ),
        (
            "https://www.medrxiv.org",
            "/content/10.64898/2000.01.01.123452.full-text",
            "/content/10.64898/2000.01.01.123452v2.full.pdf",
            "/content/10.64898/2000.01.01.1234523v2.full.pdf",
            "/content/10.64898/2000.01.01.123452.full.pdf",
        ),
        (
            "https://www.sciencedirect.com",
            "/science/article/abs/pii/INVENTED",
            "/science/article/pii/INVENTED/pdfft?download=true",
            "/science/article/pii/INVENTEDREF/pdfft?download=true",
            "/science/article/pii/INVENTED/pdfft",
        ),
    ],
    ids=[
        "biorxiv-legacy",
        "biorxiv-openrxiv",
        "medrxiv-unversioned-full-text",
        "sciencedirect",
    ],
)
@pytest.mark.parametrize(
    "has_own_pdf", [True, False], ids=["own-link", "references-only"]
)
@pytest.mark.asyncio
async def test_general_search_returns_only_the_article_pdf(
    tmp_path, origin, article_path, own_pdf, reference_pdf, fallback_pdf, has_own_pdf
):
    # Arrange
    from scitex_scholar.config import ScholarConfig
    from scitex_scholar.url_finder.ScholarURLFinder import ScholarURLFinder

    article_links = ("", f'<a href="{own_pdf}">Download this article</a>')
    own_link = article_links[has_own_pdf]
    results = (
        {"url": origin + fallback_pdf, "source": "publisher_pattern"},
        {"url": origin + own_pdf, "source": "direct_link"},
    )
    page = _HTMLPage(
        url=origin + article_path,
        html=f"""
        <!doctype html>
        <title>An invented article</title>
        <meta name="citation_pdf_url" content="{reference_pdf}">
        <article><h1>An invented article</h1>{own_link}</article>
        <section aria-label="References">
          <a class="article-pdfLink" href="{reference_pdf}">Same-site cited PDF</a>
          <a class="article-pdfLink" href="https://example.org{own_pdf}">Other site</a>
        </section>
        """,
    )
    finder = ScholarURLFinder(None, ScholarConfig(scholar_dir=tmp_path))

    # Act
    urls = await finder.find_pdf_urls(page, "https://academic.oup.com/article/example")

    # Assert
    assert urls == [results[has_own_pdf]]


@dataclass
class _RedirectingPage(_HTMLPage):
    landed_url: str

    async def goto(self, url: str, **options):
        self.url = self.landed_url

    async def close(self):
        pass


@dataclass
class _RedirectingContext:
    page: _RedirectingPage

    async def new_page(self):
        return self.page


@pytest.mark.parametrize(
    "origin, requested_path, landed_path",
    [
        (
            "https://www.biorxiv.org",
            "/content/10.64898/2000.01.01.123451v1",
            "/content/10.64898/2000.01.01.999999v2",
        ),
        (
            "https://www.medrxiv.org",
            "/content/10.64898/2000.01.01.123452",
            "/content/10.64898/2000.01.01.999999",
        ),
        (
            "https://www.sciencedirect.com",
            "/science/article/pii/INVENTED",
            "/science/article/pii/OTHER",
        ),
        (
            "https://www.sciencedirect.com",
            "/science/article/pii/INVENTED",
            "/login",
        ),
    ],
    ids=["biorxiv", "medrxiv", "sciencedirect", "sign-in"],
)
@pytest.mark.asyncio
async def test_redirect_to_different_article_or_sign_in_is_rejected(
    tmp_path, caplog, origin, requested_path, landed_path
):
    # Arrange
    from scitex_scholar.config import ScholarConfig
    from scitex_scholar.url_finder.ScholarURLFinder import ScholarURLFinder

    requested_url = origin + requested_path
    page = _RedirectingPage(
        requested_url, "<title>Redirected</title>", origin + landed_path
    )
    finder = ScholarURLFinder(
        _RedirectingContext(page), ScholarConfig(scholar_dir=tmp_path)
    )

    # Act
    urls = await finder.find_pdf_urls(requested_url)

    # Assert
    assert (urls, "Article redirect mismatch" in caplog.text) == ([], True)


@pytest.mark.asyncio
async def test_redirect_to_new_version_uses_only_the_landed_version(tmp_path):
    # Arrange
    from scitex_scholar.config import ScholarConfig
    from scitex_scholar.url_finder.ScholarURLFinder import ScholarURLFinder

    doi = "10.64898/2000.01.01.123453"
    origin = "https://www.biorxiv.org"
    page = _HTMLPage(
        origin + f"/content/{doi}v2.full-text",
        f"""
        <a href="/content/{doi}v1.full.pdf">Old version</a>
        <a href="/content/{doi}v2.full.pdf">Current version</a>
        """,
    )
    finder = ScholarURLFinder(None, ScholarConfig(scholar_dir=tmp_path))

    # Act
    urls = await finder.find_pdf_urls(page, f"https://doi.org/{doi}v1")

    # Assert
    assert urls == [
        {"url": origin + f"/content/{doi}v2.full.pdf", "source": "direct_link"}
    ]


def test_zbmath_uses_its_credited_translator():
    # Arrange
    from scitex_scholar.url_finder.translators import TranslatorRegistry
    from scitex_scholar.url_finder.translators._individual.zbmath import (
        ZbMATHTranslator,
    )

    # Act
    translator = TranslatorRegistry.get_translator_for_url("https://zbmath.org/example")

    # Assert
    assert translator is ZbMATHTranslator
