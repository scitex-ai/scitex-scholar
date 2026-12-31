#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's Frontiers.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Abe Jellinek.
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

"""Frontiers translator.

Based on Frontiers.js (lines 1-667)
Author: Abe Jellinek
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class FrontiersTranslator(BaseTranslator):
    """Frontiers translator for frontiersin.org.

    Extracts PDF URLs from Frontiers journal articles.
    Based on JavaScript implementation lines 214-219.
    """

    LABEL = "Frontiers"
    URL_TARGET_PATTERN = r"^https?://[^./]+\.frontiersin\.org/"
    ARTICLE_BASEURL = "https://www.frontiersin.org/articles"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Check if URL matches Frontiers pattern.

        Args:
            url: URL to check

        Returns:
            True if URL matches frontiersin.org domains
        """
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    def _extract_doi(cls, url: str) -> str:
        """Extract DOI from Frontiers URL.

        Based on JavaScript getDOI() function (lines 225-228).

        Args:
            url: Frontiers article URL

        Returns:
            DOI string (e.g., "10.3389/fnins.2024.1417748") or empty string
        """
        # Pattern: https://[subdomain].frontiersin.org/[journals/name/]articles/(DOI)
        match = re.search(
            r"https://[^/]+\.frontiersin\.org/(?:journals/[^/]+/)?articles?/(10\.\d{4,}/[^/]+)",
            url,
        )
        return match.group(1) if match else ""

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs from Frontiers article page.

        Based on JavaScript finalizeItem() function (lines 214-219).
        PDF URL format: https://www.frontiersin.org/articles/{DOI}/pdf

        Args:
            page: Playwright page object

        Returns:
            List containing PDF URL if DOI found, empty list otherwise
        """
        pdf_urls = []

        # Get current page URL
        url = page.url

        # Extract DOI from URL
        doi = cls._extract_doi(url)

        if doi:
            # Construct PDF URL using DOI
            # Based on JavaScript line 217: `${ARTICLE_BASEURL}/${doi}/pdf`
            pdf_url = f"{cls.ARTICLE_BASEURL}/{doi}/pdf"
            pdf_urls.append(pdf_url)

        return pdf_urls
