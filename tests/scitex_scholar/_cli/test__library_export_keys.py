"""A key that ``library export --format bibtex`` once gave a paper stays."""

import json
import re
from contextlib import suppress

import pytest

from scitex_scholar._cli._library_export import _export_bibtex
from scitex_scholar._library_files import write_record
from scitex_scholar.config import ScholarConfig
from scitex_scholar.core.Paper import Paper
from scitex_scholar.storage import LibraryManager
from scitex_scholar.storage._master_store import add_paper
from scitex_scholar.storage.PaperIO import PaperIO

# Stored without a key, with the key that 1.36.0 and 1.37.1 gave (from their code)
BEFORE = [
    (["Smith, John"], 2020, "John2020"),
    (["John Smith"], 2020, "Smith2020"),
    (["Smith, J. A.", "Lee, Ann"], 2020, "A.2020"),
    (["van der Berg, Jan"], 2021, "Jan2021"),
    ([r"M{\"u}ller, Ren{\'e}"], 2020, r"Ren{\'e}2020"),
    (["Müller, René"], "2020", "René2020"),
    ([{"family": "de Boer", "given": "Ann"}], 2019, "de Boer2019"),
    ([{"last": "Kim", "first": "Bo"}], 2019, "Kim2019"),
    ([{"name": "Ann Lee"}], 2019, "Ann Lee2019"),
    ([{}], 2019, "Unknown2019"),
    ("Smith, John", 2020, "S2020"),
    ([], 2020, "Unknown2020"),
    (None, None, "Unknown0000"),
    (["Smith, John"], None, "John0000"),
]


def _record(authors, year, **container):
    basic = {"title": "Sleep", "authors": authors, "year": year}
    return {
        "metadata": {"basic": basic},
        "container": {"projects": ["demo"], **container},
    }


def _put(root, paper_id, record):
    """A record as an earlier version left it."""
    file = root / "MASTER" / paper_id / "metadata.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(record), encoding="utf-8")
    return file


def _keys(root):
    out = root / "export.bib"
    _export_bibtex(root, "demo", out)
    return re.findall(r"^@\w+\{(.*),$", out.read_text(encoding="utf-8"), re.M)


def _corrected(file, **basic):
    record = json.loads(file.read_text(encoding="utf-8"))
    record["metadata"]["basic"].update(basic)
    return record


def test_a_library_of_an_earlier_version_keeps_every_key(tmp_path):
    # Arrange
    for number, (authors, year, _key) in enumerate(BEFORE):
        _put(tmp_path, f"PAPER{number:03}", _record(authors, year))
    # Act
    keys = _keys(tmp_path)
    # Assert
    assert keys == [f"{key}_PAPER{n:03}" for n, (_, _, key) in enumerate(BEFORE)]


def test_an_exported_key_stays_when_the_author_is_corrected(tmp_path):
    # Arrange
    file = _put(tmp_path, "ABCD1234", _record(None, None))
    given = _keys(tmp_path)
    file.write_text(json.dumps(_corrected(file, authors=["Lee, Ann"], year=2021)))
    # Act
    keys = _keys(tmp_path)
    # Assert
    assert keys == given


def _by_record(root, file):
    write_record(file, _corrected(file, authors=["Lee, Ann"], year=2021))


def _by_paper(root, file):
    paper = Paper.from_dict(_corrected(file, authors=["Lee, Ann"], year=2021))
    paper.container.library_id = file.parent.name
    PaperIO(paper, base_dir=root / "MASTER").save_metadata()


@pytest.mark.parametrize("save", [_by_record, _by_paper])
def test_the_save_that_corrects_the_author_keeps_the_earlier_key(tmp_path, save):
    # Arrange: exported by an earlier version, which kept no key
    file = _put(tmp_path, "ABCD1234", _record(["Smith, John"], 2020))
    # Act
    save(tmp_path, file)
    # Assert
    year = json.loads(file.read_text())["metadata"]["basic"]["year"]
    assert (year, _keys(tmp_path)) == (2021, ["John2020_ABCD1234"])


def _new_by_command_line(tmp_path, authors):
    config = ScholarConfig(scholar_dir=tmp_path)
    basic = {"title": "Sleep", "authors": authors, "year": 2020}
    paper = Paper.from_dict({"metadata": {"basic": basic}})
    LibraryManager(config=config, project="demo").save_resolved_paper(paper_data=paper)
    return config.path_manager.library_dir


def _new_by_hub(tmp_path, authors):
    basic = {"title": "Sleep", "authors": authors, "year": 2020}
    add_paper(tmp_path, "2001.00001", "arxiv", metadata={"basic": basic})
    return tmp_path


def _new_by_page(tmp_path, authors):
    paper = Paper.from_dict(_record(authors, 2020))
    paper.container.library_id = "ABCD1234"
    PaperIO(paper, base_dir=tmp_path / "MASTER").save_metadata()
    return tmp_path


def _kept(root):
    (file,) = root.glob("MASTER/*/metadata.json")
    return json.loads(file.read_text(encoding="utf-8"))["container"].get("export_key")


