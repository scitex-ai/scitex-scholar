#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_list.py

"""``library list`` command and the per-project summariser it uses.

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import json as _json
from pathlib import Path

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs

# ----- library list -------------------------------------------------------


@click.command(
    "list",
    **spec_command_kwargs(
        "List projects and their paper counts.",
        description=(
            "Without PROJECT: every project's totals. With PROJECT: only "
            "that project. Verbosity: (none) project/total/downloaded, "
            "-v adds paper_id and title, -vv adds URL and PDF flag, -vvv "
            "adds DOI and full container.projects.",
        ),
        examples=(
            ("{prog} library list", "Every project's totals."),
            ("{prog} library list neurovista", "One project."),
            ("{prog} library list --json", "Machine-readable output."),
        ),
    ),
)
@click.option(
    "--library-root",
    default=None,
    type=click.Path(path_type=Path),
    help="Library root (default: ~/.scitex/scholar/library).",
)
@click.option("-v", "--verbose", count=True, help="-v per-paper; -vv +URL; -vvv full.")
@click.option("--json", "as_json", is_flag=True, help="JSON output.")
@click.argument("project", required=False)
def library_list(library_root, verbose, as_json, project):
    """List projects and their paper counts.

    \b
    Without PROJECT: list every project's totals.
    With PROJECT name: show only that project (auto-verbose unless --json).

    \b
    Verbosity:
      (none)  project, total, downloaded
      -v      + per-paper paper_id and title
      -vv     + URL and PDF flag
      -vvv    + DOI and full container.projects

    \b
    Examples:
      $ scitex-scholar library list
      $ scitex-scholar library list neurovista
      $ scitex-scholar library list -vv
      $ scitex-scholar library list --json
    """
    root = Path(library_root) if library_root else _default_library_root()
    if project and verbose == 0 and not as_json:
        verbose = 1
    summary = _summarize_projects(root, verbose=verbose)

    if project:
        summary["projects"] = [p for p in summary["projects"] if p["name"] == project]
        if not summary["projects"]:
            click.echo(
                f"Project '{project}' has no entries (or doesn't exist) under {root}."
            )
            return

    if as_json:
        click.echo(_json.dumps(summary, indent=2, default=str))
        return

    if not summary["projects"]:
        click.echo(f"No projects found under {root}.")
        return

    for proj in summary["projects"]:
        click.echo(
            f"{proj['name']:<24} total={proj['total']:>3}  "
            f"downloaded={proj['downloaded']:>3}  missing={proj['missing']:>3}"
        )
        if verbose >= 1:
            for p in proj["papers"]:
                line = f"    {p['paper_id']}  {(p.get('title') or '')[:80]}"
                click.echo(line)
                if verbose >= 2:
                    click.echo(
                        f"        url={p.get('url') or '(none)'}  has_pdf={p['has_pdf']}"
                    )
                if verbose >= 3:
                    click.echo(
                        f"        doi={p.get('doi') or '(none)'}  "
                        f"projects={p.get('projects')}"
                    )


def _summarize_projects(library_root: Path, *, verbose: int = 0) -> dict:
    """Build a per-project summary by reading every primary metadata.json.

    Returns ``{"projects": [{name, total, downloaded, missing, papers: [...]}]}``.
    The ``papers`` list is populated only when ``verbose >= 1``.
    """
    from collections import defaultdict

    from ..cli._url_utils import get_best_url

    master = Path(library_root) / "MASTER"
    by_project: dict[str, list[dict]] = defaultdict(list)
    if not master.is_dir():
        return {"projects": []}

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

        container = data.get("container") or {}
        projects = list(container.get("projects") or [])
        if not projects:
            continue

        has_pdf = bool(list(entry_dir.glob("*.pdf")))
        meta = data.get("metadata", {}) or {}
        url_obj = meta.get("url", {}) or {}
        record = {
            "paper_id": entry_dir.name,
            "title": (meta.get("basic") or {}).get("title"),
            "doi": (meta.get("id") or {}).get("doi"),
            "has_pdf": has_pdf,
            "projects": projects,
            "url": get_best_url(
                openurl_resolved=url_obj.get("openurl_resolved"),
                url_publisher=url_obj.get("publisher"),
                url_doi=url_obj.get("doi"),
                doi=(meta.get("id") or {}).get("doi"),
            ),
        }
        for p in projects:
            by_project[p].append(record)

    out = []
    for name in sorted(by_project):
        papers = by_project[name]
        downloaded = sum(1 for p in papers if p["has_pdf"])
        out.append(
            {
                "name": name,
                "total": len(papers),
                "downloaded": downloaded,
                "missing": len(papers) - downloaded,
                "papers": papers if verbose >= 1 else [],
            }
        )
    return {"projects": out}
