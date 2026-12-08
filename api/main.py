import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import ssl
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit

import certifi
import psycopg2
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field
from psycopg2.extras import Json, RealDictCursor
from starlette.concurrency import run_in_threadpool
from performance import journal_timezone, summarize
from reports import ReportSpec, build_report, metadata as report_metadata, report_csv


@contextmanager
def database():
    # Native development uses DATABASE_URL; Compose supplies libpq PG* settings.
    with closing(psycopg2.connect(os.getenv("DATABASE_URL", ""))) as conn:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
            yield cursor


@asynccontextmanager
async def lifespan(app):
    with database() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                username text UNIQUE NOT NULL,
                password_hash bytea NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash bytea PRIMARY KEY,
                account_id bigint NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                expires_at timestamptz NOT NULL DEFAULT now() + interval '7 days'
            );
            CREATE TABLE IF NOT EXISTS trades (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                account_id bigint NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                opened_at timestamptz NOT NULL,
                details jsonb NOT NULL,
                review jsonb,
                chart bytea,
                chart_type text
            );
            CREATE INDEX IF NOT EXISTS trades_account_date
                ON trades (account_id, opened_at DESC, id DESC);
            CREATE TABLE IF NOT EXISTS performance_reviews (
                account_id bigint NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
                batch_index integer NOT NULL CHECK (batch_index >= 0),
                reflection jsonb NOT NULL,
                PRIMARY KEY (account_id, batch_index)
            )
        """)
    yield


app = FastAPI(title="Stacks & Strategy", lifespan=lifespan)


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    password: str = Field(min_length=12, max_length=128)
    invite: str = Field(default="", max_length=128)


class Trade(BaseModel):
    asset: str = Field(min_length=1, max_length=32, pattern=r"^\S+$")
    setup: str = Field(default="", max_length=120)
    direction: Literal["Long", "Short"]
    opened_at: datetime
    size: Decimal | None = Field(default=None, gt=0, max_digits=24, decimal_places=10)
    rr_ratio: Decimal | None = Field(default=None, ge=0, max_digits=24, decimal_places=10)
    stop: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    target: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    result: Literal["Win", "Loss", "Break-even"] | None = None
    point_gain_loss: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    equity: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    pnl: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    trade_rate: int | None = Field(default=None, ge=1, le=10)


class Review(BaseModel):
    adherence: str = Field(default="", max_length=1000)
    mindset: str = Field(default="", max_length=4000)
    execution: str = Field(default="", max_length=4000)
    management: str = Field(default="", max_length=4000)
    mistakes: str = Field(default="", max_length=1000)
    adjustment: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=4000)


class CheckIn(BaseModel):
    trade_id: int | None = Field(default=None, gt=0)
    adherence: str = Field(default="", max_length=1000)
    mistakes: str = Field(default="", max_length=1000)
    adjustment: str = Field(default="", max_length=1000)


class PerformanceItem(BaseModel):
    text: str = Field(default="", max_length=1000)
    checked: bool = False


class PerformanceReflection(BaseModel):
    emotions: list[Literal["Confident", "Stressed", "Excited", "FOMO", "Good", "Anxiety"]] = Field(default_factory=list, max_length=6)
    emotion_triggers: str = Field(default="", max_length=4000)
    emotional_plan: str = Field(default="", max_length=4000)
    feelings_influence: str = Field(default="", max_length=4000)
    mistakes: list[PerformanceItem] = Field(default_factory=lambda: [PerformanceItem() for _ in range(6)], min_length=6, max_length=6)
    mistake_plan: str = Field(default="", max_length=4000)
    positives: list[PerformanceItem] = Field(default_factory=lambda: [PerformanceItem() for _ in range(6)], min_length=6, max_length=6)
    positive_plan: str = Field(default="", max_length=4000)


def checkin_embed(data):
    fields = [
        {"name": name, "value": value.strip(), "inline": False}
        for name, value in (
            ("Is the trade in accordance with my rules?", data.adherence),
            ("Errors", data.mistakes),
            ("What needs to be improved", data.adjustment),
        ) if value.strip()
    ]
    if not fields:
        raise HTTPException(422, "Add at least one check-in field before sending.")
    return {"title": "Trade check-in", "color": 0x105DB0, "fields": fields,
            "footer": {"text": "Stacks & Strategy"}}




def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


def token_hash(token):
    return hashlib.sha256(token.encode()).digest()


def user_id(journal_session: str | None = Cookie(default=None)):
    if not journal_session:
        raise HTTPException(401, "Sign in to continue.")
    with database() as conn:
        conn.execute(
            "SELECT account_id FROM sessions WHERE token_hash=%s AND expires_at>now()",
            (token_hash(journal_session),),
        )
        session = conn.fetchone()
    if not session:
        raise HTTPException(401, "Sign in to continue.")
    return session["account_id"]


@app.post("/api/checkins/discord")
def send_discord_checkin(data: CheckIn, account: int = Depends(user_id)):
    embed = checkin_embed(data)
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        raise HTTPException(503, "Discord is not configured. Set DISCORD_WEBHOOK_URL on the server.")
    # Only Discord webhook endpoints are supported; never follow redirects or
    # expose the secret webhook token in errors returned to the browser.
    try:
        url = urlsplit(webhook)
    except ValueError:
        raise HTTPException(503, "The server's Discord webhook configuration is invalid.") from None
    if (url.scheme != "https" or url.netloc != "discord.com"
            or not re.fullmatch(r"/api(?:/v\d+)?/webhooks/\d+/[A-Za-z0-9_-]+", url.path)
            or url.query or url.fragment):
        raise HTTPException(503, "The server's Discord webhook configuration is invalid.")
    with database() as conn:
        conn.execute("SELECT username FROM accounts WHERE id=%s", (account,))
        sender = conn.fetchone()
    if not sender:
        raise HTTPException(401, "Sign in to continue.")
    embed["author"] = {"name": sender["username"]}
    chart = None
    if data.trade_id is not None:
        with database() as conn:
            conn.execute("SELECT chart,chart_type FROM trades WHERE id=%s AND account_id=%s", (data.trade_id, account))
            chart = conn.fetchone()
        if not chart:
            raise HTTPException(404, "Trade not found.")
    payload = {"embeds": [embed], "allowed_mentions": {"parse": []}}
    content_type = "application/json"
    if chart and chart["chart"] is not None:
        extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(chart["chart_type"])
        if not extension:
            raise HTTPException(422, "The trade chart has an unsupported image type.")
        filename = f"trade-chart.{extension}"
        embed["image"] = {"url": f"attachment://{filename}"}
        payload["attachments"] = [{"id": 0, "filename": filename}]
        boundary = "journal-" + secrets.token_hex(24)
        content_type = f"multipart/form-data; boundary={boundary}"
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n'.encode()
            + json.dumps(payload).encode()
            + f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="{filename}"\r\nContent-Type: {chart["chart_type"]}\r\n\r\n'.encode()
            + bytes(chart["chart"])
            + f'\r\n--{boundary}--\r\n'.encode()
        )
    else:
        body = json.dumps(payload).encode()
    # Python.org macOS installations may not have a configured CA store.
    # Keep TLS verification enabled using the bundled Mozilla trust roots.
    connection = http.client.HTTPSConnection(
        "discord.com", timeout=10, context=ssl.create_default_context(cafile=certifi.where()),
    )
    try:
        connection.request("POST", url.path + "?wait=true", body=body,
                           headers={"Content-Type": content_type, "User-Agent": "StacksAndStrategy/0.1"})
        response = connection.getresponse()
        if response.status == 429:
            raise HTTPException(429, "Discord is rate limiting messages. Wait a moment before trying again.")
        if response.status != 200:
            raise HTTPException(502, "Discord did not accept the check-in. Check the server's webhook configuration.")
        message = json.loads(response.read())
        if not isinstance(message, dict) or not message.get("id"):
            raise HTTPException(502, "Discord did not confirm delivery. Check the channel before trying again.")
    except ssl.SSLCertVerificationError:
        raise HTTPException(502, "The server could not verify Discord's HTTPS certificate. Update the API's certifi dependency.") from None
    except (OSError, http.client.HTTPException, ValueError):
        raise HTTPException(502, "Discord delivery could not be confirmed. Check the channel before trying again.") from None
    finally:
        connection.close()
    return {"message": "Check-in sent to Discord."}



@app.post("/api/register", status_code=201)
def register(data: Credentials):
    invite = os.getenv("JOURNAL_INVITE", "")
    if not invite or not hmac.compare_digest(invite.encode(), data.invite.encode()):
        raise HTTPException(403, "Invalid invitation code.")
    salt = secrets.token_bytes(16)
    with database() as conn:
        conn.execute(
            "INSERT INTO accounts (username,password_hash) VALUES (%s,%s) "
            "ON CONFLICT DO NOTHING RETURNING id",
            (data.username.lower(), salt + digest(data.password, salt)),
        )
        row = conn.fetchone()
    if row is None:
        raise HTTPException(409, "That username is taken.")
    return {"username": data.username.lower()}


@app.post("/api/login")
def login(data: Credentials, response: Response):
    with database() as conn:
        conn.execute(
            "SELECT id,password_hash FROM accounts WHERE username=%s",
            (data.username.lower(),),
        )
        account = conn.fetchone()
        stored = bytes(account["password_hash"]) if account else bytes(48)
        valid = hmac.compare_digest(digest(data.password, stored[:16]), stored[16:])
        if not account or not valid:
            raise HTTPException(401, "Invalid username or password.")
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token_hash,account_id) VALUES (%s,%s)",
            (token_hash(token), account["id"]),
        )
    response.set_cookie(
        "journal_session", token, httponly=True, samesite="strict",
        secure=os.getenv("COOKIE_SECURE", "1") == "1", max_age=604800,
    )
    return {"username": data.username.lower()}


@app.post("/api/logout", status_code=204)
def logout(response: Response, journal_session: str | None = Cookie(default=None)):
    if journal_session:
        with database() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=%s", (token_hash(journal_session),))
    response.delete_cookie("journal_session")


@app.get("/api/trades")
def trades(account: int = Depends(user_id)):
    with database() as conn:
        conn.execute(
            "SELECT id,opened_at,details,review,chart IS NOT NULL AS has_chart "
            "FROM trades WHERE account_id=%s ORDER BY opened_at DESC,id DESC",
            (account,),
        )


        return conn.fetchall()


@app.get("/api/performance")
def performance(timezone: str = "UTC", account: int = Depends(user_id)):
    try:
        zone = journal_timezone(timezone)
    except ValueError as failure:
        raise HTTPException(422, str(failure)) from None
    with database() as conn:
        conn.execute("SELECT id,opened_at,details FROM trades WHERE account_id=%s ORDER BY id", (account,))
        entries = conn.fetchall()
        conn.execute("SELECT batch_index,reflection FROM performance_reviews WHERE account_id=%s", (account,))
        reflections = {row["batch_index"]: row["reflection"] for row in conn.fetchall()}
    batches = []
    for start in range(0, len(entries), 10):
        group = entries[start:start + 10]
        batches.append({
            "batch_index": start // 10, "start": start + 1, "end": start + len(group),
            "metrics": summarize(group, zone), "reflection": reflections.get(start // 10),
            "trade_ids": [trade["id"] for trade in group],
        })
    return {"batches": batches, "timezone": timezone}


@app.get("/api/reports/options")
def report_options(account: int = Depends(user_id)):
    with database() as conn:
        conn.execute("SELECT details->>'asset' AS asset,details->>'setup' AS setup FROM trades WHERE account_id=%s", (account,))
        rows = conn.fetchall()
    return {**report_metadata(),
            "assets": sorted({row["asset"] for row in rows if row["asset"]}),
            "setups": sorted({row["setup"] for row in rows if row["setup"]})}


def report_entries(account):
    with database() as conn:
        conn.execute("SELECT id,opened_at,details,review,chart IS NOT NULL AS has_chart FROM trades WHERE account_id=%s ORDER BY opened_at DESC,id DESC", (account,))
        return conn.fetchall()


@app.post("/api/reports/run")
def run_report(data: ReportSpec, account: int = Depends(user_id)):
    return build_report(report_entries(account), data)


@app.post("/api/reports/export")
def export_report(data: ReportSpec, account: int = Depends(user_id)):
    report = build_report(report_entries(account), data, paginate=False)
    return Response(report_csv(report), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="journal-report.csv"', "Cache-Control": "no-store",
    })


@app.put("/api/performance/{batch_index}")
def save_performance(batch_index: int, data: PerformanceReflection, account: int = Depends(user_id)):
    if batch_index < 0 or batch_index > 214748364:
        raise HTTPException(422, "Invalid trade group.")
    with database() as conn:
        conn.execute("SELECT id FROM trades WHERE account_id=%s ORDER BY id LIMIT 1 OFFSET %s", (account, batch_index * 10))
        if not conn.fetchone():
            raise HTTPException(404, "Trade group not found.")
        reflection = data.model_dump()
        reflection["emotions"] = list(dict.fromkeys(reflection["emotions"]))
        conn.execute(
            "INSERT INTO performance_reviews (account_id,batch_index,reflection) VALUES (%s,%s,%s) "
            "ON CONFLICT (account_id,batch_index) DO UPDATE SET reflection=EXCLUDED.reflection",
            (account, batch_index, Json(reflection)),
        )
    return reflection


def save_trade(data, account, trade_id=None):
    if data.opened_at.utcoffset() is None:
        raise HTTPException(422, "Trade time must include a time zone.")
    details = data.model_dump(mode="json", exclude={"opened_at"})
    with database() as conn:
        if trade_id is None:
            conn.execute(
                "INSERT INTO trades (account_id,opened_at,details) VALUES (%s,%s,%s) RETURNING id",
                (account, data.opened_at, Json(details)),
            )
        else:
            conn.execute(
                "UPDATE trades SET opened_at=%s,details=%s WHERE id=%s AND account_id=%s RETURNING id",
                (data.opened_at, Json(details), trade_id, account),
            )
        row = conn.fetchone()
    if not row:
        raise HTTPException(404, "Trade not found.")
    return row


@app.post("/api/trades", status_code=201)
def create_trade(data: Trade, account: int = Depends(user_id)):
    return save_trade(data, account)


@app.put("/api/trades/{trade_id}")
def edit_trade(trade_id: int, data: Trade, account: int = Depends(user_id)):
    return save_trade(data, account, trade_id)


@app.put("/api/trades/{trade_id}/review")
def save_review(trade_id: int, data: Review, account: int = Depends(user_id)):
    with database() as conn:
        conn.execute(
            "SELECT details,opened_at FROM trades WHERE id=%s AND account_id=%s FOR UPDATE",
            (trade_id, account),
        )
        trade = conn.fetchone()
        if not trade:
            raise HTTPException(404, "Trade not found.")
        required_fields = (
            ("setup", "Setup Name"), ("asset", "Pair/Asset"), ("direction", "Direction"),
            ("size", "Position Size"), ("rr_ratio", "RR Ratio"), ("stop", "Stop Loss"),
            ("target", "Take Profit"), ("result", "Result"), ("point_gain_loss", "Point Gain/Loss"),
            ("equity", "Equity"), ("pnl", "PNL (%)"), ("trade_rate", "Trade Rate"),
        )
        missing = [label for key, label in required_fields
                   if trade["details"].get(key) is None or str(trade["details"][key]).strip() == ""]
        if not trade["opened_at"]:
            missing.append("Date and Time")
        if missing:
            raise HTTPException(422, "Complete the trade log before entering a review. Missing: " + ", ".join(missing) + ".")
        conn.execute(
            "UPDATE trades SET review=%s WHERE id=%s AND account_id=%s RETURNING id",
            (Json(data.model_dump()), trade_id, account),
        )
        row = conn.fetchone()
    if not row:
        raise HTTPException(404, "Trade not found.")
    return row


@app.put("/api/trades/{trade_id}/chart")
async def upload_chart(trade_id: int, request: Request, account: int = Depends(user_id)):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 5 * 1024 * 1024:
            raise HTTPException(413, "Chart must be 5 MB or smaller.")
        data.extend(chunk)
    return await run_in_threadpool(store_chart, trade_id, account, bytes(data))


def store_chart(trade_id, account, data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        media_type = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        media_type = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        media_type = "image/webp"
    else:
        raise HTTPException(415, "Choose a PNG, JPEG, or WebP image.")
    with database() as conn:
        conn.execute(
            "UPDATE trades SET chart=%s,chart_type=%s WHERE id=%s AND account_id=%s RETURNING id",
            (data, media_type, trade_id, account),
        )
        row = conn.fetchone()
    if not row:
        raise HTTPException(404, "Trade not found.")
    return row


@app.get("/api/trades/{trade_id}/chart")
def chart(trade_id: int, account: int = Depends(user_id)):
    with database() as conn:
        conn.execute(
            "SELECT chart,chart_type FROM trades WHERE id=%s AND account_id=%s",
            (trade_id, account),
        )
        row = conn.fetchone()
    if not row or row["chart"] is None:
        raise HTTPException(404, "Chart not found.")
    return Response(bytes(row["chart"]), media_type=row["chart_type"], headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
    })


