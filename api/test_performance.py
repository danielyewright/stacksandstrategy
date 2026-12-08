import unittest
from datetime import datetime
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

import main
from performance import journal_timezone, summarize


def trade(identifier, time, result="Win", pnl="2", equity="10000"):
    return {"id": identifier, "opened_at": datetime.fromisoformat(time),
            "details": {"result": result, "pnl": pnl, "equity": equity}}


class PerformanceCalculationTests(unittest.TestCase):
    def test_mixed_results_and_daily_equity(self):
        rows = [trade(1, "2026-12-01T14:00:00+00:00", pnl="2", equity="10200"),
                trade(2, "2026-12-01T16:00:00+00:00", "Loss", "-1", "10100"),
                trade(3, "2026-12-02T14:00:00+00:00", "Break-even", "0", "10100"),
                trade(4, "2026-12-03T14:00:00+00:00", "Win", "3", "10400")]
        result = summarize(rows, journal_timezone("America/New_York"))
        for key, expected in {"trades": 4, "wins": 2, "losses": 1, "break_even": 1, "win_rate": "50.00",
                              "equity": "10400.00", "pnl": "4.00", "profitable_days": 2, "trading_days": 3,
                              "avg_daily_close": "10200.00", "avg_win": "2.50", "avg_loss": "-1.00"}.items():
            self.assertEqual(result[key], expected, key)

    def test_timezone_changes_day_boundaries(self):
        rows = [trade(1, "2026-12-02T00:30:00+00:00", pnl="2"),
                trade(2, "2026-12-02T14:00:00+00:00", "Loss", "-1")]
        self.assertEqual(summarize(rows, journal_timezone("UTC"))["trading_days"], 1)
        self.assertEqual(summarize(rows, journal_timezone("America/New_York"))["trading_days"], 2)

    def test_equity_uses_trade_time_not_creation_order(self):
        rows = [trade(1, "2026-12-03T14:00:00+00:00", equity="10500"),
                trade(2, "2026-12-01T14:00:00+00:00", equity="10000")]
        self.assertEqual(summarize(rows, journal_timezone("UTC"))["equity"], "10500.00")

    def test_zero_is_valid_and_absent_win_loss_average_is_blank(self):
        result = summarize([trade(1, "2026-12-01T14:00:00+00:00", "Break-even", "0", "0")], journal_timezone("UTC"))
        self.assertEqual(result["pnl"], "0.00")
        self.assertEqual(result["equity"], "0.00")
        self.assertEqual(result["profitable_days"], 0)
        self.assertIsNone(result["avg_win"])
        self.assertIsNone(result["avg_loss"])

    def test_missing_values_are_not_silently_zero(self):
        for missing in (None, "", "NaN", "Infinity"):
            result = summarize([trade(1, "2026-12-01T14:00:00+00:00", pnl=missing, equity=None)], journal_timezone("UTC"))
            self.assertIsNone(result["pnl"])
            self.assertIsNone(result["profitable_days"])
            self.assertIsNone(result["avg_daily_close"])
            self.assertEqual(result["missing_pnl"], 1)

    def test_empty_group(self):
        result = summarize([], journal_timezone("UTC"))
        self.assertEqual(result["trades"], 0)
        self.assertIsNone(result["win_rate"])


class PerformanceEndpointTests(unittest.TestCase):
    def setUp(self):
        self.patch = patch.object(main, "database")
        self.cursor = self.patch.start().return_value.__enter__.return_value
        self.addCleanup(self.patch.stop)

    def test_batches_and_saved_reflections_are_scoped_to_account(self):
        rows = [trade(i, "2026-12-01T14:00:00+00:00") for i in range(1, 12)]
        self.cursor.fetchall.side_effect = [rows, [{"batch_index": 0, "reflection": {"emotions": ["Confident"]}}]]
        result = main.performance(timezone="UTC", account=42)
        self.assertEqual([(batch["start"], batch["end"]) for batch in result["batches"]], [(1, 10), (11, 11)])
        self.assertEqual(result["batches"][1]["trade_ids"], [11])
        self.assertEqual(result["batches"][0]["reflection"]["emotions"], ["Confident"])
        self.assertTrue(all(call.args[1] == (42,) for call in self.cursor.execute.call_args_list))

    def test_empty_account(self):
        self.cursor.fetchall.side_effect = [[], []]
        self.assertEqual(main.performance(timezone="UTC", account=42)["batches"], [])

    def test_save_and_deduplicate_emotions(self):
        self.cursor.fetchone.return_value = {"id": 11}
        data = main.PerformanceReflection(emotions=["Good", "Good"], emotion_triggers="Waited for confirmation")
        result = main.save_performance(1, data, account=42)
        self.assertEqual(result["emotions"], ["Good"])
        self.assertEqual(self.cursor.execute.call_args_list[0].args[1], (42, 10))
        self.assertEqual(self.cursor.execute.call_args_list[1].args[1][:2], (42, 1))
        self.assertEqual(len(result["mistakes"]), 6)

    def test_cannot_save_nonexistent_or_other_accounts_group(self):
        self.cursor.fetchone.return_value = None
        with self.assertRaises(HTTPException) as failure:
            main.save_performance(0, main.PerformanceReflection(), account=42)
        self.assertEqual(failure.exception.status_code, 404)
        self.cursor.execute.assert_called_once()

    def test_invalid_timezone_and_batch(self):
        with self.assertRaises(HTTPException) as failure:
            main.performance(timezone="Invalid/Zone", account=42)
        self.assertEqual(failure.exception.status_code, 422)
        for index in (-1, 214748365):
            with self.assertRaises(HTTPException):
                main.save_performance(index, main.PerformanceReflection(), account=42)
        self.cursor.execute.assert_not_called()

    def test_reflection_validation(self):
        for data in ({"emotions": ["Unknown"]}, {"mistakes": []}, {"emotion_triggers": "x" * 4001}):
            with self.assertRaises(ValidationError):
                main.PerformanceReflection(**data)

    def test_routes_require_authenticated_session(self):
        for path in ("/api/performance", "/api/performance/{batch_index}"):
            route = next(route for route in main.app.routes if route.path == path)
            self.assertIn(main.user_id, [dependency.call for dependency in route.dependant.dependencies])


if __name__ == "__main__":
    unittest.main()
