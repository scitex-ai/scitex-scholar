#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Timestamp: "2025-08-22 08:02:27 (ywatanabe)"
# File: src/scitex_scholar/examples/04_01-url.py
# ----------------------------------------
from __future__ import annotations

import os

__FILE__ = __file__
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------

"""
Functionalities:
- Demonstrates ScholarURLFinder capabilities for PDF discovery
- Shows URL resolution through multiple methods (DOI, OpenURL, Zotero translators)
- Validates authenticated browser context for URL finding
- Displays comprehensive URL finding results

Dependencies:
- scripts:
  - None
- packages:
  - scitex, asyncio

Input:
- DOI for URL resolution
- Authenticated browser context

Output:
- Console output with discovered URLs and their sources
- PDF URLs from multiple discovery methods
"""

"""Imports"""
import argparse
import asyncio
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


async def demonstrate_url_finding(doi: str = None, use_cache: bool = False) -> dict:
    """Demonstrate URL finding capabilities.

    Parameters
    ----------
    doi : str, optional
        DOI to find URLs for
    use_cache : bool, default=False
        Whether to use cached results

    Returns
    -------
    dict
        URL finding results
    """
    from scitex_scholar import (
        ScholarAuthManager,
        ScholarBrowserManager,
        ScholarURLFinder,
    )

    search_doi = doi or "10.1016/j.smrv.2020.101353"

    _console.print("🌐 Initializing authenticated browser context...")
    auth_manager = ScholarAuthManager()
    browser_manager = ScholarBrowserManager(
        auth_manager=auth_manager,
        browser_mode="interactive",
        chrome_profile_name="system",
    )
    (
        browser,
        context,
    ) = await browser_manager.get_authenticated_browser_and_context_async()

    _console.print(f"🔍 Creating URL finder (cache: {use_cache})...")
    url_finder = ScholarURLFinder(context, use_cache=use_cache)

    _console.print(f"🔗 Finding URLs for DOI: {search_doi}")
    urls = await url_finder.find_urls(doi=search_doi)

    _console.print("📊 URL Finding Results:")
    _console.print("=" * 50)
    _console.print(urls)

    return urls


async def main_async(args) -> dict:
    """Main async function to demonstrate URL finding.

    Parameters
    ----------
    args : argparse.Namespace
        Command line arguments

    Returns
    -------
    dict
        URL finding results
    """
    _console.print("🔗 Scholar URL Finder Demonstration")
    _console.print("=" * 40)

    results = await demonstrate_url_finding(doi=args.doi, use_cache=not args.no_cache)

    _console.print("✅ URL finding demonstration completed")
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
        description="Demonstrate Scholar URL finding capabilities"
    )
    parser.add_argument(
        "--doi",
        "-d",
        type=str,
        # default="10.1016/j.smrv.2020.101353",
        default="10.1016/j.neubiorev.2020.07.005",
        help="DOI to find URLs for (default: %(default)s)",
    )
    # https://doi.org/10.1016/j.neubiorev.2020.07.005
    # Should be pdf_url: https://example.org/papers/a.pdf

    # https://doi.org/10.1016/j.smrv.2020.101353
    # Should be pdf_url: https://example.org/papers/b.pdf

    # https://doi.org/10.1016/j.neuroimage.2021.118403
    # Should be pdf_url: https://example.org/papers/c.pdf

    # https://doi.org/10.1016/j.neuroimage.2021.118573
    # https://example.org/papers/d.pdf

    # https://doi.org/10.1523/eneuro.0334-16.2016
    # https://www.eneuro.org/content/eneuro/3/6/ENEURO.0334-16.2016.full.pdf

    # https://doi.org/10.1016/j.neuroimage.2019.116178
    # https://example.org/papers/f.pdf

    parser.add_argument(
        "--no-cache",
        "-nc",
        action="store_true",
        default=False,
        help="Disable caching for URL finder (default: %(default)s)",
    )
    args = parser.parse_args()
    stx.str.printc(args, c="yellow")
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

# src/scitex_scholar/examples/04_01-url.py  --no-cache

# EOF
