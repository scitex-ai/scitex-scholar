"""The DOI printed on an imported PDF is compared with the DOI of the paper."""

import asyncio
import hashlib
import json
import logging
import os
import sys

import pytest
from click.testing import CliRunner

from scitex_scholar._cli_main import cli
from scitex_scholar.config import ScholarConfig
from scitex_scholar.core import Paper
from scitex_scholar.pipelines import _single_steps
from scitex_scholar.storage import PaperIO

_PRINTED = "10.1234/printed"


class _Steps(_single_steps.PipelineStepsMixin, _single_steps.PipelineHelpersMixin):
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


def _pdf_of_one_page(printed, padding=0):
    """The bytes of a PDF with one line of text, ``padding`` bytes larger."""
    text = f"BT /F1 12 Tf 20 100 Td ({printed}) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = f"%PDF-1.4\n%{'-' * padding}\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    out += (
        f"xref\n0 6\n0000000000 65535 f \n{table}"
        f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n"
    )
    return out.encode("ascii")


@pytest.fixture
def pdf(tmp_path):
    """A PDF of one page with a DOI on it."""
    path = tmp_path / "paper.pdf"
    path.write_bytes(_pdf_of_one_page(f"doi {_PRINTED}"))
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


# ----------------------------------------
# A PDF the user saved by hand
# ----------------------------------------
_LARGE = 120_000
_LOGIN = b"<html>Please sign in" + b" " * _LARGE


@pytest.fixture
def downloads(tmp_path):
    """The downloads folder of a library of its own."""
    before = os.environ.get("SCITEX_DIR")
    os.environ["SCITEX_DIR"] = str(tmp_path / "scitex")
    yield ScholarConfig().get_library_downloads_dir()
    del os.environ["SCITEX_DIR"]
    if before is not None:
        os.environ["SCITEX_DIR"] = before


def _stored_paper(doi=_PRINTED):
    paper = _paper(doi)
    paper.metadata.basic.title = "Long ripples in sleep and waking"
    paper.container.library_id = "0A1B2C3D"
    return paper, PaperIO(paper)


@pytest.mark.parametrize(
    "content, stored",
    [
        (_pdf_of_one_page(f"doi {_PRINTED}", _LARGE), True),
        (_pdf_of_one_page("Long ripples in sleep and waking", _LARGE), True),
        (_pdf_of_one_page("Cooking with gas, doi 10.1234/gas", _LARGE), False),
        (_LOGIN, False),
    ],
    ids=["its-doi", "its-title", "another-paper", "login-page"],
)
def test_only_the_pdf_of_the_paper_is_taken_from_the_downloads(
    downloads, content, stored
):
    # Arrange
    pytest.importorskip("pypdf")
    (downloads / "saved-just-now.pdf").write_bytes(content)
    paper, io = _stored_paper()
    # Act
    _Steps()._check_manual_download(io, paper)
    # Assert
    assert io.has_pdf() is stored


def test_a_file_not_taken_is_named_in_the_metadata(downloads):
    # Arrange
    (downloads / "login.pdf").write_bytes(_LOGIN)
    paper, io = _stored_paper()
    # Act
    _Steps()._check_manual_download(io, paper)
    # Assert
    assert "login.pdf" in paper.metadata.access.pdf_download_error


def _imported(steps, io, paper, pdf):
    steps._step_07_import_files(
        paper, io, pdf_main=pdf, pdf_supples=(), attachments=(), force=True
    )


def _downloaded(steps, io, paper, pdf):
    steps._handle_downloaded_pdf(paper, io, pdf, pdf, "automated")


def _downloaded_elsewhere(steps, io, paper, pdf):
    steps._handle_downloaded_pdf(paper, io, pdf, io.paper_dir / "none", "automated")


def _saved_by_hand(steps, io, paper, pdf):
    steps._check_manual_download(io, paper)


@pytest.mark.parametrize(
    "way, engine",
    [
        (_imported, "manual_import"),
        (_downloaded, "automated"),
        (_downloaded_elsewhere, "automated"),
        (_saved_by_hand, "manual_download"),
    ],
)
def test_a_pdf_the_record_names_already_stays_named(downloads, way, engine):
    # Arrange
    pytest.importorskip("pypdf")
    pdf = downloads / "paper.pdf"
    pdf.write_bytes(_pdf_of_one_page(f"doi {_PRINTED}", _LARGE))
    paper, io = _stored_paper()
    paper.metadata.path.pdfs = ["/moved/0A1B2C3D/mine.pdf"]
    paper.metadata.path.pdfs_engines = ["zotero"]
    # Act
    way(_Steps(), io, paper, pdf)
    # Assert
    named = io.load_metadata().metadata.path
    assert (named.pdfs, named.pdfs_engines) == (
        [str(io.get_pdf_path()), "/moved/0A1B2C3D/mine.pdf"],
        [engine, "zotero"],
    )


