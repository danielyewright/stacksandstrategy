"""Replace the configured app database with fictional demo data.

Run with the API virtual environment from any directory. Existing accounts,
login sessions, trades, charts, reviews and performance reflections are deleted.
No HTTP endpoints are called and no Discord messages are sent.
"""
import argparse
import asyncio
from contextlib import closing
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_DOWN
import math
import os
from pathlib import Path
import random
import re
import secrets
import struct
import sys
from zoneinfo import ZoneInfo
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

import psycopg2
from psycopg2.extras import Json
import main as journal


# Small raster font keeps chart generation self-contained (no plotting packages).
FONT = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.-/#: ", (
    "01110 10001 10011 10101 11001 10001 01110", "00100 01100 00100 00100 00100 00100 01110",
    "01110 10001 00001 00010 00100 01000 11111", "11110 00001 00001 01110 00001 00001 11110",
    "00010 00110 01010 10010 11111 00010 00010", "11111 10000 10000 11110 00001 00001 11110",
    "01110 10000 10000 11110 10001 10001 01110", "11111 00001 00010 00100 01000 01000 01000",
    "01110 10001 10001 01110 10001 10001 01110", "01110 10001 10001 01111 00001 00001 01110",
    "01110 10001 10001 11111 10001 10001 10001", "11110 10001 10001 11110 10001 10001 11110",
    "01111 10000 10000 10000 10000 10000 01111", "11110 10001 10001 10001 10001 10001 11110",
    "11111 10000 10000 11110 10000 10000 11111", "11111 10000 10000 11110 10000 10000 10000",
    "01111 10000 10000 10111 10001 10001 01111", "10001 10001 10001 11111 10001 10001 10001",
    "01110 00100 00100 00100 00100 00100 01110", "00111 00010 00010 00010 10010 10010 01100",
    "10001 10010 10100 11000 10100 10010 10001", "10000 10000 10000 10000 10000 10000 11111",
    "10001 11011 10101 10101 10001 10001 10001", "10001 11001 10101 10011 10001 10001 10001",
    "01110 10001 10001 10001 10001 10001 01110", "11110 10001 10001 11110 10000 10000 10000",
    "01110 10001 10001 10001 10101 10010 01101", "11110 10001 10001 11110 10100 10010 10001",
    "01111 10000 10000 01110 00001 00001 11110", "11111 00100 00100 00100 00100 00100 00100",
    "10001 10001 10001 10001 10001 10001 01110", "10001 10001 10001 10001 10001 01010 00100",
    "10001 10001 10001 10101 10101 10101 01010", "10001 10001 01010 00100 01010 10001 10001",
    "10001 10001 01010 00100 00100 00100 00100", "11111 00001 00010 00100 01000 10000 11111",
    "00000 00000 00000 00000 00000 00110 00110", "00000 00000 00000 11111 00000 00000 00000",
    "00001 00010 00100 00100 01000 10000 00000", "01010 11111 01010 01010 11111 01010 00000",
    "00000 00110 00110 00000 00110 00110 00000", "00000 00000 00000 00000 00000 00000 00000",
)))


def demo_chart(asset, ordinal, entry, exit_price, stop, target):
    """Return a labeled 960x540 PNG with synthetic candles and trade levels."""
    width, height = 960, 540
    pixels = bytearray(bytes((12, 20, 33)) * width * height)
    def rect(x, y, w, h, color):
        left, right = max(0, x), min(width, x + w)
        if right <= left:
            return
        row = bytes(color) * (right - left)
        for yy in range(max(0, y), min(height, y + h)):
            start = (yy * width + left) * 3
            pixels[start:start + len(row)] = row
    def text(x, y, value, color=(219, 230, 242), scale=2):
        for char in value.upper():
            glyph = FONT.get(char, FONT[" "]).split()
            for yy, row in enumerate(glyph):
                for xx, pixel in enumerate(row):
                    if pixel == "1":
                        rect(x + xx * scale, y + yy * scale, scale, scale, color)
            x += 6 * scale
    entry, exit_price, stop, target = map(float, (entry, exit_price, stop, target))
    span = max(abs(target - stop), .1)
    low, high = min(stop, target, entry, exit_price) - span * .25, max(stop, target, entry, exit_price) + span * .25
    yprice = lambda price: round(425 - (price - low) / (high - low) * 300)
    rect(30, 105, 900, 350, (17, 30, 48))
    for y in range(125, 445, 60):
        rect(30, y, 900, 1, (38, 52, 72))
    rng = random.Random(ordinal)
    previous = entry - (exit_price - entry) * .15
    for i in range(55):
        close = entry + (exit_price - entry) * i / 54 + math.sin(i * .65) * span * .05 + rng.uniform(-.035, .035) * span
        wick_high = max(previous, close) + rng.uniform(.015, .05) * span
        wick_low = min(previous, close) - rng.uniform(.015, .05) * span
        color = (54, 201, 155) if close >= previous else (240, 120, 128)
        x = 46 + i * 16
        rect(x + 4, yprice(wick_high), 1, max(1, yprice(wick_low) - yprice(wick_high)), color)
        rect(x, min(yprice(previous), yprice(close)), 9, max(2, abs(yprice(previous) - yprice(close))), color)
        previous = close
    for price, label, color in ((entry, 'ENTRY', (114, 181, 255)), (stop, 'STOP', (240, 120, 128)), (target, 'TARGET', (54, 201, 155))):
        y = yprice(price)
        for x in range(30, 930, 14):
            rect(x, y, 8, 1, color)
        label = f'{label} {price:.2f}'
        rect(36, y - 20, len(label) * 12 + 12, 18, (17, 30, 48))
        text(42, y - 18, label, color)
    text(30, 25, f'{asset} / DEMO TRADE #{ordinal:03d}', scale=3)
    text(30, 65, 'FICTIONAL PRICES - TEST DATA', (145, 164, 186))
    text(30, 480, f'EXIT {exit_price:.2f}', (219, 230, 242))
    text(30, 510, 'STACKS AND STRATEGY / SYNTHETIC CHART', (145, 164, 186))
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)
    rows = b''.join(b'\0' + pixels[y * width * 3:(y + 1) * width * 3] for y in range(height))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', width, height, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')


