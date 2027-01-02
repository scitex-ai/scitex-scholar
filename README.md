# SciTeX Scholar (<code>scitex-scholar</code>)

<p align="center">
  <a href="https://scitex.ai">
    <img src="docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="80">
  </a>
</p>

<p align="center"><b>Scientific paper search, enrichment, PDF download, and library management for reproducible research.</b></p>

<p align="center">
  <a href="https://scitex-scholar.readthedocs.io/">Full Documentation</a> · <code>uv pip install "scitex-scholar[all]"</code>
</p>

<!-- scitex-badges:start -->
<p align="center">
  <a href="https://pypi.org/project/scitex-scholar/"><img src="https://img.shields.io/pypi/v/scitex-scholar?label=pypi" alt="pypi"></a>
  <a href="https://pypi.org/project/scitex-scholar/"><img src="https://img.shields.io/pypi/pyversions/scitex-scholar?label=python" alt="python"></a>
  <a href="https://scitex-scholar.readthedocs.io/"><img src="https://img.shields.io/readthedocs/scitex-scholar?label=docs" alt="docs"></a>
</p>
<p align="center">
  <a href="https://github.com/scitex-ai/scitex-scholar/actions/workflows/pytest-matrix-on-ubuntu-py3-11-3-12-3-13.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-scholar/pytest-matrix-on-ubuntu-py3-11-3-12-3-13.yml?branch=develop&label=tests" alt="tests"></a>
  <a href="https://github.com/scitex-ai/scitex-scholar/actions/workflows/import-smoke-on-ubuntu-py3-12.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-scholar/import-smoke-on-ubuntu-py3-12.yml?branch=develop&label=install-check" alt="install-check"></a>
  <a href="https://github.com/scitex-ai/scitex-scholar/actions/workflows/quality-audit-on-ubuntu-latest.yml"><img src="https://img.shields.io/github/actions/workflow/status/scitex-ai/scitex-scholar/quality-audit-on-ubuntu-latest.yml?branch=develop&label=quality" alt="quality"></a>
  <a href="https://codecov.io/gh/scitex-ai/scitex-scholar"><img src="https://img.shields.io/codecov/c/github/scitex-ai/scitex-scholar/develop?label=cov" alt="cov"></a>
</p>
<!-- scitex-badges:end -->

---

## Problem and Solution

| # | Problem | Solution |
|---|---------|----------|
| 1 | **Literature search is balkanized** — CrossRef, OpenAlex, Semantic Scholar, arXiv and PubMed each have their own API, rate limits and auth. | **One search** — `scitex-scholar search "topic"` queries the sources in parallel and returns one deduplicated result list. |
| 2 | **BibTeX gaps** — real-world BibTeX lacks DOIs, abstracts and impact factors, and manuscript prep wastes hours filling them in. | **Enrichment** — `scitex-scholar bibtex import` resolves DOIs, fetches abstracts and citation counts, adds impact factors and normalizes the file. |
| 3 | **Paywalled PDFs** — every journal needs an institutional login; manual login, download and rename is the bottleneck. | **Authenticated download** — a persistent browser profile with OpenAthens / EZProxy / Shibboleth SSO; `scitex-scholar paper fetch --doi ...` gets the PDF end to end. |

## Try the Gaia citation map

Download the titles, abstracts, and citations of about 47 astronomy papers
selected on 2027-01-02 from the public OpenAlex Works API (CC0 1.0).
You need an internet connection for the download.
Search titles and abstracts or draw the saved sample offline.
SciTeX Scholar 1.39.2 includes citation-map support in the standard install.

```bash
pip install scitex-scholar
scitex-scholar fetch-sample --to gaia-sample --yes
scitex-scholar search "black hole" --sample gaia-sample
scitex-scholar plot-citation-map --sample gaia-sample --output gaia-citations.svg
```

