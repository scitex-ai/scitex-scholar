#!/usr/bin/env python3
"""The job tools say what is missing when their command is not installed."""

import asyncio
import os

import pytest

from scitex_scholar._mcp import job_handlers


@pytest.fixture
def scitex_without_jobs(tmp_path):
    """A ``scitex`` that ends as the real one does when it lacks a command."""
    (tmp_path / "scitex.py").write_text(
        "raise SystemExit(\"Error: No such command 'jobs'.\")\n"
    )
    before = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [str(tmp_path), before]))
    yield
    if before is None:
        del os.environ["PYTHONPATH"]
    else:
        os.environ["PYTHONPATH"] = before


@pytest.mark.parametrize(
    "tool, command",
    [
        (job_handlers.list_jobs_handler, "jobs"),
        (job_handlers.fetch_papers_handler, "fetch"),
    ],
    ids=["jobs", "fetch"],
)
def test_a_missing_command_is_named_in_one_sentence(scitex_without_jobs, tool, command):
    # Arrange
    # Act
    answer = asyncio.run(tool())
    # Assert
    assert (answer["success"], answer["error"]) == (
        False,
        f"This installation has no `scitex scholar {command}` command, which this tool "
        "needs: use `scitex-scholar paper fetch` or `scitex-scholar bibtex import`.",
    )