def demo_trades(count, end_date):
    days = []
    day = end_date
    while len(days) < math.ceil(count / 5):
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    days.reverse()
    equity = Decimal('10000')
    assets = [('AAPL', '250'), ('MSFT', '420'), ('NVDA', '140'), ('TSLA', '300'), ('AMZN', '210'), ('SPY', '600'), ('QQQ', '520'), ('AMD', '150')]
    setups = ['Opening range breakout', 'Support retest', 'Trend continuation', 'Range rejection', 'Pullback to moving average']
    results = ['Win', 'Win', 'Loss', 'Win', 'Break-even', 'Loss', 'Win', 'Loss', 'Win', 'Win']
    for i in range(count):
        asset, base = assets[i % len(assets)]
        entry = Decimal(base) + Decimal(i % 13) * Decimal('.25')
        risk = (entry * Decimal('.005')).quantize(Decimal('.01'))
        rr = Decimal('2') if i % 3 else Decimal('2.5')
        result = results[i % 10]
        direction = 'Long' if i % 2 == 0 else 'Short'
        sign = Decimal(1) if direction == 'Long' else Decimal(-1)
        points = risk * rr if result == 'Win' else -risk if result == 'Loss' else Decimal(0)
        size = max(Decimal(1), (equity * Decimal('.0025') / risk).to_integral_value(rounding=ROUND_DOWN))
        cash = (points * size).quantize(Decimal('.01'))
        pnl = (cash / equity * 100).quantize(Decimal('.0001'))
        equity = (equity + cash).quantize(Decimal('.01'))
        stop, target, exit_price = entry - sign * risk, entry + sign * risk * rr, entry + sign * points
        opened = datetime.combine(days[i // 5], time(9, 35), tzinfo=ZoneInfo('America/New_York')) + timedelta(minutes=(i % 5) * 50)
        data = journal.Trade(asset=asset, setup=setups[i % 5], direction=direction, opened_at=opened,
                             size=size, rr_ratio=rr, stop=stop, target=target, result=result,
                             point_gain_loss=points, equity=equity, pnl=pnl, trade_rate=9 if result == 'Win' else 6 if result == 'Loss' else 7)
        review = journal.Review(
            mindset=['Calm and focused.', 'Confident after checking the setup.', 'Slightly anxious; paused before entering.'][i % 3],
            adherence='Yes. Position size and stop matched my plan.' if i % 4 else 'Partly. I entered before the confirmation candle closed.',
            execution=f'{direction} {asset} using {data.setup.lower()}. Entry reference {entry:.2f}; exit reference {exit_price:.2f}.',
            management='Kept the planned stop and target. Used alerts to reduce unnecessary monitoring.',
            mistakes=['Entered before confirmation.', 'Checked unrealized PNL too frequently.', 'No major execution errors.'][i % 3],
            adjustment=['Wait for the candle to close.', 'Set price alerts before entering.', 'Repeat the pre-trade checklist.'][i % 3],
            notes=f'Fictional demo trade {i + 1}/{count}. Result: {result}. Fees excluded; equity is the post-trade balance.',
        )
        chart = demo_chart(asset, i + 1, entry, exit_price, stop, target)
        yield data, review, chart


def demo_reflection(index):
    return journal.PerformanceReflection(
        emotions=['Confident', 'Good'] if index % 2 == 0 else ['Stressed', 'FOMO', 'Anxiety'],
        emotion_triggers='Clear setups improved confidence. Fast moves tempted me to enter early.',
        emotional_plan='Pause before entry, follow the checklist, and take a break after a loss.',
        feelings_influence='Excitement occasionally rushed confirmation. Slowing down improved decision-making.',
        mistakes=[journal.PerformanceItem(text=text, checked=i < 3) for i, text in enumerate([
            'Entered before confirmation.', 'Watched unrealized PNL too often.', 'Chased one extended move.',
            'Skipped an alert.', 'Hesitated at the planned entry.', 'Reviewed the setup too late.'])],
        mistake_plan='Set alerts, wait for confirmation, and record the entry reason before placing the trade.',
        positives=[journal.PerformanceItem(text=text, checked=i < 4) for i, text in enumerate([
            'Respected the planned stop.', 'Kept position risk consistent.', 'Completed the trade review.',
            'Waited patiently for a pullback.', 'Accepted losses without chasing.', 'Saved a chart for review.'])],
        positive_plan=f'For the next group after trades {index * 10 + 1}–{index * 10 + 10}, repeat the checklist and review decisions after each session.',
    )


def load_database_url(env_file):
    value = os.getenv('DATABASE_URL', '')
    if value.strip():
        return value
    if env_file.is_file():
        for line in env_file.read_text().splitlines():
            match = re.match(r'^\s*DATABASE_URL\s*=\s*(.*?)\s*$', line)
            if match:
                value = match[1]
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                    value = value[1:-1]
                if value.strip():
                    return value
                break
    raise ValueError('Set DATABASE_URL or configure it in the project .env file.')


def reset_database(database_url, username, password, count=500, end_date=None):
    """Atomically replace all application records; roll back on any error."""
    if not database_url or not database_url.strip():
        raise ValueError('DATABASE_URL must not be empty.')
    if count < 10 or count % 10:
        raise ValueError('Trade count must be a positive multiple of 10.')
    journal.Credentials(username=username, password=password)
    end_date = end_date or datetime.now(ZoneInfo('America/New_York')).date()
    print(f'Preparing {count} trades, reviews and PNG charts...', flush=True)
    rows = list(demo_trades(count, end_date))
    salt = secrets.token_bytes(16)
    password_hash = salt + journal.digest(password, salt)
    # Use an explicit DSN for this connection. No fallback to a different DB.
    with closing(psycopg2.connect(database_url)) as connection:
        with connection, connection.cursor() as cursor:
            cursor.execute('TRUNCATE TABLE performance_reviews, sessions, trades, accounts RESTART IDENTITY')
            cursor.execute('INSERT INTO accounts(username,password_hash) VALUES (%s,%s) RETURNING id', (username.lower(), password_hash))
            account = cursor.fetchone()[0]
            for data, review, chart in rows:
                cursor.execute('INSERT INTO trades(account_id,opened_at,details,review,chart,chart_type) VALUES (%s,%s,%s,%s,%s,%s)',
                               (account, data.opened_at, Json(data.model_dump(mode='json', exclude={'opened_at'})), Json(review.model_dump()), chart, 'image/png'))
            for index in range(count // 10):
                cursor.execute('INSERT INTO performance_reviews(account_id,batch_index,reflection) VALUES (%s,%s,%s)',
                               (account, index, Json(demo_reflection(index).model_dump())))
            cursor.execute('SELECT (SELECT count(*) FROM accounts), (SELECT count(*) FROM sessions), (SELECT count(*) FROM trades), (SELECT count(*) FROM trades WHERE review IS NOT NULL), (SELECT count(*) FROM trades WHERE chart IS NOT NULL), (SELECT count(*) FROM performance_reviews)')
            actual = cursor.fetchone()
            expected = (1, 0, count, count, count, count // 10)
            if actual != expected:
                raise RuntimeError('Demo row-count validation failed; changes rolled back.')
    return {'accounts': 1, 'sessions': 0, 'trades': count, 'reviews': count, 'charts': count, 'performance_reviews': count // 10}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path, default=ROOT / '.env')
    parser.add_argument('--trades', type=int, default=500, help='Multiple of 10; defaults to 500 trades and 50 performance groups.')
    parser.add_argument('--username', default='demo')
    parser.add_argument('--password', default=os.getenv('DEMO_PASSWORD', 'DemoTrading2026!'))
    parser.add_argument('--end-date', type=date.fromisoformat, default=None, help='Last demo trading date (YYYY-MM-DD). Defaults to today in New York.')
    args = parser.parse_args()
    try:
        database_url = load_database_url(args.env_file)
        # Validate options before touching the database.
        journal.Credentials(username=args.username, password=args.password)
        if args.trades < 10 or args.trades % 10:
            raise ValueError('--trades must be a positive multiple of 10.')
        os.environ['DATABASE_URL'] = database_url
        async def initialize():
            async with journal.lifespan(journal.app):
                pass
        asyncio.run(initialize())
        print('Replacing ALL existing app records in the configured DATABASE_URL.', flush=True)
        counts = reset_database(database_url, args.username, args.password, args.trades, args.end_date)
        print('Demo data ready: ' + ', '.join(f'{value} {key}' for key, value in counts.items()))
        print(f'Username: {args.username.lower()}\nPassword: {args.password}')
        print('Existing login sessions were removed. Sign in again. No Discord messages were sent.')
        return 0
    except (ValueError, RuntimeError) as failure:
        print(str(failure), file=sys.stderr)
    except psycopg2.Error:
        print('Database setup failed. Data replacement was rolled back. Check DATABASE_URL and database permissions.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
