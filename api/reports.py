"""Account-scoped custom report configuration, calculations and CSV formatting."""
import csv
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from performance import average, journal_timezone, number, serialize, summarize

TRADE_COLUMNS = {
    'date': ('Date', 'text'), 'time': ('Time', 'text'), 'asset': ('Pair/Asset', 'text'),
    'setup': ('Setup Name', 'text'), 'direction': ('Direction', 'text'), 'size': ('Position Size', 'number'),
    'rr_ratio': ('RR Ratio', 'number'), 'stop': ('Stop Loss', 'number'), 'target': ('Take Profit', 'number'),
    'result': ('Result', 'text'), 'point_gain_loss': ('Point Gain/Loss', 'number'), 'equity': ('Equity', 'number'),
    'pnl': ('PNL (%)', 'number'), 'trade_rate': ('Trade Rate', 'number'), 'reviewed': ('Review Status', 'text'),
    'has_chart': ('Chart Uploaded', 'text'), 'mindset': ('Mindset', 'text'), 'adherence': ('Rule Adherence', 'text'),
    'execution': ('Analysis and Execution', 'text'), 'management': ('Trade Management', 'text'),
    'mistakes': ('Errors', 'text'), 'adjustment': ('What Needs to Be Improved', 'text'), 'notes': ('Comments and Notes', 'text'),
}
GROUP_COLUMNS = {
    'group': ('Group', 'text'), 'trades': ('Trades', 'number'), 'wins': ('Wins', 'number'),
    'losses': ('Losses', 'number'), 'break_even': ('Break-even', 'number'), 'win_rate': ('Win Rate (%)', 'number'),
    'pnl': ('PNL Sum (%)', 'number'), 'avg_pnl': ('Avg PNL (%)', 'number'), 'avg_win': ('Avg Win (%)', 'number'),
    'avg_loss': ('Avg Loss (%)', 'number'), 'avg_rr': ('Avg RR Ratio', 'number'), 'avg_trade_rate': ('Avg Trade Rate', 'number'),
    'point_gain_loss': ('Total Point Gain/Loss', 'number'), 'equity': ('Latest Equity', 'number'),
    'profitable_days': ('Profitable Days', 'number'), 'trading_days': ('Trading Days', 'number'),
}
DEFAULT_TRADE_COLUMNS = ['date', 'asset', 'setup', 'direction', 'result', 'pnl', 'trade_rate']
DEFAULT_GROUP_COLUMNS = ['group', 'trades', 'wins', 'losses', 'win_rate', 'pnl', 'avg_rr', 'avg_trade_rate']
TRADE_SORTS = ['opened_at', 'asset', 'setup', 'pnl', 'rr_ratio', 'trade_rate', 'equity']
GROUP_SORTS = ['group', 'trades', 'win_rate', 'pnl', 'avg_rr', 'avg_trade_rate']


