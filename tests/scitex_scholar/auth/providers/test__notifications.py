"""A notification mail needs a configured mail server; none is built in."""

import asyncio
import os

import pytest

from scitex_scholar.auth.providers import _notifications
from scitex_scholar.auth.providers._notifications import (
    MailNotConfigured,
    ScholarNotifier,
    smtp_settings,
)

_PREFIX = "SCITEX_SCHOLAR_FROM_EMAIL_"
_FULL = {
    "SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS": "sender@example.org",
    "SCITEX_SCHOLAR_FROM_EMAIL_PASSWORD": "not-a-password",
    "SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER": "smtp.example.org",
}


@pytest.fixture
def environ():
    """The process environment without mail settings; put back afterwards."""
    before = dict(os.environ)
    for name in [n for n in os.environ if n.startswith(_PREFIX)]:
        del os.environ[name]
    yield os.environ
    os.environ.clear()
    os.environ.update(before)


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