def _import(io, paper, folder, text, force=False):
    """Import a main PDF, a supplement and an attachment with ``text`` in them."""
    folder.mkdir(exist_ok=True)
    for name in ("paper.pdf", "table.csv", "notes.txt"):
        (folder / name).write_text(text)
    _Steps()._step_07_import_files(
        paper,
        io,
        pdf_main=folder / "paper.pdf",
        pdf_supples=[folder / "table.csv"],
        attachments=[folder / "notes.txt"],
        force=force,
    )
    return PaperIO(paper).load_metadata().metadata.path


def test_an_import_records_each_file_with_its_role_and_checksum(downloads, tmp_path):
    # Arrange
    paper, io = _stored_paper()
    digest = hashlib.sha256(b"%PDF-1.4 one").hexdigest()
    # Act
    path = _import(io, paper, tmp_path / "given", "%PDF-1.4 one")
    # Assert
    recorded = [(f["role"], f["name"], f["sha256"]) for f in path.files]
    assert recorded == [
        ("main", io.get_pdf_path().name, digest),
        ("supplementary", "supple-table.csv", digest),
        ("additional", "additional-notes.txt", digest),
    ]


def test_an_import_by_force_replaces_the_files_and_their_records(downloads, tmp_path):
    # Arrange
    paper, io = _stored_paper()
    _import(io, paper, tmp_path / "given", "%PDF-1.4 one")
    # Act
    path = _import(io, paper, tmp_path / "given", "%PDF-1.4 two", force=True)
    # Assert
    digest = hashlib.sha256(b"%PDF-1.4 two").hexdigest()
    assert (
        [f["sha256"] for f in path.files],
        path.supplementary_files + path.additional_files,
        io.get_pdf_path().read_text(),
    ) == ([digest] * 3, ["supple-table.csv", "additional-notes.txt"], "%PDF-1.4 two")


def test_the_audit_of_a_library_finds_nothing_wrong_after_an_import(
    downloads, tmp_path
):
    # Arrange
    paper, io = _stored_paper()
    _import(io, paper, tmp_path / "given", "%PDF-1.4 one")
    root = str(io.paper_dir.parent.parent)
    # Act
    result = CliRunner().invoke(
        cli, ["library", "audit-files", "--library-root", root, "--json"]
    )
    # Assert
    assert json.loads(result.stdout)["totals"] == {
        "papers": 1,
        "missing": 0,
        "orphan": 0,
        "hash_mismatch": 0,
    }


# ----------------------------------------
# Metadata of a paper no database answered for
# ----------------------------------------
class _Databases:
    """All databases: down at first, back when ``answer`` is set."""

    answer = None

    async def search_async(self, **_):
        return self.answer


@pytest.mark.parametrize("title", [None, "Pending metadata resolution"])
def test_a_paper_stored_without_an_answer_is_asked_for_again(downloads, title):
    # Arrange
    databases = _Databases()
    paper, io = _stored_paper()
    paper.metadata.basic.title = title
    io.save_metadata()
    databases.answer = {"basic": {"title": "Long ripples", "title_engines": ["X"]}}
    # Act
    asyncio.run(_Steps()._step_04_resolve_metadata(paper, io, False, databases))
    # Assert
    assert io.load_metadata().metadata.basic.title == "Long ripples"


def test_a_forced_fetch_keeps_what_the_answer_does_not_give(downloads):
    # Arrange
    databases = _Databases()
    databases.answer = {"basic": {"title": "New", "title_engines": ["X"]}}
    paper, io = _stored_paper()
    paper.container.projects = ["thesis"]
    io.save_metadata()
    record = json.loads(io.get_metadata_path().read_text())
    io.get_metadata_path().write_text(json.dumps({**record, "of_a_newer_version": 5}))
    again, io = _stored_paper()
    # Act
    asyncio.run(_Steps()._step_04_resolve_metadata(again, io, True, databases))
    # Assert
    data = json.loads(io.get_metadata_path().read_text())
    assert (
        data["metadata"]["basic"]["title"],
        data["container"]["projects"],
        data.get("of_a_newer_version"),
    ) == ("New", ["thesis"], 5)


def test_without_an_answer_no_title_is_made_up(downloads):
    # Arrange
    paper, io = _stored_paper()
    paper.metadata.basic.title = None
    # Act
    asyncio.run(_Steps()._step_04_resolve_metadata(paper, io, False, _Databases()))
    # Assert
    assert io.load_metadata().metadata.basic.title is None