In Python, `from scitex_scholar import fetch_sample` followed by
`fetch_sample("gaia-sample")` downloads the same sample. Use `--dry-run`
to see the plan and choose a new or empty folder. The list of DOIs is fixed,
and OpenAlex may update the records. For the full index, use
`scitex-scholar search` online without `--sample`. The
[OpenAlex snapshot](https://help.openalex.org/access/snapshot/) takes about
675 GB compressed for works alone and several terabytes when unpacked.

## Quick Start

```bash
scitex-scholar search "phase-amplitude coupling hippocampus" --max-results 20
scitex-scholar bibtex import --bibtex refs.bib --project demo --output refs.enriched.bib
scitex-scholar paper fetch --doi 10.1038/nature12373 --project demo
scitex-scholar library list demo
```

```python
from scitex_scholar import Scholar

scholar = Scholar(project="demo")
papers = scholar.load_bibtex("refs.bib")      # Papers collection
papers = scholar.enrich_papers(papers)        # DOIs, abstracts, citation counts, impact factors
papers.save("refs.enriched.bib")
```

Each fetched paper lands once under `~/.scitex/scholar/library/MASTER/<ID>/`
(metadata, PDF, attachments) and is linked into every project that uses it.
For an additive starting library for the worked MNIST project, see the
[MNIST showcase guide](docs/mnist-showcase.md).

## Installation

```bash
uv pip install "scitex-scholar[all]"
```

`pip install scitex-scholar` gives the core (search, enrichment, download,
library; Playwright browser automation included). `[all]` adds the GUI server,
MCP server, PDF text extraction, XLSX export, the library watcher and
scitex-clew PDF hashing. Requires Python >= 3.10.

Scholar sends no contact address by default. Set `SCHOLAR_EMAIL` or pass
your email to an engine to supply your own contact details. Basic requests to
PubMed, PMC, Crossref, and OpenAlex work without an email. Unpaywall requires
one, so Scholar skips those lookups until you provide an address.

## Architecture

```mermaid
flowchart TB
    CLI["scitex-scholar CLI"] --> CORE["core/<br/>Scholar · Paper · Papers"]
    MCP["MCP tools<br/>scholar_*"] --> CORE
    GUI["Django GUI<br/>_django/"] --> CORE
    CORE --> SEARCH["search_engines<br/>CrossRef · OpenAlex · arXiv ·<br/>PubMed · Semantic Scholar · ..."]
    CORE --> META["metadata_engines<br/>DOI · abstracts · citations · IF"]
    META --> URL["url_finder + auth<br/>OpenURL · OpenAthens / SSO"]
    URL --> PDF["pdf_download<br/>Playwright strategies"]
    PDF --> STORE["storage/<br/>MASTER/&lt;ID&gt; + project links"]
    STORE --> HL["pdf_highlight<br/>claim / method / limitation"]
```

<p align="center"><sub><b>Figure 1.</b> Module architecture. The CLI, MCP and GUI surfaces drive <code>core/</code>; search and enrichment feed URL discovery and authenticated download into the library.</sub></p>

- **One library, many projects.** Papers are stored once under `MASTER/<ID>/`; each project directory holds links to them. `library refresh` reconciles links and readable names and can rsync the library to other hosts.
- **Semantic PDF highlighting.** `scitex-scholar pdf highlight paper.pdf` marks each sentence as claim, method, limitation, supportive or contradicting citation, as standard PDF annotations on a copy. [Semantic highlighting](https://scitex-scholar.readthedocs.io/en/latest/semantic_highlight.html)
- **Citation verification.** `scitex_scholar.verify_cites` resolves every `\cite` in a manuscript against the bibliographic sources and writes a citation-status sidecar.
- **State location.** Library, cache and auth state live under `~/.scitex/scholar/`; override the root with `SCITEX_DIR`. [Environment variables](src/scitex_scholar/_skills/scitex-scholar/20_env-vars.md)

## Five Interfaces

<details open>
<summary><strong>Python API</strong> — <code>import scitex_scholar</code></summary>

<br>

`Scholar` (enrich, download, save, library), `Paper` / `Papers` (records and
export), `ScholarSearchEngine` (federated search), `to_bibtex` / `to_ris` /
`to_endnote` (formats), `CitationGraphBuilder` (citation graph).

[Find papers that cite a DOI](src/scitex_scholar/citation_graph/README.md#find-papers-citing-a-doi-with-openalex)
using the public OpenAlex API. For citation-similarity analysis with
`CitationGraphBuilder`, set up a
[running crossref-local server](src/scitex_scholar/citation_graph/README.md#backend).
`scitex-scholar list-python-apis -v` prints the full surface.

**[Full API reference](https://scitex-scholar.readthedocs.io/en/latest/api/index.html)**

</details>

<details>
<summary><strong>CLI</strong> — <code>scitex-scholar</code></summary>

<br>

```bash
scitex-scholar --help-recursive                 # every command
scitex-scholar paper fetch-batch --dois 10.1038/xxx --dois 10.1126/yyy --project demo
scitex-scholar library refresh demo --sync myhost
scitex-scholar library export demo --format bibtex
scitex-scholar auth status
```

Mutating verbs accept `--dry-run` and `-y/--yes`; read verbs support `--json`.

**[Full CLI reference](https://scitex-scholar.readthedocs.io/en/latest/cli.html)**

</details>

<details>
<summary><strong>MCP Server</strong> — <code>scitex-scholar mcp start</code></summary>

<br>

24 `scholar_*` tools for agents: search, DOI resolution, BibTeX enrichment,
PDF download and validation, highlighting, projects and async jobs.
`scitex-scholar mcp list-tools` lists them.

**[MCP reference](https://scitex-scholar.readthedocs.io/en/latest/mcp.html)**

</details>

<details>
<summary><strong>Web GUI</strong> — <code>scitex-scholar gui open</code></summary>

<br>

Browser GUI for the paper library and citation graph. See
[search pages](docs/gui/search-pages.md),
[details pane](docs/gui/details-pane.md) and
[graph library](docs/gui/graph-library.md).

</details>

<details>
<summary><strong>Skills</strong> — <code>scitex-scholar dev skills list</code></summary>

<br>

Workflow pages for agents: search, DOI resolution, enrichment, PDF download,
library management, authentication and semantic highlighting.
[Skill pages](src/scitex_scholar/_skills/scitex-scholar/SKILL.md)

</details>

## SciTeX Ecosystem

```mermaid
flowchart LR
    browser["scitex-browser"] -->|Playwright browser sessions| scholar["<b>scitex-scholar</b>"]
    writer["scitex-writer"] -->|"cite keys + .bib<br/>(check-citation-trust)"| scholar
    scholar -->|citations/v1 artifact<br/>via scitex_io.save| io["scitex-io"]
    io -->|save hook, no import| clew["scitex-clew"]
```

<p align="center"><sub><b>Figure 2.</b> scitex-scholar and the packages it is most often used with.</sub></p>

- **scitex-browser** owns browser automation; scholar drives it to authenticate and download PDFs.
- **scitex-writer** owns the manuscript; its `check-citation-trust` calls scholar's `verify_cites` to resolve each `\cite` against the real bibliographic record.
- **scitex-io** owns file saving; scholar writes the resolved-citation artifact (`scitex-clew/citations/v1`) through it.
- **scitex-clew** keeps the citation ledger. Its io-save observer ingests the artifact; scholar's citation code never imports clew. With `[all]`, scholar also uses clew to hash stored PDFs.

## Part of SciTeX

`scitex-scholar` is part of [**SciTeX**](https://scitex.ai).

>Four Freedoms for Scientific Research
>
>0. The freedom to **run** your research anywhere — your machine, your terms.
>1. The freedom to **study** how every step works — from raw data to final manuscript.
>2. The freedom to **redistribute** your workflows, not just your papers.
>3. The freedom to **modify** any module and share improvements with the community.
>
>AGPL-3.0 — because we believe research infrastructure deserves the same freedoms as the software it runs on.

---

<p align="center">
  <a href="https://scitex.ai" target="_blank"><img src="docs/scitex-icon-navy-inverted.png" alt="SciTeX" width="40"/></a>
</p>
