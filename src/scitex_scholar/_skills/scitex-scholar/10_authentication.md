---
description: |
  [TOPIC] Authentication
  [DETAILS] OpenAthens / Shibboleth SSO authentication for institutional PDF access.
tags: [scitex-scholar-authentication, scitex-scholar]
---


# Authentication

Scholar uses **OpenAthens** (and Shibboleth-compatible) SSO to access paywalled PDFs through your institution's subscription. Cookies are cached so subsequent runs don't re-prompt.

## CLI — `scitex-scholar auth {status, login, logout, refresh}`

```bash
# Read-only inspection (no browser launch). Exit 0 if any session valid.
scitex-scholar auth status
scitex-scholar auth status --json

# Pre-warm the cached session (triggers SSO flow now — debug-friendly).
scitex-scholar auth login
scitex-scholar auth login --browser-mode interactive

# Clear cached session(s). --yes/-y is REQUIRED (mutating, non-interactive).
scitex-scholar auth logout -y
scitex-scholar auth logout --provider openathens -y
scitex-scholar auth logout --dry-run

# Force re-login: logout --yes + login
scitex-scholar auth refresh
```

`auth login` runs the same flow `paper fetch` triggers lazily — useful
when iterating on the SSO automator without needing a real DOI to
fetch.

## Python — `ScholarAuthManager`

```python
from scitex_scholar.auth import ScholarAuthManager

auth = ScholarAuthManager()   # login email from SCITEX_SCHOLAR_OPENATHENS_EMAIL

# In async code:
await auth.is_authenticate_async(verify_live=False)   # → bool, from the cached session
await auth.authenticate_async(provider_name="openathens")
await auth.logout_async()
```

## Login

`scitex-scholar auth login` or `authenticate_async()` launches a Chromium window. Sign in with your institutional credentials and complete MFA (e.g. Okta Verify push). The session cookies are persisted to:

```
~/.scitex/scholar/runtime/cache/auth/openathens.json
```

Subsequent pipeline runs reuse this file until cookies expire.

## Cookie file

Important entries written to `openathens.json`:
- `myAthens` session cookie
- Federated `_shibsession_*` (per-resource)
- `oamps` (OpenAthens MPS)

If a publisher fails authorization despite a "logged in" status, expire the cache and re-auth:

```bash
scitex-scholar auth logout --provider openathens -y
scitex-scholar auth login
```

## Environment variables

- `SCITEX_SCHOLAR_OPENATHENS_EMAIL` (required for login)
- `SCITEX_SCHOLAR_2CAPTCHA_API_KEY` (for CAPTCHA solver extension)

## MCP

```
scholar_authenticate(method="openathens", confirm=True)
scholar_check_auth_status(method="openathens", verify_live=True)
scholar_logout(method="openathens")
```

## MFA / CAPTCHA escalation

During pipeline runs the authenticator detects when human input is needed (Okta Verify push, hCaptcha) and either:
- Pauses and shows a visible browser tab (interactive mode)
- Sends a notification via `scitex-notification` (configured backend)

See the `scitex-notification` package for phone-call/SMS escalation when running unattended.
