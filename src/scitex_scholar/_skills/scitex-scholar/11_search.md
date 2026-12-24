---
description: |
  [TOPIC] Search
  [DETAILS] Search papers across local library and external databases.
tags: [scitex-scholar-search, scitex-scholar]
---


# Search

## Sources

| Source | Coverage | Notes |
|--------|----------|-------|
| `local` | Your library | Metadata + full-text (if PDF parsed) |
| `crossref` | 167M+ works | DOI authority; via crossref-local for offline |
| `openalex` | 284M+ works | Abstracts, citations; via openalex-local for offline |
| `semantic_scholar` | ~210M | TLDR summaries, embeddings |
| `pubmed` | Biomedical | MeSH terms |
| `arxiv` | Preprints | Full PDFs always available |

## Python

```python
import asyncio
from scitex_scholar import ScholarSearchEngine

hits = asyncio.run(
    ScholarSearchEngine().search(
        "circadian seizure forecasting",
        filters={"year_min": 2018, "year_max": 2025},
        max_results=50,
    )
)
for paper in hits["results"]:
    print(paper.get("title"), paper.get("doi"))
```

A year bound holds for the result, whatever a source sends. A paper whose year is
unknown is left out as soon as a bound is given; `hits["metadata"]["left_out"]` counts
them.

`metadata["literature_reach"]` gives the newest publication and the date of each local
database, or empty values when the database does not report them.

## Titles

Search for the title as it is, with its punctuation: the paper of that title comes first,
then titles that differ by a subtitle, then the matches of the words. The local databases,
CrossRef, OpenAlex and arXiv are asked for the title.

A title is no identifier. Records of the same authors are taken as one work; the most cited
work leads, without citations the earliest, and a record registered again years later never
stands for the first one. Check `metadata["title_lookup"]` before citing the first paper:

- `exact`: two sources have the paper, no earlier one has the same title, and every source
  asked for the title answered. Otherwise `note` says why not, such as "Found in one source (CrossRef). Check authors and year."
- `same_title_records`: how many other records carry the title. They stay in the list.
- `sources_asked`, `sources_found`, `sources_unanswered`.

`metadata["not_waited_for"]` names slower sources that were left behind.

## Options in a query

`-a Smith` author, `-t theta` title word, `-j Nature` journal, `-ymin 2018`, `-ymax 2024`,
`-cmin 50` citations, `-seizure` excluded word; `-a -Smith` excludes an author. They work in
Python, MCP and REST queries and in the search page. On the command line the first three
are options of the command as well.

## CLI / MCP

```bash
scitex-scholar search "circadian seizure forecasting" --year-min 2018 --max-results 20
scitex-scholar search hippocampus -a Smith -t theta -j Nature
scitex-scholar search "Attention is all you need"
```

```
scholar_search_papers(query, search_mode="local"|"external", sources=[...], year_min=, year_max=, limit=20)
```

## Local databases (offline, fast)

When the full-text databases are present, prefer them over the live APIs:

```bash
crossref-local search "seizure forecasting"
openalex-local search "seizure forecasting"
```

These commands come with the `crossref-local` and `openalex-local` packages.

## GUI / Python local Crossref pages

With only **Crossref (SciTeX)** selected, GUI Search uses `api/search/page` and
**Load more**. Its source count precedes filters/deduplication; do not describe it
as the count of matching filtered papers. Online/multiple-source search remains
bounded and has no global total.

```python
from scitex_scholar import ScholarSearchEngine

engine = ScholarSearchEngine()
import asyncio
page = asyncio.run(engine.search_page("hippocampus", offset=1000, page_size=50))
next_offset = page["metadata"]["pagination"]["next_offset"]
```

There is no total-result cap on this local page route. Each request is limited
to 1–1000 source records; follow the returned offset explicitly rather than
starting an automatic all-corpus download. See the installed
[page provider](../../search_engines/_crossref_pages.py) and checkout document
`docs/gui/search-pages.md`. Regression coverage for this contract lives in
`tests/scitex_scholar/search_engines/test__crossref_pages.py` and
`tests/scitex_scholar/_django/test_views_search_pages.py`. This does not claim all-results virtualization or bounded browser
memory across arbitrarily many loaded pages.

## Seeding citation graphs

Select works in Search or Library, then choose **Graph** / **Graph selected**.
Library selection survives sorting. A graph accepts 1–20 distinct valid DOIs;
larger selections are refused with a visible message, not silently truncated.
The Citation Graph tab offers links back to those selection tabs and puts its
visualization above the saved Graph Library. Selecting works does not itself
save papers or graphs.

Graph Library saves rebuild recipes (the seed DOI list and `top_n`), not frozen
node/edge/layout snapshots. Loading uses the current configured citation
backend. Mounted files live in the host-provided user's
`.scitex/scholar/library/SAVED_GRAPHS/saved_graphs.json`; existing empty files
remain authoritative over stale mirror rows. See
the installed [persistence implementation](../../citation_graph/_saved_graph_store.py)
and checkout document `docs/gui/graph-library.md` for provider precedence, legacy
migration, and the fact that listing can maintain its mirror.
