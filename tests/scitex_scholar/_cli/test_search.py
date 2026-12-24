"""CLI search verb: query in, paper rows out (no network in tests).

One assertion per test (STX-TQ007): tuple compares.
"""

from click.testing import CliRunner

from scitex_scholar._cli.search import _format_row
from scitex_scholar._cli_main import cli


def test_search_verb_is_listed_in_top_level_help():
    # Arrange
    # Act
    result = CliRunner().invoke(cli, ["--help"], prog_name="scitex-scholar")
    # Assert
    assert (result.exit_code, "search" in result.output) == (0, True)


def test_search_dry_run_prints_plan_without_executing():
    # Arrange
    # Act
    result = CliRunner().invoke(
        cli, ["search", "hippocampus", "--dry-run"], prog_name="scitex-scholar"
    )
    # Assert
    assert (result.exit_code, "DRY RUN" in result.output) == (0, True)


def test_search_rejects_out_of_range_max_results():
    # Arrange
    # Act
    result = CliRunner().invoke(
        cli, ["search", "x", "--max-results", "0"], prog_name="scitex-scholar"
    )
    # Assert
    assert (result.exit_code != 0, "max-results" in result.output) == (True, True)


def test_search_row_formats_title_year_doi():
    # Arrange
    paper = {"title": "Seizure prediction", "year": 2024, "doi": "10.1/x"}
    # Act
    line = _format_row(0, paper)
    # Assert
    assert line == "1. Seizure prediction (2024) 10.1/x"


def _plan(*options):
    return CliRunner().invoke(
        cli, ["search", "hippocampus", "--dry-run", *options], prog_name="scitex-scholar"
    )


def test_search_takes_the_first_and_the_last_year():
    # Arrange
    # Act
    result = _plan("--year-min", "2018", "--year-max", "2020")
    # Assert
    assert "year_min=2018, year_max=2020" in result.output


def test_search_refuses_a_first_year_after_the_last():
    # Arrange
    # Act
    result = _plan("--year-min", "2020", "--year-max", "2018")
    # Assert
    assert (result.exit_code, "--year-min must not exceed" in result.output) == (2, True)
