---
description: |
  [TOPIC] Bibtex Enrichment
  [DETAILS] Enrich BibTeX entries with metadata (DOI, abstract, citations, IF); sources per field in the library.
tags: [scitex-scholar-bibtex-enrichment, scitex-scholar]
---


# BibTeX Enrichment

Adds missing fields (DOI, abstract, citation count, journal impact factor, etc.) to the entries of a BibTeX file by asking CrossRef, OpenAlex, Semantic Scholar and other sources.

## CLI

```bash
scitex-scholar bibtex enrich --bibtex refs.bib --project demo --output refs_enriched.bib
```

`refs.bib` is not changed, so its cite keys stay valid. The papers are saved to the library too. To download the PDFs as well, use `scitex-scholar bibtex import`.

## Python

```python
from scitex_scholar import Scholar

scholar = Scholar(project="demo")
papers = scholar.enrich_papers(scholar.load_bibtex("refs.bib"))
scholar.save_papers_as_bibtex(papers, "refs_enriched.bib")
```

## MCP

```
scholar_enrich_bibtex(bibtex_path="refs.bib", output_path="refs_enriched.bib")
```

## Which source gave a value

The library keeps the sources of each field in `~/.scitex/scholar/library/MASTER/<ID>/metadata.json`, for example `doi` and `doi_engines`. The BibTeX file holds only the values.
