# Local verification — December 7, 2026

Verified this project's `api` and `web` sources with native PostgreSQL 18, Python 3.13, and Node.js. No Docker was used. Existing source was present, so no archive or earlier source copy was restored. This directory has no Git repository; existing files were inspected and edits were limited to setup documentation, Compose credentials, ignored test files, and verification tooling. A frontend package lock was generated for repeatable installs.

## Production build

`npm run build` passed with Vite 7.3.8. FastAPI imported and completed application startup against an isolated PostgreSQL database, creating the schema successfully.

## API workflow

`scripts/verify_local.py` passed against the real API through Vite's `/api` proxy:

- Invalid invitations, duplicate usernames, and incorrect passwords are rejected.
- Registration, cookie login, trade creation/editing, and review saving work.
- Decimal values survive storage; timestamps without a timezone are rejected.
- PNG upload/download preserves bytes; invalid types and files above 5 MB are rejected.
- A second account cannot list, edit, review, replace charts on, or retrieve charts from another account's trades.
- Anonymous chart access is rejected. Logout invalidates the session; saved trades persist after signing back in.

The script cleans up its own randomly named accounts using `DATABASE_URL`; point both it and the API at the same dedicated local test database.

## Browser workflow

Verified in the in-app browser at `http://127.0.0.1:5173`:

- Invitation registration automatically signs in.
- A trade can be created, edited, searched, and marked reviewed.
- Review fields and the chart persist through reload. A PNG fixture uploaded through the actual file chooser rendered successfully.
- Search matches the saved asset and shows the empty state for an unmatched query. The Needs review filter excludes a reviewed trade.
- Discord preview and Copy for Discord work. Clipboard text matches the preview and excludes private review notes. Lesson and next-session text are explicitly entered in the share preview.
- Journal layout fits a 390 × 844 mobile viewport without horizontal overflow; mobile review width also stays within the viewport.
- Sign out returns to the sign-in screen.

## Environment limits and deployment scope

The sandbox blocks localhost socket connections (Windows error 10013). Permitted commands outside that restriction and the in-app browser successfully reached the local services, so localhost is no longer an end-to-end verification blocker.

The isolated verification database used port 55432 with a loopback-only test cluster. Its trust authentication and test invitation are disposable verification settings, not production configuration.

Docker is reserved for production. Compose supplies PostgreSQL only and now requires `POSTGRES_PASSWORD`; it is not a complete app deployment. Docker execution and production HTTPS/cookie routing were not tested. Production API and web hosting still need deployment configuration. Discord posting remains manual by design.
