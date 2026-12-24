---
description: |
  [TOPIC] scitex-scholar Python API
  [DETAILS] Top-level public callables — Scholar, Paper, Papers, ScholarConfig, ScholarAuthManager, ScholarBrowserManager, citation graph, formatters, migration helpers.
tags: [scitex-scholar-python-api]
---

# Python API

Top-level public surface re-exported from `scitex_scholar`.

## Core classes

| Name                 | Purpose                                                    |
|----------------------|------------------------------------------------------------|
| `Scholar`            | Main facade — load, enrich, download, organise             |
| `ScholarSearchEngine` | Search the online and local databases                     |
| `Paper`              | Single paper (metadata + PDF + BibTeX entry)               |
| `Papers`             | Collection of `Paper` (filter, dedup, save BibTeX)         |
| `ScholarConfig`      | Config loader (env + YAML) for scholar                     |
| `ScholarAuthManager` | OpenAthens / SSO session management                        |
| `ScholarBrowserManager` | Playwright browser pool for PDF download                |
| `ScholarURLFinder`   | Resolve OpenURL / publisher landing pages                  |

## Citation graph

| Name                  | Purpose                                  |
|-----------------------|------------------------------------------|
| `CitationGraphBuilder`| Build citation networks from a corpus    |
| `plot_citation_graph` | Render the network                       |

## Formatting / export

| Name                | Purpose                                        |
|---------------------|------------------------------------------------|
| `to_bibtex`         | One paper dict → BibTeX string                 |
| `to_endnote`        | → EndNote                                      |
| `to_ris`            | → RIS                                          |
| `to_text_citation`  | → human citation string                        |
| `make_citation_key` | BibTeX key from last name and year             |
| `generate_cite_key` | BibTeX key from a paper dict                   |
| `papers_to_format`  | List of paper dicts → `bibtex`, `ris`, …       |

## Migration helpers

| Name                     | Purpose                                |
|--------------------------|----------------------------------------|
| `from_connected_papers`  | Import a Connected Papers JSON         |
| `to_connected_papers`    | Export to Connected Papers schema      |

## Filters / utilities

| Name             | Purpose                                                  |
|------------------|----------------------------------------------------------|
| `apply_filters`  | Filter a list of paper dicts by year, citations, journal |
| `clean_abstract` | Normalise whitespace / encoding in abstract text         |

See `06_api-overview.md` for storage layout and subpackages.

## Concrete examples

```python
import asyncio
from scitex_scholar import (
    Scholar, ScholarConfig, ScholarSearchEngine,
    apply_filters, generate_cite_key, make_citation_key,
    papers_to_format, to_bibtex,
)

# Search: returns {"results": [paper dict, ...], "metadata": {...}}
hits = asyncio.run(ScholarSearchEngine().search("seizure forecasting", max_results=20))
recent = apply_filters(hits["results"], {"year_from": 2018})

# A BibTeX file as a Papers collection
scholar = Scholar(project="NeuroVista")
papers = scholar.load_bibtex("refs.bib")
papers = papers.filter(lambda p: (p.metadata.basic.year or 0) >= 2015)
scholar.save_papers_as_bibtex(papers, "filtered.bib")
for p in papers:
    print(p.metadata.basic.title, p.metadata.id.doi)

# Config
cfg = ScholarConfig()
cfg.paths.library_dir    # ~/.scitex/scholar/library
cfg.paths.cache_dir      # ~/.scitex/scholar/runtime/cache

# Citation keys and formatting work on paper dicts
paper = {"title": "The circadian profile...", "authors_str": "Karoly, P.",
         "year": 2017, "journal": "Brain"}
generate_cite_key(paper)              # "karoly2017"
make_citation_key("Karoly", 2017)     # "karoly2017"
to_bibtex(paper)                      # also to_ris, to_endnote, to_text_citation
papers_to_format([paper], "bibtex")
```

To fetch one paper with its PDF, use
`scitex-scholar paper fetch --doi DOI --project NAME`. For login, see
`10_authentication.md`.
