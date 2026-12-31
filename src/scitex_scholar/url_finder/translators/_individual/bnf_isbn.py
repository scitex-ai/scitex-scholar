#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Rewritten in Python from Zotero's BnF ISBN.js; recorded by scitex-scholar on 2026-10-24.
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

"""Python implementation of BnF ISBN Zotero translator.

Original JavaScript: ./src/zotero_translators_javascript/BnF ISBN.js
Translator type: Search (8) - ISBN lookup
Key logic:
- Line 44-46: detectSearch checks for ISBN
- Line 48-87: doSearch queries BnF SRU API with ISBN
- Line 50: API URL pattern
- Line 79-83: Loads MARCXML translator to process results

This is a search translator that looks up books by ISBN in the French National
Library (Bibliothèque nationale de France) catalogue.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List, Optional

import scitex_logging as slogging

logger = slogging.getLogger(__name__)

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class BnFISBNTranslator(BaseTranslator):
    """BnF ISBN search translator - Python implementation."""

    LABEL = "BnF ISBN"
    # Search translator - no target URL pattern
    URL_TARGET_PATTERN = r""
    TRANSLATOR_TYPE = "search"  # Type 8: Search

    @classmethod
    def matches_url(cls, url: str) -> bool:
        """Search translators don't match URLs.

        Args:
            url: URL to check

        Returns:
            False - search translators don't match URLs
        """
        return False

    @classmethod
    def detect_search(cls, isbn: Optional[str] = None) -> bool:
        """Check if search is possible with given ISBN.

        Corresponds to JS detectSearch() function (line 44).

        Args:
            isbn: ISBN to search for

        Returns:
            True if ISBN is provided
        """
        return bool(isbn)

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        """Extract PDF URLs - not applicable for search translators.

        Search translators retrieve metadata, not PDFs.

        Args:
            page: Playwright page (not used)

        Returns:
            Empty list - search translators don't extract PDFs
        """
        return []

    @classmethod
    def search_by_isbn(cls, isbn: str) -> str:
        """Generate BnF SRU API search URL for ISBN.

        Corresponds to JS doSearch() function (line 48-87).
        API endpoint: https://catalogue.bnf.fr/api/SRU

        Args:
            isbn: ISBN to search (will be cleaned)

        Returns:
            BnF SRU API search URL
        """
        # Clean ISBN (remove hyphens and spaces)
        clean_isbn = re.sub(r"[-\s]", "", isbn)

        # BnF SRU API query
        # Line 50: URL template with ISBN query
        url = (
            f"https://catalogue.bnf.fr/api/SRU?"
            f"version=1.2&"
            f"operation=searchRetrieve&"
            f"query=bib.isbn%20all%20%22{clean_isbn}%22"
        )

        return url


if __name__ == "__main__":
    """Demonstration of BnFISBNTranslator usage."""

    # Example ISBN
    test_isbn = "9781841692203"

    logger.info(f"Testing BnFISBNTranslator with ISBN: {test_isbn}")
    logger.info(f"Can search: {BnFISBNTranslator.detect_search(test_isbn)}\n")

    # Generate search URL
    search_url = BnFISBNTranslator.search_by_isbn(test_isbn)
    logger.info("BnF SRU API URL:")
    logger.info(f"  {search_url}\n")

    logger.info("Note: This is a search translator.")
    logger.info("To retrieve actual metadata, query the API URL and parse MARCXML response.")


# EOF
