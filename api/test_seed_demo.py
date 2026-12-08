from datetime import date
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import seed_demo


class DemoSeedTests(unittest.TestCase):
    def test_complete_varied_valid_trades_and_reviews(self):
        rows = list(seed_demo.demo_trades(20, date(2026, 12, 7)))
        self.assertEqual(len(rows), 20)
        self.assertEqual({trade.result for trade, _, _ in rows}, {'Win', 'Loss', 'Break-even'})
        self.assertEqual({trade.direction for trade, _, _ in rows}, {'Long', 'Short'})
        self.assertGreater(len({trade.asset for trade, _, _ in rows}), 1)
        dates = [trade.opened_at for trade, _, _ in rows]
        self.assertEqual(dates, sorted(dates))
        self.assertTrue(all(day.weekday() < 5 for day in dates))
        previous_equity = seed_demo.Decimal('10000')
        for trade, review, chart in rows:
            self.assertTrue(all(value is not None and str(value).strip() for value in trade.model_dump().values()))
            self.assertTrue(all(review.model_dump().values()))
            cash = (trade.point_gain_loss * trade.size).quantize(seed_demo.Decimal('.01'))
            self.assertEqual(trade.equity, previous_equity + cash)
            self.assertEqual(trade.pnl, (cash / previous_equity * 100).quantize(seed_demo.Decimal('.0001')))
            self.assertLess(len(chart), 5 * 1024 * 1024)
            previous_equity = trade.equity
        again = next(seed_demo.demo_trades(20, date(2026, 12, 7)))
        self.assertEqual(hashlib.sha256(rows[0][2]).digest(), hashlib.sha256(again[2]).digest())
        self.assertNotEqual(rows[0][2], rows[1][2])

    def test_valid_png_chunks_and_pixels(self):
        _, _, image = next(seed_demo.demo_trades(10, date(2026, 12, 7)))
        self.assertEqual(image[:8], b'\x89PNG\r\n\x1a\n')
        offset, compressed = 8, b''
        while offset < len(image):
            size = struct.unpack('!I', image[offset:offset + 4])[0]
            kind = image[offset + 4:offset + 8]
            data = image[offset + 8:offset + 8 + size]
            crc = struct.unpack('!I', image[offset + 8 + size:offset + 12 + size])[0]
            self.assertEqual(crc, zlib.crc32(kind + data) & 0xffffffff)
            if kind == b'IHDR':
                self.assertEqual(struct.unpack('!2I5B', data), (960, 540, 8, 2, 0, 0, 0))
            if kind == b'IDAT':
                compressed += data
            offset += 12 + size
        self.assertEqual(len(zlib.decompress(compressed)), 540 * (960 * 3 + 1))

    def test_reflections_have_all_paper_journal_fields(self):
        for index in range(50):
            reflection = seed_demo.demo_reflection(index)
            self.assertEqual(len(reflection.mistakes), 6)
            self.assertEqual(len(reflection.positives), 6)
            self.assertTrue(all(reflection.model_dump().values()))

    def test_env_is_data_and_shell_takes_precedence(self):
        with tempfile.TemporaryDirectory() as temp:
            env = Path(temp) / '.env'
            env.write_text('OTHER=value\nDATABASE_URL="postgresql://local/test"\n')
            with patch.dict(os.environ, {'DATABASE_URL': ''}):
                self.assertEqual(seed_demo.load_database_url(env), 'postgresql://local/test')
                env.write_text('DATABASE_URL=$(do-not-execute)\n')
                self.assertEqual(seed_demo.load_database_url(env), '$(do-not-execute)')
            with patch.dict(os.environ, {'DATABASE_URL': 'override'}):
                self.assertEqual(seed_demo.load_database_url(env), 'override')
            env.write_text('DATABASE_URL=\n')
            with patch.dict(os.environ, {'DATABASE_URL': ''}), self.assertRaises(ValueError):
                seed_demo.load_database_url(env)

    def test_invalid_count_does_not_connect(self):
        with patch.object(seed_demo.psycopg2, 'connect') as connect:
            for count in (0, 9, 15, -10):
                with self.assertRaises(ValueError):
                    seed_demo.reset_database('unused', 'demo', 'DemoTrading2026!', count=count)
            connect.assert_not_called()

    def test_empty_database_url_never_uses_libpq_defaults(self):
        with patch.object(seed_demo.psycopg2, 'connect') as connect:
            for value in ('', '   ', None):
                with self.assertRaises(ValueError):
                    seed_demo.reset_database(value, 'demo', 'DemoTrading2026!')
            connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
