#!/usr/bin/env python3
"""Does a page that came instead of a PDF ask the user to sign in?"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Iterable
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from playwright.async_api import Page

__all__ = ["SignInNeeded", "asks_to_sign_in", "is_sign_in_page"]

_SIGN_IN = r"(log[ -]?in|sign[ -]?in|log[ -]?on|sign[ -]?on)"

#: "Sign in to your account", "Journal of Sleep | Log in"; not a title such as
#: "The Babinski sign in infants", which only has the words.
_TITLE = re.compile(rf"(please )?{_SIGN_IN}\b(\W+\w+){{0,6}}\W*", re.IGNORECASE)

_ADDRESS = re.compile(
    rf"(?<![a-z])({_SIGN_IN}|sso|idp|saml2?|wayf|shibboleth|openathens)(?![a-z])",
    re.IGNORECASE,
)

_READ_PAGE = """() => {
    const seen = field => field.checkVisibility
        ? field.checkVisibility({visibilityProperty: true})
        : field.offsetParent !== null;
    const fields = [...document.querySelectorAll('input[type="password"]')];
    const heads = [...document.querySelectorAll("h1")].map(h => h.innerText);
    return {password: fields.some(seen), titles: [document.title, ...heads]};
}"""


class SignInNeeded(Exception):
    """The site gives a page to sign in on instead of the PDF."""

    def __init__(self, address: str):
        parts = urlsplit(address)
        #: Without what follows "?", which may hold a key of the session.
        self.address = f"{parts.scheme}://{parts.netloc}{parts.path}"
        super().__init__(f"This page asks you to sign in: {self.address}")


def is_sign_in_page(address: str, titles: Iterable[str], password: bool) -> bool:
    """Whether at least two of three signs are there.

    They are a password field that can be seen, a title or heading that begins
    with "Sign in" or the like, and an address made for it. One alone is no
    clear sign: many pages of articles have a field to sign in at their edge.
    """
    parts = urlsplit(address)
    segments = [part for title in titles for part in re.split(r"[|\n–—:·]| - ", title)]
    signs = [
        password,
        any(_TITLE.fullmatch(segment.strip()) for segment in segments),
        bool(_ADDRESS.search(f"{parts.hostname or ''}{parts.path}")),
    ]
    return sum(signs) >= 2


async def asks_to_sign_in(page: Page) -> bool:
    """Whether the page on show is one to sign in on."""
    try:
        found = await page.evaluate(_READ_PAGE)
    except Exception:  # the page is just going on to another one
        return False
    return is_sign_in_page(page.url, found["titles"], found["password"])


# EOF
