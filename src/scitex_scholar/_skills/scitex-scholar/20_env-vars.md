---
description: |
  [TOPIC] Env Vars
  [DETAILS] every SCITEX_SCHOLAR_* variable, its purpose and default.
tags: [scitex-scholar-env-vars, scitex-scholar]
---


# scitex-scholar — Environment Variables

Only the `SCITEX_SCHOLAR_*` family is module-owned; ecosystem-shared vars
(`SCITEX_CLOUD_*`, `SCITEX_NOTIFICATION_*`, etc.) are documented by their
owning packages and only consumed read-only here.

## Project / paths

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_PROJECT` | Default scholar project name. | `default` | string |

## Email / SSO / SMTP

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_FROM_EMAIL_ADDRESS` | SMTP login of the sender. | `—` | string |
| `SCITEX_SCHOLAR_FROM_EMAIL_PASSWORD` | SMTP password. | `—` | string |
| `SCITEX_SCHOLAR_FROM_EMAIL_SMTP_SERVER` | SMTP host. Without it no screenshot mail is sent. | `—` | string |
| `SCITEX_SCHOLAR_FROM_EMAIL_SMTP_PORT` | SMTP port. | `587` | int |
| `SCITEX_SCHOLAR_FROM_EMAIL_SMTP_CA_FILE` | Certificate file of the authority behind a private mail server. The server's certificate is always verified; unset, the authorities of the system are asked. | `—` | path |
| `SCITEX_SCHOLAR_NOTIFICATION_EMAIL` | Where sign-in mails go. With a mail server and no `SCITEX_SCHOLAR_ALERT_BACKENDS`, only the screenshot of the page that needs a code is sent. | `—` | string |
| `SCITEX_SCHOLAR_ALERT_BACKENDS` | Who tells about a sign-in, comma-separated, e.g. `audio,email`. `email` uses the settings above, any other name is a backend of scitex-notification (in `scitex-scholar[all]`). | `—` (no notice) | string (CSV) |
| `SCITEX_SCHOLAR_SSO_EMAIL` / `_USERNAME` / `_PASSWORD` | Generic SSO credentials. | `—` | string |
| `SCITEX_SCHOLAR_UNIMELB_SSO_USERNAME` / `_PASSWORD` | University of Melbourne SSO credentials. | `—` | string |
| `SCITEX_SCHOLAR_SHIBBOLETH_EMAIL` | Shibboleth login email. | `—` | string |

## Paywall / OpenAthens

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_ENABLE_PAYWALL_ACCESS` | Opt-in: allow authenticated paywall traversal. | `false` | bool |
| `SCITEX_SCHOLAR_TRACK_PAYWALL_ATTEMPTS` | Record paywall attempts in the paper's metadata. | `true` | bool |
| `SCITEX_SCHOLAR_OPENATHENS_ENABLED` | OpenAthens backend. | `true` | bool |
| `SCITEX_SCHOLAR_OPENATHENS_EMAIL` | OpenAthens email. | `—` | string |
| `SCITEX_SCHOLAR_OPENURL_RESOLVER_URL` | Institutional OpenURL resolver. | `—` | URL |
| `SCITEX_SCHOLAR_EZPROXY_EMAIL` | EZproxy email. | `—` | string |

## Anti-bot / CAPTCHA

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_2CAPTCHA_API_KEY` | 2Captcha API key. | `—` | string |

