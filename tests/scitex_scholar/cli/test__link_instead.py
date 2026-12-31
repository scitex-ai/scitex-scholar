"""A folder goes for a link only when the library has all that is in it."""

import os
from contextlib import suppress

import pytest

from scitex_scholar.cli._link_instead import (
    _advice,
    link_instead,
    only_in,
    swap_in,
)
from scitex_scholar.cli._materialize import dematerialize


def _tree(folder):
    """Every name below a folder with its content, or the text of a link."""
    return {
        str(path.relative_to(folder)): os.readlink(path)
        if path.is_symlink()
        else path.is_file() and path.read_bytes()
        for path in folder.rglob("*")
    }


@pytest.fixture
def copy(tmp_path):
    """A copy of a paper in a project, and the library that has the same."""
    for root in ("copy", "library"):
        paper = tmp_path / root / "MASTER" / "ABCD1234"
        (paper / "notes").mkdir(parents=True)
        (paper / "main.pdf").write_bytes(b"%PDF")
        (paper / "notes" / "mine.txt").write_text("read again")
        (tmp_path / root / "demo").mkdir()
        (tmp_path / root / "demo" / "Smith-2020").symlink_to("../MASTER/ABCD1234")
    (tmp_path / "library" / "MASTER" / "WXYZ9876").mkdir()
    return tmp_path / "copy"


def test_a_copy_that_the_library_has_becomes_a_link(copy):
    # Arrange
    library = copy.parent / "library"
    # Act
    dematerialize(copy, target=library)
    # Assert
    assert copy.is_symlink() and copy.resolve() == library.resolve()


def test_nothing_else_is_left_beside_the_link(copy):
    # Arrange
    before = sorted(os.listdir(copy.parent))
    # Act
    dematerialize(copy, target=copy.parent / "library")
    # Assert
    assert sorted(os.listdir(copy.parent)) == before


def _changed(copy):
    # The same length and time: only the content tells
    file = copy / "MASTER" / "ABCD1234" / "main.pdf"
    state = file.stat()
    file.write_bytes(b"%PDG")
    os.utime(file, ns=(state.st_atime_ns, state.st_mtime_ns))
    return copy.parent / "library"


def _extra(copy):
    (copy / "MASTER" / "ABCD1234" / "notes" / "more.txt").write_text("only here")
    return copy.parent / "library"


def _extra_link(copy):
    (copy / "demo" / "Lee-2021").symlink_to("../MASTER/WXYZ9876")
    return copy.parent / "library"


def _extra_empty_paper(copy):
    (copy / "MASTER" / "EMPTY123").mkdir()
    return copy.parent / "library"


def _empty_library(copy):
    (copy.parent / "empty").mkdir()
    return copy.parent / "empty"


def _no_library(copy):
    return copy.parent / "not-there"


def _library_in_the_copy(copy):
    return copy / "MASTER"


def _the_copy_itself(copy):
    (copy.parent / "way").symlink_to(copy)
    return copy.parent / "way"


def _library_links_to_the_paper(copy):
    paper = copy.parent / "library" / "MASTER" / "ABCD1234"
    paper.rename(copy.parent / "set-aside")
    paper.symlink_to(copy / "MASTER" / "ABCD1234")
    return copy.parent / "library"


def _library_links_to_the_file(copy):
    file = copy.parent / "library" / "MASTER" / "ABCD1234" / "main.pdf"
    file.unlink()
    file.symlink_to(copy / "MASTER" / "ABCD1234" / "main.pdf")
    return copy.parent / "library"


def _equal_links_into_the_copy(copy):
    for root in (copy, copy.parent / "library"):
        (root / "demo" / "Lee-2021").symlink_to(copy / "MASTER" / "ABCD1234")
    return copy.parent / "library"


LEADS_BACK = [
    (_library_links_to_the_paper, "MASTER/ABCD1234"),
    (_library_links_to_the_file, "MASTER/ABCD1234/main.pdf"),
    (_equal_links_into_the_copy, "demo/Lee-2021"),
]
REFUSED = [
    _library_links_to_the_paper,
    _library_links_to_the_file,
    _equal_links_into_the_copy,
    _changed,
    _extra,
    _extra_link,
    _extra_empty_paper,
    _empty_library,
    _no_library,
    _library_in_the_copy,
    _the_copy_itself,
]


@pytest.mark.parametrize("case", REFUSED)
def test_a_copy_that_would_lose_something_stays_as_it_is(copy, case):
    # Arrange
    library = case(copy)
    before = _tree(copy.parent)
    # Act
    with suppress(OSError):
        dematerialize(copy, target=library)
    # Assert
    assert _tree(copy.parent) == before


@pytest.mark.parametrize("case", REFUSED)
def test_the_refusal_is_an_error_that_says_so(copy, case):
    # Arrange
    library = case(copy)
    # Act
    refusal = pytest.raises(OSError, match="(?s)Nothing was changed")
    # Assert
    with refusal:
        link_instead(copy, library)


def test_what_is_only_in_the_copy_is_named(copy):
    # Arrange
    _changed(copy)
    _extra(copy)
    # Act
    named = only_in(copy, copy.parent / "library")
    # Assert
    assert named == [
        ("MASTER/ABCD1234/main.pdf", "differs"),
        ("MASTER/ABCD1234/notes/more.txt", "missing"),
    ]


def test_when_the_link_cannot_be_made_the_copy_goes_back(copy):
    # Arrange: the system takes no link text of this length
    before = _tree(copy.parent)
    # Act
    with suppress(OSError):
        swap_in(copy, lambda place: place.symlink_to("x" * 100_000))
    # Assert
    assert _tree(copy.parent) == before


@pytest.mark.parametrize("case,name", LEADS_BACK)
def test_a_link_of_the_library_into_the_copy_is_named_as_such(copy, case, name):
    # Arrange
    library = case(copy)
    # Act
    named = only_in(copy, library)
    # Assert
    assert (name, "is a link into this folder") in named


@pytest.mark.parametrize("case,name", LEADS_BACK)
def test_copying_is_not_advised_where_the_library_links_to_the_copy(copy, case, name):
    # Arrange
    library = case(copy)
    # Act
    said = _advice(copy, library, only_in(copy, library))
    # Assert
    assert "cp -Rn" not in said


def test_a_file_that_the_library_has_on_another_disk_is_the_same(copy):
    # Arrange
    file = copy.parent / "library" / "MASTER" / "ABCD1234" / "main.pdf"
    file.rename(copy.parent / "other-disk.pdf")
    file.symlink_to(copy.parent / "other-disk.pdf")
    # Act
    named = only_in(copy, copy.parent / "library")
    # Assert
    assert named == []


# EOF
