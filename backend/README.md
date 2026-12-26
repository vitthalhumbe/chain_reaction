# ChainReaction backend

Run from the repository root with Python 3.13 and SQLite 3.37 or newer.

```sh
uv venv --python 3.13
uv pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Reuse the existing virtual environment if present. Local defaults work without a configuration file. Open http://127.0.0.1:8000/docs and use the same hostname throughout. The API checks the Host header against APP_ORIGIN.

## Configuration

Copy .env.example to .env for local overrides. Use simple KEY=value lines. Process environment variables take precedence. Restart after changing settings. Keep .env, database files, and all email outboxes private.

- APP_ORIGIN is the exact public API origin with no trailing slash. For a separate local React server set FRONTEND_ORIGIN to its exact origin, e.g. http://127.0.0.1:5173. Use the same hostname and scheme for both servers. Use fetch with credentials set to include.
- DATABASE_PATH defaults to chainreaction.db. Startup migrates schema v1 to v2. Existing accounts start unverified. Make a SQLite backup before upgrading a deployed instance.
- SESSION_HOURS defaults to 168. The session cookie is HttpOnly, SameSite=Lax and Secure for HTTPS.
- MAX_BODY_BYTES defaults to 262144. Send application/json for requests with bodies.
- REQUESTS_PER_MINUTE defaults to 240 per IP. AUTH_PER_MINUTE defaults to 10 auth POSTs per IP and 10 login attempts per email. Windows live in one process and reset on restart. Respect Retry-After on 429.
- LOG_LEVEL defaults to INFO. Request logs use route templates and request IDs. Never put credentials or codes in URLs.

## Account flows

All routes below use /api/v1/auth. Passwords must have 15 to 128 characters. Codes go in JSON bodies.

| Method and route | Body or behavior |
| --- | --- |
| POST /register | email, password. Starts a session and requests a verification code. |
| POST /login | email, password. Starts a fresh session. |
| GET /me | Returns account, workspace ID and email_verified. |
| POST /verify-email | token. Sign in to the matching account first. |
| POST /resend-verification | Signed-in session required. |
| POST /forgot-password | email. Returns the same 202 response for known and unknown accounts. |
| POST /reset-password | token, new_password. Signs out all sessions. |
| POST /change-password | current_password, new_password. Signs out all sessions. |
| POST /logout | Revokes the current session. |
| POST /logout-all | Revokes every session for the signed-in account. |

With no SMTP_HOST in development, open the newest .local-mail/chainreaction-*.eml file for the code. Files older than a day are removed on subsequent deliveries. Verification codes last 60 minutes and reset codes last 15 minutes. Only the latest code of each kind works. Wait 60 seconds before requesting a replacement. Delivery runs after the HTTP response. On mail_failure, check SMTP configuration and request a new code.

## Production

Set APP_ENV=production, APP_ORIGIN=https://your-host, an absolute DATABASE_PATH in a writable private directory, SMTP_HOST and MAIL_FROM. Set SMTP_USER and SMTP_PASSWORD together if required. Use a STARTTLS server (default port 587). Store settings in a protected server-side environment file. Production disables API docs and requires verified email for business access. Existing accounts can sign in and use resend-verification.

Run one Uvicorn worker bound to loopback behind HTTPS Nginx. Preserve the public Host, overwrite forwarded client IP and scheme headers, and trust only the loopback proxy in Uvicorn. Match the proxy body limit to MAX_BODY_BYTES. For production cookie-authenticated writes send the exact Origin header. No real email service is bundled. Verify sending with a controlled inbox before opening registration.

## Errors

Errors return an error object with code, message, details and request_id. The same ID is in X-Request-ID. Validation details contain field and reason. Use the ID to correlate failures with server logs.
