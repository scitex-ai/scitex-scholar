#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_export.py

"""``library export`` command and its format writers (BibTeX, tarball,
flat PDFs).

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import json as _json
import re
from datetime import datetime, timezone
from pathlib import Path

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs

# ----- library export ----------------------------------------------------


def _resolve_export_dir(library_root: Path, project: str) -> Path:
    """Exports always live under the home tree at ``~/.scitex/scholar/exports/``.

    (Bind no longer relocates data, so there's no project-repo location
    to special-case.)
    """
    return library_root.parent / "exports"


def _project_papers(library_root: Path, project: str):
    """Yield (paper_id, paper_dir, metadata_dict) for every paper in PROJECT."""
    master = library_root / "MASTER"
    if not master.is_dir():
        return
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
        if project not in projects:
            continue
        yield entry_dir.name, entry_dir, data


def _author_name(author) -> str:
    """One BibTeX author: a stored string as is, a name dict as `Family, Given`."""
    if isinstance(author, dict):
        family = author.get("family") or author.get("last") or ""
        given = author.get("given") or author.get("first") or ""
        if family and given:
            return f"{family}, {given}"
        return family or given or author.get("name") or ""
    return str(author)


def _metadata_to_bibtex(paper_id: str, data: dict) -> str:
    # Values go through the package's single BibTeX encoder; stored titles and
    # authors keep their markup ({DNA}, {\'e}, \&), so nothing is doubled.
    from scitex_scholar._bibtex_text import bibtex_field_line
    from scitex_scholar._library_names import family_name

    md = data.get("metadata", {}) or {}
    basic = md.get("basic", {}) or {}
    pub = md.get("publication", {}) or {}
    id_ = md.get("id", {}) or {}

    authors = basic.get("authors") or []
    first_author, earlier = "Unknown", []
    if authors:
        first = authors[0]
        if isinstance(first, str):
            first_author = family_name(first)
            earlier = first.replace(",", " ").split()[-1:]
        elif isinstance(first, dict):
            first_author = (
                first.get("family")
                or first.get("last")
                or first.get("name")
                or "Unknown"
            )
    year = basic.get("year") or "0000"
    key = re.sub(r"[\s{},\\]+", "", f"{first_author}{year}_{paper_id}")
    # Up to 1.37.1 "Smith, John" was exported as John2020_...: biblatex finds an
    # entry by its field "ids" too
    old_key = f"{earlier[0]}{year}_{paper_id}" if earlier else key
    if old_key == key or re.search(r"[\s{},\\]", old_key):
        old_key = None

    fields = {
        "ids": old_key,
        "title": basic.get("title"),
        "author": (
            " and ".join(filter(None, map(_author_name, authors)))
            if isinstance(authors, list) and authors
            else None
        ),
        "year": year,
        "journal": pub.get("journal") or basic.get("venue"),
        "volume": pub.get("volume"),
        "number": pub.get("issue") or pub.get("number"),
        "pages": pub.get("pages"),
        "doi": id_.get("doi"),
        "url": (md.get("url") or {}).get("doi"),
        "abstract": basic.get("abstract"),
    }
    lines = [f"@article{{{key},"]
    for k, v in fields.items():
        if v in (None, "", []):
            continue
        lines.append(bibtex_field_line(k, v))
    lines.append("}")
    return "\n".join(lines)


def _export_bibtex(library_root: Path, project: str, out: Path) -> int:
    n = 0
    with out.open("w", encoding="utf-8") as f:
        f.write("% Exported by scitex-scholar library export\n")
        f.write(f"% project = {project}\n")
        f.write(f"% generated_at = {datetime.now(timezone.utc).isoformat()}\n\n")
        for paper_id, _, data in _project_papers(library_root, project):
            f.write(_metadata_to_bibtex(paper_id, data))
            f.write("\n\n")
            n += 1
    return n


def _export_tarball(library_root: Path, project: str, out: Path) -> int:
    import tarfile

    home_proj = library_root / project
    if not home_proj.exists():
        raise click.ClickException(f"Project dir missing: {home_proj}")
    n = 0
    # dereference=True copies PDF contents through symlinks → self-contained.
    with tarfile.open(out, "w:gz", dereference=True) as tar:
        for path in sorted(home_proj.rglob("*")):
            tar.add(path, arcname=str(Path(project) / path.relative_to(home_proj)))
            n += 1
        # Also add the project root itself (rglob doesn't include it).
        tar.add(home_proj, arcname=project, recursive=False)
    return n


def _export_flat_pdfs(library_root: Path, project: str, out: Path) -> int:
    import shutil
    import tarfile
    import tempfile

    n = 0
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / project
        staging.mkdir(parents=True)
        for paper_id, paper_dir, data in _project_papers(library_root, project):
            for pdf in paper_dir.glob("*.pdf"):
                # Use the existing readable name on disk if available.
                shutil.copy2(pdf, staging / pdf.name)
                n += 1
        with tarfile.open(out, "w:gz") as tar:
            tar.add(staging, arcname=project)
    return n


@click.command(
    "export",
    **spec_command_kwargs(
        "Export PROJECT in a portable format.",
        description=(
            "Default location: `<project-dir>/.scitex/scholar/exports/"
            "<project>-<ts>.<ext>` when bound, "
            "`~/.scitex/scholar/exports/<project>-<ts>.<ext>` otherwise.",
        ),
        examples=(
            ("{prog} library export neurovista --dry-run", "Preview only."),
            ("{prog} library export neurovista --yes", "Real run."),
        ),
    ),
)
@click.argument("project")
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["bibtex", "tarball", "flat-pdfs", "zotero"]),
    default="tarball",
    show_default=True,
    help="bibtex (.bib only), tarball (full tree, follows symlinks), "
    "flat-pdfs (PDFs in one dir tarred), zotero (RDF — not implemented).",
)
@click.option(
    "--output",
    default=None,
    type=click.Path(path_type=Path),
    help="Output path. Default: <export_dir>/<project>-<ts>.<ext>.",
)
@click.option(
    "--library-root",
    default=None,
    type=click.Path(path_type=Path),
    help="Library root (default: ~/.scitex/scholar/library).",
)
@click.option("--dry-run", is_flag=True, help="Preview only.")
@click.option(
    "--yes",
    "-y",
    is_flag=True,
    help="Proceed without confirmation (required to write the export).",
)
def library_export(project, fmt, output, library_root, dry_run, yes):
    """Export PROJECT in a portable format.

    \b
    Default location:
      <project-dir>/.scitex/scholar/exports/<project>-<ts>.<ext>  (when bound)
      ~/.scitex/scholar/exports/<project>-<ts>.<ext>              (otherwise)

    \b
    Examples:
      $ scitex-scholar library export neurovista --dry-run
      $ scitex-scholar library export neurovista --yes
      $ scitex-scholar library export neurovista --format flat-pdfs -o /tmp/x.tar.gz --yes
    """
    from datetime import datetime, timezone

    root = Path(library_root) if library_root else _default_library_root()
    home_proj = root / project
    if not home_proj.exists():
        raise click.ClickException(f"Project not found: {home_proj}")

    if output is None:
        export_dir = _resolve_export_dir(root, project)
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        ext = {
            "bibtex": "bib",
            "tarball": "tar.gz",
            "flat-pdfs": "tar.gz",
            "zotero": "rdf",
        }[fmt]
        out_path = export_dir / f"{project}-{ts}.{ext}"
    else:
        out_path = Path(output)

    if dry_run:
        click.echo(f"DRY RUN — would export {fmt} -> {out_path}")
        return
    if not yes:
        raise click.UsageError(
            f"library export writes {out_path}. Re-run with --dry-run to "
            "preview, or --yes/-y to proceed."
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)

    if fmt == "bibtex":
        n = _export_bibtex(root, project, out_path)
        click.secho(f"Wrote {n} BibTeX entries -> {out_path}", fg="green")
    elif fmt == "tarball":
        n = _export_tarball(root, project, out_path)
        click.secho(f"Wrote {n} files -> {out_path}", fg="green")
    elif fmt == "flat-pdfs":
        n = _export_flat_pdfs(root, project, out_path)
        click.secho(f"Wrote {n} PDFs -> {out_path}", fg="green")
    elif fmt == "zotero":
        raise click.ClickException("zotero export not yet implemented")
