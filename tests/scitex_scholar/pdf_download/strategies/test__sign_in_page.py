"""Only a page with clear signs is taken for a page to sign in on."""

from __future__ import annotations

import pytest

from scitex_scholar.pdf_download.strategies._sign_in_page import (
    SignInNeeded,
    is_sign_in_page,
)


@pytest.mark.parametrize(
    "address, title, password",
    [
        ("https://press.example/doi/pdf/1", "Sign in", True),
        ("https://press.example/doi/pdf/1", "Journal of Sleep | Log in", True),
        ("https://press.example/login", "Welcome", True),
        ("https://idp.example/saml/request", "Sign in to your account", False),
        ("https://sso.example/", "Example University Login", True),
    ],
)
def test_two_signs_make_a_sign_in_page(address, title, password):
    # Arrange
    titles = [title]
    # Act
    answer = is_sign_in_page(address, titles, password)
    # Assert
    assert answer is True


@pytest.mark.parametrize(
    "address, title, password",
    [
        ("https://press.example/doi/1", "Ripples in sleep", True),
        ("https://press.example/doi/1", "The Babinski sign in infants", True),
        ("https://press.example/doi/1", "Sign in", False),
        ("https://press.example/doi/pdf/login.2020", "Ripples in sleep", False),
        ("https://press.example/blogin/1", "Just a moment...", True),
        ("https://press.example/doi/1", "Get access to this article", False),
    ],
)
def test_one_sign_alone_is_not_clear(address, title, password):
    # Arrange
    titles = [title]
    # Act
    answer = is_sign_in_page(address, titles, password)
    # Assert
    assert answer is False


def test_the_message_does_not_show_a_key_of_the_session():
    # Arrange
    address = "https://idp.example/login?ticket=ST-123#x"
    # Act
    message = str(SignInNeeded(address))
    # Assert
    assert message == "This page asks you to sign in: https://idp.example/login"
