import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime
from decimal import Decimal
from typing import Literal

import psycopg2
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field
from psycopg2.extras import Json, RealDictCursor
from starlette.concurrency import run_in_threadpool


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
                ON trades (account_id, opened_at DESC, id DESC)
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
    status: Literal["Open", "Closed"] = "Open"
    size: Decimal | None = Field(default=None, gt=0, max_digits=24, decimal_places=10)
    entry: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    exit: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    stop: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    target: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    pnl: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)
    equity: Decimal | None = Field(default=None, max_digits=24, decimal_places=10)


class Review(BaseModel):
    adherence: Literal["Yes", "Partly", "No"]
    mindset: str = Field(default="", max_length=4000)
    execution: str = Field(default="", max_length=4000)
    management: str = Field(default="", max_length=4000)
    mistakes: str = Field(default="", max_length=1000)
    lesson: str = Field(default="", max_length=1000)
    adjustment: str = Field(default="", max_length=1000)
    notes: str = Field(default="", max_length=4000)
    rating: int | None = Field(default=None, ge=1, le=10)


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


