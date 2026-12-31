#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2025-08-22 19:24:28 (ywatanabe)"
# File: src/scitex_scholar/examples/03_01-engine.py
# ----------------------------------------
from __future__ import annotations

import os

__FILE__ = __file__
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------

"""
Functionalities:
- Demonstrates ScholarEngine unified search capabilities
- Shows metadata retrieval by title and DOI
- Validates multi-engine aggregation results
- Displays comprehensive paper metadata structures

Dependencies:
- scripts:
  - None
- packages:
  - scitex, asyncio

Input:
- Paper titles and DOIs for search queries
- Search engine configurations

Output:
- Console output with detailed metadata from multiple engines
- Structured metadata showing engine sources and aggregated results
"""

"""Imports"""
import argparse
import asyncio
import time
from pprint import pprint
import scitex_logging as slogging
_console = slogging.getPlainConsole(__name__)

try:
    import scitex as stx
except ImportError:
    stx = None

"""Warnings"""

"""Parameters"""

"""Functions & Classes"""


async def search_by_queries(
    title: str = None, doi: str = None, use_cache: bool = False
) -> dict:
    """Demonstrate unified search capabilities.

    Parameters
    ----------
    title : str, optional
        Paper title to search for
    doi : str, optional
        DOI to search for
    use_cache : bool, default=False
        Whether to use cached results

    Returns
    -------
    dict
        Search results containing metadata from multiple engines
    """
    from scitex_scholar.metadata_engines.ScholarEngine import ScholarEngine

    # Default queries if not provided
    search_title = title or "Attention is All You Need"
    search_doi = doi or "10.1038/nature14539"

    _console.print(f"🔍 Initializing ScholarEngine (cache: {use_cache})...")
    engine = ScholarEngine(use_cache=use_cache)
    outputs = {}

    _console.print("🔍 Searching by title...")
    outputs["metadata_by_title"] = await engine.search_async(
        title=search_title,
    )

    _console.print("🔍 Searching by DOI...")
    outputs["metadata_by_doi"] = await engine.search_async(
        doi=search_doi,
    )

    for k, v in outputs.items():
        _console.print("=" * 50)
        _console.print(f"📊 {k.replace('_', ' ').title()}")
        _console.print("=" * 50)
        _console.print(v)
        time.sleep(1)

    return outputs


async def main_async(args) -> dict:
    """Main async function to demonstrate engine capabilities.

    Parameters
    ----------
    args : argparse.Namespace
        Command line arguments

    Returns
    -------
    dict
        Search results
    """
    _console.print("🔍 Scholar Engine Demonstration")
    _console.print("=" * 40)

    results = await search_by_queries(
        title=args.title, doi=args.doi, use_cache=not args.no_cache
    )

    _console.print("✅ Engine demonstration completed")
    return results


def main(args) -> int:
    """Main function wrapper for asyncio execution.

    Parameters
    ----------
    args : argparse.Namespace
        Command line arguments

    Returns
    -------
    int
        Exit status code (0 for success, 1 for failure)
    """
    try:
        asyncio.run(main_async(args))
        return 0
    except Exception as e:
        _console.print(f"❌ Error: {e}")
        return 1


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Demonstrate Scholar engine unified search capabilities"
    )
    parser.add_argument(
        "--title",
        "-t",
        type=str,
        default="Attention is All You Need",
        help="Paper title to search for (default: %(default)s)",
    )
    parser.add_argument(
        "--doi",
        "-d",
        type=str,
        default="10.1038/nature14539",
        help="DOI to search for (default: %(default)s)",
    )
    parser.add_argument(
        "--no_cache",
        "-nc",
        action="store_true",
        default=False,
        help="Disable caching for search engines (default: %(default)s)",
    )
    args = parser.parse_args()
    return args


def run_main() -> None:
    """Initialize scitex framework, run main function, and cleanup."""
    global CONFIG, CC, sys, plt

    import sys

    import matplotlib.pyplot as plt

    args = parse_args()

    CONFIG, sys.stdout, sys.stderr, plt, CC = stx.session.start(
        sys,
        plt,
        args=args,
        file=__FILE__,
        verbose=False,
        agg=True,
    )

    exit_status = main(args)

    stx.session.close(
        CONFIG,
        verbose=False,
        notify=False,
        message="",
        exit_status=exit_status,
    )


if __name__ == "__main__":
    run_main()

# EOF
