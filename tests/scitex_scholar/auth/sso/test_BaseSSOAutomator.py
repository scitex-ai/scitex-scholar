"""An SSO automator tells about the code it needs only when asked to."""

import asyncio

import pytest

from scitex_scholar.auth.sso.UniversityOfMelbourneSSOAutomator import (
    UniversityOfMelbourneSSOAutomator,
)

_ASKED = "SCITEX_SCHOLAR_ALERT_BACKENDS"


def _notify(event="2fa_required"):
    automator = UniversityOfMelbourneSSOAutomator()
    asyncio.run(automator.notify_user_async(event))


def test_the_backend_asked_for_gets_the_event(webhook, environ, said):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "webhook"
    # Act
    _notify()
    # Assert
    assert webhook.received == [
        "*SciTeX Scholar*\nTwo factor authentication required. Check your device."
    ]


def test_the_mail_asked_for_is_sent(mail_server, environ, said):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "email"
    # Act
    _notify()
    # Assert
    assert "Subject: SciTeX Scholar: 2FA Required" in mail_server.mails[0]


def test_unasked_no_mail_is_sent(mail_server, said):
    # Arrange
    event = "2fa_required"
    # Act
    _notify(event)
    # Assert
    assert mail_server.mails == []


def test_unasked_no_backend_is_told(webhook, environ, said):
    # Arrange
    environ["SCITEX_NOTIFICATION_DEFAULT_BACKEND"] = "webhook"
    # Act
    _notify()
    # Assert
    assert webhook.received == []


def test_a_notice_that_cannot_be_sent_does_not_raise(environ, without_package, said):
    # Arrange
    environ[_ASKED] = "webhook,email"
    # Act
    _notify("authentication_failed")
    # Assert
    assert len(said) == 1
