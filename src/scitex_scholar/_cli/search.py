#!/usr/bin/env python3
# File: src/scitex_scholar/_cli/search.py

"""``search`` command for the Scholar CLI.

Thin adapter over :class:`ScholarSearchEngine.search` (the same CUI the
Django ``api/search`` view forwards to): query in, paper rows out. Human
output is one line per paper; ``--json`` emits the raw payload for pipes.

Registered by ``_cli_main`` as a top-level verb
(``cli.add_command(search)``): searching is a domain verb, not
self-maintenance plumbing (same rationale as ``list-python-apis``).
"""

from __future__ import annotations

import asyncio
import json as _json
from pathlib import Path

import click

from ._scaffolding import CONTEXT_SETTINGS, spec_command_kwargs

_DEFAULT_MAX_RESULTS = 50
_MAX_RESULTS_CAP = 1000


def _format_row(index: int, paper: dict) -> str:
    """One human line per paper: title, year, DOI or arXiv number, namesakes."""
    title = paper.get("title") or "Untitled"
    year = paper.get("year") or ""
    doi = paper.get("doi") or ""
    if not doi and paper.get("arxiv_id"):
        doi = f"arXiv:{paper['arxiv_id']}"
    others = paper.get("same_title_records")
    if others:
        noun = "record" if others == 1 else "records"
        doi = f"{doi} [{others} other {noun} with this title]".strip()
    head = f"{index + 1}. {title}"
    tail = " ".join(part for part in (f"({year})" if year else "", doi) if part)
    return f"{head} {tail}" if tail else head


def _word_filters(**values) -> dict:
    """``author=("Smith", "-Jones")`` as ``author_includes``/``_excludes``."""
    filters = {}
    for field, words in values.items():
        for word in words:
            kind = "excludes" if word.startswith("-") else "includes"
            word = word.removeprefix("-").strip()
            if word:
                filters.setdefault(f"{field}_{kind}", []).append(word)
    return filters


def _notes(metadata: dict) -> list:
    """What the reader should know about the list: gaps and reach."""
    notes = []
    left_out = (metadata.get("left_out") or {}).get("message")
    if left_out:
        notes.append(left_out)
    title_note = (metadata.get("title_lookup") or {}).get("note")
    if title_note:
        notes.append(title_note)
    late = metadata.get("not_waited_for")
    if late:
        notes.append(f"Paper found by its title; not waited for: {', '.join(late)}.")
    for source, reach in (metadata.get("literature_reach") or {}).items():
        newest, updated = reach.get("newest_publication"), reach.get("updated")
        if newest:
            notes.append(f"{source}: newest publication {newest}.")
        elif updated:
            notes.append(f"{source}: data as of {updated}.")
    return notes


