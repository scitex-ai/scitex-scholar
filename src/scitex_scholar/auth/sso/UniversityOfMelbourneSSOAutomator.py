#!/usr/bin/env python3
# Timestamp: "2025-08-21 14:44:29 (ywatanabe)"
# File: /home/ywatanabe/proj/SciTeX-Code/src/scitex/scholar/auth/sso_automation/_UniversityOfMelbourneSSOAutomator.py
# ----------------------------------------
from __future__ import annotations

import os

import scitex_logging as slogging

logger = slogging.getLogger(__name__)

__FILE__ = __file__
__DIR__ = os.path.dirname(__FILE__)
# ----------------------------------------

"""University of Melbourne SSO automation."""

from typing import Optional

from playwright.async_api import Page

# from scitex_scholar.browser import BrowserUtils
from scitex_browser.interaction import (
    click_with_fallbacks_async,
    fill_with_fallbacks_async,
)

from scitex_scholar.config import ScholarConfig

from ._unimelb_mfa import UniMelbMFAMixin
from .BaseSSOAutomator import BaseSSOAutomator


class UniversityOfMelbourneSSOAutomator(UniMelbMFAMixin, BaseSSOAutomator):
    """SSO automator for University of Melbourne."""

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
        config: Optional[ScholarConfig] = None,
        **kwargs,
    ):
        """Initialize UniMelb SSO automator.

        Args:
            username: UniMelb username (defaults to UNIMELB_SSO_USERNAME env var)
            password: UniMelb password (defaults to UNIMELB_SSO_PASSWORD env var)
            config: ScholarConfig
            **kwargs: Additional arguments for BaseSSOAutomator
        """
        # Get credentials from environment if not provided
        if config is None:
            config = ScholarConfig()

        _u = config.resolve("sso_username", username, default="")
        _p = config.resolve("sso_password", password, default="")
        username = _u if isinstance(_u, str) else ""
        password = _p if isinstance(_p, str) else ""

        super().__init__(username=username, password=password, **kwargs)

    def get_institution_name(self) -> str:
        """Get human-readable institution name."""
        return "University of Melbourne"

    def get_institution_id(self) -> str:
        """Get machine-readable institution ID."""
        return "unimelb"

    def is_sso_page(self, url: str) -> bool:
        """Check if URL is UniMelb SSO page."""
        sso_domains = [
            "login.unimelb.edu.au",
            "okta.unimelb.edu.au",
            "authenticate_async.unimelb.edu.au",
            "sso.unimelb.edu.au",
        ]
        return any(domain in url.lower() for domain in sso_domains)

    async def perform_login_async(self, page: Page) -> bool:
        """Perform UniMelb login flow using proven working patterns."""
        try:
            self.logger.info("Starting UniMelb SSO login with proven patterns")

            # Step 1: Handle username entry (first step - proven working pattern)
            username_success = await self._handle_username_step_async(page)
            if not username_success:
                # Try generic login as fallback
                self.logger.info("Trying generic login form detection as fallback")
                username_success = await self._handle_generic_login_async(page)
                if not username_success:
                    return False

            # Step 2: Handle password entry (second step)
            password_success = await self._handle_password_step_async(page)
            if not password_success:
                return False

            # Step 3: Handle 2FA if needed (click push button)
            await self._handle_duo_authentication_async(page)

            # Return immediately after filling forms
            # BrowserAuthenticator will handle monitoring and notifications
            self.logger.info(
                "Form filling complete - returning to caller for monitoring"
            )
            return True

        except Exception as e:
            self.logger.error(f"UniMelb SSO login failed: {e}")
            await self._save_debug_screenshot_async(page)

            # Send failure notification
            await self.notify_user_async("authentication_failed", error=str(e))

            return False

    async def _handle_username_step_async(self, page: Page) -> bool:
        """Handle username entry using proven working selector."""
        try:
            # Use the proven working selector from your implementation
            username_selector = "input[name='identifier']"

            success = await fill_with_fallbacks_async(
                page, username_selector, self.username
            )
            if not success:
                self.logger.error("Failed to fill username field")
                return False

            self.logger.info("Filled username (value not logged)")

            # Click Next button using proven working selector and JavaScript click
            next_selector = "input.button-primary[value='Next']"
            success = await click_with_fallbacks_async(page, next_selector)
            if not success:
                self.logger.error("Failed to click Next button")
                return False

            self.logger.info("Next button clicked successfully")

            # Small delay for page transition
            await page.wait_for_timeout(1000)
            return True

        except Exception as e:
            self.logger.error(f"Username step failed: {e}")
            return False

    async def _handle_password_step_async(self, page: Page) -> bool:
        """Handle password entry — Okta UI refresh 2026-05-06.

        The Verify button is now a `<button type='submit'>` with text
        'Verify' (was `<input type='submit' value='Verify'>` pre-2026-05).
        Try the legacy selector first for backward compat, then fall
        back to the new shape.
        """
        try:
            password_selector = "input[name='credentials.passcode']"
            success = await fill_with_fallbacks_async(
                page, password_selector, self.password, capture_debug=False
            )
            if not success:
                self.logger.error("Failed to fill password field")
                return False

            self.logger.info("Password filled successfully")

            for verify_selector in (
                "input[type='submit'][value='Verify']",
                "button[type='submit']:has-text('Verify')",
                "button.button-primary:has-text('Verify')",
                "form button[type='submit']",
            ):
                if await click_with_fallbacks_async(page, verify_selector):
                    self.logger.info(
                        f"Verify button clicked successfully "
                        f"(selector={verify_selector!r})"
                    )
                    # Okta sometimes shows a new MFA-method picker after
                    # password. Handle if present.
                    await page.wait_for_timeout(1500)
                    await self._handle_mfa_select_step_async(page)
                    return True

            self.logger.error("Failed to click Verify button — all selectors failed")
            return False

        except Exception as e:
            self.logger.error(f"Password step failed: {e}")
            return False

    async def _save_debug_screenshot_async(self, page: Page, label: str) -> None:
        """Capture screenshot + page HTML via the shared scitex-browser helper.

        Writes both artifacts to
        `~/.scitex/scholar/cache/engine/screenshots/sso_<label>_<ts>.{png,html}`.

        Browser automation is fundamentally unreliable; HTML alongside
        the screenshot is what makes "the locator picked the wrong row"
        post-mortem actually possible.
        """
        from scitex_browser.debugging import capture_debug_artifacts_async

        from scitex_scholar.config import ScholarConfig

        await capture_debug_artifacts_async(
            page,
            label=f"sso_{label}",
            base_dir=ScholarConfig().path_manager.get_cache_engine_dir()
            / "screenshots",
        )

    async def _handle_generic_login_async(self, page: Page) -> bool:
        """Handle generic login form as fallback."""
        try:
            await self._save_debug_screenshot_async(page, label="generic_login_entry")
            # Find any username/email input field
            username_elements = await page.query_selector_all(
                'input[type="text"], input[type="email"], input[name*="user"], input[id*="user"]'
            )

            if username_elements:
                await page.evaluate(
                    '(args) => { args.element.value = args.value; args.element.dispatchEvent(new Event("input", { bubbles: true })); }',
                    {"element": username_elements[0], "value": self.username},
                )
                self.logger.info("Filled generic username field")
                await self._save_debug_screenshot_async(
                    page, label="generic_login_after_username"
                )

            # Find any password field
            password_elements = await page.query_selector_all('input[type="password"]')
            if password_elements:
                await page.evaluate(
                    '(args) => { args.element.value = args.value; args.element.dispatchEvent(new Event("input", { bubbles: true })); }',
                    {"element": password_elements[0], "value": self.password},
                )
                self.logger.info("Filled generic password field")
                await self._save_debug_screenshot_async(
                    page, label="generic_login_after_password"
                )

            # Find and click submit button
            login_buttons = await page.query_selector_all(
                'button:has-text("Log"), button:has-text("Sign"), button[type="submit"], input[type="submit"]'
            )

            if login_buttons:
                await self._save_debug_screenshot_async(
                    page, label="generic_login_before_submit"
                )
                await login_buttons[0].click()
                self.logger.info("Generic login button clicked")
                await self._save_debug_screenshot_async(
                    page, label="generic_login_after_submit"
                )
                return True

            await self._save_debug_screenshot_async(
                page, label="generic_login_no_button"
            )
            return False

        except Exception as e:
            self.logger.error(f"Generic login failed: {e}")
            await self._save_debug_screenshot_async(
                page, label="generic_login_exception"
            )
            return False

    async def _wait_for_completion_async(self, page: Page) -> bool:
        """Wait for login completion using proven success detection."""
        try:
            self.logger.info("Waiting for login completion...")

            for ii in range(60):
                await page.wait_for_timeout(1000)

                try:
                    # Check if moved away from SSO
                    if not self.is_sso_page(page.url):
                        self.logger.info("Login successful - redirected away from SSO")
                        return True

                    # Check for success indicators only if context is still valid
                    success_elements = await page.query_selector_all(
                        'input[name="prompt"], .chat-interface, .dashboard, .main-content'
                    )
                    if success_elements:
                        self.logger.info("Login successful - found success elements")
                        return True

                except Exception as context_error:
                    # Context destroyed likely means navigation happened (success)
                    if "Execution context was destroyed" in str(context_error):
                        await page.wait_for_timeout(2000)
                        if not self.is_sso_page(page.url):
                            self.logger.info(
                                "Login successful - context destroyed due to navigation"
                            )
                            return True

                if ii > 0 and ii % 10 == 0:
                    self.logger.info(f"Still waiting... ({60 - ii}s remaining)")

            return False

        except Exception as e:
            self.logger.error(f"Error waiting for completion: {e}")
            return False

    async def _take_debug_screenshot_async(self, page: Page):
        """Take debug screenshot."""
        try:
            import time

            from scitex_scholar.config import ScholarConfig

            screenshot_path = (
                ScholarConfig().path_manager.get_workspace_screenshots_dir()
                / f"unimelb_debug_{int(time.time())}.png"
            )
            screenshot_path.parent.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=str(screenshot_path))
            self.logger.debug(f"Debug screenshot: {screenshot_path}")
        except Exception as e:
            self.logger.debug(f"Screenshot failed: {e}")


if __name__ == "__main__":
    import asyncio

    def main():
        """Test UniMelb SSO automator."""
        from playwright.async_api import async_playwright

        async def test_automator():
            automator = UniversityOfMelbourneSSOAutomator()

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=False)
                page = await browser.new_page()

                try:
                    await page.goto("https://sso.unimelb.edu.au/")
                    success = await automator.perform_login_async(page)
                    logger.info(f"Login success: {success}")

                    await page.wait_for_timeout(5000)
                except Exception as e:
                    logger.info(f"Error: {e}")
                finally:
                    await browser.close()

        asyncio.run(test_automator())

    main()


# python -m scitex_scholar.auth.sso_automation._UniversityOfMelbourneSSOAutomator

# EOF
