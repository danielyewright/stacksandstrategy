import csv
from datetime import datetime
from io import StringIO
import unittest
from unittest.mock import patch

from pydantic import ValidationError

import main
from reports import ReportSpec, build_report, report_csv


def row(identifier, asset='AAPL', result='Win', pnl='2', reviewed=True, time='2026-12-07T15:00:00+00:00'):
    return {'id': identifier, 'opened_at': datetime.fromisoformat(time),
            'details': {'asset': asset, 'setup': 'Breakout', 'direction': 'Long', 'result': result, 'pnl': pnl,
                        'rr_ratio': '2', 'trade_rate': 8, 'equity': '10000', 'point_gain_loss': '1'},
            'review': {'notes': 'Waited for confirmation.', 'adherence': 'Yes.'} if reviewed else None, 'has_chart': reviewed}


class ReportTests(unittest.TestCase):
    def test_combined_filters_use_all_matching_trades(self):
        rows = [row(1), row(2, asset='MSFT'), row(3, result='Loss', pnl='-1'), row(4, reviewed=False)]
        spec = ReportSpec(asset='aapl', setup='breakout', direction='Long', result='Win', review_status='reviewed', date_from='2026-12-07', date_to='2026-12-07')
        report = build_report(rows, spec)
        self.assertEqual(report['row_count'], 1)
        self.assertEqual(report['summary']['pnl'], '2.00')
        self.assertEqual(report['rows'][0]['asset'], 'AAPL')

    def test_date_boundaries_use_local_timezone_and_are_inclusive(self):
        rows = [row(1, time='2026-12-08T04:59:00+00:00'), row(2, time='2026-12-08T05:00:00+00:00'), row(3, time='2026-12-07T04:59:00+00:00')]
        spec = ReportSpec(date_from='2026-12-07', date_to='2026-12-07', timezone='America/New_York', columns=['date', 'time'])
        report = build_report(rows, spec)
        self.assertEqual(report['rows'], [{'date': '2026-12-07', 'time': '23:59'}])

    def test_pagination_does_not_change_summary_or_export(self):
        rows = [row(i) for i in range(25)]
        spec = ReportSpec(page=3, page_size=10)
        report = build_report(rows, spec)
        self.assertEqual(len(report['rows']), 5)
        self.assertEqual(report['summary']['trades'], 25)
        self.assertEqual(report['summary']['pnl'], '50.00')
        self.assertEqual(report['page_count'], 3)
        self.assertEqual(len(build_report(rows, spec, paginate=False)['rows']), 25)
        self.assertEqual(build_report(rows, ReportSpec(page=99))['page'], 3)

    def test_numeric_sort_is_numeric_missing_last(self):
        rows = [row(1, pnl='2'), row(2, pnl='10'), row(3, pnl=None), row(4, pnl='-1')]
        for direction, expected in [('desc', ['10', '2', '-1', None]), ('asc', ['-1', '2', '10', None])]:
            report = build_report(rows, ReportSpec(columns=['pnl'], sort_by='pnl', sort_direction=direction))
            self.assertEqual([item['pnl'] for item in report['rows']], expected)

    def test_grouped_metrics_and_break_even(self):
        rows = [row(1), row(2, result='Loss', pnl='-1'), row(3, result='Break-even', pnl='0'), row(4, asset='MSFT')]
        report = build_report(rows, ReportSpec(group_by='asset', columns=['group', 'trades', 'wins', 'losses', 'win_rate', 'pnl', 'avg_pnl'], sort_by='group', sort_direction='asc'))
        self.assertEqual(report['row_count'], 2)
        self.assertEqual(report['rows'][0], {'group': 'AAPL', 'trades': 3, 'wins': 1, 'losses': 1, 'win_rate': '33.33', 'pnl': '1.00', 'avg_pnl': '0.33'})
        self.assertEqual(report['summary']['trades'], 4)

    def test_day_week_and_month_grouping(self):
        rows = [row(1, time='2026-12-06T15:00:00+00:00'), row(2, time='2026-12-07T15:00:00+00:00')]
        for key, expected in [('day', ['2026-12-06', '2026-12-07']), ('week', ['Week of 2026-11-30', 'Week of 2026-12-07']), ('month', ['2026-12'])]:
            spec = ReportSpec(group_by=key, columns=['group'], sort_by='group', sort_direction='asc')
            self.assertEqual([item['group'] for item in build_report(rows, spec)['rows']], expected)

    def test_review_and_chart_columns(self):
        report = build_report([row(1), row(2, reviewed=False)], ReportSpec(review_status='unreviewed', columns=['reviewed', 'notes', 'has_chart']))
        self.assertEqual(report['rows'], [{'reviewed': 'Needs review', 'notes': None, 'has_chart': 'No'}])

    def test_empty_and_missing_values_are_not_zero(self):
        report = build_report([], ReportSpec())
        self.assertEqual(report['rows'], [])
        self.assertEqual(report['summary']['trades'], 0)
        self.assertIsNone(report['summary']['pnl'])
        self.assertIsNone(build_report([row(1, pnl=None)], ReportSpec())['summary']['pnl'])

    def test_selected_columns_and_csv_escaping(self):
        entry = row(1, pnl='-1.25');entry['review']['notes'] = '=HYPERLINK("https://example.com", "x")\nSecond line, comma'
        report = build_report([entry], ReportSpec(columns=['notes', 'pnl']))
        self.assertEqual(list(report['rows'][0]), ['notes', 'pnl'])
        payload = report_csv(report)
        self.assertTrue(payload.startswith(b'\xef\xbb\xbf'))
        records = list(csv.reader(StringIO(payload.decode('utf-8-sig'))))
        self.assertEqual(records[0], ['Comments and Notes', 'PNL (%)'])
        self.assertEqual(records[1], ["'" + entry['review']['notes'], '-1.25'])
        for text in ('+formula', '-formula', '@formula', '\tformula', '  =formula'):
            entry['review']['notes'] = text
            value = list(csv.reader(StringIO(report_csv(build_report([entry], ReportSpec(columns=['notes']))).decode('utf-8-sig'))))[1][0]
            self.assertTrue(value.startswith("'"))

    def test_invalid_specs(self):
        for update in ({'date_from': '2026-12-08', 'date_to': '2026-12-07'}, {'timezone': 'Unknown/Zone'}, {'columns': []}, {'columns': ['unknown']}, {'columns': ['pnl', 'pnl']}, {'sort_by': 'sql'}, {'page_size': 1000}, {'group_by': 'asset', 'columns': ['notes'], 'sort_by': 'group'}):
            with self.subTest(update=update), self.assertRaises(ValidationError):
                ReportSpec(**update)


