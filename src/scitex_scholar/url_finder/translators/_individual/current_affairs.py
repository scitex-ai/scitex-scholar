# Rewritten in Python from Zotero's Current Affairs.js; recorded by scitex-scholar on 2026-10-24.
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

"""
Current Affairs Translator

Translates Current Affairs magazine articles to Zotero format.

Metadata:
    translatorID: f16f8542-9038-492d-8669-7ffe40869294
    label: Current Affairs
    creator: Abe Jellinek
    target: ^https?://www\\.currentaffairs\\.org/
    minVersion: 3.0
    priority: 100
    inRepository: True
    translatorType: 4
    browserSupport: gcsibv
    lastUpdated: 2021-08-07 00:42:35
"""

import re
from typing import Any, Dict, List

from bs4 import BeautifulSoup


class CurrentAffairsTranslator:
    """Translator for Current Affairs magazine articles."""

    METADATA = {
        "translatorID": "f16f8542-9038-492d-8669-7ffe40869294",
        "label": "Current Affairs",
        "creator": "Abe Jellinek",
        "target": r"^https?://www\.currentaffairs\.org/",
        "minVersion": "3.0",
        "priority": 100,
        "inRepository": True,
        "translatorType": 4,
        "browserSupport": "gcsibv",
        "lastUpdated": "2021-08-07 00:42:35",
    }

    def detect_web(self, doc: BeautifulSoup, url: str) -> str:
        """Detect if the page is a magazine article."""
        if doc.select_one("h1.title") and doc.select_one(".primary"):
            return "magazineArticle"
        return ""

    def do_web(self, doc: BeautifulSoup, url: str) -> List[Dict[str, Any]]:
        """Extract article data."""
        if self.detect_web(doc, url):
            return [self.scrape(doc, url)]
        return []

    def scrape(self, doc: BeautifulSoup, url: str) -> Dict[str, Any]:
        """Scrape article data from the document."""
        item = {
            "itemType": "magazineArticle",
            "publicationTitle": "Current Affairs",
            "language": "en",
            "ISSN": "2471-2647",
            "url": re.sub(r"[#?].*$", "", url),  # Remove query params and anchors
            "creators": [],
            "tags": [],
            "attachments": [],
        }

        # Extract title
        title_elem = doc.select_one("h1.title")
        if title_elem:
            item["title"] = title_elem.get_text(strip=True)

        # Extract abstract from meta description
        description_meta = doc.find("meta", {"name": "description"})
        if description_meta and description_meta.get("content"):
            item["abstractNote"] = description_meta["content"]

        # Extract issue
        issue_input = doc.select_one("#wpIssueName")
        if issue_input and issue_input.get("value"):
            item["issue"] = issue_input["value"]

        # Extract date from dateline
        dateline_elem = doc.select_one(".dateline span")
        if dateline_elem:
            date_text = dateline_elem.get_text(strip=True)
            # Convert to ISO format if possible
            item["date"] = date_text

        # Extract authors from bylines
        for byline in doc.select(".primary .bylines li"):
            author_name = byline.get_text(strip=True)
            if author_name:
                item["creators"].append(self._clean_author(author_name, "author"))

        # Add snapshot attachment
        item["attachments"].append(
            {"title": "Snapshot", "mimeType": "text/html", "url": url}
        )

        return item

    def _clean_author(self, name: str, creator_type: str) -> Dict[str, Any]:
        """Parse author name into first and last name."""
        name = name.strip()
        parts = name.split()

        if len(parts) >= 2:
            return {
                "firstName": " ".join(parts[:-1]),
                "lastName": parts[-1],
                "creatorType": creator_type,
            }
        else:
            return {"lastName": name, "creatorType": creator_type, "fieldMode": True}
