#!/usr/bin/env python3
# File: src/scitex_scholar/auth/sso/_unimelb_mfa.py
"""Second-factor (MFA) steps of the University of Melbourne SSO login.

Split out of ``UniversityOfMelbourneSSOAutomator`` so the automator keeps the
username/password/completion flow and this module keeps the Okta method
picker and the Duo hand-off. Both steps only click UI controls and ask the
user to act on their device; neither reads nor logs credential values.
"""

from __future__ import annotations

from playwright.async_api import Page, TimeoutError
from scitex_browser.debugging import capture_debug_artifacts_async

__all__ = ["UniMelbMFAMixin"]


class UniMelbMFAMixin:
    """MFA handling mixed into :class:`UniversityOfMelbourneSSOAutomator`."""

    async def _handle_mfa_select_step_async(self, page: Page) -> bool:
        """Pick an MFA method on the post-password 'Verify it's you with a
        security method' page (Okta UI refresh 2026-05-06).

        Page typically shows two 'Select' buttons — one for Okta Verify
        push notification, one for Okta Verify code entry. Push is the
        cleanest hand-off (user just taps phone), so prefer that.

        Implementation note: a CSS chain `div:has-text('X') >> button` is
        ambiguous on Okta's layout — any ancestor container that *also*
        contains the other row's text matches, and the first-DOM Select
        (top row, 'Enter a code') gets clicked regardless of preference.
        Use Playwright `Locator.filter(has_text=...)` to scope by ROW.

        No-op if the page isn't a method picker.
        """
        try:
            # Heuristic: only fire on the picker page.
            heading = await page.query_selector(
                "h2:has-text('security method'), h2:has-text('Verify it')"
            )
            if heading is None:
                return False

            await self._save_debug_screenshot_async(page, "mfa_picker_before")
            self.logger.info("MFA method picker detected — preferring Okta Verify push")

            # Use Playwright Locator API with row-scoped filtering AND
            # negative filtering. `.filter(has_text='X')` alone matches
            # any ancestor whose subtree contains 'X' — including the
            # outer container that contains BOTH options. The first-DOM
            # Select inside that container is 'Enter a code' (top row),
            # so push always lost. Add `has_not_text` to exclude rows
            # that *also* contain the other option's text — the leaf
            # row passes (only its own text), the outer container fails
            # (has both).
            row_candidates = (
                (
                    "push",
                    page.locator("li, div")
                    .filter(has_text="Get a push notification")
                    .filter(has_not_text="Enter a code")
                    .get_by_text("Select", exact=True)
                    .first,
                ),
                (
                    "code",
                    page.locator("li, div")
                    .filter(has_text="Enter a code")
                    .filter(has_not_text="Get a push notification")
                    .get_by_text("Select", exact=True)
                    .first,
                ),
            )

            for kind, locator in row_candidates:
                try:
                    count = await locator.count()
                except Exception:
                    count = 0
                if not count:
                    self.logger.debug(f"No row-scoped Select for kind={kind}")
                    continue
                try:
                    await locator.click(timeout=5000)
                except Exception as e:
                    self.logger.debug(f"Row-scoped click failed (kind={kind}): {e}")
                    continue
                await self._save_debug_screenshot_async(
                    page, f"mfa_picker_after_{kind}"
                )
                self.logger.info(f"MFA Select clicked (kind={kind})")
                if kind == "push":
                    bar = "=" * 60
                    self.logger.info(bar)
                    self.logger.info(
                        "  ACTION REQUIRED: tap the Okta Verify push "
                        "notification on your phone now"
                    )
                    self.logger.info(
                        "  (the 'Waiting for login...' polling below is "
                        "expected — not a hang)"
                    )
                    self.logger.info(bar)
                elif kind == "code":
                    self.logger.info(
                        "ACTION REQUIRED: open Okta Verify on your phone, "
                        "read the 6-digit code, type it into the browser window"
                    )
                await page.wait_for_timeout(2000)
                return True

            self.logger.warning(
                "MFA Select button not clicked — neither row matched. "
                "Manual completion required (see screenshot)."
            )
            await self._save_debug_screenshot_async(page, "mfa_picker_no_match")
            return False
        except Exception as e:
            self.logger.warning(f"MFA select step skipped: {e}")
            return False

    async def _handle_duo_authentication_async(self, page: Page) -> bool:
        """Handle Duo 2FA using proven working patterns."""
        try:
            # Quick check for Duo auth elements
            duo_elements = await page.query_selector_all(".authenticator-verify-list")

            if not duo_elements:
                try:
                    await page.wait_for_selector(
                        ".authenticator-verify-list", timeout=3000
                    )
                except TimeoutError:
                    return True  # No 2FA required

            self.logger.info("Duo 2FA detected, handling...")

            # Try push notification first (proven working pattern)
            push_buttons = await page.query_selector_all(
                'xpath=//h3[contains(text(), "Get a push notification")]/../..//a[contains(@class, "button")]'
            )

            if push_buttons:
                await push_buttons[0].click()
                self.logger.info("Push notification requested - check your device")

                # Send notification to user - USER INTERVENTION REQUIRED
                await self.notify_user_async(
                    "2fa_required",
                    timeout=60,
                    method="Duo Push Notification",
                    device="Registered mobile device",
                    action="Tap 'Approve' on your device",
                )

            else:
                # Fallback to any auth method
                auth_buttons = await page.query_selector_all(
                    ".authenticator-button a.button"
                )
                if auth_buttons:
                    await auth_buttons[0].click()
                    self.logger.info("Alternative authentication method selected")

                    # Send notification for alternative auth - USER INTERVENTION REQUIRED
                    await self.notify_user_async(
                        "2fa_required",
                        timeout=60,
                        method="Alternative 2FA method",
                        device="Follow instructions on screen",
                        action="Complete authentication on your device",
                    )

            return True

        except Exception as e:
            self.logger.error(f"Duo authentication handling failed: {e}")
            await capture_debug_artifacts_async(page, label="sso_duo_failed")
            return False


# EOF
