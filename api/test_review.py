import unittest
from decimal import Decimal
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

import main


class ReviewCompletenessTests(unittest.TestCase):
    def setUp(self):
        self.details = dict(asset="AAPL", setup="Breakout", direction="Long", result="Break-even",
                            size="10", rr_ratio="2", stop="249", target="252", pnl=0, equity="10000",
                            point_gain_loss=0, trade_rate=8)
        self.trade = {"details": self.details, "opened_at": "2026-12-07T15:05:00Z"}
        self.patch = patch.object(main, "database")
        self.cursor = self.patch.start().return_value.__enter__.return_value
        self.addCleanup(self.patch.stop)

    def test_complete_trade_with_zero_pnl_can_be_reviewed(self):
        self.cursor.fetchone.side_effect = [self.trade, {"id": 7}]
        self.assertEqual(main.save_review(7, main.Review(adherence="Yes"), account=3), {"id": 7})
        self.assertEqual(self.cursor.execute.call_args_list[0].args, (
            "SELECT details,opened_at FROM trades WHERE id=%s AND account_id=%s FOR UPDATE", (7, 3)))
        self.assertEqual(self.cursor.execute.call_args_list[1].args[1][1:], (7, 3))

    def test_each_missing_or_blank_field_blocks_review(self):
        for key in self.details:
            for value in (None, "", "  "):
                with self.subTest(key=key, value=value):
                    trade = {**self.trade, "details": {**self.details, key: value}}
                    self.cursor.reset_mock()
                    self.cursor.fetchone.side_effect = [trade]
                    with self.assertRaises(HTTPException) as failure:
                        main.save_review(7, main.Review(adherence="Yes"), account=3)
                    self.assertEqual(failure.exception.status_code, 422)
                    self.cursor.execute.assert_called_once()

    def test_missing_entry_time_blocks_review(self):
        self.cursor.fetchone.side_effect = [{**self.trade, "opened_at": None}]
        with self.assertRaises(HTTPException) as failure:
            main.save_review(7, main.Review(adherence="Yes"), account=3)
        self.assertIn("Date and Time", failure.exception.detail)
        self.cursor.execute.assert_called_once()

    def test_missing_or_other_accounts_trade_is_not_found(self):
        self.cursor.fetchone.side_effect = [None]
        with self.assertRaises(HTTPException) as failure:
            main.save_review(7, main.Review(adherence="Yes"), account=3)
        self.assertEqual(failure.exception.status_code, 404)
        self.cursor.execute.assert_called_once()

    def test_paper_journal_trade_fields_round_trip(self):
        trade = main.Trade.model_validate({**self.details, "opened_at": self.trade["opened_at"], "pnl": "6.25"})
        self.assertEqual(trade.pnl, Decimal("6.25"))
        self.assertEqual(trade.trade_rate, 8)
        self.assertEqual(trade.model_dump(mode="json")["rr_ratio"], "2")
        for update in ({"trade_rate": 11}, {"rr_ratio": -1}, {"result": "Unknown"}):
            with self.subTest(update=update), self.assertRaises(ValidationError):
                main.Trade.model_validate({**self.details, "opened_at": self.trade["opened_at"], **update})

    def test_written_rule_adherence_and_paper_review_prompts(self):
        review = main.Review(adherence="Yes, it aligns with my risk management strategy.",
                             mindset="Optimistic", execution="Waited for confirmation", management="Held to target",
                             mistakes="Entered late", adjustment="Set alerts", notes="Monitor lower timeframes")
        self.assertEqual(review.adherence, "Yes, it aligns with my risk management strategy.")
        self.assertEqual(set(review.model_dump()), {"adherence", "mindset", "execution", "management", "mistakes", "adjustment", "notes"})


if __name__ == "__main__":
    unittest.main()
