---
description: |
  [TOPIC] Bibtex Enrichment
  [DETAILS] Add metadata (abstract, citations, impact factor, pages, publisher) to BibTeX entries without changing the fields they already have.
tags: [scitex-scholar-bibtex-enrichment, scitex-scholar]
---


# BibTeX Enrichment

Adds missing fields to the entries of a BibTeX file by asking CrossRef,
OpenAlex, Semantic Scholar, PubMed and arXiv.

## CLI

```bash
# Metadata only: no browser, no PDF; the input file is not changed
scitex-scholar bibtex enrich --bibtex refs.bib --output refs.enriched.bib

# Metadata, PDFs and the project library
scitex-scholar bibtex import --bibtex refs.bib --project demo
```

## Citation keys that 1.37.0 changed

The .bib files of the web page and of the Zotero and Connected Papers exports
name an entry after its first author. Before 1.37.0 "John Smith and Jane Doe"
gave `doe2020`; now it is `smith2020`. A changed entry names its key up to 1.36
in a comment above it, and in `ids`, with which biblatex and biber find it under
either key. For BibTeX, export again and replace the old keys in your text:

```bash
scitex-scholar bibtex list-changed-keys library.bib   # old key, tab, new key
```

## Python

```python
from scitex_scholar import Scholar

scholar = Scholar(project="demo")
papers = scholar.enrich_papers(scholar.load_bibtex("refs.bib"))
papers.save("refs.enriched.bib")
```

## What is asked, and what is kept

- An entry with a `doi` (or an arXiv `eprint`) is looked up by it; the title
  is searched only when there is neither.
- A field the entry already has is never replaced: its year stays its year,
  also when the arXiv record of the same work has another one. Fields come
  out as they were written.
- When sources disagree on the journal, publisher, volume, number or pages,
  the order is CrossRef, OpenAlex, Semantic Scholar, PubMed/arXiv. First and
  last page are taken from the same source.
- Which source gave a value is recorded in the library's `metadata.json`
  (`journal_engines`, `pages_engines`, ...), not in the BibTeX file.

A source that is rate-limited gives nothing for that run, so a field may be
missing. Run it again later; answers already received are cached in
`~/.scitex/scholar/runtime/cache/engine/`.
