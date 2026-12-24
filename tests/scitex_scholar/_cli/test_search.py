"""CLI search verb: query in, paper rows out (no network in tests).

One assertion per test (STX-TQ007): tuple compares.
"""

from click.testing import CliRunner

from scitex_scholar._cli.search import _format_row, _notes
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


def test_search_row_names_the_arxiv_number_and_the_namesakes():
    # Arrange
    paper = {
        "title": "Attention Is All You Need",
        "year": 2017,
        "arxiv_id": "1706.03762v7",
        "same_title_records": 7,
    }
    # Act
    line = _format_row(0, paper)
    # Assert
    assert line == (
        "1. Attention Is All You Need (2017) arXiv:1706.03762v7 "
        "[7 other records with this title]"
    )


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


def test_search_takes_author_title_and_journal_as_options():
    # Arrange
    # Act
    result = _plan("-a", "Smith", "-a", "-Jones", "-t", "theta", "-j", "Nature")
    # Assert
    assert (
        "title_includes=['theta'], author_includes=['Smith'], "
        "author_excludes=['Jones'], journal_includes=['Nature']" in result.output
    )


def test_search_needs_no_words_beside_an_author():
    # Arrange
    # Act
    result = CliRunner().invoke(cli, ["search", "", "-a", "Smith", "--dry-run"])
    # Assert
    assert result.exit_code == 0


def test_search_without_any_words_is_refused():
    # Arrange
    # Act
    result = CliRunner().invoke(cli, ["search", "", "-a", "-Smith", "--dry-run"])
    # Assert
    assert result.exit_code == 2


def test_notes_name_what_was_left_out_and_how_far_the_sources_reach():
    # Arrange
    unknown = {"newest_publication": None, "updated": None}
    metadata = {
        "left_out": {"year_unknown": 2, "message": "2 papers were left out."},
        "title_lookup": {"note": "Found in one source (CrossRef). Check authors and year."},
        "not_waited_for": ["OpenAlexLocal"],
        "literature_reach": {
            "CrossRefLocal": {"newest_publication": "2026-11", "updated": None},
            "OpenAlexLocal": unknown,
        },
    }
    # Act
    notes = _notes(metadata)
    # Assert
    assert notes == [
        "2 papers were left out.",
        "Found in one source (CrossRef). Check authors and year.",
        "Paper found by its title; not waited for: OpenAlexLocal.",
        "CrossRefLocal: newest publication 2026-11.",
    ]
