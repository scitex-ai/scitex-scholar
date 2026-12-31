#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's SSRN.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Sebastian Karcher.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# Copyright © 2013-2022 Sebastian Karcher and Abe Jellinek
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

# Timestamp: "2025-10-09 23:39:08 (ywatanabe)"
# File: src/scitex_scholar/url_finder/translators/_individual/ssrn.py
# ----------------------------------------
from __future__ import annotations

import os

__FILE__ = "./src/zotero_translators_python/individual/ssrn.py"
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------
"""SSRN translator."""

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class SSRNTranslator(BaseTranslator):
    """SSRN."""

    LABEL = "SSRN"
    URL_TARGET_PATTERN = r"^https?://(www|papers|hq)\.ssrn\.com/"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from SSRN paper page.

        Based on JavaScript translator scrape() function, line 124:
        var pdfURL = attr(doc, 'a.primary[data-abstract-id]', 'href');

        Matches JavaScript implementation exactly - no fallbacks.
        """
        pdf_urls = []

        try:
            # Extract the correct PDF URL from the download button
            # JavaScript line 124: var pdfURL = attr(doc, 'a.primary[data-abstract-id]', 'href');
            pdf_url = await page.locator(
                "a.primary[data-abstract-id]"
            ).first.get_attribute("href", timeout=5000)

            if pdf_url:
                # Make absolute URL if relative
                if pdf_url.startswith("/"):
                    base_url = await page.evaluate("window.location.origin")
                    pdf_url = f"{base_url}{pdf_url}"
                pdf_urls.append(pdf_url)
        except Exception:
            # No fallback - matches JavaScript behavior
            pass

        return pdf_urls


# EOF
