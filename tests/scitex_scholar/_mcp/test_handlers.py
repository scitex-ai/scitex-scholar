"""Tests for scitex_scholar._mcp.handlers.

Covers ``_get_scholar_dir()``, which every handler that touches on-disk
state calls before doing anything else.

REGRESSION CONTEXT. The helper resolved the directory as
``ScholarConfig().path_manager.dirs["scholar_dir"]``, but that key does not
exist on the path manager -- only the ``.scholar_dir`` attribute does. Every
call raised ``KeyError: 'scholar_dir'``, and the helper has nine call sites
in that module, so the whole on-disk half of the MCP surface was
unreachable. The identical line had already been corrected in
``gui/_app.py`` by the verify-cites fix; this copy was missed because the
module had no test mirror at all.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest


def test_get_scholar_dir_returns_a_path_instead_of_raising_keyerror():
    """The helper resolves at all -- this is the failing call, pinned."""
    # Arrange
    from scitex_scholar._mcp.handlers import _get_scholar_dir

    # Act
    resolved = _get_scholar_dir()

    # Assert
    assert isinstance(resolved, Path)


def test_get_scholar_dir_returns_an_absolute_path():
    """Callers join filenames onto it, so a relative path would resolve
    against the process CWD and silently write to the wrong place."""
    # Arrange
    from scitex_scholar._mcp.handlers import _get_scholar_dir

    # Act
    resolved = _get_scholar_dir()

    # Assert
    assert resolved.is_absolute()


def test_get_scholar_dir_creates_the_directory_it_returns():
    """The helper promises ``mkdir(parents=True, exist_ok=True)``; a path
    that does not exist would fail every caller at write time instead."""
    # Arrange
    from scitex_scholar._mcp.handlers import _get_scholar_dir

    # Act
    resolved = _get_scholar_dir()

    # Assert
    assert resolved.is_dir()


def test_path_manager_exposes_scholar_dir_as_an_attribute():
    """Pins the supported spelling, so a refactor that drops the attribute
    fails here rather than nine call sites away."""
    # Arrange
    from scitex_scholar.config import ScholarConfig

    path_manager = ScholarConfig().path_manager

    # Act
    scholar_dir = path_manager.scholar_dir

    # Assert
    assert isinstance(scholar_dir, Path)


def test_path_manager_dirs_mapping_has_no_scholar_dir_key():
    """POSITIVE CONTROL for the regression above.

    Without this, a future refactor that reintroduced a ``scholar_dir`` key
    would let the broken spelling start working again -- the tests above
    would still pass, and they would have stopped protecting anything. This
    pins the actual shape of the contract, not only the symptom.
    """
    # Arrange
    from scitex_scholar.config import ScholarConfig

    dirs = ScholarConfig().path_manager.dirs

    # Act / (the lookup under test is the raising expression below)
    # Assert
    with pytest.raises(KeyError):
        dirs["scholar_dir"]


@pytest.fixture
def without_pdf_readers():
    """Python's own way to say "not installed": ``None`` in ``sys.modules``."""
    before = {name: sys.modules.get(name) for name in ("scitex_io", "pypdf")}
    sys.modules.update(dict.fromkeys(before))
    yield
    for name, module in before.items():
        del sys.modules[name]
        if module is not None:
            sys.modules[name] = module


def test_parse_pdf_without_a_reader_names_the_install_command(
    tmp_path, without_pdf_readers
):
    # Arrange
    from scitex_scholar._mcp.handlers import parse_pdf_content_handler

    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    # Act
    result = asyncio.run(parse_pdf_content_handler(pdf_path=str(pdf)))
    # Assert
    assert "scitex-scholar[all]" in result["error"]


