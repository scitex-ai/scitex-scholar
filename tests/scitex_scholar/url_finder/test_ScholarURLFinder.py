"""Smoke import mirror for scitex_scholar.url_finder.ScholarURLFinder.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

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
    "url, expected",
    [
        (
            "https://www.biorxiv.org/content/example",
            "this publisher is not supported at present (www.biorxiv.org)",
        ),
        (
            "https://www.medrxiv.org/search/example",
            "this publisher is not supported at present (www.medrxiv.org)",
        ),
        (
            "https://www.sciencedirect.com/science/article/example",
            "this publisher is not supported at present (www.sciencedirect.com)",
        ),
        (
            "https://zbmath.org/example",
            "No PDFs found at https://zbmath.org/example",
        ),
        (
            "https://arxiv.org/abs/example",
            "No PDFs found at https://arxiv.org/abs/example",
        ),
        (
            "https://example.org/biorxiv.org",
            "No PDFs found at https://example.org/biorxiv.org",
        ),
    ],
)
def test_pdf_finder_reports_removed_publishers(url, expected):
    """Use a specific diagnostic for providers that lost their translators."""
    # Arrange
    from scitex_scholar.url_finder.ScholarURLFinder import _no_pdf_message

    # Act
    message = _no_pdf_message(url)

    # Assert
    assert message == expected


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
