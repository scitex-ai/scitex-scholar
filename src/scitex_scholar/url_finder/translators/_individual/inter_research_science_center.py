#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's Inter-Research Science Center.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Philipp Zumstein.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Copyright © 2017 Philipp Zumstein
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

"""Python implementation of Inter-Research Science Center translator.

Original JavaScript: Inter-Research Science Center.js
Translator ID: 0eeb2ac0-fbaf-4994-b98f-203d273eb9fa

Inter-Research Science Center translator.
Key features:
- Line 44: Uses citation_title meta tag for detection
- Line 86-106: Uses Embedded Metadata translator
- Line 154-160: PDF and snapshot attachments
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class InterResearchScienceCenterTranslator:
    """Inter-Research Science Center translator."""

    LABEL = "Inter-Research Science Center"
    URL_TARGET_PATTERN = r"^https?://www\.int-res\.com/"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches Inter-Research Science Center pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from Inter-Research Science Center page.

        Inter-Research provides PDF URLs via citation_pdf_url meta tag.
        """
        pdf_urls = []

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # Extract PDF URL from meta tags and direct links
        urls = await page.evaluate(
            """
            () => {
                const pdfUrls = [];

                // Check for citation_pdf_url meta tag (standard for embedded metadata)
                const pdfMeta = document.querySelector('meta[name="citation_pdf_url"]');
                if (pdfMeta && pdfMeta.content) {
                    pdfUrls.push(pdfMeta.content);
                }

                // Look for direct PDF links
                const pdfLinks = document.querySelectorAll('a[href*=".pdf"]');
                for (const link of pdfLinks) {
                    if (link.href && !pdfUrls.includes(link.href)) {
                        pdfUrls.push(link.href);
                    }
                }

                // Look for download/PDF buttons
                const downloadLinks = document.querySelectorAll('a[href*="pdf"], a[href*="download"]');
                for (const link of downloadLinks) {
                    if (link.href && link.href.includes('pdf') && !pdfUrls.includes(link.href)) {
                        pdfUrls.push(link.href);
                    }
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
        """Demonstration of InterResearchScienceCenterTranslator usage."""
        test_url = "http://www.int-res.com/abstracts/meps/v403/p13-27/"

        logger.info(f"Testing InterResearchScienceCenterTranslator with URL: {test_url}")
        logger.info(
            f"URL matches pattern: {InterResearchScienceCenterTranslator.matches_url(test_url)}\n"
        )

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to Inter-Research Science Center page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = (
                    await InterResearchScienceCenterTranslator.extract_pdf_urls_async(page)
                )

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(page, label="demo_inter_research_error")
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
