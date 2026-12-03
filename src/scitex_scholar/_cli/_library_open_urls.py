#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/_library_open_urls.py

"""``library open-urls`` command and the project-paper gatherer it uses.

Split out of ``_cli/library.py`` (behaviour unchanged); registered on the
``library`` group there via ``library.add_command``.
"""

from __future__ import annotations

import json as _json
from pathlib import Path

import click

from ._library_shared import default_library_root as _default_library_root
from ._scaffolding import spec_command_kwargs

# ----- library open-urls --------------------------------------------------


@click.command(
    "open-urls",
    **spec_command_kwargs(
        "Open per-paper URLs in a browser for PROJECT.",
        description=(
            "Smart URL pick (OpenURL → publisher → DOI). With `--watch`, "
            "downloaded PDFs are matched and moved into the primary store; "
            "unmatched PDFs go to `library/downloads/unmatched/<project>/`.",
        ),
        examples=(
            ("{prog} library open-urls neurovista", "Open the URLs."),
            (
                "{prog} library open-urls neurovista --watch",
                "Auto-import downloaded PDFs.",
            ),
        ),
    ),
)
@click.argument("project")
@click.option(
    "--all",
    "open_all",
    is_flag=True,
    help="Open every paper in the project (default: only those without a PDF).",
)
@click.option("--profile", default=None, help="Browser profile name (default: system).")
@click.option("--headless", is_flag=True, help="Headless browser (testing).")
@click.option(
    "--library-root",
    default=None,
    type=click.Path(path_type=Path),
    help="Library root (default: ~/.scitex/scholar/library).",
)
@click.option(
    "--watch",
    is_flag=True,
    help=(
        "Watch the download dir during the session and auto-import new "
        "PDFs. Unmatched PDFs are moved to "
        "library/downloads/unmatched/<project>/."
    ),
)
@click.option(
    "--watch-dir",
    default=None,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory to watch (default: ~/Downloads).",
)
@click.option("--dry-run", is_flag=True, help="List URLs; do not open browser.")
@click.option("--json", "as_json", is_flag=True, help="JSON output.")
def library_open_urls(
    project,
    open_all,
    profile,
    headless,
    library_root,
    watch,
    watch_dir,
    dry_run,
    as_json,
):
    """Open per-paper URLs in a browser for PROJECT.

    \b
    Smart URL pick (OpenURL → publisher → DOI). Membership is read from
    ``container.projects``; run ``library reconcile-projects`` first if
    the field is stale.

    \b
    With ``--watch``, downloaded PDFs are matched (filename → PDF /Title →
    DOI on page 1) and moved into the primary store. Unmatched PDFs go to
    ``library/downloads/unmatched/<project>/``.

    \b
    Examples:
      $ scitex-scholar library open-urls neurovista
      $ scitex-scholar library open-urls neurovista --watch
      $ scitex-scholar library open-urls neurovista --watch --watch-dir ~/Downloads
      $ scitex-scholar library open-urls neurovista --dry-run --json
    """
    root = Path(library_root) if library_root else _default_library_root()
    papers = _gather_project_papers(root, project, open_all=open_all)

    if dry_run or as_json:
        from ..cli._url_utils import get_best_url

        entries = []
        for p in papers:
            url = get_best_url(
                openurl_resolved=p.get("openurl_resolved"),
                url_publisher=p.get("url_publisher"),
                url_doi=p.get("url_doi"),
                doi=p.get("doi"),
            )
            entries.append(
                {
                    "paper_id": p["paper_id"],
                    "first_author": p.get("first_author"),
                    "year": p.get("year"),
                    "journal": p.get("journal"),
                    "title": p.get("title"),
                    "url": url,
                    "has_pdf": p["has_pdf"],
                }
            )
        if as_json:
            click.echo(
                _json.dumps(
                    {"project": project, "count": len(entries), "papers": entries},
                    indent=2,
                    default=str,
                )
            )
        else:
            click.echo(
                f"Project '{project}': {len(entries)} paper(s) "
                f"({'all' if open_all else 'missing-PDF only'})"
            )
            for e in entries:
                parts = [
                    str(x)
                    for x in (
                        e.get("first_author"),
                        e.get("year"),
                        e.get("journal"),
                    )
                    if x
                ]
                label = " ".join(parts) if parts else e["paper_id"]
                click.echo(f"  {label:<40}  {e['url'] or '(no URL)'}")
        return

    if not papers:
        click.echo(f"No papers to open for project '{project}'.")
        return

    if watch:
        from ..cli.open_browser_monitored import open_browser_with_monitoring
        from ..config import ScholarConfig

        cfg = ScholarConfig()
        unmatched = root / "downloads" / "unmatched" / project
        watch_path = (
            Path(watch_dir).expanduser() if watch_dir else Path.home() / "Downloads"
        )
        open_browser_with_monitoring(
            papers,
            project=project,
            config=cfg,
            profile=profile,
            downloads_dir=watch_path,
            unmatched_dir=unmatched,
        )
        return

    from ..cli.open_browser import open_browser_with_urls

    open_browser_with_urls(papers, profile=profile, headless=headless)


def _gather_project_papers(
    library_root: Path, project: str, *, open_all: bool
) -> list[dict]:
    """Collect papers in ``project`` from primary metadata.

    Filtering:
      * project membership: ``container.projects`` contains ``project``
      * default: only entries with **no** ``*.pdf`` in the primary entry dir
      * with ``open_all=True``: every project member
    """
    master = Path(library_root) / "MASTER"
    out: list[dict] = []
    if not master.is_dir():
        return out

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

        has_pdf = bool(list(entry_dir.glob("*.pdf")))
        if not open_all and has_pdf:
            continue

        meta = data.get("metadata", {}) or {}
        basic = meta.get("basic", {}) or {}
        url = meta.get("url", {}) or {}
        publication = meta.get("publication", {}) or {}

        # Derive a short last-name for the first author.
        authors = basic.get("authors") or []
        first_author = ""
        if isinstance(authors, list) and authors:
            first = authors[0]
            if isinstance(first, str):
                # "Elliot H. Smith" -> "Smith"; "Smith E.H." -> "Smith"
                tokens = first.replace(",", " ").split()
                first_author = tokens[-1] if tokens else first
            elif isinstance(first, dict):
                first_author = (
                    first.get("family") or first.get("last") or first.get("name") or ""
                )

        out.append(
            {
                "paper_id": entry_dir.name,
                "title": basic.get("title"),
                "year": basic.get("year"),
                "doi": (meta.get("id") or {}).get("doi"),
                "first_author": first_author,
                "journal": (
                    publication.get("journal_short")
                    or publication.get("journal")
                    or basic.get("venue")
                    or ""
                ),
                "url_doi": url.get("doi"),
                "url_publisher": url.get("publisher"),
                "openurl_resolved": url.get("openurl_resolved", []) or [],
                "pdf_urls": url.get("pdfs", []) or [],
                "has_pdf": has_pdf,
            }
        )
    return out
