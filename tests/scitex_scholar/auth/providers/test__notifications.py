"""A notification mail needs a configured mail server; none is built in."""

import asyncio
import logging
from email import message_from_string

import pytest

from scitex_scholar.auth.providers import _notifications
from scitex_scholar.auth.providers._notifications import (
    MailNotConfigured,
    ScholarNotifier,
    smtp_settings,
)

_FULL = {
    "SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS": "sender@example.org",
    "SCITEX_SCHOLAR_FROM_EMAIL_PASSWORD": "not-a-password",
    "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER": "smtp.example.org",
}


def test_the_configured_server_is_used(environ):
    # Arrange
    environ.update(_FULL)
    # Act
    settings = smtp_settings()
    # Assert
    assert settings == (
        "smtp.example.org",
        587,
        "sender@example.org",
        "not-a-password",
    )


@pytest.mark.parametrize("name", sorted(_FULL))
def test_a_missing_setting_is_named_in_one_sentence(environ, name):
    # Arrange
    environ.update({k: v for k, v in _FULL.items() if k != name})
    # Act
    ctx = pytest.raises(
        MailNotConfigured, match=f"^No notification mail was sent: set {name}\\.$"
    )
    # Assert
    with ctx:
        smtp_settings()


def test_without_a_server_no_mail_is_sent(environ):
    # Arrange
    environ.update(_FULL)
    del environ["SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER"]
    environ["SCITEX_SCHOLAR_NOTIFICATION_EMAIL"] = "reader@example.org"
    # Act
    sent = asyncio.run(
        ScholarNotifier()._send_screenshot_email({"base64": "aGVsbG8="}, None)
    )
    # Assert
    assert sent is False


def test_no_mail_server_is_named_in_the_code():
    # Arrange
    with open(_notifications.__file__, encoding="utf-8") as handle:
        source = handle.read()
    # Act
    lines = [line for line in source.splitlines() if ".ne.jp" in line]
    # Assert
    assert lines == []


_ASKED = "SCITEX_SCHOLAR_ALERT_BACKENDS"
_SCREENSHOT = {"base64": "aGVsbG8=", "url": "https://example.org", "timestamp": "now"}


def _sign_in(screenshot=None):
    """The notices of one successful sign-in, in their order."""

    async def _notices():
        notifier = ScholarNotifier()
        await notifier.notify_intervention_needed(screenshot_data=screenshot)
        await notifier.notify_success()

    asyncio.run(_notices())


def test_a_sign_in_tells_the_backend_asked_for(webhook, environ, said):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "webhook"
    # Act
    _sign_in()
    # Assert
    assert [text.splitlines()[0] for text in webhook.received] == [
        "*SciTeX: 2FA*",
        "*SciTeX: Auth Success*",
    ]


def test_a_failed_sign_in_tells_the_backend_asked_for(webhook, environ, said):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "webhook"
    # Act
    asyncio.run(ScholarNotifier().notify_failed(error_details="timed out"))
    # Assert
    assert "timed out" in webhook.received[0]


def test_a_sign_in_sends_the_mails_asked_for(mail_server, environ, said):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "email"
    # Act
    _sign_in()
    # Assert
    assert len(mail_server.mails) == 2


def test_unasked_a_sign_in_without_screenshot_sends_no_mail(mail_server, said):
    # Arrange
    screenshot = None
    # Act
    _sign_in(screenshot)
    # Assert
    assert mail_server.mails == []


def test_unasked_a_sign_in_sends_only_the_screenshot_as_before(mail_server, said):
    # Arrange
    screenshot = _SCREENSHOT
    # Act
    _sign_in(screenshot)
    # Assert
    assert ["Auth Screenshot" in mail for mail in mail_server.mails] == [True]


def test_backends_without_email_send_no_screenshot(mail_server, environ, said):
    # Arrange
    environ[_ASKED] = "emacs-that-is-not-there"
    # Act
    _sign_in(_SCREENSHOT)
    # Assert
    assert mail_server.mails == []


_CA_FILE = "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_CA_FILE"


@pytest.fixture
def warned():
    """The warnings about a screenshot mail that was not sent."""
    records = []

    class _Keep(logging.Handler):
        def emit(self, record):
            if record.levelno == logging.WARNING:
                records.append(record.getMessage())

    handler = _Keep()
    _notifications.logger.addHandler(handler)
    yield records
    _notifications.logger.removeHandler(handler)


def test_the_screenshot_goes_to_a_server_whose_authority_is_set(mail_server, said):
    # Arrange
    screenshot = _SCREENSHOT
    # Act
    _sign_in(screenshot)
    # Assert
    assert mail_server.logins == ["sender@example.org"]


def test_the_screenshot_uses_the_configured_sender(mail_server, said):
    # Arrange
    screenshot = _SCREENSHOT
    # Act
    _sign_in(screenshot)
    # Assert
    assert message_from_string(mail_server.mails[0])["From"] == "sender@example.org"


def test_the_screenshot_without_a_sender_explains_how_to_configure_it(
    mail_server, environ, warned
):
    # Arrange
    environ["SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS"] = " "
    # Act
    sent = asyncio.run(ScholarNotifier()._send_screenshot_email(_SCREENSHOT))
    # Assert
    assert (sent, warned, mail_server.logins) == (
        False,
        ["No notification mail was sent: set SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS."],
        [],
    )


def test_an_unknown_certificate_gets_no_login(mail_server, environ, said):
    # Arrange
    del environ[_CA_FILE]
    # Act
    _sign_in(_SCREENSHOT)
    # Assert
    assert mail_server.logins == []


def test_an_unknown_certificate_names_the_setting(mail_server, environ, said, warned):
    # Arrange
    del environ[_CA_FILE]
    # Act
    _sign_in(_SCREENSHOT)
    # Assert
    assert [_CA_FILE in text for text in warned] == [True]


def test_a_missing_authority_file_names_the_setting(mail_server, environ, said, warned):
    # Arrange
    environ[_CA_FILE] = "/nowhere/ca.pem"
    # Act
    _sign_in(_SCREENSHOT)
    # Assert
    assert [_CA_FILE in text for text in warned] == [True]


def test_a_plain_mail_to_an_unknown_certificate_names_the_setting(
    mail_server, environ, said
):
    # Arrange
    pytest.importorskip("scitex_notification")
    del environ[_CA_FILE]
    environ[_ASKED] = "email"
    # Act
    _sign_in()
    # Assert
    assert [_CA_FILE in text for text in said] == [True]
