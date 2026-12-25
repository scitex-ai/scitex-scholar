"""ScholarBrowserManager ends only the programs it started itself."""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import subprocess
import sys
from contextlib import suppress

import pytest

browser = pytest.importorskip("scitex_scholar.browser.ScholarBrowserManager")
ScholarConfig = pytest.importorskip("scitex_scholar.config").ScholarConfig

_WAIT = "import time; print(1, flush=True); time.sleep(60)"


@pytest.fixture
def program():
    """Starts a real program that only waits, with the arguments given."""
    started = []

    def start(*arguments):
        process = subprocess.Popen(
            [sys.executable, "-c", _WAIT, *arguments], stdout=subprocess.PIPE
        )
        started.append(process)
        process.stdout.readline()
        return process

    yield start
    for process in started:
        process.kill()
        process.wait()
        process.stdout.close()


@pytest.fixture
def manager(tmp_path):
    return browser.ScholarBrowserManager(
        browser_mode="interactive",
        chrome_profile_name="test",
        config=ScholarConfig(scholar_dir=tmp_path),
    )


def _profile(folder, pid, host=None):
    """A profile with the lock Chrome leaves in it."""
    folder.mkdir()
    os.symlink(f"{host or socket.gethostname()}-{pid}", folder / "SingletonLock")
    return folder


async def _launch(manager, profile):
    """Up to the start of the browser, which cannot start here."""
    manager.chrome_profile_manager.profile_dir = profile
    await manager._launch_persistent_context_async()


def test_the_browser_of_the_user_keeps_running(manager, program, tmp_path):
    # Arrange
    other = program(f"--user-data-dir={tmp_path / 'profile'}")
    profile = _profile(tmp_path / "profile", other.pid)
    # Act
    with suppress(RuntimeError, AttributeError):
        asyncio.run(_launch(manager, profile))
    # Assert
    assert other.poll() is None


def test_the_message_names_the_browser_that_has_the_profile(manager, program, tmp_path):
    # Arrange
    other = program(f"--user-data-dir={tmp_path / 'profile'}")
    # Act
    profile = _profile(tmp_path / "profile", other.pid)
    # Assert
    with pytest.raises(RuntimeError, match=f"in use by process {other.pid}"):
        manager._free_profile(profile)


def test_a_browser_started_here_is_ended(manager, program, tmp_path):
    # Arrange
    own = program(f"--user-data-dir={tmp_path / 'profile'}")
    profile = _profile(tmp_path / "profile", own.pid)
    browser._OWN_BROWSERS.add(own.pid)
    # Act
    manager._free_profile(profile)
    # Assert
    assert own.wait(timeout=10) == -15


@pytest.mark.parametrize(
    "host, locked", [(None, False), ("another-machine", True)], ids=["crash", "other"]
)
def test_only_a_lock_left_behind_here_is_removed(manager, program, tmp_path, host, locked):
    # Arrange
    unrelated = program("some other program that got the number")
    profile = _profile(tmp_path / "profile", unrelated.pid, host)
    # Act
    manager._free_profile(profile)
    # Assert
    assert os.path.lexists(profile / "SingletonLock") == locked


@pytest.mark.parametrize(
    "name, option, in_use",
    [
        # opened through a link or another spelling of the path
        ("chrome", "--user-data-dir=another/spelling", True),
        ("chromium-browser", "--headless", True),
        # the number went to a tab of another browser, or to another program
        ("chrome", "--type=renderer", False),
        ("chromatin", "--headless", False),
    ],
)
def test_a_running_chrome_counts_as_the_one_that_has_the_profile(
    tmp_path, name, option, in_use
):
    # Arrange
    (tmp_path / name).symlink_to("/bin/sh")
    running = subprocess.Popen(
        [tmp_path / name, "-c", "read line", "sh", option], stdin=subprocess.PIPE
    )
    profile = _profile(tmp_path / "profile", running.pid)
    # Act
    found = browser._browser_using(profile)
    running.communicate()
    # Assert
    assert found == (running.pid if in_use else None)


@pytest.fixture
def machine_without_xvfb(tmp_path):
    """Programs can be ended here, but no display can be started."""
    if not shutil.which("pkill"):
        pytest.skip("needs pkill")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "pkill").symlink_to(shutil.which("pkill"))
    before = os.environ["PATH"]
    os.environ["PATH"] = str(tmp_path / "bin")
    yield
    os.environ["PATH"] = before


def test_starting_the_display_ends_no_other_program(
    manager, program, machine_without_xvfb
):
    # Arrange
    manager.display = 64999
    other = program("notes about Xvfb and :64999")
    # Act
    with suppress(FileNotFoundError):
        manager._verify_xvfb_running()
    # Assert
    assert other.poll() is None


def test_without_a_mode_the_browser_is_interactive(tmp_path):
    # Arrange
    config = ScholarConfig(scholar_dir=tmp_path)
    # Act
    manager = browser.ScholarBrowserManager(chrome_profile_name="test", config=config)
    # Assert
    assert manager.display == 0
