#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's GMS German Medical Science.js; recorded by scitex-scholar on 2026-10-24.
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

"""Python implementation of GMS German Medical Science translator.

Original JavaScript: GMS German Medical Science.js
Translator ID: 8d5984e8-3ba9-4faa-8b84-a58adae56439

GMS German Medical Science translator.
Key features:
- Line 40-42: detectWeb checks for /journals/ or /meetings/ in URL
- Line 86: XML export via format_xml link
- Line 136-139: PDF and snapshot attachments
- Pattern: www.egms.de/static/(de|en)/
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class GMSGermanMedicalScienceTranslator:
    """GMS German Medical Science translator."""

    LABEL = "GMS German Medical Science"
    URL_TARGET_PATTERN = r"^https?://www\.egms\.de/static/(de|en)/"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches GMS German Medical Science pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from GMS German Medical Science page.

        GMS provides PDF links directly on the page.
        """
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

                // Look for PDF download links (standard pattern)
                const pdfLinks = document.querySelectorAll('a[href*=".pdf"], a.format_pdf');
                for (const link of pdfLinks) {
                    if (link.href && !pdfUrls.includes(link.href)) {
                        pdfUrls.push(link.href);
                    }
                }

                // Look for download section links
                const downloadLinks = document.querySelectorAll('a[class*="format"]');
                for (const link of downloadLinks) {
                    if (link.href && link.href.includes('.pdf') && !pdfUrls.includes(link.href)) {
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
        """Demonstration of GMSGermanMedicalScienceTranslator usage."""
        test_url = "https://www.egms.de/static/de/journals/gms/2017-15/000242.shtml"

        logger.info(f"Testing GMSGermanMedicalScienceTranslator with URL: {test_url}")
        logger.info(
            f"URL matches pattern: {GMSGermanMedicalScienceTranslator.matches_url(test_url)}\n"
        )

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to GMS German Medical Science page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = await GMSGermanMedicalScienceTranslator.extract_pdf_urls_async(
                    page
                )

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(page, label="demo_gms_error")
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
