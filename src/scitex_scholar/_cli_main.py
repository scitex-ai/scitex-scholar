#!/usr/bin/env python3
# File: src/scitex_scholar/__main__.py

"""Scholar CLI entry point — Click-based noun-verb subcommand interface.

Top-level groups:

- ``paper``   {fetch, fetch-batch}                       — fetch paper(s) into the library
- ``bibtex``  {import}                                   — import a BibTeX file
- ``pdf``     {highlight}                                — PDF post-processing
- ``library`` {link-project-tree, materialize, dematerialize, db}
- ``gui``     {open, serve, status, stop}                — browser-based paper library GUI
- ``mcp``     {start, list-tools, doctor, install}       — MCP server commands
- ``dev``     {skills {list, get, install}}              — self-maintenance (doctrine §13)
- ``list-python-apis``                                   — print public API names

Pre-1.3.0 top-level forms (``single``, ``parallel``, ``bibtex --bibtex …``,
``highlight``, ``link-project-tree``, ``materialize``, ``dematerialize``,
``db``) remain as **hidden deprecation aliases**: they parse cleanly,
emit a one-line yellow warning to stderr, and dispatch to the new handler.

This module itself only holds the root ``cli`` group, its shared
scaffolding (``_CategorizedGroup`` / ``CONTEXT_SETTINGS`` / ...), and the
process entry point. Each command group was extracted into its own
``._cli.<name>`` module (this file had grown past the repo's 512-line
limit) — see ``GITIGNORED/REFACTORING.md`` and ``src/scitex_scholar/_cli/``.
"""

from __future__ import annotations

import sys

import click

# Shared Click scaffolding lives one level down, in ``_cli._scaffolding``,
# so the group modules can reach it without importing this module back
# (that cycle made a cold ``import scitex_scholar._cli.<group>`` fail).
# Re-exported here for back-compat with the old import site.
from ._cli._scaffolding import (  # noqa: F401
    _INT_OR_HELP,
    CONTEXT_SETTINGS,
    _CategorizedGroup,
    _IntOrHelp,
    _warn_deprecated,
    spec_group_kwargs,
)

# Top-level cli: SpecGroup (audit §4b) with the old Workflow / Service / Dev
# split as command_categories. Replaces the bespoke `_RootGroup` subclass —
# doctrine-standard section rendering now covers it.
_ROOT_CATEGORIES = [
    (
        "Workflow",
        [
            "paper",
            "bibtex",
            "pdf",
            "library",
            "auth",
            "fetch-sample",
            "plot-citation-map",
        ],
    ),
    ("Service", ["gui"]),
    (
        "Dev",
        [
            "dev",
            "list-python-apis",
            "mcp",
            "skills",
            "completion",
        ],
    ),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _print_command_help(
    cmd: click.Command, prefix: str, parent_ctx: click.Context
) -> None:
    """Recursively print help for a command and its subcommands."""
    click.echo(f"\n{'=' * 50}")
    click.echo(prefix)
    click.echo("=" * 50)
    sub_ctx = click.Context(cmd, info_name=prefix.split()[-1], parent=parent_ctx)
    click.echo(cmd.get_help(sub_ctx))
    if isinstance(cmd, click.Group):
        for sub_name, sub_cmd in sorted(cmd.commands.items()):
            if getattr(sub_cmd, "hidden", False):
                continue
            _print_command_help(sub_cmd, f"{prefix} {sub_name}", sub_ctx)


# ---------------------------------------------------------------------------
# Root group
# ---------------------------------------------------------------------------


@click.group(
    **spec_group_kwargs(
        "Scientific literature management.",
        description=(
            "Storage layout: ~/.scitex/scholar/library/MASTER/{8DIGITID}/ "
            "(canonical), {project}/ (symlinks).",
        ),
        command_categories=_ROOT_CATEGORIES,
        version_of="scitex-scholar",
    ),
    context_settings=CONTEXT_SETTINGS,
    invoke_without_command=True,
)
@click.version_option(None, "-V", "--version", package_name="scitex-scholar")
@click.option(
    "--help-recursive",
    is_flag=True,
    help="Show help for every command and subcommand.",
)
@click.option(
    "--json",
    "as_json",
    is_flag=True,
    help="Emit machine-readable JSON output where supported.",
)
@click.pass_context
def cli(ctx: click.Context, help_recursive: bool, as_json: bool) -> None:
    ctx.ensure_object(dict)
    ctx.obj["json"] = as_json

    if help_recursive:
        click.echo(cli.get_help(ctx))
        for name, cmd in sorted(cli.commands.items()):
            if getattr(cmd, "hidden", False):
                continue
            _print_command_help(cmd, f"scitex-scholar {name}", ctx)
        ctx.exit(0)

    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


# ---------------------------------------------------------------------------
# Group: paper  (extracted -> ._cli.paper; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.paper import paper  # noqa: E402  (after `cli` is defined above)

cli.add_command(paper)


# ---------------------------------------------------------------------------
# Group: bibtex  (extracted -> ._cli.bibtex; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.bibtex import bibtex  # noqa: E402

cli.add_command(bibtex)


# ---------------------------------------------------------------------------
# Group: pdf  (extracted -> ._cli.pdf; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.pdf import pdf  # noqa: E402

cli.add_command(pdf)


# ---------------------------------------------------------------------------
# Group: library  (extracted -> ._cli.library; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.library import (  # noqa: E402  (after `cli` is defined above)
    _do_dematerialize,
    _do_link_project_tree,
    _do_materialize,
    _library_dematerialize_options,
    _library_link_options,
    _library_materialize_options,
    library,
    library_db_audit,
    library_db_build,
    library_db_list,
    library_db_lookup,
)

