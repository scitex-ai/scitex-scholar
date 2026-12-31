#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's IEEE Computer Society.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Philipp Zumstein.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Copyright © 2016 Philipp Zumstein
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

"""Python implementation of IEEE Computer Society translator.

Original JavaScript: IEEE Computer Society.js
Translator ID: 8d72adbc-376c-4a33-b6be-730bc235190f

IEEE Computer Society translator.
Key features:
- Line 114-126: BibTeX import from bibtex link
- Line 194-200: PDF URL from panel-body PDF link
- Complex target pattern for computer.org domains
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class IEEEComputerSocietyTranslator:
    """IEEE Computer Society translator."""

    LABEL = "IEEE Computer Society"
    URL_TARGET_PATTERN = r"^https?://(www[0-9]?|search[0-9]?)\.computer\.org/(csdl/(mags/[0-9a-z/]+|trans/[0-9a-z/]+|letters/[0-9a-z]+|proceedings/[0-9a-z/]+|doi|abs/proceedings)|search/results|portal/web/computingnow/.*content\?)"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches IEEE Computer Society pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from IEEE Computer Society page.

        IEEE Computer Society PDFs are found in panel-body sections (line 194).
        """
        pdf_urls = []

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # Extract PDF URL from panel-body (line 194)
        urls = await page.evaluate(
            """
            () => {
                const pdfUrls = [];

                // Standard PDF link in panel-body (line 194)
                const pdfLink = document.querySelector('div.panel-body a[href*="PDF"]');
                if (pdfLink && pdfLink.href) {
                    pdfUrls.push(pdfLink.href);
                }

                // Alternative: direct PDF links
                const directPdfLinks = document.querySelectorAll('a[href*=".pdf"]');
                for (const link of directPdfLinks) {
                    if (link.href && !pdfUrls.includes(link.href)) {
                        pdfUrls.push(link.href);
                    }
                }

                // Look for download section
                const downloadLinks = document.querySelectorAll('a[href*="download"]');
                for (const link of downloadLinks) {
                    if (link.href && link.textContent &&
                        link.textContent.toLowerCase().includes('pdf') &&
                        !pdfUrls.includes(link.href)) {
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
        """Demonstration of IEEEComputerSocietyTranslator usage."""
        test_url = (
            "https://www.computer.org/csdl/trans/ta/2012/01/tta2012010003-abs.html"
        )

        logger.info(f"Testing IEEEComputerSocietyTranslator with URL: {test_url}")
        logger.info(
            f"URL matches pattern: {IEEEComputerSocietyTranslator.matches_url(test_url)}\n"
        )

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to IEEE Computer Society page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = await IEEEComputerSocietyTranslator.extract_pdf_urls_async(page)

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(page, label="demo_ieee_computer_society_error")
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
