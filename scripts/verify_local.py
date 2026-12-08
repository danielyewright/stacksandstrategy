"""Exercise the running API through Vite against a disposable local database.

Set JOURNAL_INVITE and DATABASE_URL, then run python scripts/verify_local.py.
Only the randomly named accounts created by this check are removed.
"""
import base64
import http.cookiejar
import json
import os
import secrets
import urllib.error
import urllib.request

import psycopg2


BASE = os.getenv("JOURNAL_BASE_URL", "http://127.0.0.1:5173")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a5xkAAAAASUVORK5CYII=")


def client():
    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(browser, method, path, data=None, expected=200):
    raw = isinstance(data, bytes)
    body = data if raw else json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(BASE + "/api" + path, data=body, method=method,
                                 headers={"Content-Type": "image/png" if raw else "application/json"})
    try:
        response = browser.open(req, timeout=15)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        payload = response.read()
        assert response.status == expected, (method, path, response.status, payload[:300])
        if payload and "application/json" in response.headers.get("Content-Type", ""):
            return json.loads(payload)
        return payload


def main():
    invite = os.environ["JOURNAL_INVITE"]
    database_url = os.environ["DATABASE_URL"]
    users = ["verify_" + secrets.token_hex(6) for _ in range(2)]
    password = secrets.token_urlsafe(24)
    first, second, anonymous = client(), client(), client()
    try:
        request(anonymous, "GET", "/trades", expected=401)
        for browser, username in zip((first, second), users):
            credentials = dict(username=username, password=password, invite=invite)
            request(browser, "POST", "/register", {**credentials, "invite": "invalid"}, 403)
            request(browser, "POST", "/register", credentials, 201)
            request(browser, "POST", "/register", credentials, 409)
            request(browser, "POST", "/login", {**credentials, "password": "invalid-password"}, 401)
            request(browser, "POST", "/login", credentials)
        print("PASS invite-only registration, duplicate handling, login and cookies")
        trade = dict(asset="ES", setup="Local smoke test", direction="Long",
                     opened_at="2026-12-07T10:15:00-05:00", result="Loss", rr_ratio="2",
                     stop="5990.125", target="6020.125", size="2", pnl="-0.255",
                     equity="10000", point_gain_loss="-10", trade_rate=8)
        request(first, "POST", "/trades", {**trade, "opened_at": "2026-12-07T10:15:00"}, 422)
        trade_id = request(first, "POST", "/trades", trade, 201)["id"]
        path = f"/trades/{trade_id}"
        request(first, "PUT", path, {**trade, "result": "Win"})
        review = dict(adherence="Yes", notes="Private smoke test note", adjustment="Wait for confirmation", mistakes="Entered early")
        request(first, "PUT", path + "/review", review)
        request(first, "PUT", path + "/chart", b"invalid", 415)
        request(first, "PUT", path + "/chart", b"x" * (5 * 1024 * 1024 + 1), 413)
        request(first, "PUT", path + "/chart", PNG)
        assert request(first, "GET", path + "/chart") == PNG
        saved = next(row for row in request(first, "GET", "/trades") if row["id"] == trade_id)
        assert saved["details"]["result"] == "Win"
        assert saved["details"]["stop"] == "5990.125"
        assert saved["review"]["notes"] == review["notes"] and saved["has_chart"]
        print("PASS trade create/edit, decimal and timezone data, private review, chart round-trip and limits")
        assert request(second, "GET", "/trades") == []
        for suffix, data in (("", trade), ("/review", review), ("/chart", PNG)):
            request(second, "PUT", path + suffix, data, 404)
        request(second, "GET", path + "/chart", expected=404)
        request(anonymous, "GET", path + "/chart", expected=401)
        print("PASS account isolation for trade, review and chart access")
        request(first, "POST", "/logout", expected=204)
        request(first, "GET", "/trades", expected=401)
        request(first, "POST", "/login", dict(username=users[0], password=password))
        assert any(row["id"] == trade_id for row in request(first, "GET", "/trades"))
        print("PASS logout invalidation and persistence after sign-in")
    finally:
        with psycopg2.connect(database_url) as connection, connection.cursor() as cursor:
            cursor.execute("DELETE FROM accounts WHERE username = ANY(%s)", (users,))


if __name__ == "__main__":
    main()
