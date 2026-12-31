"""Smoke import mirror for scitex_scholar.pdf_highlight._annotator.

Auto-generated subpackage mirror placeholder; replace with real tests
as the module matures. Satisfies the src<->tests mirror audit rule.
"""

import pytest


def test_import__annotator_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.pdf_highlight._annotator"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


def test_pdf_highlight_explains_how_to_install_the_optional_backend():
    # Arrange
    import subprocess
    import sys
    from pathlib import Path

    source = Path(__file__).resolve().parents[3] / "src"
    script = """
import sys

sys.path.insert(0, sys.argv[1])
import scitex_scholar

try:
    import scitex_scholar.pdf_highlight
except ModuleNotFoundError as exc:
    print(exc)
"""

    # Act
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-c", script, str(source)],
        check=True,
        capture_output=True,
        text=True,
    )

    # Assert
    assert result.stdout.strip() == (
        "Semantic PDF highlighting requires PyMuPDF. "
        "Install it with pip install 'scitex-scholar[all]'."
    )
