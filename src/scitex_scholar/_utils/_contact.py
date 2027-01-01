"""Identify Scholar requests and send contact details only when configured."""

import os

USER_AGENT = "scitex-scholar (+https://github.com/scitex-ai/scitex-scholar)"


def contact_email(email: str | None = None) -> str | None:
    """Use an explicit contact or the caller's SCHOLAR_EMAIL setting."""
    if email is None:
        email = os.getenv("SCHOLAR_EMAIL")
    return (email or "").strip() or None


def contact_user_agent(email: str | None = None) -> str:
    """Build the identifying header with optional contact information."""
    if email:
        return f"{USER_AGENT} (mailto:{email})"
    return USER_AGENT


def contact_params(email: str | None, field: str) -> dict[str, str]:
    """Omit the contact query parameter when no address was supplied."""
    return {field: email} if email else {}