@pytest.fixture(scope="module")
def long_pdf(tmp_path_factory):
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    path = tmp_path_factory.mktemp("long-pdf") / "paper.pdf"
    with PdfPages(path) as pdf:
        for number in range(1, 8):
            figure = Figure(figsize=(9, 11))
            if number == 1:
                figure.text(0.06, 0.97, "Methods", va="top")
            lines = [
                f"Page {number} record {line:02d}: This is original synthetic material."
                for line in range(20)
            ]
            figure.text(0.06, 0.94, "\n".join(lines), va="top")
            axes = figure.add_axes([0.06, 0.35, 0.45, 0.12])
            axes.set_axis_off()
            axes.table(cellText=[[f"Table {number}", "Value"]], bbox=[0, 0, 1, 1])
            pdf.savefig(figure)
    return path


def test_parse_pdf_returns_all_text_from_a_long_pdf(long_pdf):
    # Arrange
    from scitex_scholar._mcp.handlers import parse_pdf_content_handler

    # Act
    result = asyncio.run(parse_pdf_content_handler(pdf_path=str(long_pdf), mode="text"))

    # Assert
    assert "Page 7 record 19" in result["text"]


def test_parse_pdf_returns_every_page_with_its_full_text(long_pdf):
    # Arrange
    from scitex_scholar._mcp.handlers import parse_pdf_content_handler

    # Act
    result = asyncio.run(parse_pdf_content_handler(pdf_path=str(long_pdf), mode="pages"))

    # Assert
    assert "Page 7 record 19" in result["pages"][6]["text"]


@pytest.mark.parametrize("mode", ["sections", "scientific", "full"])
def test_parse_pdf_returns_complete_sections(long_pdf, mode):
    # Arrange
    from scitex_scholar._mcp.handlers import parse_pdf_content_handler

    # Act
    result = asyncio.run(parse_pdf_content_handler(pdf_path=str(long_pdf), mode=mode))

    # Assert
    assert "Page 7 record 19" in result["sections"]["methods"]


def test_parse_pdf_returns_every_cell_of_all_tables(long_pdf):
    # Arrange
    from scitex_scholar._mcp.handlers import parse_pdf_content_handler

    # Act
    result = asyncio.run(parse_pdf_content_handler(pdf_path=str(long_pdf), mode="tables"))
    rows = [table["data"][0] for tables in result["tables"].values() for table in tables]

    # Assert
    assert rows == [[f"Table {number}", "Value"] for number in range(1, 8)]


def test_pdf_page_limit_is_reported_in_the_result_and_to_the_reader(long_pdf):
    # Arrange
    from scitex_scholar._mcp.handlers import parse_pdf_content_handler
    from scitex_scholar.mcp_server import ScholarServer

    notice = (
        "PDF output was cut: returned 2 of 7 pages. Run parse_pdf_content "
        "again without max_pages to get all pages."
    )

    # Act
    message, payload = asyncio.run(
        ScholarServer()._wrap_result(
            parse_pdf_content_handler(pdf_path=str(long_pdf), mode="pages", max_pages=2),
            show_notice=True,
        )
    )
    result = json.loads(payload.text)

    # Assert
    assert (message.text, result["truncation"], result["notice"], len(result["pages"])) == (
        notice,
        {"unit": "pages", "returned": 2, "total": 7},
        notice,
        2,
    )


def test_parse_pdf_finds_the_paper_of_a_doi_in_the_library():
    # Arrange
    from scitex_scholar._mcp.handlers import (
        _get_scholar_dir,
        parse_pdf_content_handler,
    )

    paper = _get_scholar_dir() / "library" / "MASTER" / "PARSE001"
    paper.mkdir(parents=True)
    record = {"metadata": {"id": {"doi": "10.5/Parse"}}}
    (paper / "metadata.json").write_text(json.dumps(record))
    (paper / "main.pdf").write_bytes(b"%PDF-1.4 cut")
    # Act
    answer = asyncio.run(parse_pdf_content_handler(doi="10.5/parse"))
    # Assert
    assert "PDF not found" not in str(answer)


# ----- the papers of a project are links -----------------------------------


