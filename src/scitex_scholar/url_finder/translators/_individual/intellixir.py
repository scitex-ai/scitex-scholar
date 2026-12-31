#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SciTeX Scholar adapted the URL target from Zotero's Intellixir.js.
# Original JavaScript creator: Maxime Escourbiac.
# Licensed to Intellixir under one
# or more contributor license agreements. Intellixir licenses this
# file to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
# See NOTICE for the original source.

"""Intellixir translator."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from playwright.async_api import Page

from .._core.base import BaseTranslator


class IntellixirTranslator(BaseTranslator):
    """Intellixir."""

    LABEL = "Intellixir"
    URL_TARGET_PATTERN = r"/intellixir/(afficheliste\.aspx|liste_articles\.aspx)"

    @classmethod
    def matches_url(cls, url: str) -> bool:
        return bool(re.match(cls.URL_TARGET_PATTERN, url))

    @classmethod
    async def extract_pdf_urls_async(cls, page: Page) -> List[str]:
        return []
