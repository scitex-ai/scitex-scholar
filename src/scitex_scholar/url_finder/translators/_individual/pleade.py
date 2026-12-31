#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# URL target adapted from Zotero's Pleade.js.
# Original JavaScript license: GPL-2.0-or-later
#
# Pleade: Publishing Tool for finding, authority records
# and a series of digitized images.
# Copyright (C) 2003-2011 AJLSM
#
# AJLSM
# 17, rue Vital Carles
# 33000 Bordeaux, France
# info@ajlsm.com
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
# See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the
# Free Software Foundation, Inc.
# 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA
# or connect to:
# http://www.fsf.org/copyleft/gpl.html

"""Pleade translator."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class PleadeTranslator(BaseTranslator):
    """Pleade."""

    LABEL = "Pleade"
    URL_TARGET_PATTERN = r"(list-results|results|ead)\.html\?.*(base=ead|mode=|id=)"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        return []
