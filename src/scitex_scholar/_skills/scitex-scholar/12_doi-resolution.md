---
description: |
  [TOPIC] Doi Resolution
  [DETAILS] Resolve DOIs from titles, one by one or for a whole BibTeX file.
tags: [scitex-scholar-doi-resolution, scitex-scholar]
---


# DOI Resolution

Titles become DOIs when a paper is enriched or fetched. The lookup asks CrossRef, OpenAlex and the other metadata sources.

## CLI

```bash
# Whole BibTeX file: DOIs and metadata only, no PDFs. refs.bib is not changed.
scitex-scholar bibtex enrich --bibtex refs.bib --project demo --output refs_enriched.bib

# One title: resolves the DOI, then fetches the PDF
scitex-scholar paper fetch --title "The circadian profile of epilepsy improves seizure forecasting" --project demo
```

The last line of `bibtex enrich` says how many entries have a DOI.

## MCP

```
scholar_resolve_dois(titles=[...], project=None)
scholar_resolve_dois(bibtex_path="refs.bib")
```

The answer lists `resolved` (title, DOI) and `failed` (title, reason).

## Tips

- Give author and year when titles are short or generic: this tells near-duplicates apart
- CrossRef limits fast callers (HTTP 429). For long batches set `--num-workers` of `bibtex import` low (4-8)
