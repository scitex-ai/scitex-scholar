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
| `Scholar`            | Library facade — load, enrich, download, organise          |
| `Paper`              | Single paper (metadata + PDF + BibTeX entry)               |
| `Papers`             | Collection of `Paper` (filter, sort, save BibTeX)          |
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
| `key_changes`       | Old and new keys named in an exported .bib     |
| `papers_to_format`  | List of paper dicts → `bibtex`, `ris`, …       |

## Migration helpers

| Name                     | Purpose                                |
|--------------------------|----------------------------------------|
| `from_connected_papers`  | Import a Connected Papers JSON         |
| `to_connected_papers`    | Export to Connected Papers schema      |

## Filters / utilities

| Name             | Purpose                                                  |
|------------------|----------------------------------------------------------|
| `apply_filters`  | Year / citation / journal filters on a list of paper dicts |
| `clean_abstract` | Normalise whitespace / encoding in abstract text         |

See `06_api-overview.md` for storage layout and subpackages.

## Concrete examples

```python
import asyncio

from scitex_scholar import (
    Scholar, ScholarConfig, ScholarSearchEngine,
    apply_filters, papers_to_format, to_bibtex,
)

# Search the literature
hits = asyncio.run(ScholarSearchEngine().search("seizure forecasting", max_results=20))

# Papers collection from BibTeX, with metadata added
scholar = Scholar(project="NeuroVista")
papers  = scholar.enrich_papers(scholar.load_bibtex("refs.bib"))
papers  = papers.filter(year_min=2018, has_doi=True).sort_by("year", reverse=True)
papers.save("filtered.bib")
papers.save("filtered.csv")

# One paper through the whole pipeline (metadata, PDF, library)
paper = scholar.process_paper(doi="10.1093/brain/awx173")
paper.metadata.basic.title, paper.metadata.id.doi

# Config
cfg = ScholarConfig()
cfg.paths.library_dir    # ~/.scitex/scholar/library
cfg.paths.cache_dir      # ~/.scitex/scholar/runtime/cache

# Formatting: these take plain paper dicts, such as search hits
rows = [{"title": "A study", "authors_str": "Karoly, P", "year": 2017}]
to_bibtex(rows[0]); papers_to_format(rows, "ris")

# Filters on paper dicts
apply_filters(rows, {"year_from": 2016, "min_citations": None})
```

To fetch one paper with its PDF, use
`scitex-scholar paper fetch --doi DOI --project NAME`. For login, see
`10_authentication.md`.
