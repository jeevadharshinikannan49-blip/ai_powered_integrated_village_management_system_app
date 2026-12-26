# Integrated Village Information Management System

The original standalone village application is preserved at
`website/original-village-app.html`. It is not embedded in `/app` because it
contains a separate demo login. The Flask-authenticated dashboard provides the
portal overview and feature navigation directly. Sign in at `/`; public
registration at `/register` creates resident accounts only.

## Setup

1. Create a MySQL database/user and apply `database/schema.sql`. Use MySQL
   8.0.16 or newer so the urgency and impact `CHECK` constraints are enforced.
2. Install dependencies with `python -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and replace its placeholder values with your
   local MySQL credentials. Alternatively, set `DATABASE_URL` to a
   `mysql://` / `mysql+pymysql://` connection URL. `DATABASE_URL` takes
   precedence; if it is absent, set `MYSQL_HOST`, `MYSQL_USER`,
   `MYSQL_PASSWORD`, and `MYSQL_DATABASE` (plus optional `MYSQL_PORT`, which
   defaults to `3306`). The backend loads `.env` automatically in local
   development and does not print its values. Database settings are checked
   when a database connection is requested, not at app startup, so the login
   page can load without them; database-backed sign-in requires valid
   credentials.
4. Set a persistent random `SECRET_KEY` in `.env` (the legacy
   `FLASK_SECRET_KEY` name is also supported). Set
   `SESSION_COOKIE_SECURE=true` when serving over HTTPS.
5. Create accounts using
   `python -m backend.create_user <username> <admin|village_officer|resident>`.
   The command securely prompts for a password and stores only its hash.
6. Start the server from the project root using `python -m backend.app`.

The development server binds to `0.0.0.0:5000` by default so another device on
the same trusted Wi-Fi network can connect. On the computer running Flask, find
its private IPv4 address (for example with `ipconfig` on Windows), then open
`http://<computer-ip>:5000/` on the phone. Allow Python through the private
network firewall if prompted; do not expose this development server to the
public internet. `HOST` and `PORT` environment variables can override the
defaults.

The login and dashboard include a web app manifest, icons, and a service worker
that caches only versioned static assets; authenticated pages and API responses
are always fetched from Flask. Service workers and home-screen installation
require a secure context: use HTTPS on the phone for PWA testing (plain HTTP
LAN access is suitable for responsive-browser testing but is not a secure
context). On supported browsers, use the browser's Install app / Add to Home
Screen action.

## Public internet deployment (Render / Railway)

The project includes a `Procfile`, `render.yaml`, `runtime.txt`, and
`.python-version` for Python 3.13.13. Gunicorn serves the WSGI app in production;
local `python -m backend.app` continues to bind to `0.0.0.0` and uses `PORT`
when provided. Gunicorn is intended for Linux cloud hosts; on Windows, use the
local Flask command. Do not expose Flask's development server to the internet.

1. **Create a cloud MySQL database.** Provision MySQL with a provider that
   permits connections from the web service. Use encrypted connections when
   the provider requires them. Keep database credentials in the cloud
   provider's private environment-variable settings, never in source control,
   screenshots, or chat.
2. **Apply the schema once.** Use the provider's SQL console or a trusted
   MySQL client to apply `database/schema.sql`. The schema uses
   `village_management`; if the provider pre-creates a differently named
   database and does not allow `CREATE DATABASE`, select that database and run
   the table definitions after omitting the file's initial `CREATE DATABASE`
   and `USE` statements. Set the application's database name/URL to match.
   The application does not run schema creation automatically.
3. **Deploy the code.** Push the project to a private Git repository and
   confirm `.env` is not tracked (it is excluded by `.gitignore`). On Render,
   create a Blueprint from `render.yaml`; provide `DATABASE_URL` in the service
   settings. On Railway, deploy the repository and configure its web service
   to use the included `Procfile` start command.
4. **Set production variables in the host dashboard.**
   - `APP_ENV=production`
   - `SECRET_KEY` set to a strong, persistent random value; Render's Blueprint
     generates one. Do not use the development fallback.
   - Either `DATABASE_URL` (recommended; must use a MySQL URL), or all of
     `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, and
     `MYSQL_DATABASE`.
   - `SESSION_COOKIE_SECURE=true` and `SESSION_COOKIE_SAMESITE=Lax` when served
     over HTTPS. `SameSite=None` is accepted only with secure cookies.
   - If the MySQL provider requires TLS and the URL does not include
     `ssl-mode=REQUIRED`, set `MYSQL_SSL=true`; optionally provide
     `MYSQL_SSL_CA` with the CA certificate path for certificate verification.
   Values in `DATABASE_URL` override individual MySQL settings. Never commit
   or log any of these credentials.
5. **Create the initial staff account** from the deployed service's private
   shell/console using
   `python -m backend.create_user <username> admin`. Enter the password at the
   secure prompt. Public `/register` sign-up can create resident accounts
   only; admin and village-officer roles remain provisioned by staff.
6. **Verify the live deployment.** Open the host's HTTPS URL, create a
   resident account at `/register`, sign in at `/`, and check `/app` and its
   features. HTTPS is required for secure session cookies, service workers,
   and home-screen installation.
7. **Protect public auth routes.** Configure the hosting provider or an edge
   firewall to rate-limit `/login` and `/register` before sharing the URL
   publicly. Public sign-up intentionally creates resident accounts without
   email verification; do not allow public role selection for staff.

In production, `ProxyFix` trusts one reverse-proxy hop by default; local
development trusts no forwarded headers. The `PROXY_FIX_X_FOR`,
`PROXY_FIX_X_PROTO`, `PROXY_FIX_X_HOST`, `PROXY_FIX_X_PORT`, and
`PROXY_FIX_X_PREFIX` variables control the counts. Only trust headers supplied
by the actual hosting proxy; do not expose the app directly while trusting
arbitrary forwarded headers.

## Added capabilities

- Complaint relationships use local character n-gram TF-IDF similarity. A
  similarity score is shown with each related report; the curated action
  guidance is labeled as a suggested action, not an automatically verified fix.
- Priority scores combine urgency (45%), public impact (35%), and a logarithmic
  affected-resident factor (20%). The factor is capped to avoid a single
  unusually large report dominating the ranking. High starts at 70, Medium at
  40, and lower scores are Low.
- Tamil voice input uses the browser Web Speech API with `ta-IN`; answers
  report actual problem records, not an assumed resident or village registry.
  Speech recognition availability and audio handling depend on the browser.
- Problem analysis and ranking stay empty until reports are registered. No
  demonstration records are inserted.
- Original portal scheme and village/resident figures are displayed as static
  reference data, not live MySQL records. Grievances, priorities, and exports
  use the project's MySQL problem reports. External data sync and compliance
  submission workflows are not configured in the current schema.
- The AI Chat Board reads current MySQL problem reports. Optionally configure
  `OPENAI_API_KEY`, `OPENAI_MODEL`, and `OPENAI_BASE_URL` in the root `.env` to
  use an OpenAI-compatible chat-completions endpoint. When no key is present or
  the endpoint is unavailable, the app answers locally from live report data.
  Configured LLM requests include the user's question and limited report
  metadata, not report titles or descriptions.