@pytest.mark.parametrize("save", [_new_by_command_line, _new_by_hub, _new_by_page])
@pytest.mark.parametrize(
    "author,name",
    [("Smith, John", "Smith"), ("John Smith", "Smith"), ("Müller, René", "Muller")],
)
def test_a_new_paper_gets_the_family_name(tmp_path, save, author, name):
    # Arrange
    root = save(tmp_path, [author])
    # Act
    key = _kept(root)
    # Assert
    assert str(key).startswith(f"{name}2020_")


def test_the_export_gives_the_key_that_a_new_paper_got(tmp_path):
    # Arrange
    root = _new_by_page(tmp_path, ["Smith, John"])
    # Act
    keys = _keys(root)
    # Assert
    assert keys == ["Smith2020_ABCD1234"]


def test_a_paper_gets_its_key_when_author_and_year_are_known(tmp_path):
    # Arrange
    file = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    file.parent.mkdir(parents=True)
    write_record(file, _record(None, None))
    # Act
    write_record(file, _corrected(file, authors=["Smith, John"], year=2020))
    # Assert
    assert _keys(tmp_path) == ["Smith2020_ABCD1234"]


def test_a_key_that_comes_with_a_new_paper_is_not_taken(tmp_path):
    # Arrange
    file = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    file.parent.mkdir(parents=True)
    foreign = _record(["Smith, John"], 2020, export_key="Other2001_WXYZ9876")
    # Act
    write_record(file, foreign)
    # Assert
    assert _keys(tmp_path) == ["Smith2020_ABCD1234"]


def test_an_export_changes_nothing_else_in_the_record(tmp_path):
    # Arrange
    record = {**_record(["Smith, John"], 2020), "mine": "Größe"}
    file = _put(tmp_path, "ABCD1234", record)
    # Act
    _keys(tmp_path)
    # Assert
    stored = json.loads(file.read_text(encoding="utf-8"))
    assert (stored["container"].pop("export_key"), stored) == (
        "John2020_ABCD1234",
        record,
    )


def test_a_library_that_cannot_be_written_to_is_still_exported(tmp_path):
    # Arrange
    file = _put(tmp_path, "ABCD1234", _record(["Smith, John"], 2020))
    file.parent.chmod(0o555)
    # Act
    keys = _keys(tmp_path)
    file.parent.chmod(0o755)
    # Assert
    assert keys == ["John2020_ABCD1234"]


ODD_AUTHORS = [[None], [""], [{}], [" , "], [{"family": None}], [{"name": 7}], [7], [["Lee"]]]


@pytest.mark.parametrize("authors", ODD_AUTHORS)
def test_an_author_without_a_name_is_unknown_in_the_key(tmp_path, authors):
    # Arrange
    file = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    file.parent.mkdir(parents=True)
    # Act
    write_record(file, _record(authors, 2020))
    # Assert
    assert _kept(tmp_path) in ("Unknown2020_ABCD1234", "Lee2020_ABCD1234")


@pytest.mark.parametrize(
    "year,part",
    [("2020", "2020"), ("2020 (online)", "2020online"), ("{2020}", "2020"), ("?", "0000")],
)
def test_a_year_as_text_makes_a_key_that_can_be_cited(tmp_path, year, part):
    # Arrange
    file = tmp_path / "MASTER" / "ABCD1234" / "metadata.json"
    file.parent.mkdir(parents=True)
    # Act
    write_record(file, _record(["Smith, John"], year))
    # Assert
    assert _kept(tmp_path) == f"Smith{part}_ABCD1234"


@pytest.mark.parametrize("authors", [*ODD_AUTHORS, 7, {"family": "Lee"}])
def test_a_stored_paper_with_odd_authors_is_exported(tmp_path, authors):
    # Arrange
    _put(tmp_path, "ABCD1234", _record(authors, 2020))
    # Act
    keys = _keys(tmp_path)
    # Assert
    assert len(keys) == 1


def test_keys_that_could_not_be_kept_are_told_in_one_line(tmp_path, capsys):
    # Arrange
    files = [_put(tmp_path, f"PAPER{n}", _record(["Lee, Ann"], 2020)) for n in range(3)]
    for file in files:
        file.parent.chmod(0o555)
    # Act
    _keys(tmp_path)
    for file in files:
        file.parent.chmod(0o755)
    # Assert
    (line,) = capsys.readouterr().err.splitlines()
    assert line.startswith("3 of 3 keys could not be kept")


def _new_record(file, record):
    write_record(file, record)


def _new_paper(file, record):
    paper = Paper.from_dict(record)
    paper.container.library_id = file.parent.name
    PaperIO(paper, base_dir=file.parent.parent).save_metadata()


@pytest.mark.parametrize("save", [_new_record, _new_paper])
def test_a_record_that_cannot_be_read_is_not_written_over(tmp_path, save):
    # Arrange
    file = _put(tmp_path, "ABCD1234", _record(["Smith, John"], 2020))
    file.write_text(file.read_text()[:-5])
    before = file.read_text()
    # Act
    with suppress(ValueError):
        save(file, _record(["Lee, Ann"], 2021))
    # Assert
    assert file.read_text() == before


# EOF
