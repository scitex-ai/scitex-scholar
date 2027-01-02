"""Command-line entry points for Scholar's public sample."""

import shlex
from pathlib import Path

import click

from ._scaffolding import CONTEXT_SETTINGS, spec_command_kwargs


@click.command(
    **spec_command_kwargs(
        "Download a fixed OpenAlex sample for offline search and citation maps.",
        examples=(("{prog} fetch-sample --yes", "Download the sample."),),
    ),
    context_settings=CONTEXT_SETTINGS,
)
@click.option(
    "--to", type=click.Path(path_type=Path), help="New or empty sample folder."
)
@click.option("--yes", is_flag=True, help="Download without asking for confirmation.")
@click.option(
    "--dry-run", is_flag=True, help="Show the download plan without changing files."
)
def fetch_sample(to, yes, dry_run):
    from .._sample import (
        _ESTIMATED_MB,
        _MAX_BYTES,
        check_sample_folder,
        sample_folder,
        sample_manifest,
    )
    from .._sample import fetch_sample as download

    folder = sample_folder(to)
    manifest = sample_manifest()
    click.echo(f"Source: OpenAlex Works API ({manifest['source']})")
    click.echo(
        f"Sample dated {manifest['date']}: about {manifest['expected_papers']} papers (CC0 1.0)"
    )
    click.echo(
        f"Download: about {_ESTIMATED_MB} MB (limit {_MAX_BYTES // 1_000_000} MB)"
    )
    click.echo(f"Folder: {folder}")
    try:
        check_sample_folder(folder)
        if dry_run:
            return
        if not yes:
            # audit-cli: interactive-ok — the shared fetch-sample contract asks once.
            click.confirm("Download the sample?", abort=True)
        download(folder)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from None
    target = shlex.quote(str(folder))
    click.echo(f'Next: scitex-scholar search "black hole" --sample {target}')


@click.command(
    **spec_command_kwargs(
        "Draw a citation map from a downloaded sample without network access.",
        examples=(
            (
                "{prog} plot-citation-map --sample scholar-sample --output gaia.svg",
                "Save the Gaia citation map.",
            ),
        ),
    ),
    context_settings=CONTEXT_SETTINGS,
)
@click.option(
    "--sample", required=True, type=click.Path(path_type=Path), help="Sample folder."
)
@click.option(
    "--output", required=True, type=click.Path(dir_okay=False, path_type=Path)
)
def plot_citation_map(sample, output):
    from .._sample import sample_citation_graph
    from ..citation_graph import plot_citation_graph

    try:
        graph = sample_citation_graph(sample)
        plot_citation_graph(graph, backend="matplotlib", output=output)
    except (ImportError, OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from None
    click.echo(
        f"Saved {output}: {graph.node_count} papers, {graph.edge_count} citations."
    )
    click.echo(f"OpenAlex sample dated {graph.metadata['snapshot_date']}.")
