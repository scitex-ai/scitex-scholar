#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_audit.py

"""``library`` integrity commands: audit-files and dedupe.

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import json as _json
import sys
from pathlib import Path

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs


@click.command(
    "audit-files",
    **spec_command_kwargs(
        "Verify recorded files vs disk state for every paper.",
        description=(
            "For each primary entry, cross-references `metadata.path.files` "
            "(role + sha256 + name) against what's actually in the "
            "directory. Reports missing (recorded file not on disk), "
            "orphan (file on disk with no record), and hash_mismatch "
            "(name matches but content differs).",
        ),
        examples=(
            ("{prog} library audit-files", "Audit the whole library."),
            (
                "{prog} library audit-files --project neurovista --json",
                "One project, machine-readable.",
            ),
        ),
    ),
)
@click.option(
    "--library-root",
    default=None,
    type=click.Path(path_type=Path),
    help="Library root (default: ~/.scitex/scholar/library).",
)
@click.option("--project", default=None, help="Limit to a single project.")
@click.option(
    "--rehash/--no-rehash",
    default=True,
    show_default=True,
    help="Recompute SHA-256 of every file on disk and verify against the "
    "stored entry. Disable for a fast presence-only audit.",
)
@click.option("--json", "as_json", is_flag=True, help="JSON output.")
def library_audit_files(library_root, project, rehash, as_json):
    """Verify recorded files vs disk state for every paper.

    \b
    For each primary entry, cross-references ``metadata.path.files``
    (role + sha256 + name) against what's actually in the directory.

    \b
    Reports:
      • missing       — recorded file not on disk
      • orphan        — file on disk with no record (role guessed from
                        prefix: 'supple-' / 'additional-' / main PDF)
      • hash_mismatch — name matches but content differs (file replaced)

    \b
    Examples:
      $ scitex-scholar library audit-files
      $ scitex-scholar library audit-files --project neurovista --no-rehash
      $ scitex-scholar library audit-files --json
    """
    import hashlib

    root = Path(library_root) if library_root else _default_library_root()
    master = root / "MASTER"
    if not master.is_dir():
        raise click.ClickException(f"MASTER dir not found: {master}")

    def _sha(p: Path) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def _guess_role(name: str) -> str:
        if name.startswith("supple-"):
            return "supplementary"
        if name.startswith("additional-"):
            return "additional"
        if name.lower().endswith(".pdf"):
            return "main"
        return "unknown"

    report: dict = {
        "papers": [],
        "totals": {"papers": 0, "missing": 0, "orphan": 0, "hash_mismatch": 0},
    }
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
        if project:
            projs = (data.get("container") or {}).get("projects") or []
            if project not in projs:
                continue

        recorded = (data.get("metadata", {}).get("path", {}).get("files")) or []
        recorded_by_name = {e["name"]: e for e in recorded if isinstance(e, dict)}
        on_disk = {
            p.name: p
            for p in entry_dir.iterdir()
            if p.is_file()
            and p.suffix.lower() not in (".json", ".log")
            and p.name != "metadata.json"
        }

        missing, orphan, mismatch = [], [], []
        for name, entry in recorded_by_name.items():
            if name not in on_disk:
                missing.append(
                    {
                        "name": name,
                        "role": entry.get("role"),
                        "sha256": entry.get("sha256"),
                    }
                )
                continue
            if rehash and entry.get("sha256"):
                actual = _sha(on_disk[name])
                if actual != entry["sha256"]:
                    mismatch.append(
                        {
                            "name": name,
                            "role": entry.get("role"),
                            "recorded_sha": entry["sha256"],
                            "disk_sha": actual,
                        }
                    )
        for name in on_disk:
            if name not in recorded_by_name:
                orphan.append({"name": name, "guessed_role": _guess_role(name)})

        if missing or orphan or mismatch:
            report["papers"].append(
                {
                    "paper_id": entry_dir.name,
                    "missing": missing,
                    "orphan": orphan,
                    "hash_mismatch": mismatch,
                }
            )
        report["totals"]["papers"] += 1
        report["totals"]["missing"] += len(missing)
        report["totals"]["orphan"] += len(orphan)
        report["totals"]["hash_mismatch"] += len(mismatch)

    if as_json:
        click.echo(_json.dumps(report, indent=2, default=str))
        return

    t = report["totals"]
    click.echo(
        f"Scanned {t['papers']} papers. "
        f"missing={t['missing']} orphan={t['orphan']} "
        f"hash_mismatch={t['hash_mismatch']}"
    )
    for p in report["papers"][:30]:
        click.secho(f"  [{p['paper_id']}]", fg="yellow")
        for m in p["missing"]:
            click.echo(f"    MISSING       {m['name']} (role={m['role']})")
        for o in p["orphan"]:
            click.echo(
                f"    ORPHAN        {o['name']} (guessed_role={o['guessed_role']})"
            )
        for h in p["hash_mismatch"]:
            click.echo(f"    HASH_MISMATCH {h['name']}")
    if len(report["papers"]) > 30:
        click.echo(f"  ... and {len(report['papers']) - 30} more")


# ----- library dedupe -----------------------------------------------------


@click.command(
    "dedupe",
    **spec_command_kwargs(
        "Resolve duplicate-DOI entries in the primary store (fail-loud).",
        description=(
            "Wraps the public `storage._library_dedupe` planner so a "
            "production library-sync cron can gate on the exit code "
            "without importing a private module.",
        ),
        examples=(
            ("{prog} library dedupe --dry-run", "Plan only."),
            ("{prog} library dedupe --apply", "Quarantine duplicates."),
        ),
        exit_codes=(
            (0, "clean state (or empty plan on --dry-run)."),
            (1, "duplicates need resolving, or conflicts remain."),
        ),
    ),
)
@click.option(
    "--library-root",
    default=None,
    type=click.Path(path_type=Path),
    help="Library root (default: ~/.scitex/scholar/library).",
)
@click.option(
    "--dry-run",
    "mode",
    flag_value="dry-run",
    default=True,
    help="Preview the dedupe plan (default). Exit non-zero if conflicts exist.",
)
@click.option(
    "--apply",
    "mode",
    flag_value="apply",
    help="Quarantine duplicate-DOI losers to MASTER_quarantine/.",
)
@click.option(
    "--hard-delete",
    is_flag=True,
    help="With --apply, delete losers instead of quarantining (irreversible).",
)
def library_dedupe(library_root, mode, hard_delete):
    """Resolve duplicate-DOI entries in the primary store (fail-loud).

    Wraps the public ``storage._library_dedupe`` planner so a production
    library-sync cron can gate on it without importing a private module.

    \b
    Exit codes (a cron pre-sync gate depends on these):
      dry-run : 0 if the plan is empty, non-zero if duplicates need resolving.
      --apply : 0 once the library reaches a clean state (duplicates
                quarantined, or none to begin with); non-zero only if
                conflicts remain unresolved or an error occurs.

    Links of projects to a duplicate lead to the kept paper afterwards, also
    those that an earlier run left dead. PDFs and notes that only the duplicate
    has are named, not joined.

    \b
    Examples:
      $ scitex-scholar library dedupe --dry-run
      $ scitex-scholar library dedupe --apply
      $ scitex-scholar library dedupe --apply --hard-delete
    """
    root = library_root or _default_library_root()
    try:
        from ..storage._library_dedupe import (
            apply_plan,
            format_plan,
            plan_dedupe,
        )

        plan = plan_dedupe(root)

        if mode == "apply":
            moved = apply_plan(root, plan, hard_delete=hard_delete)
            click.echo(format_plan(plan))
            verb = "deleted" if hard_delete else "quarantined"
            click.echo(f"{moved} entries {verb}.")
            residual = plan_dedupe(root)
            if residual.decisions:
                raise click.ClickException(
                    f"{len(residual.decisions)} duplicate-DOI group(s) remain "
                    "unresolved after apply."
                )
            return

        click.echo(format_plan(plan))
        if plan.decisions or plan.links:
            sys.exit(1)
    except (click.ClickException, SystemExit):
        raise
    except Exception as exc:  # fail-loud — never swallow
        raise click.ClickException(f"library dedupe failed: {exc}") from exc
