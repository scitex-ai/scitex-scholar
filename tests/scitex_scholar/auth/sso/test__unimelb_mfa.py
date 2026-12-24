"""The UniMelb automator keeps its MFA steps after their move to a mixin."""

from __future__ import annotations

import asyncio

import pytest


def test_automator_resolves_mfa_steps_from_the_mixin():
    # Arrange
    pytest.importorskip("playwright")
    from scitex_scholar.auth.sso._unimelb_mfa import UniMelbMFAMixin
    from scitex_scholar.auth.sso.UniversityOfMelbourneSSOAutomator import (
        UniversityOfMelbourneSSOAutomator,
    )

    # Act
    owners = {
        name: getattr(UniversityOfMelbourneSSOAutomator, name).__qualname__
        for name in (
            "_handle_mfa_select_step_async",
            "_handle_duo_authentication_async",
        )
    }
    # Assert
    assert owners == {
        "_handle_mfa_select_step_async": (
            f"{UniMelbMFAMixin.__name__}._handle_mfa_select_step_async"
        ),
        "_handle_duo_authentication_async": (
            f"{UniMelbMFAMixin.__name__}._handle_duo_authentication_async"
        ),
    }



_DUO_PAGE = """
<div class="authenticator-verify-list"><div>
  <div><h3>Get a push notification</h3></div>
  <a class="button" href="#asked" onclick="document.title = 'pushed'">Select</a>
</div></div>
"""


async def _duo_step():
    """The Duo step on a real page; the title says whether a push was asked for."""
    from playwright.async_api import Error, async_playwright

    from scitex_scholar.auth.sso.UniversityOfMelbourneSSOAutomator import (
        UniversityOfMelbourneSSOAutomator,
    )

    async with async_playwright() as playwright:
        try:
            browser = await playwright.chromium.launch()
        except Error:
            pytest.skip("no Chromium for playwright")
        page = await browser.new_page()
        await page.set_content(_DUO_PAGE)
        automator = UniversityOfMelbourneSSOAutomator()
        await automator._handle_duo_authentication_async(page)
        title = await page.title()
        await browser.close()
    return title


def test_the_duo_step_asks_for_a_push(environ):
    # Arrange
    pytest.importorskip("playwright")
    # Act
    title = asyncio.run(_duo_step())
    # Assert
    assert title == "pushed"


def test_the_duo_step_leaves_the_notice_to_the_authenticator(webhook, environ, said):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ["SCITEX_SCHOLAR_ALERT_BACKENDS"] = "webhook"
    # Act
    asyncio.run(_duo_step())
    # Assert
    assert webhook.received == []


# EOF
