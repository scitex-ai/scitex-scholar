#!/usr/bin/env python3
"""Notices about a sign-in: sent only to backends the user has named.

``SCITEX_SCHOLAR_ALERT_BACKENDS`` is the wish, for example ``audio,email``.
Without it none of these notices is sent. ``email`` sends a mail through
scholar's own mail settings; every other name is a backend of the optional
package scitex-notification, of which the first that works is used.

A notice that was asked for and cannot be sent gives one warning. It never
fails or holds the sign-in.
"""

from __future__ import annotations

import asyncio
import os
import ssl
from typing import Awaitable, Callable, Optional

import scitex_logging as logging

logger = logging.getLogger(__name__)

BACKENDS_ENV = "SCITEX_SCHOLAR_ALERT_BACKENDS"

#: Certificate file of the authority behind a private mail server.
CA_FILE_ENV = "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_CA_FILE"

#: Longest wait for one backend, in seconds.
TIMEOUT = 30

#: Warnings already given in this process: a sign-in has several notices, and
#: they fail for the same reason.
SAID: set[str] = set()


class NoticeProblem(RuntimeError):
    """A notice was not sent; the text says why and how to repair it."""


class MailNotConfigured(NoticeProblem):
    """No notification mail can be sent: a setting is missing."""


def asked_backends() -> list[str]:
    """The backends the user has named; empty when no notice is wanted."""
    names = os.getenv(BACKENDS_ENV, "").split(",")
    return [name.strip() for name in names if name.strip()]


def smtp_settings(
    server: Optional[str] = None,
    port: Optional[int] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
) -> tuple[str, int, str, str]:
    """Server, port, user and password for notification mails.

    What is not given is read from ``SCITEX_SCHOLAR_FROM_EMAIL_*``. There is
    no default server: the login would be sent to it.
    """
    prefix = "SCITEX_SCHOLAR_FROM_EMAIL_"
    values = {
        "SMTP_SERVER": server,
        "ADDRESS": user,
        "PASSWORD": password,
    }
    values = {k: v or os.getenv(prefix + k, "") for k, v in values.items()}
    values["ADDRESS"] = values["ADDRESS"].strip()
    missing = [prefix + name for name, value in values.items() if not value]
    if missing:
        raise MailNotConfigured(
            f"No notification mail was sent: set {', '.join(missing)}."
        )
    port = int(port or os.getenv(f"{prefix}SMTP_PORT") or 587)
    return values["SMTP_SERVER"], port, values["ADDRESS"], values["PASSWORD"]


def smtp_context() -> ssl.SSLContext:
    """The TLS settings for the mail server: its certificate is verified.

    As in scitex-notification, the authorities of the system decide. A private
    authority is trusted only when its file is set in ``CA_FILE_ENV``.
    """
    ca_file = os.getenv(CA_FILE_ENV) or None
    try:
        return ssl.create_default_context(cafile=ca_file)
    except OSError as e:  # also ssl.SSLError
        raise NoticeProblem(
            f"the certificate file set in {CA_FILE_ENV} cannot be read: {e}"
        ) from e


async def talk_to_server(function: Callable, *args, **kwargs) -> None:
    """Run a blocking mail ``function``; say how to repair an unknown certificate."""
    try:
        await asyncio.to_thread(function, *args, **kwargs)
    except ssl.SSLCertVerificationError as e:
        raise NoticeProblem(
            f"the certificate of the mail server is not trusted ({e.verify_message}). "
            f"For a private authority set {CA_FILE_ENV} to its certificate file"
        ) from e


def _package():
    try:
        import scitex_notification
    except ModuleNotFoundError as e:
        if e.name not in (None, "scitex_notification"):
            raise
        raise NoticeProblem(
            "the package scitex-notification is missing. "
            "Install it: pip install 'scitex-scholar[all]'"
        ) from e
    return scitex_notification


async def _alert(backends: list[str], message: str, title: str, level: str) -> None:
    sent = await _package().alert_async(
        message,
        title=title,
        # A single name makes scitex-notification say why it failed.
        backend=backends[0] if len(backends) == 1 else backends,
        level=level,
        fallback=False,
    )
    if not sent:
        raise NoticeProblem(
            f"none of {', '.join(backends)} worked. See: "
            "scitex-notification list-backends"
        )


async def send_mail(
    subject: str,
    body: str,
    to_email: Optional[str],
    settings: tuple[str, int, str, str],
    sender_name: str = "SciTeX Scholar",
) -> None:
    """Send a plain mail with ``settings`` (see :func:`smtp_settings`)."""
    if not to_email:
        raise NoticeProblem(
            "no address for the mail: set SCITEX_SCHOLAR_NOTIFICATION_EMAIL"
        )
    server, port, user, password = settings
    await talk_to_server(
        _package().send_email,
        to_email,
        subject,
        body,
        from_addr=user,
        password=password,
        smtp_host=server,
        smtp_port=port,
        from_name=sender_name,
        ssl_context=smtp_context(),
    )


async def send_notice(
    message: str,
    *,
    title: str,
    level: str,
    send_mail: Callable[[], Awaitable[None]],
    timeout: float = TIMEOUT,
) -> bool:
    """Send one notice to the backends asked for; True when one took it.

    ``send_mail`` sends the detailed version and is called only when ``email``
    is among them. It raises when the mail was not sent.
    """
    asked = asked_backends()
    others = [name for name in asked if name != "email"]
    attempts = []
    if others:
        attempts.append(_alert(others, message, title, level))
    if "email" in asked:
        attempts.append(send_mail())
    problems = []
    for attempt in attempts:
        try:
            await asyncio.wait_for(attempt, timeout)
        except asyncio.TimeoutError:
            problems.append(f"no answer within {timeout:g} s")
        except Exception as e:  # noqa: BLE001 - a notice never fails a sign-in
            problems.append(str(e) or type(e).__name__)
    if problems:
        _warn_once(
            f"A sign-in notice asked for with {BACKENDS_ENV} was not sent: "
            + "; ".join(dict.fromkeys(problems))
        )
    return len(problems) < len(attempts)


def _warn_once(text: str) -> None:
    if text not in SAID:
        SAID.add(text)
        logger.warning(text)


# EOF
