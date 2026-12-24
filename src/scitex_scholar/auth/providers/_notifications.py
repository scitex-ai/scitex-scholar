#!/usr/bin/env python3
# Timestamp: "2026-01-13 (ywatanabe)"
# File: /home/ywatanabe/proj/scitex-code/src/scitex/scholar/auth/providers/_notifications.py

"""Notices about an OpenAthens sign-in.

Environment Variables:
    SCITEX_SCHOLAR_ALERT_BACKENDS: Comma-separated list of the backends that
        shall tell about a sign-in, e.g. "audio,emacs,email". Unset: no notice,
        except the mail with a screenshot described below.
    SCITEX_SCHOLAR_NOTIFICATION_EMAIL: Where the mails go.
    SCITEX_SCHOLAR_FROM_EMAIL_SMTP_CA_FILE: Certificate file of the authority
        behind a private mail server. The server's certificate is verified.

The mail with a screenshot of the page that needs a code is also sent without
SCITEX_SCHOLAR_ALERT_BACKENDS, to whoever has set an address and a mail server.
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import TYPE_CHECKING, Optional

import scitex_logging as logging

from .._notice import (
    MailNotConfigured,
    NoticeProblem,
    asked_backends,
    send_mail,
    send_notice,
    smtp_context,
    smtp_settings,
    talk_to_server,
)

if TYPE_CHECKING:
    from scitex_scholar.config import ScholarConfig

logger = logging.getLogger(__name__)


class ScholarNotifier:
    """Tells the user about a sign-in, on the backends the user has named.

    Example:
        notifier = ScholarNotifier(scholar_config)
        await notifier.notify_intervention_needed(email="user@uni.edu", timeout=120)
        await notifier.notify_success(email="user@uni.edu", expiry_info="2 hours")
        await notifier.notify_failed(email="user@uni.edu", error="Timeout")
    """

    def __init__(self, scholar_config: Optional[ScholarConfig] = None):
        """Initialize notifier with optional scholar config.

        Parameters
        ----------
        scholar_config : ScholarConfig, optional
            Scholar configuration for email addresses and other settings.
        """
        self.scholar_config = scholar_config

    def _get_email_addresses(self) -> tuple[Optional[str], str]:
        """Get to/from email addresses for notifications.

        Note: SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS is for SMTP auth, not From header.
        The From header should always be noreply@scitex.ai for notifications.

        Priority for to_email: env var → config → default
        """
        # Check env var first (highest priority for runtime override)
        to_email = os.getenv("SCITEX_SCHOLAR_NOTIFICATION_EMAIL")

        # From header is always noreply (SMTP auth uses different env var)
        from_email = "noreply@scitex.ai"

        # Fall back to config if env var not set
        if not to_email and self.scholar_config:
            _resolved = self.scholar_config.resolve(
                "notification_email", None, None, str
            )
            to_email = _resolved if isinstance(_resolved, str) else None

        return to_email, from_email

    async def _send_email(self, subject: str, message: str) -> None:
        """Send the detailed version as a mail; raise when it cannot be sent."""
        to_email, _ = self._get_email_addresses()
        await send_mail(subject, message, to_email, smtp_settings())

    async def notify_intervention_needed(
        self,
        email: Optional[str] = None,
        timeout: int = 120,
        login_url: str = "https://my.openathens.net",
        screenshot_data: Optional[dict] = None,
    ) -> bool:
        """Notify that user intervention is needed (2FA) with optional screenshot.

        Parameters
        ----------
        email : str, optional
            Account email being authenticated
        timeout : int
            Authentication timeout in seconds
        login_url : str
            URL for manual login
        screenshot_data : dict, optional
            Screenshot with 'base64', 'url', 'timestamp' keys

        Returns
        -------
        bool
            True if at least one notification succeeded
        """
        has_screenshot = bool(screenshot_data and screenshot_data.get("base64"))

        async def _mail() -> None:
            if has_screenshot:
                await self._deliver_screenshot(screenshot_data, email)
                return
            await self._send_email(
                "SciTeX: 2FA Required",
                f"Please check browser for 2FA prompt.\nAccount: {email}\nTimeout: {timeout}s",
            )

        if has_screenshot and not asked_backends():
            return await self._send_screenshot_email(screenshot_data, email)
        return await send_notice(
            "2FA required! Check your device or the browser.",
            title="SciTeX: 2FA",
            level="warning",
            send_mail=_mail,
        )

    async def notify_success(
        self,
        email: Optional[str] = None,
        expiry_info: str = "Unknown",
        verification_url: str = "https://my.openathens.net",
    ) -> bool:
        """Notify that authentication was successful.

        Parameters
        ----------
        email : str, optional
            Account email that was authenticated
        expiry_info : str
            Session expiry information
        verification_url : str
            URL to verify authentication status

        Returns
        -------
        bool
            True if at least one notification succeeded
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Short message for immediate UI feedback
        ui_message = f"OpenAthens authenticated! Session expires: {expiry_info}"

        # Detailed email message
        email_message = f"""
OpenAthens Authentication Complete

Your OpenAthens authentication has been completed successfully.

Details:
- System: SciTeX Scholar Module
- Service: OpenAthens Single Sign-On
- Account: {email or "Not specified"}
- Session expires: {expiry_info}
- Verification URL: {verification_url}

Status: Authenticated

You can now access institutional resources through SciTeX Scholar.
The system will use this session for automatic PDF downloads and research access.

This is an automated notification from the SciTeX Scholar authentication system.
Time: {timestamp}
        """.strip()

        return await send_notice(
            ui_message,
            title="SciTeX: Auth Success",
            level="info",
            send_mail=lambda: self._send_email(
                "SciTeX Scholar: OpenAthens Authentication Successful", email_message
            ),
        )

    async def _send_screenshot_email(
        self,
        screenshot_data: dict,
        email: Optional[str] = None,
    ) -> bool:
        """Send the screenshot to whoever set an address; False when not sent."""
        if not self._get_email_addresses()[0]:
            return False
        try:
            await self._deliver_screenshot(screenshot_data, email)
        except MailNotConfigured as e:
            logger.warning(str(e))
            return False
        except Exception as e:
            logger.warning(f"Screenshot email failed: {e}")
            return False
        return True

    async def _deliver_screenshot(
        self,
        screenshot_data: dict,
        email: Optional[str] = None,
    ) -> None:
        """Send email with screenshot as proper MIME attachment."""
        import base64
        import smtplib
        from email.mime.image import MIMEImage
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        to_email, from_email = self._get_email_addresses()
        if not to_email:
            raise NoticeProblem(
                "no address for the mail: set SCITEX_SCHOLAR_NOTIFICATION_EMAIL"
            )

        timestamp = screenshot_data.get("timestamp", "Unknown")
        url = screenshot_data.get("url", "Unknown")
        b64_data = screenshot_data.get("base64", "")

        # Create multipart message with related content (for inline images)
        msg = MIMEMultipart("related")
        msg["Subject"] = f"SciTeX: Auth Screenshot - {timestamp}"
        msg["From"] = from_email
        msg["To"] = to_email

        # HTML body with CID reference to image
        html_message = f"""
<html>
<body>
<h2>OpenAthens Authentication Progress</h2>
<p><strong>Time:</strong> {timestamp}</p>
<p><strong>Account:</strong> {email or "Not specified"}</p>
<p><strong>Current URL:</strong> {url}</p>
<p><strong>Action Required:</strong> Check the screenshot below for 2FA codes or login prompts.</p>
<hr>
<img src="cid:screenshot" style="max-width: 100%; border: 1px solid #ccc;">
<hr>
<p><em>This is an automated notification from SciTeX Scholar.</em></p>
</body>
</html>
        """.strip()

        msg_alternative = MIMEMultipart("alternative")
        msg_alternative.attach(MIMEText(html_message, "html"))
        msg.attach(msg_alternative)

        # Attach image with Content-ID
        image_data = base64.b64decode(b64_data)
        image = MIMEImage(image_data, _subtype="png")
        image.add_header("Content-ID", "<screenshot>")
        image.add_header("Content-Disposition", "inline", filename="screenshot.png")
        msg.attach(image)

        # Send email
        smtp_server, smtp_port, smtp_user, smtp_password = smtp_settings()

        context = smtp_context()

        def _send_sync():
            server = smtplib.SMTP(smtp_server, smtp_port)
            server.starttls(context=context)
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
            server.quit()

        await talk_to_server(_send_sync)
        logger.info(f"Screenshot email sent to {to_email}")

    async def notify_failed(
        self,
        email: Optional[str] = None,
        error_details: str = "Unknown error",
        timeout: int = 120,
        login_url: str = "https://my.openathens.net",
    ) -> bool:
        """Notify that authentication failed.

        Parameters
        ----------
        email : str, optional
            Account email that failed authentication
        error_details : str
            Error description
        timeout : int
            Timeout that was used
        login_url : str
            URL for manual login

        Returns
        -------
        bool
            True if at least one notification succeeded
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Short message for immediate UI feedback
        ui_message = f"OpenAthens authentication failed: {error_details}"

        # Detailed email message
        email_message = f"""
OpenAthens Authentication Failed

The OpenAthens authentication process was not completed successfully.

Details:
- System: SciTeX Scholar Module
- Service: OpenAthens Single Sign-On
- Account: {email or "Not specified"}
- Error: {error_details}
- Timeout: {timeout} seconds

Status: Authentication failed

Next Steps:
1. Check your internet connection
2. Verify your institutional email and credentials
3. Try the authentication process again
4. Contact your institution's IT support if problems persist

Manual login URL: {login_url}

This is an automated notification from the SciTeX Scholar authentication system.
Time: {timestamp}
        """.strip()

        return await send_notice(
            ui_message,
            title="SciTeX: Auth Failed",
            level="error",
            send_mail=lambda: self._send_email(
                "SciTeX Scholar: OpenAthens Authentication Failed", email_message
            ),
        )


# EOF
