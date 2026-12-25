#!/usr/bin/env python3
"""Files of one user's library, read and written inside that library.

In a host each user has a library of their own, and their own programs may
change it while Scholar works in it. The library's root is resolved and checked
once (``_django.views._library_root_for``); every file below it is then opened
folder by folder without following a link (:mod:`scitex_sdk.files_below`). The
links Scholar makes itself, ``<project>/<name> -> ../MASTER/<id>``, are read as
names of papers and never followed to a file.

On a person's own machine the library is used as it lies there: a ``MASTER/``
kept on another disk through a link is ordinary.

Names are relative to the library root. A file that is not the library's is a
:class:`LibraryPlaceError`, an ``OSError`` as every other file trouble.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import uuid
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, Dict, Iterator, Union

from ._export_keys import FIELD, with_export_key

PathLike = Union[str, Path]

__all__ = [
    "LibraryPlaceError",
    "is_file",
    "keep_export_key",
    "open_folder",
    "paper_name",
    "read_bytes",
    "read_record",
    "read_text",
    "remove_folder",
    "serves_users",
    "write_record",
    "write_text",
    "write_bytes",
]


class LibraryPlaceError(PermissionError):
    """The file is not inside the library."""


def serves_users() -> bool:
    """Whether this process serves a host's users, not one local person."""
    try:
        from django.conf import settings
    except ImportError:
        return False
    if not settings.configured:
        return False
    return _sdk()[1].is_hosted()


def _sdk():
    """``(files_below, host)`` of scitex-sdk, which the GUI needs anyway."""
    try:
        from scitex_sdk import files_below, host
    except ImportError as exc:
        raise ImportError(
            "Scholar in a Django host needs scitex-sdk: "
            "pip install 'scitex-scholar[all]'"
        ) from exc
    return files_below, host


def paper_name(library_id: str, name: str = "metadata.json") -> str:
    """The library-relative name of the file ``name`` of one paper."""
    return f"MASTER/{library_id}/{name}"


@contextmanager
def _in_library() -> Iterator[None]:
    try:
        yield
    except _sdk()[1].AccessError as exc:
        raise LibraryPlaceError(str(exc)) from None


def read_bytes(root: PathLike, name: str) -> bytes:
    if not serves_users():
        return (Path(root) / name).read_bytes()
    with _in_library():
        return _sdk()[0].read_below(root, name)


def read_text(root: PathLike, name: str) -> str:
    return read_bytes(root, name).decode("utf-8")


def is_file(root: PathLike, name: str) -> bool:
    if not serves_users():
        return (Path(root) / name).is_file()
    try:
        with _in_library(), _sdk()[0].open_file_below(root, name):
            return True
    except OSError:
        return False


def write_bytes(root: PathLike, name: str, data: bytes) -> None:
    """Put ``data`` at ``name`` in one step; missing folders are made."""
    if serves_users():
        Path(root).mkdir(parents=True, exist_ok=True)
        with _in_library():
            _sdk()[0].write_below(root, name, data, parents=True)
        return
    path = Path(root) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    _replace(path, data)


def read_record(path: PathLike) -> Dict[str, Any]:
    """The record stored at ``path``, to add to it; empty if there is none.

    A record that cannot be read is a ValueError: taken for empty, it would be
    written over, and with it what the user can still repair.
    """
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError("this is no record")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError(
            f"{path} cannot be read, so nothing was saved over it: {exc}"
        ) from exc
    return record


def write_record(path: PathLike, record: Any) -> None:
    """Put a metadata.json at ``path`` in one step.

    A program that ends in the middle leaves the earlier record, not half of
    the new one, which no later save could read or would write over. The key that
    the paper has in an export stays, whatever changed in the record.
    """
    path = Path(path)
    try:
        record = with_export_key(path.parent.name, read_record(path), record)
    except ValueError:
        pass  # what is there cannot be read, so its key is not known
    _put_record(path, record)


def keep_export_key(path: PathLike, key: str) -> None:
    """Write the key into the record at ``path``, as it is now."""
    record = read_record(path)
    container = record.get("container")
    kept = {**container} if isinstance(container, dict) else {}
    _put_record(Path(path), {**record, "container": {**kept, FIELD: key}})


def _put_record(path: Path, record: Any) -> None:
    text = json.dumps(record, indent=2, ensure_ascii=False)
    _replace(path, text.encode("utf-8"))


def _replace(path: Path, data: bytes) -> None:
    """Put ``data`` at ``path``. A replaced file keeps its rights and its group.

    On a person's own machine a link stays a link: the file it names is written.
    """
    if path.is_symlink() and not serves_users():
        path = path.resolve()
    unfinished = path.with_name(f".writing-{uuid.uuid4().hex}")
    try:
        with unfinished.open("xb") as stream:
            if path.exists():  # before there is anything in it to read
                _give_same_rights(path, unfinished)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(unfinished, path)
    finally:
        unfinished.unlink(missing_ok=True)


def _give_same_rights(path: Path, new: Path) -> None:
    group = path.stat().st_gid
    if new.stat().st_gid != group:
        with suppress(PermissionError):  # a group the user does not belong to
            os.chown(new, -1, group)
    shutil.copymode(path, new)


def write_text(root: PathLike, name: str, text: str) -> None:
    write_bytes(root, name, text.encode("utf-8"))


@contextmanager
def open_folder(root: PathLike, name: str, *, make: bool = False) -> Iterator[int]:
    """The library's folder ``name``, open: usable as ``dir_fd``.

    ``make`` makes it, with the library itself, when it is missing.
    """
    if make:
        Path(root).mkdir(parents=True, exist_ok=True)
    if serves_users():
        files_below, _host = _sdk()
        if make:
            try:
                with _in_library():
                    files_below.make_folder_below(root, name)
            except FileExistsError:
                pass
        with _in_library(), files_below.open_folder_below(root, name) as folder:
            yield folder
        return
    if make:
        (Path(root) / name).mkdir(exist_ok=True)
    folder = os.open(Path(root) / name, os.O_RDONLY)
    try:
        yield folder
    finally:
        os.close(folder)


def remove_folder(root: PathLike, parent: str, name: str) -> None:
    """Delete the folder ``name`` of the library's folder ``parent``, and all in it."""
    if not serves_users():
        shutil.rmtree(Path(root) / parent / name)
        return
    with open_folder(root, parent) as folder:
        _remove_tree(folder, name)


def _remove_tree(folder: int, name: str) -> None:
    """Delete the tree ``name`` in the open ``folder``; a link in it is deleted,
    never followed. (``shutil.rmtree(dir_fd=...)`` needs Python 3.11.)"""
    for _path, folders, files, opened in os.fwalk(name, topdown=False, dir_fd=folder):
        for entry in files:
            os.unlink(entry, dir_fd=opened)
        for entry in folders:
            info = os.stat(entry, dir_fd=opened, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                os.unlink(entry, dir_fd=opened)
            else:
                os.rmdir(entry, dir_fd=opened)
    os.rmdir(name, dir_fd=folder)


# EOF
