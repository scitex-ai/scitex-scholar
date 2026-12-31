#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# URL target adapted from Zotero's Wanfang Data.js.
# Original JavaScript license: GPL-3.0-or-later
#
# Wanfang Data Translator
# Copyright (C) 2010 TAO Cheng, acestrong@gmail.com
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

"""Wanfang Data translator."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class WanfangDataTranslator(BaseTranslator):
    """Wanfang Data."""

    LABEL = "Wanfang Data"
    URL_TARGET_PATTERN = r"^https?://[ds]\.(g\.)?wanfangdata\.com\.cn"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        return []
