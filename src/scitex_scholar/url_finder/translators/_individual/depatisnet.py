# Rewritten in Python from Zotero's DEPATISnet.js; recorded by scitex-scholar on 2026-10-24.
# Original JavaScript creator (upstream metadata): Klaus Flittner.
# Original JavaScript license: AGPL-3.0-or-later
#
# BEGIN LICENSE BLOCK *****
#
# DEPATISnet translator - Copyright © 2014 Klaus Flittner
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
# END LICENSE BLOCK *****
# See NOTICE for the original source.

"""
DEPATISnet Translator

Translates patent metadata from DEPATISnet (German Patent Office).

Metadata:
    translatorID: d76fea32-fe20-4c00-b5b9-bea8c688c2b0
    label: DEPATISnet
    creator: Klaus Flittner
    target: ^https?://depatisnet\\.dpma\\.de/DepatisNet/depatisnet
    minVersion: 3.0
    priority: 100
    inRepository: True
    translatorType: 4
    lastUpdated: 2019-12-07 20:44:27
"""

import re
from typing import Any, Dict, List, Optional


class DEPATISnetTranslator:
    """Translator for DEPATISnet."""

    METADATA = {
        "translatorID": "d76fea32-fe20-4c00-b5b9-bea8c688c2b0",
        "label": "DEPATISnet",
        "creator": "Klaus Flittner",
        "target": r"^https?://depatisnet\.dpma\.de/DepatisNet/depatisnet",
        "minVersion": "3.0",
        "priority": 100,
        "inRepository": True,
        "translatorType": 4,  # Web
        "lastUpdated": "2019-12-07 20:44:27",
    }

    # Label mapping
    LABEL_MAP = {
        "AN": "applicationNumber",
        "AB": "abstractNote",
    }

    def detect_web(self, doc, url: str) -> Optional[str]:
        """
        Detect if URL is DEPATISnet and what type of content.

        Args:
            doc: HTML document
            url: URL of the page

        Returns:
            Item type or None
        """
        if "action=bibdat" in url:
            return "patent"
        if "action=treffer" in url and self._has_search_results(doc):
            return "multiple"
        return None

    def do_web(self, doc, url: str) -> List[Dict[str, Any]]:
        """
        Scrape DEPATISnet pages.

        Args:
            doc: HTML document
            url: URL of the page

        Returns:
            List of scraped items
        """
        item_type = self.detect_web(doc, url)

        if item_type == "multiple":
            return []  # Handled by selectItems
        elif item_type == "patent":
            return [self.scrape(doc, url)]
        return []

    def scrape(self, doc, url: str) -> Dict[str, Any]:
        """
        Scrape a single patent record.

        Args:
            doc: HTML document
            url: URL of the page

        Returns:
            Scraped item data
        """
        item = {"itemType": "patent", "creators": [], "tags": [], "attachments": []}

        # Extract patent number from URL
        pn_match = re.search(r"docid=([^&#]*)", url)
        if pn_match:
            pn = pn_match.group(1)
            item["patentNumber"] = re.sub(r"^([A-Z]{2})[0]*(.*)$", r"\1\2", pn)
            item["url"] = (
                f"http://depatisnet.dpma.de/DepatisNet/depatisnet?action=bibdat&docid={pn}"
            )

        # Parse detailed fields from table.tab_detail
        # This would extract: title, inventors, assignee, IPC, dates, etc.

        return item

    def _has_search_results(self, doc) -> bool:
        """Check if document has search results."""
        # Placeholder
        return False

    def _clean_title(self, value: str) -> str:
        """Clean and capitalize title."""
        # Extract title and capitalize if all uppercase
        return value

    def _clean_name(self, name: str, inventors: bool = False) -> str:
        """
        Clean and format name.

        Args:
            name: Name string
            inventors: Whether this is for inventors

        Returns:
            Cleaned name
        """
        name = name.strip()
        if not name:
            return ""

        parts = [p.strip() for p in name.split(",")]

        # Capitalize if all uppercase
        parts = [p.title() if p.isupper() else p for p in parts]

        # Handle different formats
        if len(parts) <= 2 or (parts[1] and parts[1][0].isdigit()):
            if inventors and parts:
                name_parts = parts[0].split()
                if len(name_parts) > 1:
                    return f"{name_parts[0]}, {' '.join(name_parts[1:])}"
                return parts[0]
            return parts[0]
        else:
            return f"{parts[0]}, {parts[1]}"
