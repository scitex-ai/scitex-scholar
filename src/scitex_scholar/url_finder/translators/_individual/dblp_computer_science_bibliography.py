#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's DBLP Computer Science Bibliography.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Sebastian Karcher, Philipp Zumstein, and Abe Jellinek.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Copyright © 2011-2021 Sebastian Karcher, Philipp Zumstein, and Abe Jellinek
#
# This file is part of Zotero.
#
# Zotero is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Zotero is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with Zotero. If not, see <http://www.gnu.org/licenses/>.
#
# END LICENSE BLOCK *****
# See NOTICE for the original source.

"""Python implementation of DBLP Computer Science Bibliography translator.

Original JavaScript: DBLP Computer Science Bibliography.js
Translator ID: 625c6435-e235-4402-a48f-3095a9c1a09c

DBLP extracts BibTeX from embedded <pre> tags.
Key features:
- Line 67-68: BibTeX data in #bibtex-section > pre
- Line 39-63: detectWeb based on URL patterns
- Line 96-130: Handles both single entry and crossref (conferences/books)
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class DBLPTranslator:
    """DBLP Computer Science Bibliography translator."""

    LABEL = "DBLP Computer Science Bibliography"
    URL_TARGET_PATTERN = (
        r"^https?://(www\.)?(dblp\d?(\.org|\.uni-trier\.de/|\.dagstuhl\.de/))"
    )

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches DBLP pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from DBLP page.

        DBLP typically doesn't host PDFs but links to them via 'ee' field
        in BibTeX which becomes 'url' in the parsed data.
        """
        pdf_urls = []

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # Extract URLs from BibTeX data
        bibtex_data = await page.evaluate(
            """
            () => {
                const pre = document.querySelector('#bibtex-section > pre');
                if (!pre) return null;
                return pre.textContent;
            }
        """
        )

        if bibtex_data:
            # Look for ee (electronic edition) or url fields
            # ee = {http://...} or url = {http://...}
            url_match = re.search(
                r"(?:ee|url)\s*=\s*\{([^}]+)\}", bibtex_data, re.IGNORECASE
            )
            if url_match:
                url = url_match.group(1).strip()
                # Check if it's a PDF
                if ".pdf" in url.lower():
                    pdf_urls.append(url)

        return pdf_urls


if __name__ == "__main__":
    import asyncio

    from playwright.async_api import async_playwright

    async def main():
        """Demonstration of DBLPTranslator usage."""
        test_url = "https://dblp.org/rec/journals/cssc/XuY12.html?view=bibtex"

        logger.info(f"Testing DBLPTranslator with URL: {test_url}")
        logger.info(f"URL matches pattern: {DBLPTranslator.matches_url(test_url)}\n")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to DBLP page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = await DBLPTranslator.extract_pdf_urls_async(page)

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(page, label="demo_dblp_error")
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
