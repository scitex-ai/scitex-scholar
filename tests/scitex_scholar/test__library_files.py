"""A record that is replaced keeps its rights, its group and its place."""

import json
import os
import signal
import stat
import subprocess
import sys

import pytest

from scitex_scholar._library_files import read_record, write_record


@pytest.fixture
def record(tmp_path):
    path = tmp_path / "metadata.json"
    path.write_text("{}")
    return path


@pytest.mark.parametrize("mode", [0o600, 0o640, 0o664])
def test_a_replaced_record_keeps_its_mode(record, mode):
    # Arrange
    record.chmod(mode)
    # Act
    write_record(record, {"a": 1})
    # Assert
    assert stat.S_IMODE(record.stat().st_mode) == mode


@pytest.mark.skipif(len(set(os.getgroups())) < 2, reason="needs a second group")
def test_a_replaced_record_keeps_its_group(record):
    # Arrange
    others = [group for group in os.getgroups() if group != record.stat().st_gid]
    os.chown(record, -1, others[0])
    # Act
    write_record(record, {"a": 1})
    # Assert
    assert record.stat().st_gid == others[0]


def test_what_a_killed_save_leaves_is_as_private_as_the_record(record):
    # Arrange
    record.chmod(0o600)
    program = (
        "import resource, signal, sys\n"
        "from scitex_scholar._library_files import write_record\n"
        "signal.signal(signal.SIGXFSZ, signal.SIG_DFL)\n"
        "resource.setrlimit(resource.RLIMIT_FSIZE, (5_000, 5_000))\n"
        "write_record(sys.argv[1], 'z' * 20_000)\n"
    )
    # Act
    ended = subprocess.run([sys.executable, "-c", program, str(record)]).returncode
    modes = {stat.S_IMODE(path.stat().st_mode) for path in record.parent.iterdir()}
    # Assert
    assert (ended, modes) == (-signal.SIGXFSZ, {0o600})


def test_a_record_that_is_a_link_stays_one(record, tmp_path):
    # Arrange
    link = tmp_path / "ABCD1234" / "metadata.json"
    link.parent.mkdir()
    link.symlink_to("../metadata.json")
    # Act
    write_record(link, {"a": 1})
    # Assert
    assert (link.is_symlink(), json.loads(record.read_text())) == (True, {"a": 1})


def test_a_record_that_is_not_there_is_empty(tmp_path):
    # Arrange
    path = tmp_path / "no-paper" / "metadata.json"
    # Act
    found = read_record(path)
    # Assert
    assert found == {}


@pytest.mark.parametrize("text", ["", "{ half", "[1, 2]", "null"])
def test_a_record_that_cannot_be_read_is_an_error(record, text):
    # Arrange
    record.write_text(text)
    # Act
    message = "nothing was saved over it"
    # Assert
    with pytest.raises(ValueError, match=message):
        read_record(record)
