#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_scholar/_rest/_handlers.py

"""REST/MCP handlers: thin adapters over the Python API (:mod:`.._operations`).

Each takes the SDK's ``ApiCall`` (validated params), calls the matching
``scitex_scholar.<resource>_<verb>`` function and returns plain JSON data.
Authentication, scopes, rate limits, metering, idempotency and the error
envelope are the host's and the SDK's -- never handled here. A public-tier
call (``call.limits``) is held to that profile's wall time.
"""

from __future__ import annotations

try:
    from scitex_sdk.app.api_exec import ApiPage, ApiProblem
except ImportError as exc:  # PS-233: fail loudly with the extra to install
    raise ImportError(
        "scitex_scholar._rest needs scitex-sdk, which is not installed. "
        "Install the optional stack: pip install 'scitex-scholar[all]'"
    ) from exc

from .. import _operations as ops


def _deadline(call, default: float) -> float:
    limits = call.limits
    wall = limits.get("wall_seconds") if limits is not None else None
    return min(default, float(wall)) if wall else default


def _problem(exc: ops.ScholarInputError) -> ApiProblem:
    return ApiProblem(exc.status, exc.code, exc.detail)


def list_papers(call):
    p = call.params
    try:
        found = ops.papers_list(
            p.get("q", ""),
            sources=p.get("sources"),
            year_min=p.get("year_min"),
            year_max=p.get("year_max"),
            limit=call.limit,
            offset=call.offset,
            timeout=_deadline(call, ops.SEARCH_TIMEOUT_SECONDS),
        )
    except ops.ScholarInputError as exc:
        raise _problem(exc) from exc
    except ops.ScholarTimeout as exc:
        raise ApiProblem(
            504, "scholar.search_timeout", str(exc), retryable=True
        ) from exc
    return ApiPage(found["results"], has_more=found["has_more"])


def enrich_bibtex(call):
    try:
        return ops.bibtex_entries_enrich(
            call.params.get("bibtex", ""),
            timeout=_deadline(call, ops.ENRICH_TIMEOUT_SECONDS),
        )
    except ops.ScholarInputError as exc:
        raise _problem(exc) from exc


# EOF