class ReportEndpointTests(unittest.TestCase):
    def setUp(self):
        self.patch = patch.object(main, 'database')
        self.cursor = self.patch.start().return_value.__enter__.return_value
        self.addCleanup(self.patch.stop)

    def test_report_and_export_are_scoped_to_authenticated_account(self):
        self.cursor.fetchall.return_value = [row(1)]
        report = main.run_report(ReportSpec(), account=42)
        self.assertEqual(report['summary']['trades'], 1)
        self.assertEqual(self.cursor.execute.call_args.args[1], (42,))
        exported = main.export_report(ReportSpec(), account=43)
        self.assertEqual(self.cursor.execute.call_args.args[1], (43,))
        self.assertEqual(exported.media_type, 'text/csv')
        self.assertIn('attachment', exported.headers['content-disposition'])
        self.assertEqual(exported.headers['cache-control'], 'no-store')

    def test_filter_options_are_account_scoped(self):
        self.cursor.fetchall.return_value = [{'asset': 'AAPL', 'setup': 'Breakout'}, {'asset': 'AAPL', 'setup': ''}]
        options = main.report_options(account=42)
        self.assertEqual(options['assets'], ['AAPL'])
        self.assertEqual(options['setups'], ['Breakout'])
        self.assertEqual(self.cursor.execute.call_args.args[1], (42,))

    def test_all_routes_require_a_session(self):
        for path in ('/api/reports/options', '/api/reports/run', '/api/reports/export'):
            route = next(route for route in main.app.routes if route.path == path)
            self.assertIn(main.user_id, [dependency.call for dependency in route.dependant.dependencies])


if __name__ == '__main__':
    unittest.main()
