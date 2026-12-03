#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_sync.py

"""``library sync`` command (rsync the library to/from a remote host).

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs

# ----- library sync ------------------------------------------------------


@click.command(
    "sync",
    **spec_command_kwargs(
        "rsync the library to/from a remote HOST.",
        description=(
            "If the project is bound (`library bind`), the synced tree is "
            "the project repo's `.scitex/scholar/library/` on each side; "
            "otherwise `~/.scitex/scholar/library/[<project>/]` is mirrored.",
        ),
        examples=(
            (
                "{prog} library sync spartan --project neurovista --dry-run",
                "Preview the push.",
            ),
            (
                "{prog} library sync spartan --pull --project neurovista",
                "Pull instead.",
            ),
        ),
    ),
)
@click.argument("host")
@click.option("--project", default=None, help="Limit to a single project.")
@click.option(
    "--pull",
    is_flag=True,
    help="Pull from host to local (default: push local to host).",
)
@click.option("--delete", is_flag=True, help="Pass --delete to rsync (mirror).")
@click.option("--dry-run", is_flag=True, help="rsync --dry-run.")
@click.option(
    "--copy-links/--preserve-links",
    "copy_links",
    default=True,
    help="--copy-links (rsync -L) follows symlinks (self-contained remote, "
    "default). --preserve-links keeps them as symlinks.",
)
@click.option(
    "--remote-path",
    default=None,
    help="Remote path (relative to remote $HOME, or absolute starting with "
    "'/'). Default: '.scitex/scholar/library/[<project>/]'.",
)
@click.option(
    "--yes",
    "-y",
    is_flag=True,
    help="Proceed without confirmation (required for a non-dry-run sync).",
)
def library_sync(host, project, pull, delete, dry_run, copy_links, remote_path, yes):
    """rsync the library to/from a remote HOST.

    \b
    Behavior:
      • If the project is bound (`library bind`), source/target is the
        project repo's `.scitex/scholar/library/` on each side, mapped to
        the same `~/proj/<project>/...` path on the remote.
      • Otherwise, mirrors `~/.scitex/scholar/library/[<project>/]` on
        each side.

    \b
    Examples:
      $ scitex-scholar library sync spartan --project neurovista --dry-run
      $ scitex-scholar library sync spartan --project neurovista
      $ scitex-scholar library sync spartan --pull --project neurovista
    """
    import shutil
    import subprocess

    if shutil.which("rsync") is None:
        raise click.ClickException("rsync not found in PATH")

    home_root = _default_library_root()

    # Data always lives under the home library (bind = view-only symlink),
    # so source/target paths are straightforward.
    if project:
        src = home_root / project
        default_remote = f".scitex/scholar/library/{project}/"
    else:
        src = home_root
        default_remote = ".scitex/scholar/library/"

    # --remote-path overrides the default. Trailing slash is normalized so
    # rsync syncs into the directory rather than nesting it under itself.
    if remote_path:
        chosen = remote_path if remote_path.endswith("/") else remote_path + "/"
        remote_path = chosen
    else:
        remote_path = default_remote

    if not src.exists():
        raise click.ClickException(f"Source missing: {src}")

    rsync_flags = ["-av", "--info=progress2", "--human-readable"]
    if copy_links:
        rsync_flags.append("--copy-links")
    else:
        rsync_flags.append("--links")
    if delete:
        rsync_flags.append("--delete")
    if dry_run:
        rsync_flags.append("--dry-run")

    src_arg = f"{src}/"
    remote_arg = f"{host}:{remote_path}"

    if pull:
        cmd = ["rsync", *rsync_flags, remote_arg, src_arg]
    else:
        cmd = ["rsync", *rsync_flags, src_arg, remote_arg]

    click.echo("Running: " + " ".join(cmd))
    if dry_run:
        click.secho("(dry-run — no changes written)", fg="yellow")
    elif not yes:
        raise click.UsageError(
            "library sync transfers files over rsync. Re-run with --dry-run "
            "to preview, or --yes/-y to proceed."
        )
    rc = subprocess.run(cmd).returncode
    if rc != 0:
        raise click.ClickException(f"rsync exited {rc}")
    click.secho("Done.", fg="green")