class ReportSpec(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    asset: str = Field(default='', max_length=32)
    setup: str = Field(default='', max_length=120)
    direction: Literal['', 'Long', 'Short'] = ''
    result: Literal['', 'Win', 'Loss', 'Break-even'] = ''
    review_status: Literal['all', 'reviewed', 'unreviewed'] = 'all'
    timezone: str = Field(default='UTC', max_length=100)
    group_by: Literal['none', 'asset', 'setup', 'direction', 'result', 'day', 'week', 'month'] = 'none'
    columns: list[str] = Field(default_factory=lambda: DEFAULT_TRADE_COLUMNS.copy(), min_length=1, max_length=25)
    sort_by: str = 'opened_at'
    sort_direction: Literal['asc', 'desc'] = 'desc'
    page: int = Field(default=1, ge=1, le=1000000)
    page_size: int = Field(default=10, ge=1, le=100)

    @model_validator(mode='after')
    def validate_configuration(self):
        journal_timezone(self.timezone)
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError('Start date must be on or before end date.')
        allowed = TRADE_COLUMNS if self.group_by == 'none' else GROUP_COLUMNS
        if any(column not in allowed for column in self.columns) or len(set(self.columns)) != len(self.columns):
            raise ValueError('Choose unique columns from the report column list.')
        if self.sort_by not in (TRADE_SORTS if self.group_by == 'none' else GROUP_SORTS):
            raise ValueError('Choose a supported sort field for this report type.')
        return self


def metadata():
    return {
        'trade_columns': [{'key': key, 'label': value[0], 'kind': value[1]} for key, value in TRADE_COLUMNS.items()],
        'group_columns': [{'key': key, 'label': value[0], 'kind': value[1]} for key, value in GROUP_COLUMNS.items()],
        'trade_defaults': DEFAULT_TRADE_COLUMNS, 'group_defaults': DEFAULT_GROUP_COLUMNS,
        'trade_sorts': TRADE_SORTS, 'group_sorts': GROUP_SORTS,
    }


def summary(rows, zone):
    metrics = summarize(rows, zone)
    metrics['avg_pnl'] = serialize(average([number(row['details'].get('pnl')) for row in rows]))
    metrics['avg_rr'] = serialize(average([number(row['details'].get('rr_ratio')) for row in rows]))
    metrics['avg_trade_rate'] = serialize(average([number(row['details'].get('trade_rate')) for row in rows]))
    points = [number(row['details'].get('point_gain_loss')) for row in rows]
    metrics['point_gain_loss'] = serialize(sum(points, Decimal(0))) if points and all(value is not None for value in points) else None
    return metrics


def filter_rows(rows, spec, zone):
    matched = []
    for row in rows:
        details = row['details']
        day = row['opened_at'].astimezone(zone).date()
        if spec.date_from and day < spec.date_from or spec.date_to and day > spec.date_to:
            continue
        if any(value and str(details.get(key, '')).strip().casefold() != value.strip().casefold()
               for key, value in (('asset', spec.asset), ('setup', spec.setup), ('direction', spec.direction), ('result', spec.result))):
            continue
        reviewed = row.get('review') is not None
        if spec.review_status == 'reviewed' and not reviewed or spec.review_status == 'unreviewed' and reviewed:
            continue
        matched.append(row)
    return matched


def trade_row(row, zone):
    local = row['opened_at'].astimezone(zone)
    details = row['details']
    result = {key: details.get(key) for key in TRADE_COLUMNS}
    for key, (_, kind) in TRADE_COLUMNS.items():
        if kind == 'number':
            value = number(details.get(key))
            result[key] = str(value) if value is not None else None
    result.update(row.get('review') or {})
    result.update(date=local.date().isoformat(), time=local.strftime('%H:%M'),
                  reviewed='Reviewed' if row.get('review') is not None else 'Needs review',
                  has_chart='Yes' if row.get('has_chart') else 'No')
    return result


def group_label(row, spec, zone):
    if spec.group_by in ('asset', 'setup', 'direction', 'result'):
        return str(row['details'].get(spec.group_by) or 'Not recorded')
    day = row['opened_at'].astimezone(zone).date()
    if spec.group_by == 'month':
        return day.strftime('%Y-%m')
    if spec.group_by == 'week':
        return 'Week of ' + (day - timedelta(days=day.weekday())).isoformat()
    return day.isoformat()


def sort_present_last(rows, key, reverse):
    present = [row for row in rows if key(row) is not None]
    missing = [row for row in rows if key(row) is None]
    return sorted(present, key=key, reverse=reverse) + missing


def build_report(rows, spec, paginate=True):
    zone = journal_timezone(spec.timezone)
    matched = filter_rows(rows, spec, zone)
    reverse = spec.sort_direction == 'desc'
    if spec.group_by == 'none':
        def sort_key(row):
            if spec.sort_by == 'opened_at':
                return (row['opened_at'], row['id'])
            value = row['details'].get(spec.sort_by)
            return str(value).casefold() if value is not None and spec.sort_by in ('asset', 'setup') else number(value)
        output = [trade_row(row, zone) for row in sort_present_last(matched, sort_key, reverse)]
        available = TRADE_COLUMNS
    else:
        groups = {}
        for row in matched:
            groups.setdefault(group_label(row, spec, zone), []).append(row)
        output = [{'group': label, **summary(group, zone)} for label, group in groups.items()]
        output = sort_present_last(output, lambda row: row['group'].casefold() if spec.sort_by == 'group' else number(row.get(spec.sort_by)), reverse)
        available = GROUP_COLUMNS
    count = len(output)
    pages = max(1, (count + spec.page_size - 1) // spec.page_size)
    page = min(spec.page, pages)
    if paginate:
        output = output[(page - 1) * spec.page_size:page * spec.page_size]
    return {
        'columns': [{'key': key, 'label': available[key][0], 'kind': available[key][1]} for key in spec.columns],
        'rows': [{key: row.get(key) for key in spec.columns} for row in output],
        'summary': summary(matched, zone), 'row_count': count, 'page': page, 'page_count': pages,
        'page_size': spec.page_size, 'timezone': spec.timezone, 'group_by': spec.group_by,
    }


def report_csv(report):
    output = StringIO(newline='')
    writer = csv.writer(output)
    columns = report['columns']
    writer.writerow([column['label'] for column in columns])
    for row in report['rows']:
        values = []
        for column in columns:
            value = row.get(column['key'])
            value = '' if value is None else str(value)
            # Text from review fields must not execute as spreadsheet formulas.
            if column['kind'] != 'number' and (value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n'))):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
    return ('\ufeff' + output.getvalue()).encode('utf-8')