## Backend APIs

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_CROSSREF_API_KEY` | CrossRef API key (polite pool). | `—` | string |
| `SCITEX_SCHOLAR_CROSSREF_API_URL` | crossref-local HTTP endpoint (metadata engine AND citation graph / GUI). Not the public api.crossref.org, which is fixed in code. | http://127.0.0.1:3333 | URL |
| `SCITEX_SCHOLAR_CROSSREF_EMAIL` | Mailto for CrossRef polite pool. | `—` | string |
| `SCITEX_SCHOLAR_CROSSREF_LOCAL_API_URL` | DEPRECATED alias of `SCITEX_SCHOLAR_CROSSREF_API_URL` (read loudly; removed with the other legacy spellings). | — | URL |
| `SCITEX_SCHOLAR_OPENALEX_API_URL` | openalex-local HTTP endpoint. | http://127.0.0.1:31292 | URL |
| `SCITEX_SCHOLAR_PUBMED_API_KEY` | PubMed API key. | `—` | string |
| `SCHOLAR_EMAIL` | Your optional contact address for scholarly APIs. Unpaywall requires an address. | `—` | string |
| `SCITEX_SCHOLAR_PUBMED_EMAIL` | PubMed mailto. | `—` | string |
| `SCITEX_SCHOLAR_SEMANTIC_SCHOLAR_API_KEY` | Semantic Scholar API key. | `—` | string |
| `SCITEX_SCHOLAR_UNPAYWALL_EMAIL` | Unpaywall mailto. | `—` | string |

## PDF / download

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_AUTO_DOWNLOAD` | Auto-download PDFs after enrichment. | `false` | bool |
| `SCITEX_SCHOLAR_AUTO_ENRICH` | Auto-enrich on BibTeX import. | `true` | bool |
| `SCITEX_SCHOLAR_PREFER_OPEN_ACCESS` | Prefer OA versions over paywalled. | `true` | bool |
| `SCITEX_SCHOLAR_SIGN_IN_WAIT_S` | Seconds to wait for you to sign in at a publisher (`interactive` browser mode only). | `300` | int |
| `SCITEX_SCHOLAR_PDF_USE_PARALLEL` | Use parallel PDF downloads. | `true` | bool |
| `SCITEX_SCHOLAR_PDF_MAX_PARALLEL` | Max concurrent PDF downloads. | `8` | int |

## Cache

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_USE_CACHE_DOWNLOAD` | Cache PDF downloads. | `true` | bool |
| `SCITEX_SCHOLAR_USE_CACHE_ENGINE` | Cache search-engine responses. | `true` | bool |
| `SCITEX_SCHOLAR_USE_CACHE_URL` | Cache URL resolutions. | `true` | bool |

## Misc

| Variable | Purpose | Default | Type |
|---|---|---|---|
| `SCITEX_SCHOLAR_CAPTURE_SCREENSHOTS` | Capture debug screenshots during browser sessions. | `true` | bool |
| `SCITEX_SCHOLAR_CHROME_PROFILE_NAME` | Named Chrome profile for authenticated sessions. | unset | string |
| `SCITEX_SCHOLAR_DEBUG_MODE` | Verbose tracing. | `false` | bool |

## Feature flags

- **opt-out:** `SCITEX_SCHOLAR_AUTO_ENRICH=false`,
  `SCITEX_SCHOLAR_PREFER_OPEN_ACCESS=false`,
  `SCITEX_SCHOLAR_PDF_USE_PARALLEL=false`,
  `SCITEX_SCHOLAR_OPENATHENS_ENABLED=false`,
  `SCITEX_SCHOLAR_TRACK_PAYWALL_ATTEMPTS=false`,
  `SCITEX_SCHOLAR_CAPTURE_SCREENSHOTS=false`,
  `SCITEX_SCHOLAR_USE_CACHE_*=false`.
- **opt-in (external / security-sensitive):**
  `SCITEX_SCHOLAR_ENABLE_PAYWALL_ACCESS=true`,
  `SCITEX_SCHOLAR_AUTO_DOWNLOAD=true`,
  `SCITEX_SCHOLAR_DEBUG_MODE=true`.

## Cross-package (read-only)

scitex-scholar also reads a broad set of ecosystem vars (`SCITEX_CLOUD_*`,
`SCITEX_NOTIFICATION_*`, `SCITEX_AUDIO_*`, `SCITEX_OROCHI_*`,
`SCITEX_WRITER_*`, `SCITEX_DEV_*`, `SCITEX_TUNNEL_*`, `SCITEX_UI_*`). These
are documented by their owning packages — set them there, not here.

Exception with a scholar-owned canonical name: `SCITEX_SCHOLAR_APP_MODE`
(`hub` | `standalone`, default `standalone`) selects the GUI mode. The
pre-convention `SCITEX_APP_MODE` still works as a legacy fallback behind a
loud deprecation warning (see `src/scitex_scholar/_utils/_env.py`).

## Audit

```bash
grep -rhoE 'SCITEX_[A-Z0-9_]+' $HOME/proj/scitex-scholar/src/ | sort -u
```
