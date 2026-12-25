#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_refresh.py

"""``library refresh`` umbrella command and the per-project metadata
helpers it persists through.

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import json as _json
from pathlib import Path

import click

from .._library_files import read_record, write_record
from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs

# `reconcile-projects` / `refresh-symlinks` were folded into
# `library refresh` (see below). The underlying helpers
# (`storage._project_reconcile.reconcile_projects` and
# `LibraryManager.update_symlink`) remain exported and are called
# directly by the umbrella.


# ----- library refresh (umbrella) ----------------------------------------


def _project_metadata_path(library_root: Path, project: str) -> Path:
    return library_root / project / "info" / "project_metadata.json"


def _load_project_metadata(library_root: Path, project: str) -> dict:
    return read_record(_project_metadata_path(library_root, project))


def _projects_of(entry_dir: Path) -> list:
    """The projects in the record of a paper; none if it cannot be read."""
    try:
        record = read_record(entry_dir / "metadata.json")
    except ValueError as exc:
        click.secho(f"Skipped: {exc}", fg="yellow", err=True)
        return []
    return (record.get("container") or {}).get("projects") or []


def _save_project_metadata(library_root: Path, project: str, data: dict) -> None:
    p = _project_metadata_path(library_root, project)
    p.parent.mkdir(parents=True, exist_ok=True)
    write_record(p, data)


@click.command(
    "refresh",
    **spec_command_kwargs(
        "One-button maintenance: reconcile + refresh symlinks + sync.",
        description=(
            "Runs in order: reconcile-projects (sync `container.projects` "
            "with filesystem symlinks), refresh-symlinks (regenerate "
            "readable names), then an optional rsync push (or --pull) per "
            "--sync HOST.",
        ),
        examples=(
            ("{prog} library refresh", "Maintain the home library."),
            (
                "{prog} library refresh neurovista --sync spartan",
                "Plus an rsync push.",
            ),
        ),
    ),
)
@click.argument("project", required=False)
@click.option(
    "--library-root",
    default=None,
    type=click.Path(path_type=Path),
    help="Library root (default: ~/.scitex/scholar/library).",
)
@click.option(
    "--sync",
    "sync_hosts",
    multiple=True,
    help="rsync push to HOST after refresh. Repeatable: --sync a --sync b.",
)
@click.option(
    "--pull",
    is_flag=True,
    help="With --sync HOST: pull from HOST first, then refresh locally.",
)
@click.option("--delete", is_flag=True, help="Pass --delete to rsync.")
@click.option("--dry-run", is_flag=True, help="Preview only.")
@click.option("--json", "as_json", is_flag=True, help="JSON report.")
def library_refresh(project, library_root, sync_hosts, pull, delete, dry_run, as_json):
    """One-button maintenance: reconcile + refresh symlinks + optional sync.

    \b
    Runs in order:
      1. reconcile-projects  — sync ``container.projects`` with filesystem
                              symlinks
      2. refresh-symlinks    — regenerate readable names (PDF-NN_CC-...)
      3. (optional) sync     — rsync push (or --pull) per --sync HOST

    \b
    Each refresh is recorded in
    ``library/<project>/info/project_metadata.json`` as a
    ``last_refresh`` entry plus an appended ``syncs`` ledger.

    \b
    Examples:
      $ scitex-scholar library refresh
      $ scitex-scholar library refresh neurovista
      $ scitex-scholar library refresh neurovista --sync spartan
      $ scitex-scholar library refresh neurovista --sync a --sync b
      $ scitex-scholar library refresh neurovista --sync spartan --pull
    """
    import shutil
    import subprocess
    from datetime import datetime, timezone

    root = Path(library_root) if library_root else _default_library_root()
    started = datetime.now(timezone.utc)

    # 1) Reconcile container.projects vs symlinks (whole library; cheap).
    from ..storage._project_reconcile import reconcile_projects

    rec = reconcile_projects(root, dry_run=dry_run)

    # 2) Refresh symlinks: walk the primary store, call canonical update_symlink per
    #    (paper, project) pair. Limit to PROJECT if given.
    from ..config import ScholarConfig
    from ..storage._LibraryManager import LibraryManager

    cfg = ScholarConfig()

    symlink_stats = {"updated": 0, "errors": 0}
    master = root / "MASTER"
    if master.is_dir():
        for entry_dir in sorted(master.iterdir()):
            if not entry_dir.is_dir():
                continue
            meta_file = entry_dir / "metadata.json"
            if not meta_file.exists():
                continue
            try:
                data = _json.loads(meta_file.read_text())
            except (OSError, ValueError):
                continue
            projects = (data.get("container") or {}).get("projects") or []
            if project:
                projects = [p for p in projects if p == project]
            for proj in projects:
                if dry_run:
                    symlink_stats["updated"] += 1
                    continue
                try:
                    lm = LibraryManager(project=proj, config=cfg)
                    lm.update_symlink(
                        master_storage_path=entry_dir,
                        project=proj,
                        metadata=data,
                        library=root,
                    )
                    symlink_stats["updated"] += 1
                except Exception:
                    symlink_stats["errors"] += 1

    # 3) Sync (optional). Reuse the same path-resolution rules as
    #    `library sync`: detect bind, mirror to ~/proj/<p>/... when bound.
    sync_results: list[dict] = []
    if sync_hosts:
        if shutil.which("rsync") is None:
            raise click.ClickException("rsync not found in PATH")
        if not project:
            raise click.ClickException(
                "--sync requires PROJECT (per-project rsync only)"
            )

        # Data always lives under the home library now (bind is just a
        # one-way view-symlink, no relocation).
        src = root / project
        remote_path = f".scitex/scholar/library/{project}/"

        rsync_flags = [
            "-av",
            "--info=progress2",
            "--human-readable",
            "--copy-links",
        ]
        if delete:
            rsync_flags.append("--delete")
        if dry_run:
            rsync_flags.append("--dry-run")

        for host in sync_hosts:
            t0 = datetime.now(timezone.utc)
            src_arg = f"{src}/"
            remote_arg = f"{host}:{remote_path}"
            cmd = (
                ["rsync", *rsync_flags, remote_arg, src_arg]
                if pull
                else ["rsync", *rsync_flags, src_arg, remote_arg]
            )
            click.echo("Running: " + " ".join(cmd))
            rc = subprocess.run(cmd).returncode
            sync_results.append(
                {
                    "ts": t0.isoformat() + "Z",
                    "host": host,
                    "direction": "pull" if pull else "push",
                    "rc": rc,
                    "duration_sec": (datetime.now(timezone.utc) - t0).total_seconds(),
                    "delete": delete,
                    "dry_run": dry_run,
                }
            )

    # 4) Persist per-project metadata. If no PROJECT was given, write to
    #    each project that participated.
    refresh_record = {
        "ts": started.isoformat() + "Z",
        "duration_sec": (datetime.now(timezone.utc) - started).total_seconds(),
        "reconcile": {
            "updated": len(rec.updated),
            "unchanged": rec.unchanged,
            "broken_symlinks": len(rec.broken_symlinks),
        },
        "symlinks": symlink_stats,
        "dry_run": dry_run,
    }
    affected_projects = (
        [project]
        if project
        else sorted(
            {
                proj
                for entry_dir in master.iterdir()
                if entry_dir.is_dir() and (entry_dir / "metadata.json").exists()
                for proj in _projects_of(entry_dir)
                if not dry_run  # don't churn metadata in dry-run
            }
        )
    )

    written = []
    if not dry_run:
        for proj in affected_projects:
            try:
                pm = _load_project_metadata(root, proj)
            except ValueError as exc:
                click.secho(f"Skipped: {exc}", fg="yellow", err=True)
                continue
            pm.setdefault("project", proj)
            pm.setdefault("created_at", started.isoformat() + "Z")
            pm["last_refresh"] = refresh_record
            if sync_results and (project is None or project == proj):
                pm.setdefault("syncs", []).extend(sync_results)
            _save_project_metadata(root, proj, pm)
            written.append(proj)

    report = {
        "library_root": str(root),
        "project": project,
        "reconcile": rec.to_dict(),
        "symlinks": symlink_stats,
        "syncs": sync_results,
        "metadata_written": written,
    }
    if as_json:
        click.echo(_json.dumps(report, indent=2, default=str))
        return

    click.secho("Refresh complete.", fg="green")
    click.echo(
        f"  reconcile: updated={len(rec.updated)} unchanged={rec.unchanged} "
        f"broken_symlinks={len(rec.broken_symlinks)}"
    )
    click.echo(
        f"  symlinks:  updated={symlink_stats['updated']} "
        f"errors={symlink_stats['errors']}"
    )
    for s in sync_results:
        color = "green" if s["rc"] == 0 else "red"
        click.secho(
            f"  sync {s['direction']:<4} {s['host']}: rc={s['rc']} "
            f"({s['duration_sec']:.1f}s)",
            fg=color,
        )
    if written:
        click.echo(f"  metadata: wrote {len(written)} project_metadata.json")
