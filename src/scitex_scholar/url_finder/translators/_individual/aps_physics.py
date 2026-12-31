#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's APS-Physics.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Will Shanks and Abe Jellinek.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Copyright © 2021 Abe Jellinek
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

"""Python implementation of APS-Physics translator.

Original JavaScript: APS-Physics.js
Translator ID: f318ab1e-71c6-4f67-8ac3-4b1144e5bf4e

APS-Physics (American Physical Society Physics magazine) translator.
Key features:
- Line 40-42: detectWeb checks for citation_title meta tag
- Line 82-96: PDF URL pattern: https://physics.aps.org/articles/pdf/{DOI}
- Line 52: Multiple results from h3.feed-item-title > a[href*="/articles/"]
"""

import re
from typing import List

import scitex_logging as slogging
from playwright.async_api import Page

logger = slogging.getLogger(__name__)


class APSPhysicsTranslator:
    """APS-Physics (American Physical Society Physics) translator."""

    LABEL = "APS-Physics"
    URL_TARGET_PATTERN = r"^https?://(www\.)?(physics)\.aps\.org/"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches APS-Physics pattern."""
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from APS-Physics page.

        APS-Physics uses a standard pattern: https://physics.aps.org/articles/pdf/{DOI}
        """
        pdf_urls = []

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # Extract DOI and construct PDF URL (line 82-96)
        urls = await page.evaluate(
            r"""
            () => {
                const pdfUrls = [];

                // Look for DOI in citation meta tag or DOI link
                let doi = null;

                // Try citation_doi meta tag
                const doiMeta = document.querySelector('meta[name="citation_doi"]');
                if (doiMeta && doiMeta.content) {
                    doi = doiMeta.content;
                }

                // Try DOI link (line 83)
                if (!doi) {
                    const doiLink = document.querySelector('a[href*="link.aps.org/doi"]');
                    if (doiLink && doiLink.href) {
                        const match = doiLink.href.match(/doi\/(10\.\d+\/[^\s]+)/);
                        if (match) {
                            doi = match[1];
                        }
                    }
                }

                // Construct PDF URL (line 95)
                if (doi) {
                    pdfUrls.push(`https://physics.aps.org/articles/pdf/${doi}`);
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
        """Demonstration of APSPhysicsTranslator usage."""
        test_url = "https://physics.aps.org/articles/v5/100"

        logger.info(f"Testing APSPhysicsTranslator with URL: {test_url}")
        logger.info(f"URL matches pattern: {APSPhysicsTranslator.matches_url(test_url)}\n")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()
            try:
                logger.info("Navigating to APS-Physics page...")
                await page.goto(test_url, timeout=60000)
                await page.wait_for_load_state("domcontentloaded")

                logger.info("Extracting PDF URLs...")
                pdf_urls = await APSPhysicsTranslator.extract_pdf_urls_async(page)

                logger.info("\nResults:")
                logger.info(f"  Found {len(pdf_urls)} PDF URL(s)")
                for url in pdf_urls:
                    logger.info(f"  - {url}")
            except Exception:
                from scitex_browser.debugging import capture_debug_artifacts_async

                await capture_debug_artifacts_async(
                    page, label="demo_aps_physics_error"
                )
                raise
            finally:
                await browser.close()

    asyncio.run(main())


# EOF
