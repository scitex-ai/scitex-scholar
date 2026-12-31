#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# URL target adapted from Zotero's TalisPrism.js.
# Original JavaScript license: GPL-3.0-or-later
# TalisPrism translator.
# Version 1.1
# By William Smith (http://www.willsmith.org/contactme)
# and Emma Reisz
#
# TalisPrism is a library management system used by a number of universities
# and public bodies in the UK, Ireland and elsewhere.
# For example: http://qu-prism.qub.ac.uk/TalisPrism/
# and http://http://star.shef.ac.uk/TalisPrism/
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

"""TalisPrism translator."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class TalisprismTranslator(BaseTranslator):
    """TalisPrism."""

    LABEL = "TalisPrism"
    URL_TARGET_PATTERN = r"/TalisPrism/(browseResults|doSearch|doOpenURLSearch)"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        return []
