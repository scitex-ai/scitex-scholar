"""Behavioral tests for scitex_scholar.auth.ScholarAuthManager."""

import asyncio
import os

import pytest

from scitex_scholar.auth.providers.BaseAuthenticator import BaseAuthenticator


def test_import_ScholarAuthManager_module_loads_via_importorskip():
    """Module loads via ``pytest.importorskip`` and reports its declared name.

    The import itself is the production behaviour under test (a
    missing dependency is reported as a skip, not a pass). The
    single assertion verifies the loaded module's ``__name__``
    matches the requested dotted path — catches accidental aliasing
    and packaging-path drift, which a bare import does not.
    """
    # Arrange
    name = "scitex_scholar.auth.ScholarAuthManager"
    # Act
    mod = pytest.importorskip(name)
    # Assert
    assert mod.__name__ == name


class _FakeFailingAuthenticator(BaseAuthenticator):
    """Real (non-mock) authenticator stand-in whose authentication always fails."""

    async def is_authenticate_async(self, verify_live: bool = False) -> bool:
        return False

    async def authenticate_async(self, **kwargs) -> dict:
        return {}

    async def get_auth_headers_async(self) -> dict:
        return {}

    async def get_auth_cookies_async(self) -> list:
        return []

    async def logout_async(self) -> None:
        return None

    async def get_session_info_async(self) -> dict:
        return {}


class TestEnsureAuthenticateAsyncNoProvidersConfigured:
    """Regression: open-access-only usage must not hard-fail (#scholar-ai-for-science)."""

    def test_ensure_authenticate_returns_false_when_no_providers_configured(self):
        # Arrange
        from scitex_scholar.auth.ScholarAuthManager import ScholarAuthManager

        manager = ScholarAuthManager(
            email_openathens=None, email_ezproxy=None, email_shibboleth=None
        )
        # Act
        result = asyncio.run(manager.ensure_authenticate_async())
        # Assert
        assert result is False

    def test_authenticate_async_still_raises_when_no_providers_configured(self):
        """authenticate_async itself is unchanged: calling it directly with
        no providers is still an explicit error, distinct from the
        ensure_authenticate_async anonymous-fallback path."""
        # Arrange
        from scitex_logging import AuthenticationError

        from scitex_scholar.auth.ScholarAuthManager import ScholarAuthManager

        manager = ScholarAuthManager(
            email_openathens=None, email_ezproxy=None, email_shibboleth=None
        )
        # Act
        # Assert
        with pytest.raises(AuthenticationError):
            asyncio.run(manager.authenticate_async())

    def test_ensure_authenticate_raises_when_provider_configured_but_fails(self):
        """When a provider IS configured, a failed authentication attempt
        must still surface as an error (no silent fallback for a genuinely
        broken/expired institutional login)."""
        # Arrange
        from scitex_logging import AuthenticationError

        from scitex_scholar.auth.ScholarAuthManager import ScholarAuthManager

        manager = ScholarAuthManager(
            email_openathens=None, email_ezproxy=None, email_shibboleth=None
        )
        manager._register_provider("fake", _FakeFailingAuthenticator())
        # Act
        # Assert
        with pytest.raises(AuthenticationError):
            asyncio.run(manager.ensure_authenticate_async())


class _LoginRefusingAuthenticator(_FakeFailingAuthenticator):
    """Expired session whose login must never be attempted by a batch."""

    def __init__(self, valid_session: bool = False):
        super().__init__()
        self.valid_session = valid_session
        self.login_attempts = 0

    async def is_authenticate_async(self, verify_live: bool = False) -> bool:
        return self.valid_session

    async def authenticate_async(self, **kwargs) -> dict:
        self.login_attempts += 1
        return {}


def _manager_with(provider=None, **emails):
    from scitex_scholar.auth.ScholarAuthManager import ScholarAuthManager

    emails = {
        "email_openathens": None,
        "email_ezproxy": None,
        "email_shibboleth": None,
        **emails,
    }
    manager = ScholarAuthManager(**emails)
    if provider is not None:
        manager._register_provider("openathens", provider)
    return manager


class TestSessionStateAsync:
    """Batch callers read the session state; they never trigger a login."""

    def test_no_provider_is_not_configured(self):
        # Arrange
        manager = _manager_with()
        # Act
        state = asyncio.run(manager.session_state_async())
        # Assert
        assert state == "not_configured"

    def test_expired_session_is_login_required(self):
        # Arrange
        manager = _manager_with(_LoginRefusingAuthenticator())
        # Act
        state = asyncio.run(manager.session_state_async())
        # Assert
        assert state == "login_required"

    def test_expired_session_check_attempts_no_login(self):
        # Arrange
        provider = _LoginRefusingAuthenticator()
        manager = _manager_with(provider)
        # Act
        asyncio.run(manager.session_state_async())
        # Assert
        assert provider.login_attempts == 0

    def test_valid_cached_session_is_authenticated(self):
        # Arrange
        manager = _manager_with(_LoginRefusingAuthenticator(valid_session=True))
        # Act
        state = asyncio.run(manager.session_state_async())
        # Assert
        assert state == "authenticated"


@pytest.fixture
def openathens_email_in_env(tmp_path):
    """Set the OpenAthens email in the real process environment, then restore."""
    values = {
        "SCITEX_DIR": str(tmp_path),
        "SCITEX_SCHOLAR_OPENATHENS_EMAIL": "a@uni.example.edu",
        "SCITEX_SCHOLAR_EZPROXY_EMAIL": None,
        "SCITEX_SCHOLAR_SHIBBOLETH_EMAIL": None,
    }
    saved = {name: os.environ.get(name) for name in values}
    for name, value in values.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    yield
    for name, value in saved.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


class TestProviderEmailsReadPerInstance:
    """The provider email is read when the manager is built, not at import."""

    def test_email_set_after_import_registers_the_provider(
        self, openathens_email_in_env
    ):
        # Arrange
        from scitex_scholar.auth.ScholarAuthManager import ScholarAuthManager

        # Act
        manager = ScholarAuthManager()
        # Assert
        assert manager.list_providers() == ["openathens"]

    def test_explicit_none_disables_the_provider(self, openathens_email_in_env):
        # Arrange
        explicit = {"email_openathens": None}
        # Act
        manager = _manager_with(**explicit)
        # Assert
        assert manager.list_providers() == []


# EOF
