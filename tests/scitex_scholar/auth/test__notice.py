"""A sign-in notice goes out only when asked for; a failed one is said once."""

import asyncio
import logging

import pytest

from scitex_scholar.auth import _notice

_ASKED = "SCITEX_SCHOLAR_ALERT_BACKENDS"


async def _refused_mail():
    raise _notice.NoticeProblem("the mail was refused")


async def _hanging_mail():
    await asyncio.sleep(5)


def _send(send_mail=_refused_mail, **options):
    return asyncio.run(
        _notice.send_notice(
            "Code needed", title="Sign-in", level="info", send_mail=send_mail, **options
        )
    )


@pytest.fixture
def warnings_logged(said):
    """The warnings the user sees."""
    records = []

    class _Keep(logging.Handler):
        def emit(self, record):
            if record.levelno == logging.WARNING:
                records.append(record.getMessage())

    handler = _Keep()
    _notice.logger.addHandler(handler)
    yield records
    _notice.logger.removeHandler(handler)


def test_unset_means_no_backend_is_asked_for(environ):
    # Arrange
    environ.pop(_ASKED, None)
    # Act
    asked = _notice.asked_backends()
    # Assert
    assert asked == []


def test_the_backends_are_read_from_the_setting(environ):
    # Arrange
    environ[_ASKED] = "audio, email,"
    # Act
    asked = _notice.asked_backends()
    # Assert
    assert asked == ["audio", "email"]


def test_unasked_nothing_is_sent(webhook, environ):
    # Arrange
    environ["SCITEX_NOTIFICATION_DEFAULT_BACKEND"] = "webhook"
    # Act
    _send()
    # Assert
    assert webhook.received == []


def test_unasked_nothing_is_said(environ, without_package, warnings_logged):
    # Arrange
    environ.pop(_ASKED, None)
    # Act
    _send()
    # Assert
    assert warnings_logged == []


def test_an_asked_notice_reaches_its_backend(webhook, environ):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "webhook"
    # Act
    _send()
    # Assert
    assert webhook.received == ["*Sign-in*\nCode needed"]


def test_an_asked_notice_returns_that_it_was_sent(webhook, environ):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "webhook"
    # Act
    sent = _send()
    # Assert
    assert sent is True


def test_a_missing_package_is_named_with_its_install_command(
    environ, without_package, warnings_logged
):
    # Arrange
    environ[_ASKED] = "webhook"
    # Act
    _send()
    # Assert
    assert "pip install 'scitex-scholar[all]'" in warnings_logged[0]


def test_two_failures_of_one_notice_give_one_warning(
    environ, without_package, warnings_logged
):
    # Arrange
    environ[_ASKED] = "webhook,email"
    # Act
    _send()
    # Assert
    assert len(warnings_logged) == 1


def test_the_same_failure_is_said_once_in_a_sign_in(
    environ, without_package, warnings_logged
):
    # Arrange
    environ[_ASKED] = "webhook"
    _send()
    # Act
    _send()
    # Assert
    assert len(warnings_logged) == 1


def test_a_refused_notice_says_why(webhook, environ, warnings_logged):
    # Arrange
    pytest.importorskip("scitex_notification")
    environ[_ASKED] = "webhook"
    webhook.status = 500
    # Act
    _send()
    # Assert
    assert "HTTP Error 500" in warnings_logged[0]


def test_a_failed_notice_does_not_raise(environ, without_package, said):
    # Arrange
    environ[_ASKED] = "webhook,email"
    # Act
    sent = _send()
    # Assert
    assert sent is False


def test_a_mail_server_that_does_not_answer_does_not_hold_the_sign_in(
    environ, warnings_logged
):
    # Arrange
    environ[_ASKED] = "email"
    # Act
    _send(send_mail=_hanging_mail, timeout=0.2)
    # Assert
    assert "no answer within 0.2 s" in warnings_logged[0]


def test_a_mail_goes_through_the_configured_server(mail_server):
    # Arrange
    pytest.importorskip("scitex_notification")
    settings = _notice.smtp_settings()
    # Act
    asyncio.run(_notice.send_mail("Subject", "Body", "reader@example.org", settings))
    # Assert
    assert mail_server.logins == ["sender@example.org"]


def test_a_mail_without_an_address_names_the_setting(environ):
    # Arrange
    settings = ("127.0.0.1", 1, "sender@example.org", "not-a-password")
    # Act
    ctx = pytest.raises(
        _notice.NoticeProblem, match="SCITEX_SCHOLAR_NOTIFICATION_EMAIL"
    )
    # Assert
    with ctx:
        asyncio.run(_notice.send_mail("Subject", "Body", None, settings))
