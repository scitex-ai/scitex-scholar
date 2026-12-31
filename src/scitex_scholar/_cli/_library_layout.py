#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_layout.py

"""``library`` layout commands: link-project-tree, materialize,
dematerialize and bind.

Split out of ``_cli/library.py`` (behaviour unchanged). The commands are
registered on the ``library`` group there via ``library.add_command``; the
private option-decorators / ``_do_*`` helpers are re-exported from
``library`` for the legacy top-level aliases.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs


def _library_link_options(f):
    f = click.argument("project_dir", type=click.Path(file_okay=False, path_type=Path))(
        f
    )
    f = click.option(
        "--force", is_flag=True, help="Replace an existing symlink/directory."
    )(f)
    f = click.option("--dry-run", is_flag=True)(f)
    f = click.option("--yes", "-y", is_flag=True)(f)
    return f


@click.command(
    "link-project-tree",
    **spec_command_kwargs(
        "Symlink a project's .scitex/scholar/library to the home library.",
        examples=(
            (
                "{prog} library link-project-tree .",
                "Link the current project.",
            ),
        ),
    ),
)
@_library_link_options
def library_link_project_tree(project_dir, force, dry_run, yes):
    """Symlink a project's .scitex/scholar/library to the home library.

    \b
    Example:
      $ scitex-scholar library link-project-tree .
    """
    return _do_link_project_tree(project_dir, force, dry_run, yes)


def _do_link_project_tree(project_dir, force, dry_run, yes):
    if dry_run:
        click.echo(
            f"DRY RUN — would symlink {project_dir}/.scitex/scholar/library "
            f"-> ~/.scitex/scholar/library (force={force})"
        )
        return 0
    from ..cli._project_tree import link_project_tree

    try:
        link_project_tree(Path(project_dir), force=force)
        sys.exit(0)
    except OSError as exc:
        raise click.ClickException(str(exc)) from exc


def _library_materialize_options(f):
    f = click.argument("link_path", type=click.Path(path_type=Path))(f)
    f = click.option(
        "--bib",
        required=True,
        type=click.Path(dir_okay=False, path_type=Path),
        help="BibTeX file whose DOIs select papers.",
    )(f)
    f = click.option("--dry-run", is_flag=True)(f)
    f = click.option("--yes", "-y", is_flag=True)(f)
    return f


@click.command(
    "materialize",
    **spec_command_kwargs(
        "Replace a library-symlink with a bib-filtered real directory.",
        examples=(
            (
                "{prog} library materialize .scitex/scholar/library --bib refs.bib",
                "Materialize, keeping only refs.bib DOIs.",
            ),
        ),
    ),
)
@_library_materialize_options
def library_materialize(link_path, bib, dry_run, yes):
    """Replace a library-symlink with a bib-filtered real directory.

    \b
    Example:
      $ scitex-scholar library materialize .scitex/scholar/library --bib refs.bib
    """
    return _do_materialize(link_path, bib, dry_run, yes)


def _do_materialize(link_path, bib, dry_run, yes):
    if dry_run:
        click.echo(f"DRY RUN — would materialize {link_path} from {bib}")
        return 0
    from ..cli._materialize import materialize

    try:
        n, _ = materialize(Path(link_path), Path(bib))
        sys.exit(0 if n > 0 else 1)
    except (FileNotFoundError, FileExistsError) as exc:
        raise click.ClickException(str(exc)) from exc


def _library_dematerialize_options(f):
    f = click.argument("path", type=click.Path(file_okay=False, path_type=Path))(f)
    f = click.option(
        "--target",
        default=None,
        type=click.Path(file_okay=False, path_type=Path),
        help="Symlink target (default: ~/.scitex/scholar/library).",
    )(f)
    f = click.option("--dry-run", is_flag=True)(f)
    f = click.option("--yes", "-y", is_flag=True)(f)
    return f


@click.command(
    "dematerialize",
    **spec_command_kwargs(
        "Replace a materialized library directory with a symlink.",
        examples=(
            (
                "{prog} library dematerialize .scitex/scholar/library",
                "Restore the symlink.",
            ),
        ),
    ),
)
@_library_dematerialize_options
def library_dematerialize(path, target, dry_run, yes):
    """Replace a materialized library directory with a symlink.

    The directory is removed only if the library has every file of it with the
    same content. Otherwise the files are listed and nothing is changed.

    \b
    Example:
      $ scitex-scholar library dematerialize .scitex/scholar/library
    """
    return _do_dematerialize(path, target, dry_run, yes)


def _do_dematerialize(path, target, dry_run, yes):
    if dry_run:
        click.echo(
            f"DRY RUN — would dematerialize {path} -> {target or '~/.scitex/scholar/library'}"
        )
        return 0
    from ..cli._materialize import dematerialize

    try:
        dematerialize(Path(path), target=Path(target) if target else None)
        sys.exit(0)
    except OSError as exc:
        raise click.ClickException(str(exc)) from exc


# ----- library bind ------------------------------------------------------


@click.command(
    "bind",
    **spec_command_kwargs(
        "Add a project-local view of the home library via one symlink.",
        description=(
            "Effect: `<project-dir>/.scitex/scholar/library/<project>` links "
            "to `~/.scitex/scholar/library/<project>`. No data is moved. "
            "With --unbind: just remove the symlink (target untouched).",
        ),
        examples=(
            (
                "{prog} library bind neurovista ~/proj/neurovista",
                "Bind the project.",
            ),
            (
                "{prog} library bind neurovista ~/proj/neurovista --unbind",
                "Remove the symlink.",
            ),
        ),
    ),
)
@click.argument("project")
@click.argument("project_dir", type=click.Path(file_okay=False, path_type=Path))
@click.option(
    "--unbind",
    is_flag=True,
    help="Reverse: move the project tree back into the home library.",
)
@click.option("--dry-run", is_flag=True, help="Show actions without performing.")
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation.")
def library_bind(project, project_dir, unbind, dry_run, yes):
    """Add a project-local view of the home library via one symlink.

    \b
    Effect:
      <project-dir>/.scitex/scholar/library/<project>
        ─→  ~/.scitex/scholar/library/<project>

    \b
    No data is moved; no primary-store passthrough is needed (relative
    ``../MASTER/<id>`` symlinks inside the home dir resolve correctly
    because Linux follows the symlink to its real target before resolving
    relative paths).

    \b
    With --unbind: just remove the symlink (target is left untouched).

    \b
    Examples:
      $ scitex-scholar library bind neurovista ~/proj/neurovista
      $ scitex-scholar library bind neurovista ~/proj/neurovista --unbind
    """
    home_root = _default_library_root()
    home_proj = home_root / project
    repo_lib_root = Path(project_dir).expanduser() / ".scitex/scholar/library"
    repo_link = repo_lib_root / project

    if not unbind:
        if not home_proj.exists():
            raise click.ClickException(f"No project at {home_proj}")
        if repo_link.exists() or repo_link.is_symlink():
            raise click.ClickException(
                f"Already exists: {repo_link} (use --unbind to remove)"
            )
        click.echo(f"Will create  {repo_link}")
        click.echo(f"          -> {home_proj}")
        if dry_run:
            return
        if not yes:
            raise click.UsageError(
                "library bind creates a symlink. Re-run with --dry-run to "
                "preview, or --yes/-y to proceed."
            )
        repo_lib_root.mkdir(parents=True, exist_ok=True)
        repo_link.symlink_to(home_proj.resolve())
        click.secho("Bound (one symlink, no data moved).", fg="green")
        return

    # Unbind.
    if not repo_link.is_symlink():
        raise click.ClickException(f"{repo_link} is not a symlink (nothing to unbind)")
    click.echo(f"Will remove  {repo_link} (target stays: {repo_link.resolve()})")
    if dry_run:
        return
    if not yes:
        raise click.UsageError(
            "library bind --unbind removes a symlink. Re-run with --dry-run "
            "to preview, or --yes/-y to proceed."
        )
    repo_link.unlink()
    click.secho("Unbound.", fg="green")
