# Stacks & Strategy

Mobile-first trading journal built with React, Vite, FastAPI, and PostgreSQL.

The interface uses Bootstrap **6.0.0-alpha.2**, pinned in `web/package.json`, with v6 form controls, themed buttons and alerts, cards, navigation, tables, and responsive utilities. `web/style.css` contains app layout, safe-area spacing, chart sizing, the textarea-resizing rule, and Bootstrap token customizations for disabled controls and the dark palette. On mobile, the top navbar and bottom navigation stay fixed while content scrolls between them. Bootstrap Alpha 2 supports Safari 26+ on macOS/iOS, Chrome/Edge 138+, and Firefox 147+; see the [official release notes](https://blog.getbootstrap.com/2026/11/23/bootstrap-6-alpha-2/).

Use the **Color mode** button in the top bar to choose **Light**, **Dark**, or **Auto**. Auto is the default and follows the device appearance, including changes while the app is open. Your choice is stored in this browser, synchronized across tabs, and applied before the app renders. Dark mode uses near-black backgrounds across the app, forms, navigation, cards, menus, and report tables. The control is also available on the sign-in screen.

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

To access the app from a phone on the same Wi-Fi network, run:

```bash
bash dev.sh --lan
```

Open the **Network** URL printed by Vite (for example, `http://192.168.1.20:5173`) on your phone. Allow Node.js incoming connections if macOS asks. Use `COOKIE_SECURE=0` in your local `.env` for sign-in over HTTP. Vite forwards API requests to the local backend, so only port 5173 needs network access. Use this mode on a trusted local network.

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

The trade form matches the physical journal: Date, Time, Setup Name, Pair/Asset, Direction, Position Size, RR Ratio, Stop Loss, Take Profit, Result, Point Gain/Loss, Equity, PNL (%), and Trade Rate (1–10). Enter percentages directly, such as `6.25` for 6.25%. All fields must be filled before saving a trade or entering a review; zero counts as filled.

The review follows the journal's Mindset and Trade Breakdown sections: feelings about the trade, a written answer about rule adherence, Analysis and Execution, Trade Management, Errors, What needs to be improved, and Comments and Notes. Upload the chart alongside the review. Check-in provides a preview and a **Send to Discord** action. Opening it from a saved review fills the rule-adherence answer, errors, and improvements and includes its chart; opening Check-in from navigation starts blank. Sending posts the displayed fields as an embed attributed to the journal username.

To connect Discord, create a channel webhook under **Server Settings → Integrations → Webhooks**, copy its URL, and set `DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...` in your local `.env` (or `.env.production` for Compose). Restart the launcher or recreate the production API container after changing it. The webhook URL stays on the server; never put it in frontend settings or commit it. The send button reports delivery errors and disables after a successful send until the content changes. If delivery cannot be confirmed, check the channel before retrying to avoid duplicate posts.

## Trade performance

Open **Performance** to review groups of 10 trades in the order they were logged (1–10, 11–20, and so on). The latest group opens first, including an unfinished group. Each account has its own saved reflections for each group: emotions, triggers, emotional plans, decision-making, six mistake checklist entries, six positive-occurrence entries, and improvement plans.

Summary metrics use the recorded journal values. PNL is the sum of the trade percentages, not compounded account return; average wins and losses also use percentages. Win rate includes break-even trades in the denominator. Equity is the most recent equity by trade date. Profitable days use daily summed PNL, and average daily close averages each trading day's last recorded equity within the group. Days use the browser's time zone and the journal trade date. The page includes these definitions, and missing data displays as a dash.

Restart the API after updating: startup creates the `performance_reviews` table automatically. Install the updated API requirements so the time-zone data is available.

## Custom reports

Open **Reports** to filter by date range, pair/asset, setup, direction, result, and review status. Choose individual trades or group results by asset, setup, direction, result, day, week (Monday start), or month. Select trade/review columns or grouped metrics, choose a sort field and order, then select **Run report**. Dates include entire selected days in the browser's time zone.

Results show 10 rows per page, with summaries calculated across all matching trades. **Download CSV** includes every matching row and the selected columns, even when results span multiple pages. Changing options requires running the report again before export. Group PNL sums recorded trade percentages rather than compounding returns; average wins and losses use trade percentages, and win rate includes break-even trades. Missing values stay blank in CSV and appear as a dash on screen. Reports, filter choices, and exports are restricted to the signed-in account. Report definitions are configured for each run; they are not saved as named templates.

## Reset to demo data

Stop the app, keep PostgreSQL running, then run from the project root on macOS/Linux:

```bash
api/.venv/bin/python scripts/seed_demo.py
```

On Windows:

```powershell
./api/.venv/Scripts/python.exe scripts/seed_demo.py
```

This **deletes every existing account, login session, trade, review, chart, and performance reflection** in the database selected by `DATABASE_URL` (shell setting first, otherwise the root `.env`). It creates one demo account with **500 complete trades, 500 reviews, 500 generated PNG charts, and 50 performance reflections**. The replacement runs in a transaction and rolls back if insertion or count validation fails. Re-running replaces the dataset instead of duplicating it. The API does not need to be running; the script initializes its schema.

Sign in as **`demo`** with password **`DemoTrading2026!`**. Override the password with `DEMO_PASSWORD` or `--password`; use `--username` to change the username. `--trades` accepts multiples of 10, `--end-date YYYY-MM-DD` fixes the last demo date, and `--env-file PATH` selects another configuration file. The data includes wins, losses, break-even results, long/short trades, varied assets and setups, and 100 trading days. Chart prices are fictional, equity is the post-trade balance, and fees are excluded. Existing sessions are cleared, so sign in again after restarting the app. No Discord messages are sent, and there is no separate stored check-in history to seed.

## Local verification

With the API and Vite running, set `JOURNAL_INVITE` and `DATABASE_URL` to the same values as the API, then run `python scripts/verify_local.py` from the project root using the API virtual environment's Python. Use a dedicated local test database. The check creates random test accounts and removes them with their trades and sessions afterward. Set `JOURNAL_BASE_URL` if Vite runs somewhere other than `http://127.0.0.1:5173`.

The check covers invitations, authentication, trade editing, reviews, upload limits, chart retrieval, account isolation, and persistence through logout/login. Browser and clipboard checks are documented in [LOCAL_VERIFICATION.md](LOCAL_VERIFICATION.md).