@pytest.fixture
def demo(tmp_path):
    """A library with one paper, in the project "demo"; MASTER is elsewhere."""
    before = os.environ.get("SCITEX_DIR")
    os.environ["SCITEX_DIR"] = str(tmp_path / "scitex")
    root = tmp_path / "scitex" / "scholar" / "library"
    paper = tmp_path / "other-disk" / "ABCD1234"
    paper.mkdir(parents=True)
    held = {"basic": {"title": "Sleep"}, "id": {"doi": "10.5/a"}}
    (paper / "metadata.json").write_text(json.dumps({"metadata": held}))
    (paper / "main.pdf").write_bytes(b"%PDF-1.4 cut")
    (root / "demo").mkdir(parents=True)
    (root / "MASTER").symlink_to(paper.parent)
    (root / "demo" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    yield root
    os.environ.pop("SCITEX_DIR")
    if before is not None:
        os.environ["SCITEX_DIR"] = before


@pytest.mark.parametrize("project", ["demo", None])
def test_the_status_counts_each_paper_once(demo, project):
    # Arrange
    from scitex_scholar._mcp.handlers import get_library_status_handler

    # Act
    status = asyncio.run(get_library_status_handler(project))
    # Assert
    assert (status.get("entry_count"), status.get("pdf_count")) == (1, 1), status


@pytest.mark.parametrize("project", ["demo", None])
def test_the_details_of_the_status_name_the_paper(demo, project):
    # Arrange
    from scitex_scholar._mcp.handlers import get_library_status_handler

    # Act
    status = asyncio.run(get_library_status_handler(project, include_details=True))
    # Assert
    entry = {"id": "ABCD1234", "title": "Sleep", "doi": "10.5/a", "has_pdf": True}
    assert status["entries"] == [entry]


@pytest.mark.parametrize("project", ["demo", None])
def test_the_check_of_pdfs_reads_each_pdf_once(demo, project):
    # Arrange
    pytest.importorskip("pypdf")
    from scitex_scholar._mcp.handlers import validate_pdfs_handler

    # Act
    checked = asyncio.run(validate_pdfs_handler(project))
    # Assert
    assert checked["total"] == 1


@pytest.fixture
def foreign(demo, tmp_path):
    """The project also links to a large folder that is not of the library."""
    place = tmp_path / "home-folder"
    for number in range(300):
        folder = place / f"d{number % 20}" / f"{number}"
        folder.mkdir(parents=True)
        (folder / "metadata.json").write_text("{}")
        (folder / "private.pdf").write_bytes(b"%PDF")
    (demo / "demo" / "everything").symlink_to(place)
    return place


def _entered(place, run):
    """What Python opens below ``place`` while ``run`` works."""
    seen, active = [], [True]

    def hook(event, args):
        if active and event in ("open", "os.listdir", "os.scandir") and args:
            path = os.path.realpath(str(args[0]))
            if path.startswith(str(place)):
                seen.append(path)

    sys.addaudithook(hook)
    run()
    active.clear()
    return seen


@pytest.mark.parametrize("project", ["demo", None])
def test_the_tools_do_not_enter_a_folder_that_is_not_of_the_library(foreign, project):
    # Arrange
    pytest.importorskip("pypdf")
    from scitex_scholar._mcp import handlers

    def both():
        asyncio.run(handlers.get_library_status_handler(project, include_details=True))
        asyncio.run(handlers.validate_pdfs_handler(project))

    # Act
    entered = _entered(foreign, both)
    # Assert
    assert entered == []


@pytest.mark.parametrize("project", ["demo", None])
def test_the_tools_count_no_file_that_is_not_of_the_library(foreign, project):
    # Arrange
    from scitex_scholar._mcp.handlers import get_library_status_handler

    # Act
    status = asyncio.run(get_library_status_handler(project))
    # Assert
    assert (status.get("entry_count"), status.get("pdf_count")) == (1, 1), status


def test_the_projects_are_listed_with_the_number_of_their_pdfs(demo):
    # Arrange
    from scitex_scholar._mcp.handlers import projects_with_pdfs

    (demo / "downloads").mkdir()
    (demo / "empty").mkdir()
    # Act
    listed = projects_with_pdfs(demo)
    # Assert
    assert listed == [("MASTER", 1), ("demo", 1), ("empty", 0)]


# EOF