@click.command(
    **spec_command_kwargs(
        "Search academic databases for papers.",
        examples=(
            ("{prog} search hippocampus -a Smith", "Only papers by Smith."),
            ('{prog} search "graph neural networks" --max-results 20', "Fewer rows."),
            ("{prog} search epilepsy --year-min 2018", "Only from 2018 on."),
            (
                '{prog} search "year:2020-2024 epilepsy" --json',
                "Machine-readable output.",
            ),
        ),
    ),
    context_settings=CONTEXT_SETTINGS,
)
@click.argument("query")
@click.option(
    "-a",
    "--author",
    "authors",
    multiple=True,
    help="Author the paper must have; -Smith excludes. May be repeated.",
)
@click.option(
    "-t",
    "--title",
    "titles",
    multiple=True,
    help="Words the title must have; -review excludes. May be repeated.",
)
@click.option(
    "-j",
    "--journal",
    "journals",
    multiple=True,
    help="Journal of the paper; -Nature excludes. May be repeated.",
)
@click.option(
    "--max-results",
    type=click.IntRange(1, _MAX_RESULTS_CAP),
    default=_DEFAULT_MAX_RESULTS,
    show_default=True,
    help="Maximum papers to return (backend clamps 1-1000).",
)
@click.option(
    "--mode",
    type=click.Choice(["parallel", "single"]),
    default="parallel",
    show_default=True,
    help="Search mode.",
)
@click.option("--year-min", type=int, help="First publication year.")
@click.option("--year-max", type=int, help="Last publication year.")
@click.option(
    "--sample",
    type=click.Path(path_type=Path),
    help="Search a downloaded sample offline.",
)
@click.option("--dry-run", is_flag=True, help="Print plan without executing.")
@click.option("--json", "as_json", is_flag=True, help="JSON output.")
def search(
    query,
    authors,
    titles,
    journals,
    max_results,
    mode,
    year_min,
    year_max,
    sample,
    dry_run,
    as_json,
):
    """Search academic databases for papers.

    \b
    Examples:
      $ scitex-scholar search hippocampus -a Smith -t theta -j Nature
      $ scitex-scholar search "Attention is all you need"
      $ scitex-scholar search "graph neural networks" --max-results 20 --json
      $ scitex-scholar search "epilepsy" --year-min 2018 --year-max 2024

    QUERY may be empty ("") beside an author, title or journal.
    A paper of exactly the searched title comes first. With a year bound,
    papers whose year is unknown are left out; their number is shown.

    With --sample, search the downloaded titles, abstracts, authors, journals and DOIs.
    """
    if year_min is not None and year_max is not None and year_min > year_max:
        raise click.UsageError("--year-min must not exceed --year-max")
    words = _word_filters(title=titles, author=authors, journal=journals)
    if not query.strip() and not any(name.endswith("_includes") for name in words):
        raise click.UsageError("QUERY is empty: give words, an author or a title.")
    filters = {"year_min": year_min, "year_max": year_max, **words}
    if dry_run:
        click.echo(
            f"DRY RUN — would search {query!r} "
            f"(mode={mode}, max_results={max_results}, "
            f"year_min={year_min}, year_max={year_max}"
            + "".join(f", {name}={value}" for name, value in words.items())
            + (f" in sample {sample}" if sample is not None else "")
            + ")"
        )
        return
    if sample is None:
        from scitex_scholar.search_engines.ScholarSearchEngine import (
            ScholarSearchEngine,
        )

        engine = ScholarSearchEngine(default_mode=mode)
        payload = asyncio.run(
            engine.search(query, mode=mode, max_results=max_results, filters=filters)
        )
    else:
        try:
            payload = _search_sample(sample, query, filters, max_results)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from None
    if as_json:
        click.echo(_json.dumps(payload, indent=2, default=str))
        return
    for index, paper in enumerate(payload.get("results", [])):
        click.echo(_format_row(index, paper if isinstance(paper, dict) else {}))
    for line in _notes(payload.get("metadata") or {}):
        click.echo(line, err=True)


def _search_sample(folder, query, filters, max_results):
    from .._sample import abstract_text, load_sample
    from ..filters import apply_filters
    from ..pipelines._search_thresholds import merge_filters, year_bounds
    from ..pipelines.SearchQueryParser import SearchQueryParser

    data = load_sample(folder)
    parsed = SearchQueryParser.read(query)
    combined = merge_filters(parsed, filters)
    first, last = year_bounds(combined)
    if any(
        combined.get(name) is not None
        for name in (
            "open_access",
            "document_type",
            "min_impact_factor",
            "max_impact_factor",
        )
    ):
        raise ValueError(
            "The offline sample has no access, article type or impact factor data."
        )
    papers = [
        {
            **row,
            "doi": row["id"],
            "citations": row["citation_count"],
            "source": "OpenAlex",
        }
        for row in data["graph"]["nodes"]
    ]
    terms = [word.casefold() for word in parsed.get("positive_keywords", ())]
    excluded = [word.casefold() for word in parsed.get("negative_keywords", ())]
    matches = []
    for paper in apply_filters(
        papers,
        filters=combined,
        parsed_operators={**combined, "year_min": first, "year_max": last},
    ):
        abstract = abstract_text(data["graph"]["abstract_indexes"][paper["doi"]])
        fields = [
            paper["title"],
            abstract,
            paper["doi"],
            paper["journal"],
            *paper["authors"],
        ]
        haystack = " ".join(fields).casefold()
        if all(term in haystack for term in terms) and not any(
            term in haystack for term in excluded
        ):
            matches.append(paper)
    matches.sort(
        key=lambda paper: (
            query.casefold().strip() != paper["title"].casefold(),
            -paper["citations"],
            paper["doi"],
        )
    )
    return {
        "results": matches[:max_results],
        "metadata": {
            "sample_date": data["snapshot_date"],
            "literature_reach": {"OpenAlex sample": {"updated": data["snapshot_date"]}},
        },
    }