cli.add_command(library)


# ---------------------------------------------------------------------------
# Verb: search  (extracted -> ._cli.search; thin adapter over
# ScholarSearchEngine.search, the same CUI api/search forwards to)
# ---------------------------------------------------------------------------

from ._cli.search import search  # noqa: E402

cli.add_command(search)

from ._cli.sample import fetch_sample, plot_citation_map  # noqa: E402

cli.add_command(fetch_sample)
cli.add_command(plot_citation_map)


# ---------------------------------------------------------------------------
# Group: mcp  (extracted -> ._cli.mcp; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.mcp import mcp  # noqa: E402

cli.add_command(mcp)


# ---------------------------------------------------------------------------
# Group: skills + list-python-apis  (extracted -> ._cli.skills)
# ---------------------------------------------------------------------------

from ._cli.skills import list_python_apis, skills  # noqa: E402

# Doctrine §13: self-maintenance commands nest under ONE `dev` group, so
# `dev skills` is canonical. The old top-level `skills` spelling stays as
# a hidden warn-phase alias that forwards argv to the target (group
# targets re-parse argv, so every `skills <verb> [opts]` keeps working,
# including `--help`).
try:
    from scitex_dev.ecosystem import CliHelp as _CliHelp
    from scitex_dev.ecosystem import SpecGroup as _SpecGroup
    from scitex_dev.ecosystem import deprecated_alias as _deprecated_alias

    dev = _SpecGroup(
        "dev",
        help_spec=_CliHelp(summary="Package self-maintenance commands (doctrine §13)."),
    )
    dev.add_command(skills)
    cli.add_command(dev)
    _deprecated_alias(
        cli, "skills", target=skills, target_name="dev skills", remove_in="2.0"
    )
except ImportError:  # pragma: no cover — old scitex-dev without help_spec
    cli.add_command(skills)
cli.add_command(list_python_apis)


# ---------------------------------------------------------------------------
# Hidden deprecation aliases  (extracted -> ._cli.aliases)
# ---------------------------------------------------------------------------

from ._cli.aliases import (  # noqa: E402
    alias_db_group,
    alias_dematerialize,
    alias_highlight,
    alias_link_project_tree,
    alias_materialize,
    alias_parallel,
    alias_single,
)

cli.add_command(alias_single)
cli.add_command(alias_parallel)
cli.add_command(alias_highlight)
cli.add_command(alias_link_project_tree)
cli.add_command(alias_materialize)
cli.add_command(alias_dematerialize)
cli.add_command(alias_db_group)


# ---------------------------------------------------------------------------
# Group: auth  (extracted -> ._cli.auth; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.auth import auth  # noqa: E402

cli.add_command(auth)


# ---------------------------------------------------------------------------
# Group: gui  (extracted -> ._cli.gui; see GITIGNORED/REFACTORING.md)
# ---------------------------------------------------------------------------

from ._cli.gui import gui  # noqa: E402

cli.add_command(gui)


# ---------------------------------------------------------------------------
# Shell completion (§1a)
# ---------------------------------------------------------------------------

# Completion drop-in (contract v1): sac-owned file under
# $SCITEX_DIR/scholar/runtime/completion/scitex-scholar.
# Never touches shell rc files.
from ._cli.completion import register_completion_commands as _register_completion

_register_completion(cli)


# Legacy: `bibtex --bibtex …` (no subcommand) form. Click can't easily
# disambiguate that within a group, so we pre-process argv in `main()`.
# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _rewrite_argv_for_bibtex_alias(argv: list[str]) -> tuple[list[str], bool]:
    """Rewrite ``bibtex --bibtex …`` (no subcommand) → ``bibtex import --bibtex …``."""
    if len(argv) < 2 or argv[0] != "bibtex":
        return argv, False
    if argv[1] in {"import", "-h", "--help"}:
        return argv, False
    return ["bibtex", "import", *argv[1:]], True


def main(argv: list[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]

    bibtex_alias_used = False
    if raw and raw[0] == "bibtex":
        raw, bibtex_alias_used = _rewrite_argv_for_bibtex_alias(raw)

    if bibtex_alias_used:
        _warn_deprecated("bibtex --bibtex …", "bibtex import --bibtex …")

    try:
        cli.main(args=raw, prog_name="scitex-scholar", standalone_mode=False)
        return 0
    except SystemExit as exc:
        return int(exc.code) if exc.code is not None else 0
    except click.ClickException as exc:
        exc.show()
        return exc.exit_code
    except click.exceptions.Abort:
        click.secho("Aborted.", fg="red", err=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())


# EOF
