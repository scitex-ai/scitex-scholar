"""The browser that the download tests drive."""

from __future__ import annotations

import glob
import os

import pytest


@pytest.fixture(scope="session")
def chrome():
    """How to start the Chrome or Chromium of this machine, with its PDF viewer."""
    found = [
        *glob.glob(
            os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome")
        ),
        *filter(os.path.exists, ("/usr/bin/google-chrome", "/usr/bin/chromium")),
    ]
    if not found and os.environ.get("GITHUB_ACTIONS"):
        pytest.fail(
            "These tests must run on GitHub, but this machine has no Chrome. Install "
            "one before the tests: python -m playwright install chromium"
        )
    if not found:
        pytest.skip("no Chrome on this machine")
    return {
        "executable_path": found[0],
        "ignore_default_args": ["--headless"],
        "args": ["--headless=new", "--no-sandbox", "--disable-gpu"],
    }
