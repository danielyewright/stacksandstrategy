# Stacks & Strategy

Mobile-first trading journal built with React, Vite, FastAPI, and PostgreSQL.

## Local development on Windows

Local development uses native PostgreSQL, Python, and Node.js; Docker is reserved for production. Start your installed PostgreSQL service and create a dedicated database and login (for example, `journal` and `stacksandstrategy`) using pgAdmin or `psql`. Set `DATABASE_URL` to match those local credentials. The API creates its tables on startup.

For first-time setup, run these commands from the project root:

```powershell
python -m venv api/.venv
./api/.venv/Scripts/python.exe -m pip install -r api/requirements.txt
npm --prefix web install
Copy-Item .env.example .env
```

Edit `.env` with your local database credentials and invitation code. Then start both services from one PowerShell terminal:

```powershell
.\dev.ps1
```

Open http://127.0.0.1:5173. Press **Ctrl+C** to stop both services. The script uses `api/.venv` when available, loads the root `.env` without overriding settings already set in your shell, and leaves native PostgreSQL running separately. Run it from any directory using the full script path. If PowerShell blocks local scripts, use `powershell -ExecutionPolicy Bypass -File .\dev.ps1` for that invocation.

For Git Bash, WSL, Linux, or macOS, use the Bash launcher instead:

```bash
bash dev.sh
```

It uses the same root `.env`, starts both services, and stops them together on Ctrl+C. Keep native PostgreSQL running separately. Git Bash can use the existing Windows `api/.venv`; WSL/Linux/macOS need a virtual environment created with that environment's Python (`python3 -m venv api/.venv`, then `api/.venv/bin/python -m pip install -r api/requirements.txt`). Install web dependencies with `npm --prefix web install`. Copy `.env.example` to `.env` only if you have not configured it already.

Alternatively, start each service separately. In a PowerShell terminal, start the API:

```powershell
Set-Location api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL = 'postgresql://journal:journal_dev@127.0.0.1:5432/stacksandstrategy'
$env:JOURNAL_INVITE = 'replace-with-your-own-invitation-code'
$env:COOKIE_SECURE = '0'
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

In a second terminal from the project root, start the web client.

```powershell
Set-Location web
npm install
npm run dev
```

Open http://localhost:5173 and select **Use an invitation code** to create an account. Use the value of `JOURNAL_INVITE`. Usernames support letters, numbers, and underscores, and passwords require at least 12 characters.

## Build and deploy

Run `npm run build` inside `web`. Serve the resulting `dist` directory over HTTPS and route `/api/*` to FastAPI on the same origin. Leave `COOKIE_SECURE` enabled and use a dedicated database, your own database credentials, and a private invitation code.

`compose.yaml` runs all three production services: PostgreSQL (`db`), FastAPI (`api`), and the built React frontend served by Nginx (`web`). Docker remains production-only; local development uses the native scripts above.

Copy `.env.production.example` to `.env.production`, replace the password and invitation code, then run:

```bash
docker compose --env-file .env.production up -d --build
docker compose --env-file .env.production ps
```

The web service listens on `127.0.0.1:8080` by default (`WEB_PORT` changes the port) and proxies `/api/*` to the API. Put an HTTPS reverse proxy on the deployment host in front of that address. Production cookies require HTTPS; direct HTTP access is not a supported sign-in setup. PostgreSQL and API ports are internal to Compose. Startup waits for database and API health checks. Credentials stay in the backend environment and are not embedded in the frontend build.

PostgreSQL data, reviews, and uploaded charts persist in the existing `journal_data` volume. If that volume was initialized previously, use its existing database password: changing `POSTGRES_PASSWORD` does not change an existing PostgreSQL account's password. Stop the stack with `docker compose --env-file .env.production down`; do not add `-v` unless you intend to delete its database volume.

## Journal workflow

Log the asset, setup, direction, status, and time. Expand the trade details to capture prices, sizing, and outcome. Use the review to record rule adherence, mindset, execution, management, mistakes, lessons, an adjustment, notes, and an execution rating. Upload a private chart screenshot. Check-ins provide a preview and a **Send to Discord** action. Sending is currently a placeholder that reports Discord is not configured; it does not copy or transmit the message. A future server-side integration will use `.env` settings to connect Discord.

## Local verification

With the API and Vite running, set `JOURNAL_INVITE` and `DATABASE_URL` to the same values as the API, then run `python scripts/verify_local.py` from the project root using the API virtual environment's Python. Use a dedicated local test database. The check creates random test accounts and removes them with their trades and sessions afterward. Set `JOURNAL_BASE_URL` if Vite runs somewhere other than `http://127.0.0.1:5173`.

The check covers invitations, authentication, trade editing, reviews, upload limits, chart retrieval, account isolation, and persistence through logout/login. Browser and clipboard checks are documented in [LOCAL_VERIFICATION.md](LOCAL_VERIFICATION.md).

