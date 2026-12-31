"""Smoke import mirror for scitex_scholar.url_finder.ScholarURLFinder.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

import asyncio

import pytest
import pytest_asyncio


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


_SCIENCEDIRECT_URL = "https://www.sciencedirect.com/science/article/pii/INVENTED"
_SCIENCEDIRECT_PAGE = """
<!doctype html>
<title>An invented ScienceDirect article</title>
<h1>The article has no PDF link</h1>
<section aria-label="References">
  <a class="article-pdfLink" href="https://example.org/references/another-paper.pdf">
    PDF of a cited paper
  </a>
</section>
"""


def test_removed_publisher_url_reports_unsupported(tmp_path, caplog):
    # Arrange
    from scitex_scholar.config import ScholarConfig
    from scitex_scholar.url_finder.ScholarURLFinder import ScholarURLFinder

    finder = ScholarURLFinder(None, ScholarConfig(scholar_dir=tmp_path))

    # Act
    asyncio.run(finder.find_pdf_urls(_SCIENCEDIRECT_URL))

    # Assert
    assert (
        "this publisher is not supported at present (www.sciencedirect.com)"
        in caplog.text
    )


@pytest_asyncio.fixture
async def sciencedirect_page():
    from playwright.async_api import Error, async_playwright

    async with async_playwright() as playwright:
        try:
            browser = await playwright.chromium.launch()
        except Error as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("Playwright Chromium is unavailable")
            raise
        try:
            page = await browser.new_page()
            await page.route(
                _SCIENCEDIRECT_URL,
                lambda route: route.fulfill(
                    body=_SCIENCEDIRECT_PAGE, content_type="text/html"
                ),
            )
            await page.goto(_SCIENCEDIRECT_URL)
            yield page
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_sciencedirect_page_does_not_return_a_reference_pdf(
    sciencedirect_page, tmp_path
):
    # Arrange
    from scitex_scholar.config import ScholarConfig
    from scitex_scholar.url_finder.ScholarURLFinder import ScholarURLFinder

    finder = ScholarURLFinder(
        sciencedirect_page.context, ScholarConfig(scholar_dir=tmp_path)
    )

    # Act
    urls = await finder.find_pdf_urls(
        sciencedirect_page, "https://academic.oup.com/article/example"
    )

    # Assert
    assert urls == []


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
