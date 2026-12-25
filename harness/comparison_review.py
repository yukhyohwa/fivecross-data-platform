"""Deterministic review of the stored child CSVs, independent of any model."""
import csv
import re
from datetime import date, datetime, timedelta, timezone

from .conversation import calendar_context
from .core import Error
from .query import COMPARISON_ALIASES

DATE_COLUMNS = ('stat_date', 'event_date', 'day', 'date')
COUNT_COLUMNS = ('days_with_data', 'days_observed', 'observed_days')
CURRENCIES = ('USD', 'CNY', 'JPY', 'KRW', 'TWD', 'EUR', 'HKD', 'SGD')


def _day(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _month_summary(run):
    question = run['question']
    if (not re.search(r'日均|avg[_\s]+(?:daily|dau|nuu)|monthly\s+(?:total|summary)|月度汇总|整月合计', question, re.I)
            or re.search(r'每日|每天|逐日|分日|按[天日周]|明细|逐笔|逐[渠道区服]|(?:各|每|分|按)(?:渠道|区服|服务器|版本|活动|角色|卡池|平台|国家)|分组|breakdown|group\s+by|by\s+(?:day|week|channel|server)', question, re.I)):
        return None
    stamp = run.get('created_at')
    if not stamp:
        return None
    today = datetime.fromisoformat(stamp).astimezone(timezone(timedelta(hours=8))).date()
    month = calendar_context(question, today).get('inferred_month')
    if not month:
        return None
    return date.fromisoformat(month['start']), min(date.fromisoformat(month['end']), today-timedelta(days=1))


def inspect_comparison(queries, run):
    issues, targets, schemas, currencies = [], [], set(), set()
    window = _month_summary(run)
    expected_days = (window[1]-window[0]).days+1 if window else None
    for child in run['comparison_results']:
        scope = {key: child['route'].get(key, '') for key in ('game','version','source','project')}
        target = dict(scope, status=child['status'])
        targets.append(target)
        if child['status'] != 'completed' or not child.get('query_run_id'):
            continue
        try:
            _, path = queries.result(child['query_run_id'])
        except (Error, OSError):
            issues.append(dict(code='missing_artifact', target=scope, message='子查询结果不可读，无法核对。'))
            continue
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            fields = reader.fieldnames or []
            target['columns'] = fields
            schemas.add(frozenset(COMPARISON_ALIASES.get(field.lower(), field) for field in fields))
            actual_days, seen_currencies = set(), set()
            date_column = next((name for name in DATE_COLUMNS if name in fields), None)
            count_column = next((name for name in COUNT_COLUMNS if name in fields), None)
            observed_days = None
            rows = 0
            for row in reader:
                rows += 1
                if date_column and (value := _day(row.get(date_column))):
                    actual_days.add(value)
                if rows == 1 and count_column and (row.get(count_column) or '').isdigit():
                    observed_days = int(row[count_column])
                currency = (row.get('revenue_currency') or '').upper()
                if currency in CURRENCIES and (row.get('revenue') or '').strip():
                    seen_currencies.add(currency)
                for label in CURRENCIES:
                    fields_with_currency = (f'revenue_{label.lower()}', f'{label.lower()}_revenue',
                                            f'total_revenue_{label.lower()}', f'revenue_{label.lower()}_total')
                    if any((row.get(name) or '').strip() for name in fields_with_currency):
                        seen_currencies.add(label)
        target.update(rows=rows, currencies=sorted(seen_currencies))
        currencies.update(seen_currencies)
        if window and rows > 1:
            issues.append(dict(code='grain', target=scope, message=f'单月汇总应为一行，实际返回 {rows} 行。'))
        if actual_days:
            observed_days = len(actual_days)
            if window and any(not window[0]<=day<=window[1] for day in actual_days):
                issues.append(dict(code='outside_window', target=scope, message='结果含有请求窗口之外的日期。'))
        if rows > 1 and not actual_days:
            observed_days = None
        target['observed_days'] = observed_days
        if expected_days and observed_days is not None and observed_days < expected_days:
            issues.append(dict(code='coverage', target=scope, message=f'实际覆盖 {observed_days} 天，目标窗口为 {expected_days} 天。'))
        if expected_days and observed_days is None and rows:
            issues.append(dict(code='coverage_unknown', target=scope, message='结果未声明实际有数据的天数。'))
    if len(schemas) > 1:
        issues.append(dict(code='columns', message='部分子查询的字段结构不同。'))
    if len(currencies) > 1:
        issues.append(dict(code='currency', message='收入涉及多种币种：'+'、'.join(sorted(currencies))+'。'))
    return dict(issues=issues, targets=targets, window=[d.isoformat() for d in window] if window else None)
