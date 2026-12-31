#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's zbMATH.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Philipp Zumstein.
# Original JavaScript license: AGPL-3.0-or-later
# ***** BEGIN LICENSE BLOCK *****
#
# zbMATH Translator, Copyright © 2014 Philipp Zumstein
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
# ***** END LICENSE BLOCK *****
# See NOTICE for the original source.

"""Python implementation of zbMATH translator.

Original JavaScript: zbMATH.js
Translator ID: 1d84c107-9dbb-4b87-8208-e3632b87889f

zbMATH is a mathematics bibliography database.
Key features:
- Line 97-105: BibTeX export via /bibtex/ links
- Line 48-66: detectWeb based on URL patterns
- Line 123-135: PDF URLs from download links
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class ZbMATHTranslator:
    """zbMATH mathematics bibliography translator."""

    LABEL = "zbMATH"
    URL_TARGET_PATTERN = r"^https?://(www\.)?zbmath\.org/"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches zbMATH pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from zbMATH page."""
        pdf_urls = []

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # Extract PDF URLs from download links
        urls = await page.evaluate(
            """
            () => {
                const pdfUrls = [];

                // Look for PDF download links
                const links = document.querySelectorAll('a[href*=".pdf"], a[href*="/pdf/"]');
                for (const link of links) {
                    if (link.href && !pdfUrls.includes(link.href)) {
                        pdfUrls.push(link.href);
                    }
                }

                // Check for DOI links that might lead to PDFs
                const doiLinks = document.querySelectorAll('a[href*="doi.org"]');
                for (const link of doiLinks) {
                    // Note: DOI links typically require resolver
                    // This is just marking their presence
                }

                return pdfUrls;
            }
        """
        )

        pdf_urls.extend(urls)
        return pdf_urls


if __name__ == "__main__":
    import asyncio

    from playwright.async_api import async_playwright

    async def main():
        """Demonstration of ZbMATHTranslator usage."""
        test_url = "https://zbmath.org/?q=euler"

        logger.info(f"Testing ZbMATHTranslator with URL: {test_url}")
        logger.info(f"URL matches pattern: {ZbMATHTranslator.matches_url(test_url)}\n")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to zbMATH page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = await ZbMATHTranslator.extract_pdf_urls_async(page)

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(page, label="demo_zbmath_error")
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
