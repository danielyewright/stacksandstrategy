import json
from email.parser import BytesParser
from email.policy import default
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

import main


class DiscordTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(main.os.environ, {
            "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/123/test-token",
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.connection_patch = patch.object(main.http.client, "HTTPSConnection")
        self.connection = self.connection_patch.start().return_value
        self.addCleanup(self.connection_patch.stop)
        self.response = self.connection.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"id":"456"}'
        self.database_patch = patch.object(main, "database")
        self.database = self.database_patch.start().return_value.__enter__.return_value
        self.addCleanup(self.database_patch.stop)
        self.database.fetchone.return_value = {"username": "journal_user"}

    def test_embed_delivery_and_disabled_mentions(self):
        data = main.CheckIn(adherence="Yes", mistakes="  Wait for confirmation  ", adjustment="Use alerts")
        result = main.send_discord_checkin(data, account=1)
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ("POST", "/api/webhooks/123/test-token?wait=true"))
        payload = json.loads(kwargs["body"])
        self.assertEqual(payload["allowed_mentions"], {"parse": []})
        self.assertEqual(payload["embeds"][0]["author"], {"name": "journal_user"})
        self.assertEqual(payload["embeds"][0]["fields"], [
            {"name": "Is the trade in accordance with my rules?", "value": "Yes", "inline": False},
            {"name": "Errors", "value": "Wait for confirmation", "inline": False},
            {"name": "What needs to be improved", "value": "Use alerts", "inline": False},
        ])
        self.assertEqual(result["message"], "Check-in sent to Discord.")
        self.connection.close.assert_called_once()

    def test_optional_fields_and_full_review_length(self):
        embed = main.checkin_embed(main.CheckIn(mistakes="x" * 1000))
        self.assertEqual(len(embed["fields"]), 1)
        self.assertEqual(len(embed["fields"][0]["value"]), 1000)

    def test_sender_comes_from_authenticated_account(self):
        self.database.fetchone.return_value = {"username": "another_user"}
        data = main.CheckIn.model_validate({"mistakes": "Test", "username": "spoofed_user"})
        main.send_discord_checkin(data, account=42)
        self.database.execute.assert_called_once_with("SELECT username FROM accounts WHERE id=%s", (42,))
        payload = json.loads(self.connection.request.call_args.kwargs["body"])
        self.assertEqual(payload["embeds"][0]["author"], {"name": "another_user"})

    def test_deleted_account_cannot_send(self):
        self.database.fetchone.return_value = None
        with self.assertRaises(HTTPException) as failure:
            main.send_discord_checkin(main.CheckIn(mistakes="Test"), account=1)
        self.assertEqual(failure.exception.status_code, 401)
        self.connection.request.assert_not_called()

    def test_chart_uploaded_as_embed_attachment(self):
        for media_type, extension in (("image/png", "png"), ("image/jpeg", "jpg"), ("image/webp", "webp")):
            with self.subTest(media_type=media_type):
                image = b"chart bytes\x00\xff\r\n"
                self.database.fetchone.side_effect = [{"username": "journal_user"}, {"chart": memoryview(image), "chart_type": media_type}]
                main.send_discord_checkin(main.CheckIn(mistakes="Test", trade_id=7), account=3)
                self.assertEqual(self.database.execute.call_args.args, (
                    "SELECT chart,chart_type FROM trades WHERE id=%s AND account_id=%s", (7, 3)))
                request = self.connection.request.call_args.kwargs
                multipart = BytesParser(policy=default).parsebytes(
                    ("Content-Type: " + request["headers"]["Content-Type"] + "\r\nMIME-Version: 1.0\r\n\r\n").encode() + request["body"])
                parts = list(multipart.iter_parts())
                payload = json.loads(parts[0].get_payload(decode=True))
                self.assertEqual(payload["embeds"][0]["image"]["url"], f"attachment://trade-chart.{extension}")
                self.assertEqual(parts[1].get_filename(), f"trade-chart.{extension}")
                self.assertEqual(parts[1].get_content_type(), media_type)
                self.assertEqual(parts[1].get_payload(decode=True), image)

    def test_trade_without_chart_still_sends_json(self):
        self.database.fetchone.side_effect = [{"username": "journal_user"}, {"chart": None, "chart_type": None}]
        main.send_discord_checkin(main.CheckIn(mistakes="Test", trade_id=7), account=3)
        request = self.connection.request.call_args.kwargs
        self.assertEqual(request["headers"]["Content-Type"], "application/json")
        self.assertNotIn("image", json.loads(request["body"])["embeds"][0])

    def test_other_accounts_chart_is_not_sent(self):
        self.database.fetchone.side_effect = [{"username": "journal_user"}, None]
        with self.assertRaises(HTTPException) as failure:
            main.send_discord_checkin(main.CheckIn(mistakes="Test", trade_id=7), account=3)
        self.assertEqual(failure.exception.status_code, 404)
        self.connection.request.assert_not_called()

    def test_empty_checkin_rejected_without_delivery(self):
        with self.assertRaises(HTTPException) as failure:
            main.send_discord_checkin(main.CheckIn(mistakes="  \n"), account=1)
        self.assertEqual(failure.exception.status_code, 422)
        self.connection.request.assert_not_called()

    def test_invalid_inputs(self):
        for values in ({"adherence": "x" * 1001}, {"mistakes": "x" * 1001}):
            with self.assertRaises(ValidationError):
                main.CheckIn(**values)

    def test_missing_or_invalid_config_never_sends(self):
        for url in ("", "http://discord.com/api/webhooks/123/token", "https://example.com/api/webhooks/123/token",
                    "https://discord.com/api/webhooks/123/token?redirect=secret", "https://["):
            with self.subTest(url=url), patch.dict(main.os.environ, {"DISCORD_WEBHOOK_URL": url}):
                with self.assertRaises(HTTPException) as failure:
                    main.send_discord_checkin(main.CheckIn(adherence="Yes"), account=1)
                self.assertEqual(failure.exception.status_code, 503)
        self.connection.request.assert_not_called()

    def test_discord_rejection_and_rate_limit(self):
        for status, expected in ((429, 429), (404, 502), (302, 502), (500, 502)):
            self.response.status = status
            with self.assertRaises(HTTPException) as failure:
                main.send_discord_checkin(main.CheckIn(adherence="No"), account=1)
            self.assertEqual(failure.exception.status_code, expected)
            self.assertNotIn("test-token", failure.exception.detail)

    def test_uncertain_delivery_is_not_success(self):
        for body in (b'{}', b'null', b'not-json'):
            self.response.read.return_value = body
            with self.assertRaises(HTTPException) as failure:
                main.send_discord_checkin(main.CheckIn(mistakes="Test"), account=1)
            self.assertEqual(failure.exception.status_code, 502)
        self.connection.request.side_effect = TimeoutError("secret URL")
        with self.assertRaises(HTTPException) as failure:
            main.send_discord_checkin(main.CheckIn(mistakes="Test"), account=1)
        self.assertNotIn("secret URL", failure.exception.detail)

    def test_endpoint_requires_session(self):
        route = next(route for route in main.app.routes if route.path == "/api/checkins/discord")
        self.assertIn(main.user_id, [dependency.call for dependency in route.dependant.dependencies])
        with self.assertRaises(HTTPException) as failure:
            main.user_id(journal_session=None)
        self.assertEqual(failure.exception.status_code, 401)

    def test_certificate_verification_error_is_actionable(self):
        self.connection.request.side_effect = main.ssl.SSLCertVerificationError("private details")
        with self.assertRaises(HTTPException) as failure:
            main.send_discord_checkin(main.CheckIn(mistakes="Test"), account=1)
        self.assertEqual(failure.exception.status_code, 502)
        self.assertIn("certifi", failure.exception.detail)
        self.assertNotIn("private details", failure.exception.detail)


if __name__ == "__main__":
    unittest.main()
