#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/bibtex.py

"""``bibtex`` command group for the Scholar CLI.

Extracted verbatim from ``_cli_main.py`` (which had grown past the repo's
512-line limit) so the module stays under that gate. See
``GITIGNORED/REFACTORING.md``.

Registered by ``_cli_main`` via ``from ._cli.bibtex import bibtex`` +
``cli.add_command(bibtex)``. The private option-decorator / ``_do_*``
helper are re-exported for consistency with the other extracted groups
(and for the legacy ``bibtex --bibtex ...`` argv-rewrite in ``main()``,
which re-dispatches through the normal ``bibtex import`` command).
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import click

from ._scaffolding import CONTEXT_SETTINGS, spec_command_kwargs, spec_group_kwargs

# ---------------------------------------------------------------------------
# Group: bibtex
# ---------------------------------------------------------------------------


@click.group(
    **spec_group_kwargs("Operate on a BibTeX file."),
    context_settings=CONTEXT_SETTINGS,
)
def bibtex() -> None:
    """Operate on a BibTeX file."""


def _bibtex_import_options(f):
    f = click.option(
        "--bibtex",
        "bibtex_path",
        required=True,
        type=click.Path(dir_okay=False, path_type=Path),
        help="Path to BibTeX file.",
    )(f)
    f = click.option("--project", default=None)(f)
    f = click.option(
        "--output", default=None, type=click.Path(dir_okay=False, path_type=Path)
    )(f)
    f = click.option("--num-workers", type=int, default=4, show_default=True)(f)
    f = click.option(
        "--browser-mode",
        type=click.Choice(["stealth", "interactive"]),
        default="stealth",
        show_default=True,
    )(f)
    f = click.option("--chrome-profile", default="system", show_default=True)(f)
    f = click.option("--dry-run", is_flag=True)(f)
    f = click.option("--yes", "-y", is_flag=True)(f)
    return f


@bibtex.command(
    "import",
    **spec_command_kwargs(
        "Import & enrich every entry from a BibTeX file.",
        examples=(
            (
                "{prog} bibtex import --bibtex refs.bib --project demo",
                "Import and enrich every entry.",
            ),
        ),
    ),
)
@_bibtex_import_options
def bibtex_import(
    bibtex_path,
    project,
    output,
    num_workers,
    browser_mode,
    chrome_profile,
    dry_run,
    yes,
):
    """Import & enrich every entry from a BibTeX file.

    \b
    Example:
      $ scitex-scholar bibtex import --bibtex refs.bib --project demo
    """
    return _do_bibtex_import(
        bibtex_path=bibtex_path,
        project=project,
        output=output,
        num_workers=num_workers,
        browser_mode=browser_mode,
        chrome_profile=chrome_profile,
        dry_run=dry_run,
        yes=yes,
    )


def _do_bibtex_import(
    *,
    bibtex_path,
    project,
    output,
    num_workers,
    browser_mode,
    chrome_profile,
    dry_run,
    yes,
):
    bibtex_path = Path(bibtex_path)
    if dry_run:
        click.echo(
            f"DRY RUN — would import {bibtex_path} (project={project!r}, "
            f"workers={num_workers}, output={output!r})"
        )
        return 0
    if not bibtex_path.exists():
        raise click.ClickException(f"BibTeX file not found: {bibtex_path}")
    rc = asyncio.run(
        _run_bibtex_import_async(
            bibtex_path=bibtex_path,
            project=project,
            output=output,
            num_workers=num_workers,
            browser_mode=browser_mode,
            chrome_profile=chrome_profile,
        )
    )
    sys.exit(rc)


@bibtex.command(
    "enrich",
    **spec_command_kwargs(
        "Resolve every entry's metadata into the library (no browser, no PDFs).",
        examples=(
            (
                "{prog} bibtex enrich --bibtex refs.bib --project demo",
                "Add abstracts, DOIs and impact factors to the demo collection.",
            ),
        ),
    ),
)
@click.option(
    "--bibtex",
    "bibtex_path",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Path to BibTeX file (read only; never rewritten).",
)
@click.option("--project", default=None, help="Library collection to file into.")
@click.option(
    "--output",
    default=None,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Also write the enriched entries to this BibTeX file.",
)
@click.option("--dry-run", is_flag=True)
def bibtex_enrich(bibtex_path, project, output, dry_run):
    """Resolve a BibTeX file's papers into the library, metadata only.

    Unlike ``bibtex import`` this never launches a browser or downloads
    PDFs, so it suits servers and editors (e.g. scitex-writer's Enrich
    button). The input file is never rewritten, so its cite keys stay
    valid. Messages name the file as given, never an absolute path.

    \b
    Example:
      $ scitex-scholar bibtex enrich --bibtex refs.bib --project demo
    """
    bibtex_path = Path(bibtex_path)
    if dry_run:
        click.echo(f"DRY RUN: would enrich {bibtex_path} (project={project!r})")
        return
    if not bibtex_path.is_file():
        raise click.ClickException(f"BibTeX file not found: {bibtex_path}")
    from ..core.Scholar import Scholar

    scholar = Scholar(project=project) if project else Scholar()
    papers = scholar.load_bibtex(bibtex_path)
    enriched = scholar.enrich_papers(papers)
    saved = scholar.save_papers_to_library(enriched)
    if output is not None:
        scholar.save_papers_as_bibtex(enriched, output)
    with_doi = sum(1 for p in enriched if p.metadata.id.doi)
    click.echo(
        f"Enriched {len(enriched)} entries ({with_doi} with DOI); "
        f"saved {len(saved)} to the library"
        + (f" collection '{project}'." if project else ".")
    )


@bibtex.command(
    "list-changed-keys",
    **spec_command_kwargs(
        "List the citation keys that 1.37.0 changed in an exported BibTeX file.",
        examples=(
            (
                "{prog} bibtex list-changed-keys library.bib",
                "One line for each changed key: old key, tab, new key.",
            ),
        ),
    ),
)
@click.argument("bibtex_path", type=click.Path(dir_okay=False, path_type=Path))
@click.option("--json", "as_json", is_flag=True, help="One object: {old key: new key}.")
def bibtex_list_changed_keys(bibtex_path, as_json):
    """List the citation keys that 1.37.0 changed in an exported BibTeX file.

    Export the library once more, then run this on the new file. Each line has
    the old key, a tab and the new key, for a replacement in your manuscript.

    \b
    Example:
      $ scitex-scholar bibtex list-changed-keys library.bib
    """
    from ..formatting import key_changes

    if not bibtex_path.is_file():
        raise click.ClickException(f"BibTeX file not found: {bibtex_path}")
    changes = key_changes(bibtex_path.read_text(encoding="utf-8"))
    if as_json:
        click.echo(json.dumps(dict(changes), indent=2))
    else:
        click.echo("".join(f"{old}\t{new}\n" for old, new in changes), nl=False)
    click.echo(f"{len(changes)} changed keys in {bibtex_path}", err=True)


async def _run_bibtex_import_async(
    *, bibtex_path, project, output, num_workers, browser_mode, chrome_profile
) -> int:
    from ..pipelines.ScholarPipelineBibTeX import ScholarPipelineBibTeX

    pipeline = ScholarPipelineBibTeX(
        num_workers=num_workers,
        browser_mode=browser_mode,
        base_chrome_profile=chrome_profile,
    )
    await pipeline.process_bibtex_file_async(
        bibtex_path=bibtex_path,
        project=project,
        output_bibtex_path=output,
    )
    return 0


# EOF
