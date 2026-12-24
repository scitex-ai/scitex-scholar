"""The DOI printed on an imported PDF is compared with the DOI of the paper."""

import logging
import sys

import pytest

from scitex_scholar.core import Paper
from scitex_scholar.pipelines import _single_steps

_PRINTED = "10.1234/printed"


class _Steps(_single_steps.PipelineStepsMixin):
    name = "steps"


@pytest.fixture
def warned():
    """The warnings the user sees. The one about pypdf is said once per process."""
    records = []

    class _Keep(logging.Handler):
        def emit(self, record):
            if record.levelno == logging.WARNING:
                records.append(record.getMessage())

    handler = _Keep()
    _single_steps.logger.addHandler(handler)
    _single_steps._say_pypdf_is_missing.cache_clear()
    yield records
    _single_steps._say_pypdf_is_missing.cache_clear()
    _single_steps.logger.removeHandler(handler)


@pytest.fixture
def without_pypdf():
    """Python's own way to say "not installed": ``None`` in ``sys.modules``."""
    before = sys.modules.get("pypdf")
    sys.modules["pypdf"] = None
    yield
    del sys.modules["pypdf"]
    if before is not None:
        sys.modules["pypdf"] = before


@pytest.fixture
def pdf(tmp_path):
    """A PDF of one page with a DOI on it."""
    text = f"BT /F1 12 Tf 20 100 Td (doi {_PRINTED}) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = "%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    out += (
        f"xref\n0 6\n0000000000 65535 f \n{table}"
        f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n"
    )
    path = tmp_path / "paper.pdf"
    path.write_bytes(out.encode("ascii"))
    return path


def _paper(doi):
    paper = Paper()
    paper.metadata.id.doi = doi
    return paper


def test_another_doi_on_the_pdf_is_told(pdf, warned):
    # Arrange
    pytest.importorskip("pypdf")
    # Act
    _Steps()._check_doi_sanity(_paper("10.1234/another"), pdf)
    # Assert
    assert ["DOI MISMATCH" in text for text in warned] == [True]


def test_the_same_doi_on_the_pdf_is_not_told(pdf, warned):
    # Arrange
    pytest.importorskip("pypdf")
    # Act
    _Steps()._check_doi_sanity(_paper(_PRINTED), pdf)
    # Assert
    assert warned == []


def test_without_pypdf_the_skipped_check_is_said_once(pdf, warned, without_pypdf):
    # Arrange
    steps = _Steps()
    # Act
    for doi in ("10.1234/one", "10.1234/two"):
        steps._check_doi_sanity(_paper(doi), pdf)
    # Assert
    assert ["scitex-scholar[all]" in text for text in warned] == [True]
