#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_zotero.py

"""``library zotero`` subgroup: import / export / diff.

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import json as _json
from datetime import datetime, timezone
from pathlib import Path

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import (
    CONTEXT_SETTINGS,
    spec_command_kwargs,
    spec_group_kwargs,
)

# ----- library zotero (bidirectional migration) -------------------------


@click.group(
    "zotero",
    **spec_group_kwargs(
        "Bidirectional Zotero migration (local library, no API key).",
        description=(
            "Import: Zotero -> Scholar (papers + collections + tags + PDFs). "
            "Export: Scholar -> Zotero (BibTeX + PDFs, ready for "
            "File > Import). Diff: show what's in one but not the other.",
        ),
    ),
    context_settings=CONTEXT_SETTINGS,
)
def library_zotero():
    """Bidirectional Zotero migration (reads the local Zotero library, no API key).

    \b
    Import:  Zotero -> Scholar  (papers + collections + tags + PDFs)
    Export:  Scholar -> Zotero  (BibTeX + PDFs, ready for File > Import)
    Diff:    show what's in one but not the other
    """


@library_zotero.command(
    "import",
    **spec_command_kwargs(
        "Import from local Zotero database into the Scholar library.",
        examples=(
            (
                "{prog} library zotero import --project neurovista --dry-run",
                "Preview only.",
            ),
            (
                "{prog} library zotero import --project neurovista --yes",
                "Real run.",
            ),
        ),
    ),
)
@click.option("--project", default=None, help="Scholar project to import into.")
@click.option("--collection", default=None, help="Limit to one Zotero collection.")
@click.option("--tag", "tags", multiple=True, help="Filter by Zotero tag (repeatable).")
@click.option(
    "--match-all/--match-any",
    default=False,
    help="With --tag: require ALL tags (default: any).",
)
@click.option(
    "--no-pdfs",
    "include_pdfs",
    flag_value=False,
    default=True,
    help="Skip PDF copying (metadata only).",
)
@click.option("--limit", type=int, default=None, help="Max items to import.")
@click.option(
    "--dry-run", is_flag=True, help="Preview what would be imported; write nothing."
)
@click.option(
    "--yes",
    "-y",
    is_flag=True,
    help="Proceed without confirmation (required for a non-dry-run import).",
)
@click.option(
    "--db",
    default=None,
    help="Path to the Zotero database file (auto-detect if omitted).",
)
def library_zotero_import(
    project, collection, tags, match_all, include_pdfs, limit, dry_run, yes, db
):
    """Import from local Zotero database into the Scholar library.

    \b
    Examples:
      $ scitex-scholar library zotero import --project neurovista --dry-run
      $ scitex-scholar library zotero import --project neurovista --yes
      $ scitex-scholar library zotero import --project neurovista --collection EEG --yes
    """
    if not project:
        raise click.UsageError("--project is required for Zotero import.")
    if not dry_run and not yes:
        raise click.UsageError(
            "library zotero import modifies the Scholar library. Re-run with "
            "--dry-run to preview, or --yes/-y to proceed."
        )
    from ..integration.zotero import ZoteroLocalMigrator

    mig = ZoteroLocalMigrator(db_path=db, project=project)

    if collection:
        report = mig.import_collection(
            collection_name=collection, include_pdfs=include_pdfs, dry_run=dry_run
        )
    elif tags:
        report = mig.import_by_tags(
            tags=list(tags),
            match_all=match_all,
            include_pdfs=include_pdfs,
            dry_run=dry_run,
        )
    else:
        report = mig.import_all(limit=limit, include_pdfs=include_pdfs, dry_run=dry_run)

    verb = "Would import" if dry_run else "Imported"
    n = getattr(report, "total_imported", None)
    if n is None:
        n = getattr(report, "items_processed", "?")
    click.secho(f"{verb} {n} item(s) into project '{project}'.", fg="green")


@library_zotero.command(
    "export",
    **spec_command_kwargs(
        "Export Scholar papers as a Zotero-importable package.",
        description=("BibTeX + PDFs, ready for Zotero's File > Import.",),
        examples=(
            (
                "{prog} library zotero export --project neurovista --dry-run",
                "Preview only.",
            ),
            (
                "{prog} library zotero export --project neurovista --yes",
                "Real run.",
            ),
        ),
    ),
)
@click.option("--project", default=None, help="Scholar project to export.")
@click.option(
    "--output",
    "output_dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Output dir (default: ~/.scitex/scholar/exports/zotero-<ts>/).",
)
@click.option(
    "--no-pdfs",
    "include_pdfs",
    flag_value=False,
    default=True,
    help="Skip bundling PDFs (BibTeX-only export).",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Preview the output location; create nothing.",
)
@click.option(
    "--yes",
    "-y",
    is_flag=True,
    help="Proceed without confirmation (required to write the export).",
)
def library_zotero_export(project, output_dir, include_pdfs, dry_run, yes):
    """Export Scholar papers as a Zotero-importable package (BibTeX + PDFs).

    \b
    Examples:
      $ scitex-scholar library zotero export --project neurovista --dry-run
      $ scitex-scholar library zotero export --project neurovista --yes
      $ scitex-scholar library zotero export --project neurovista --output ~/zx --yes
    """
    if not project:
        raise click.UsageError("--project is required for Zotero export.")

    if output_dir is None:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        output_dir = (
            _default_library_root().parent / "exports" / f"zotero-{project}-{ts}"
        )
    output_dir = Path(output_dir)

    if dry_run:
        click.echo(
            f"DRY RUN — would export project '{project}' "
            f"({'with' if include_pdfs else 'without'} PDFs) -> {output_dir}"
        )
        return
    if not yes:
        raise click.UsageError(
            "library zotero export writes files to disk. Re-run with "
            "--dry-run to preview, or --yes/-y to proceed."
        )

    from ..integration.zotero import ZoteroLocalMigrator

    mig = ZoteroLocalMigrator(project=project)
    output_dir.mkdir(parents=True, exist_ok=True)

    pkg = mig.export_for_import(
        project=project, output_dir=output_dir, include_pdfs=include_pdfs
    )
    bib = getattr(pkg, "bibtex_path", None) or getattr(pkg, "bib_path", None)
    n = getattr(pkg, "items_exported", None) or getattr(pkg, "n_papers", "?")
    click.secho(
        f"Exported {n} paper(s) -> {output_dir}\n  BibTeX: {bib}",
        fg="green",
    )


@library_zotero.command(
    "diff",
    **spec_command_kwargs(
        "Compare Zotero vs Scholar — items in one but not the other.",
        examples=(
            (
                "{prog} library zotero diff --project neurovista",
                "Human-readable diff.",
            ),
            (
                "{prog} library zotero diff --project neurovista --json",
                "Machine-readable output.",
            ),
        ),
    ),
)
@click.option("--project", default=None, help="Scholar project to compare.")
@click.option(
    "--db", default=None, help="Path to the Zotero database file (auto-detect)."
)
@click.option("--json", "as_json", is_flag=True, help="JSON output.")
def library_zotero_diff(project, db, as_json):
    """Compare Zotero vs Scholar — show items present in one but not the other.

    \b
    Examples:
      $ scitex-scholar library zotero diff --project neurovista
      $ scitex-scholar library zotero diff --project neurovista --json
    """
    if not project:
        raise click.UsageError("--project is required.")
    from ..integration.zotero import ZoteroLocalMigrator

    mig = ZoteroLocalMigrator(db_path=db, project=project)
    diff = mig.diff() if hasattr(mig, "diff") else None
    if diff is None:
        raise click.ClickException(
            "ZoteroLocalMigrator has no .diff() — engine update required."
        )
    if as_json:
        click.echo(
            _json.dumps(getattr(diff, "to_dict", lambda: diff)(), indent=2, default=str)
        )
        return
    click.echo(
        f"Only-in-Zotero:  {len(getattr(diff, 'only_in_zotero', []) or [])}\n"
        f"Only-in-Scholar: {len(getattr(diff, 'only_in_scholar', []) or [])}\n"
        f"Both:            {len(getattr(diff, 'both', []) or [])}"
    )
