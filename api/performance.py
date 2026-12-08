"""Performance calculations for journal groups, using recorded percentages."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def journal_timezone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise ValueError("Choose a valid IANA time zone.") from None


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except InvalidOperation:
        return None


def average(values):
    return sum(values, Decimal(0)) / len(values) if values and all(value is not None for value in values) else None


def serialize(value):
    return str(value.quantize(Decimal("0.01"))) if value is not None else None


def summarize(trades, timezone):
    wins = [trade for trade in trades if trade["details"].get("result") == "Win"]
    losses = [trade for trade in trades if trade["details"].get("result") == "Loss"]
    pnl = [number(trade["details"].get("pnl")) for trade in trades]
    days = defaultdict(list)
    chronological = sorted(trades, key=lambda trade: (trade["opened_at"], trade["id"]))
    for trade in chronological:
        days[trade["opened_at"].astimezone(timezone).date()].append(trade)
    complete_pnl = bool(pnl) and all(value is not None for value in pnl)
    profitable_days = sum(sum(number(trade["details"]["pnl"]) for trade in day) > 0 for day in days.values()) if complete_pnl else None
    return {
        "trades": len(trades), "wins": len(wins), "losses": len(losses),
        "break_even": sum(trade["details"].get("result") == "Break-even" for trade in trades),
        "win_rate": serialize(Decimal(len(wins)) * 100 / len(trades)) if trades else None,
        "equity": serialize(number(chronological[-1]["details"].get("equity"))) if trades else None,
        "pnl": serialize(sum(pnl, Decimal(0))) if complete_pnl else None,
        "profitable_days": profitable_days, "trading_days": len(days),
        "avg_daily_close": serialize(average([number(day[-1]["details"].get("equity")) for day in days.values()])),
        "avg_win": serialize(average([number(trade["details"].get("pnl")) for trade in wins])),
        "avg_loss": serialize(average([number(trade["details"].get("pnl")) for trade in losses])),
        "missing_pnl": sum(value is None for value in pnl),
    }
