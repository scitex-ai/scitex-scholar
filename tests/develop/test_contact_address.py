"""Keep retired addresses out of both the source and the bundled docs."""

import asyncio
from pathlib import Path

from scitex_scholar._utils._contact import (
    contact_email,
    contact_params,
    contact_user_agent,
)
from scitex_scholar.core.open_access import check_oa_status_unpaywall


def test_retired_domain_is_absent_from_src():
    # Arrange
    src = Path(__file__).resolve().parents[2] / "src"
    retired_domain = b"scitex.io"

    # Act
    occurrences = [
        str(path.relative_to(src))
        for path in src.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and retired_domain in path.read_bytes().lower()
    ]

    # Assert
    assert occurrences == []


def test_no_contact_keeps_only_package_identity():
    # Arrange
    email = contact_email("")

    # Act
    identity = contact_user_agent(email), contact_params(email, "mailto")

    # Assert
    assert identity == (
        "scitex-scholar (+https://github.com/scitex-ai/scitex-scholar)",
        {},
    )


def test_explicit_contact_is_sent():
    # Arrange
    address = " reader@example.org "

    # Act
    email = contact_email(address)
    contact = contact_user_agent(email), contact_params(email, "email")

    # Assert
    assert contact == (
        "scitex-scholar (+https://github.com/scitex-ai/scitex-scholar) (mailto:reader@example.org)",
        {"email": "reader@example.org"},
    )


def test_unpaywall_lookup_without_contact_reports_missing_email():
    # Arrange
    doi = "10.1234/example"

    # Act
    result = asyncio.run(check_oa_status_unpaywall(doi, email=""))

    # Assert
    assert result.source == "unpaywall_email_required"
