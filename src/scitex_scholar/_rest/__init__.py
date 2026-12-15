#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_scholar/_rest/__init__.py

"""The scholar REST API and MCP tools, declared once (scitex-sdk ``ApiPlugin``).

Published under the ``scitex.apis`` entry point as ``scholar``; any SciTeX
host serves it at ``/api/v1/scholar/`` through ``scitex_sdk.app.api_serve``
with no scholar-specific host code, and :func:`register_mcp` turns the same
operations into MCP tools named ``scholar_<resource>_<verb>``.

=============================  =============================================  ==============================
operation                      REST                                           scope
=============================  =============================================  ==============================
scholar.papers.list            GET  /api/v1/scholar/papers?q=...              scholar:papers:read
scholar.bibtex-entries.enrich  POST /api/v1/scholar/bibtex-entries/enrich     scholar:bibtex-entries:write
=============================  =============================================  ==============================

``scholar.papers.list`` is the successor of the legacy
``GET /api/v1/scholar/search/``: a cursor-paginated search in the v1
``{data, next_cursor, has_more}`` envelope, declared
``exposure="public_eligible"`` so a host may open it to anonymous callers in
its public tier. ``scholar.bibtex-entries.enrich`` takes BibTeX text in a JSON
body and answers the enriched text; it is a write (an Idempotency-Key is
required) because it spends external lookups on the caller's data.

This module needs scitex-sdk (the ``all`` extra); nothing else in
``scitex_scholar`` imports it. A host loads it through the entry point.
"""

from __future__ import annotations

try:
    from scitex_sdk.app.api_ops import ApiOperation, build_plugin
    from scitex_sdk.app.api_plugin import ApiError, ApiField, ApiSchema
except ImportError as exc:  # PS-233: fail loudly with the extra to install
    raise ImportError(
        "scitex_scholar._rest needs scitex-sdk, which is not installed. "
        "Install the optional stack: pip install 'scitex-scholar[all]'"
    ) from exc

ENRICHMENT = ApiSchema(
    "BibtexEnrichment",
    (
        ApiField("bibtex", "string", True, "The enriched BibTeX text"),
        ApiField("entries", "integer", True, "Entries read from the input"),
        ApiField("enriched", "integer", True, "Entries the lookup changed"),
        ApiField("timed_out", "integer", True, "Entries left as given at the deadline"),
        ApiField("skipped", "integer", True, "Input entries that could not be read"),
    ),
)

OPERATIONS = (
    ApiOperation(
        "scholar",
        "papers",
        "list",
        "scitex_scholar._rest._handlers:list_papers",
        summary="Search scholarly papers across public literature databases",
        params=(
            ApiField("q", "string", True, "Search query, e.g. 'sharp wave ripples'"),
            ApiField(
                "sources",
                "string",
                False,
                "Comma-separated sources: pubmed, arxiv, crossref, openalex, "
                "semantic (default: the host's tiered sources)",
            ),
            ApiField("year_min", "integer", False, "Earliest publication year"),
            ApiField("year_max", "integer", False, "Latest publication year"),
        ),
        errors=(
            ApiError("scholar.invalid_query", 400, "Blank query or bad year range"),
            ApiError("scholar.window_exceeded", 400, "Past the deepest page"),
            ApiError("scholar.search_timeout", 504, "The search did not finish"),
        ),
        paginated=True,
        default_limit=20,
        max_limit=100,
        rate_class="search",
        exposure="public_eligible",
    ),
    ApiOperation(
        "scholar",
        "bibtex-entries",
        "enrich",
        "scitex_scholar._rest._handlers:enrich_bibtex",
        summary=(
            "Enrich BibTeX entries with DOI, abstract and citation counts "
            "(metadata only; cite keys kept)"
        ),
        item=False,
        params=(ApiField("bibtex", "string", True, "BibTeX source text"),),
        response=ENRICHMENT,
        errors=(
            ApiError("scholar.invalid_bibtex", 400, "No BibTeX entry in the input"),
            ApiError("scholar.bibtex_too_large", 413, "The BibTeX text is too large"),
            ApiError("scholar.too_many_entries", 413, "Too many entries in one call"),
        ),
        compute_cost="standard",
    ),
)

PLUGIN = build_plugin("scholar", "SciTeX Scholar API", "1", OPERATIONS)


def register_mcp(mcp) -> list:
    """Register every operation as an MCP tool (``scholar_<resource>_<verb>``)."""
    try:
        from scitex_sdk.app.api_mcp import register_fastmcp
    except ImportError as exc:  # PS-233: fail loudly with the extra to install
        raise ImportError(
            "register_mcp needs scitex-sdk: pip install 'scitex-scholar[all]'"
        ) from exc

    return register_fastmcp(mcp, PLUGIN)


__all__ = ["OPERATIONS", "PLUGIN", "register_mcp"]

# EOF
