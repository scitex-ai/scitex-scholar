#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's scinapse.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Vincent Carret.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Copyright © 2019-2021 Vincent Carret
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

"""Python implementation of scinapse translator.

Original JavaScript: scinapse.js
Translator ID: 42680c5e-1ae8-4171-ab53-afe1d8e840d4

Scinapse (academic search engine) translator.
Key features:
- Line 42-44: detectWeb checks for /papers/ in URL
- Line 99: PDF URL from a[href*=".pdf"][target="_blank"]
- Line 103-106: BibTeX API at /api/citations/export
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class ScinapseTranslator:
    """Scinapse academic search engine translator."""

    LABEL = "scinapse"
    URL_TARGET_PATTERN = r"^https?://(www\.)?scinapse\.io/"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches Scinapse pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from Scinapse page.

        Scinapse PDFs are found via a[href*=".pdf"][target="_blank"] (line 99).
        """
        pdf_urls = []

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # Extract PDF URL (line 99)
        urls = await page.evaluate(
            """
            () => {
                const pdfUrls = [];

                // Standard PDF link pattern (line 99)
                const pdfLink = document.querySelector('a[href*=".pdf"][target="_blank"]');
                if (pdfLink && pdfLink.href) {
                    pdfUrls.push(pdfLink.href);
                }

                // Alternative: any PDF links
                const allPdfLinks = document.querySelectorAll('a[href*=".pdf"]');
                for (const link of allPdfLinks) {
                    if (link.href && !pdfUrls.includes(link.href)) {
                        pdfUrls.push(link.href);
                    }
                }

                // Check citation_pdf_url meta tag
                const pdfMeta = document.querySelector('meta[name="citation_pdf_url"]');
                if (pdfMeta && pdfMeta.content && !pdfUrls.includes(pdfMeta.content)) {
                    pdfUrls.push(pdfMeta.content);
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
        """Demonstration of ScinapseTranslator usage."""
        test_url = "https://www.scinapse.io/papers/2981511200"

        logger.info(f"Testing ScinapseTranslator with URL: {test_url}")
        logger.info(f"URL matches pattern: {ScinapseTranslator.matches_url(test_url)}\n")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to Scinapse page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = await ScinapseTranslator.extract_pdf_urls_async(page)

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(page, label="demo_scinapse_error")
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
