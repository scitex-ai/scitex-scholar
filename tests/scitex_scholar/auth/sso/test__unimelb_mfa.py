"""The UniMelb automator keeps its MFA steps after their move to a mixin."""

from __future__ import annotations

import pytest


def test_automator_resolves_mfa_steps_from_the_mixin():
    # Arrange
    pytest.importorskip("playwright")
    from scitex_scholar.auth.sso._unimelb_mfa import UniMelbMFAMixin
    from scitex_scholar.auth.sso.UniversityOfMelbourneSSOAutomator import (
        UniversityOfMelbourneSSOAutomator,
    )

    # Act
    owners = {
        name: getattr(UniversityOfMelbourneSSOAutomator, name).__qualname__
        for name in (
            "_handle_mfa_select_step_async",
            "_handle_duo_authentication_async",
        )
    }
    # Assert
    assert owners == {
        "_handle_mfa_select_step_async": (
            f"{UniMelbMFAMixin.__name__}._handle_mfa_select_step_async"
        ),
        "_handle_duo_authentication_async": (
            f"{UniMelbMFAMixin.__name__}._handle_duo_authentication_async"
        ),
    }


# EOF
