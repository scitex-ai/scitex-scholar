---
description: |
  [TOPIC] scitex-scholar Quick Start
  [DETAILS] Smallest useful examples — federated search, BibTeX enrichment via the Scholar facade, and the noun-verb CLI for single papers and BibTeX batches.
tags: [scitex-scholar-quick-start]
---

# Quick Start

## Search

```python
import asyncio
from scitex_scholar import ScholarSearchEngine

hits = asyncio.run(
    ScholarSearchEngine().search("phase-amplitude coupling hippocampus", max_results=20)
)
for paper in hits["results"]:
    print(paper.get("title"), paper.get("doi"))
```

CLI equivalent: `scitex-scholar search "phase-amplitude coupling hippocampus" --max-results 20`.

## BibTeX enrichment

```python
from scitex_scholar import Scholar

scholar = Scholar(project="NeuroVista")
papers = scholar.load_bibtex("input.bib")   # Papers collection
papers = scholar.enrich_papers(papers)      # DOIs, abstracts, citation counts, impact factors
papers.save("output.bib")
```

`Scholar()` reads `~/.scitex/scholar/config.yaml` plus `SCITEX_SCHOLAR_*`
env vars (see `20_env-vars.md`).

## CLI — single paper

```bash
# By DOI
scitex-scholar paper fetch --doi "10.1093/brain/awx173" --project NeuroVista

# By title (resolves DOI automatically)
scitex-scholar paper fetch --title "Critical slowing down as a biomarker for seizure susceptibility" \
                           --project NeuroVista
```

## CLI — BibTeX batch

```bash
scitex-scholar bibtex import --bibtex /path/to/refs.bib \
                             --project NeuroVista \
                             --browser-mode stealth \
                             --num-workers 4
```

The pipeline parses BibTeX → resolves missing DOIs → resolves OpenURL →
downloads PDFs → stores under `MASTER/{ID}/` with project symlinks.
All long-running operations checkpoint per-paper and resume on re-run.

## Browser modes

- `stealth` — headless Chrome with anti-bot evasion (default for batches)
- `interactive` — visible browser; use when CAPTCHA or SSO MFA expected

## Where files land

Library at `~/.scitex/scholar/library/MASTER/{8DIGIT-ID}/`, with
project-scoped symlinks under `~/.scitex/scholar/library/{project}/`.
See `15_library-management.md`.

## Next steps

- `03_python-api.md` — full API surface
- `04_cli-reference.md` — `scitex-scholar paper|bibtex|library|pdf|auth|mcp|...`
- `15_library-management.md` — storage layout details
