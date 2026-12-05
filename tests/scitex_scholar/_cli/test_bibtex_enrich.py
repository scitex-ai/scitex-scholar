"""CLI ``bibtex enrich``: metadata-only enrichment for editors and servers.

scitex-writer's Enrich button calls ``scitex-scholar bibtex enrich --bibtex
<relative bib> --project <collection>``; it must exist, must not launch a
browser, and must never echo an absolute path for a relative input.

One assertion per test (STX-TQ007): tuple compares.
"""

from click.testing import CliRunner

from scitex_scholar._cli_main import cli


def test_enrich_is_listed_under_bibtex():
    # Arrange
    # Act
    result = CliRunner().invoke(cli, ["bibtex", "--help"], prog_name="scitex-scholar")
    # Assert
    assert (result.exit_code, "enrich" in result.output) == (0, True)


def test_enrich_dry_run_prints_plan_without_executing():
    # Arrange
    argv = [
        "bibtex",
        "enrich",
        "--bibtex",
        "refs.bib",
        "--project",
        "demo",
        "--dry-run",
    ]
    # Act
    result = CliRunner().invoke(cli, argv, prog_name="scitex-scholar")
    # Assert
    assert (result.exit_code, "DRY RUN" in result.output) == (0, True)


def test_enrich_missing_file_names_only_the_given_relative_path(tmp_path):
    # Arrange
    runner = CliRunner()
    argv = ["bibtex", "enrich", "--bibtex", "00_shared/bib_files/bibliography.bib"]
    # Act
    with runner.isolated_filesystem(temp_dir=tmp_path):
        result = runner.invoke(cli, argv, prog_name="scitex-scholar")
    # Assert
    assert (result.exit_code != 0, str(tmp_path) in result.output) == (True, False)


def test_enrich_requires_a_bibtex_path():
    # Arrange
    # Act
    result = CliRunner().invoke(cli, ["bibtex", "enrich"], prog_name="scitex-scholar")
    # Assert
    assert (result.exit_code != 0, "--bibtex" in result.output) == (True, True)
