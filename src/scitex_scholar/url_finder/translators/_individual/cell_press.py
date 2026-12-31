#!/usr/bin/env python3
# Rewritten in Python from Zotero's Cell Press.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Michael Berkowitz, Sebastian Karcher, Aurimas Vinckevicius.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Cell Journals Translator
# Copyright © 2011 Sebastian Karcher and Aurimas Vinckevicius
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

"""Cell Press translator.

Based on Zotero Cell Press translator by Michael Berkowitz, Sebastian Karcher,
and Aurimas Vinckevicius.

Cell Press journals include: Cell, Neuron, Immunity, Molecular Cell, etc.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class CellPressTranslator(BaseTranslator):
    """Cell Press PDF URL extractor.

    Handles journals from cell.com including:
    - Cell, Neuron, Immunity, Current Biology, etc.

    Strategy:
    1. Look for citation_pdf_url meta tag
    2. Look for direct PDF download links
    3. Construct PDF URL from article URL pattern
    """

    LABEL = "Cell Press"
    URL_TARGET_PATTERN = r"^https?://([a-zA-Z0-9-]+\.)?cell\.com(/.*)?$"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from Cell Press pages.

        Args:
            page: Playwright Page object on a cell.com article page

        Returns:
            List of PDF URL strings
        """
        pdf_urls = []
        current_url = page.url

        # Strategy 1: Look for citation_pdf_url meta tag
        try:
            pdf_meta = await page.evaluate(
                """
                () => {
                    const meta = document.querySelector('meta[name="citation_pdf_url"]');
                    return meta ? meta.getAttribute('content') : null;
                }
            """
            )
            if pdf_meta:
                pdf_urls.append(pdf_meta)
        except Exception:
            pass

        # Strategy 2: Look for PDF download links on the page
        try:
            pdf_links = await page.evaluate(
                """
                () => {
                    const links = [];
                    // Look for PDF download buttons/links
                    const selectors = [
                        'a[href*="/pdf/"]',
                        'a[href*=".pdf"]',
                        'a.article-tools__item--pdf',
                        'a[data-action="download-pdf"]',
                        'a[title*="PDF"]',
                        'a.pdfLink',
                        'a[href*="pdfft"]',
                    ];
                    for (const selector of selectors) {
                        document.querySelectorAll(selector).forEach(el => {
                            const href = el.getAttribute('href');
                            if (href && !links.includes(href)) {
                                links.push(href);
                            }
                        });
                    }
                    return links;
                }
            """
            )
            for link in pdf_links or []:
                # Make absolute URL if relative
                if link.startswith("/"):
                    link = f"https://www.cell.com{link}"
                if link not in pdf_urls:
                    pdf_urls.append(link)
        except Exception:
            pass

        # Strategy 3: Construct PDF URL from article URL pattern
        # Cell Press URLs: https://www.cell.com/{journal}/fulltext/{article-id}
        # PDF URLs: https://www.cell.com/{journal}/pdf/{article-id}.pdf
        try:
            fulltext_match = re.search(
                r"cell\.com/([^/]+)/fulltext/(S[\d-]+\(\d+\)[\d-]+)", current_url
            )
            if fulltext_match:
                journal = fulltext_match.group(1)
                article_id = fulltext_match.group(2)
                constructed_pdf = f"https://www.cell.com/{journal}/pdf/{article_id}.pdf"
                if constructed_pdf not in pdf_urls:
                    pdf_urls.append(constructed_pdf)

            # Alternative pattern: /pii/ URLs
            pii_match = re.search(r"cell\.com/([^/]+)/pii/(S[\d]+)", current_url)
            if pii_match:
                journal = pii_match.group(1)
                pii = pii_match.group(2)
                constructed_pdf = f"https://www.cell.com/{journal}/pdf/{pii}.pdf"
                if constructed_pdf not in pdf_urls:
                    pdf_urls.append(constructed_pdf)
        except Exception:
            pass

        # Strategy 4: Look for ScienceDirect-style PDF links
        # Cell Press uses ScienceDirect backend
        try:
            sd_links = await page.evaluate(
                """
                () => {
                    const links = [];
                    // ScienceDirect PDF patterns
                    document.querySelectorAll('a[href*="sciencedirect"]').forEach(el => {
                        const href = el.getAttribute('href');
                        if (href && href.includes('pdf')) {
                            links.push(href);
                        }
                    });
                    // Look for pdfft (PDF full text) links
                    document.querySelectorAll('a[href*="pdfft"]').forEach(el => {
                        const href = el.getAttribute('href');
                        if (href) links.push(href);
                    });
                    return links;
                }
            """
            )
            for link in sd_links or []:
                if link not in pdf_urls:
                    pdf_urls.append(link)
        except Exception:
            pass

        return pdf_urls
