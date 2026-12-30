"""Deterministic review of the stored child CSVs, independent of any model."""
import csv
import re
import calendar
import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from .conversation import calendar_context
from .core import Error
from .query import COMPARISON_ALIASES

DATE_COLUMNS = ('stat_date', 'event_date', 'day', 'date', 'dt', 'part_date')
DAILY_ALIASES = dict.fromkeys(DATE_COLUMNS,'stat_date')
COUNT_COLUMNS = ('days_with_data', 'days_observed', 'observed_days')
CURRENCIES = ('USD', 'CNY', 'JPY', 'KRW', 'TWD', 'EUR', 'HKD', 'SGD')
SUMMARY_COLUMNS = ('start_date','end_date','observed_from','observed_through','observed_days')
REVENUE_FIELD = re.compile(r'(?:total_)?revenue(?:_([a-z]{3}))?(?:_total)?$|([a-z]{3})_revenue$')


def resource_event_conflict(sql):
    """Catch generated resource SQL that treats an unnested field as an event."""
    import sqlglot
    from sqlglot import exp

    tree=sqlglot.parse_one(sql,read='trino')
    fields={column.name.lower() for array in tree.find_all(exp.Unnest) for column in array.find_all(exp.Column)}
    event_columns={'$part_event','#event_name','event_name'}
    for predicate in tree.find_all(exp.EQ,exp.In):
        candidates=predicate.expressions if isinstance(predicate,exp.In) else [predicate.expression]
        if not isinstance(predicate.this,exp.Column) or predicate.this.name.lower() not in event_columns:
            continue
        for value in candidates:
            if isinstance(value,exp.Literal) and value.is_string and value.this.lower() in fields:
                return f'{value.this} 是 UNNEST 读取的数组字段。请去掉把它当成事件名的条件；只有来源明确记录的事件才能用于过滤。'
    return None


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


def _month_window(run):
    stamp = run.get('created_at')
    if not stamp:
        return None
    today = datetime.fromisoformat(stamp).astimezone(timezone(timedelta(hours=8))).date()
    question = run['question']
    match = re.search(r'(?<!\d)(20\d\d)\s*年\s*(1[0-2]|0?[1-9])\s*月',question)
    if match and len(re.findall(r'\d{1,2}\s*月',question)) == 1:
        year,month = map(int,match.groups())
    elif (inferred := calendar_context(question,today).get('inferred_month')):
        year,month = inferred['year'],inferred['month']
    else:
        relative = set(re.findall(r'本月|当月|上月|上个月',question))
        if len(relative)!=1:
            return None
        pivot=today if relative.pop() in ('本月','当月') else today.replace(day=1)-timedelta(days=1)
        year,month=pivot.year,pivot.month
    start,end=date(year,month,1),min(date(year,month,calendar.monthrange(year,month)[1]),today-timedelta(days=1))
    return (start,end) if end>=start else None


def comparison_contract(run):
    question=run['question']
    window=_month_window(run)
    daily=re.search(r'每日|每天|逐日|分日|按[天日]|\bby\s+day\b',question,re.I)
    finer=re.search(r'按(?:渠道|区服|服务器|活动|角色|卡池|平台|国家)|分组|明细|逐笔|分时|每小时',question)
    if daily and not finer:
        recent=re.search(r'(?:过去|最近|近)\s*(\d{1,3})\s*(天|周|週)',question)
        days = (int(recent[1]) * (1 if recent[2]=='天' else 7) if recent else
                7 if re.search(r'(?:过去|最近|近)\s*一\s*[周週]',question) else 0)
        if not window and run.get('created_at') and 1<=days<=366:
            today=datetime.fromisoformat(run['created_at']).astimezone(timezone(timedelta(hours=8))).date()
            window=today-timedelta(days=days),today-timedelta(days=1)
        if window:
            contract=dict(grain='daily',start=window[0].isoformat(),end=window[1].isoformat())
            if re.search(r'人均',question) and re.search(r'[点點]券',question) and re.search(r'消耗|扣减|扣減',question):
                paid=bool(re.search(r'付[费費]\s*[点點]券',question))
                free=bool(re.search(r'免[费費]\s*[点點]券',question))
                contract['resource_scope']=('paid' if paid else 'free') if paid!=free else 'paid_and_free'
                contract['denominator']='spenders' if re.search(r'消耗用户|消耗用戶|消耗人数|消耗人數|消耗者',question) else 'dau'
                explicit_exclusion=re.search(r'(?:排除|过滤|過濾|剔除|去除)[^。；，\n]{0,12}(?:黑名[单單]|水[军軍]|内部|內部|测试|測試)', question)
                keep_population=re.search(r'(?:不|无需|無需)(?:要|用|需要)?(?:排除|过滤|過濾|剔除)',question)
                contract['population']='verified_exclusions' if explicit_exclusion and not keep_population else 'unfiltered'
                contract['metric_column']='avg_points_consumed'
            return contract
    metrics=[metric for metric, pattern in (
        ('revenue',r'收入|营收|營收|\brevenue\b'),
        ('avg_dau',r'日均\s*(?:dau|日活|活跃|活躍)|\bavg[_\s]+(?:daily[_\s]+)?dau\b'),
        ('avg_nuu',r'日均\s*(?:nuu?|新增)|\bavg[_\s]+(?:daily[_\s]+)?nuu?\b'),
    ) if re.search(pattern,question,re.I)]
    breakdown=re.search(r'每日|每天|逐日|分日|按[天日周]|明细|逐笔|(?:各|每|分|按)(?:渠道|区服|服务器|活动|角色|卡池|平台|国家)|分组|同比|环比|breakdown|group\s+by|by\s+(?:day|week|channel|server)',question,re.I)
    unspecified=re.search(r'加权|加權|占比|同比|环比|付费人数|[Aa][Rr][Pp][Uu]|留存',question)
    if not window or not metrics or breakdown or unspecified:
        return {'grain':'shared_shape'}
    currencies={c for c in CURRENCIES if re.search(r'(?<![A-Z])'+c+r'(?![A-Z])',question,re.I)}
    for name,c in (('美元','USD'),('人民币','CNY'),('日元','JPY'),('韩元','KRW'),('台币','TWD')):
        if name in question:currencies.add(c)
    if len(currencies)>1:return {'grain':'shared_shape'}
    return dict(grain='month_summary',start=window[0].isoformat(),end=window[1].isoformat(),
                metrics=metrics,currency=next(iter(currencies),''))


def inspect_comparison(queries, run, samples=None):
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
            if len(fields)!=len({COMPARISON_ALIASES.get(field.lower(),field.lower()) for field in fields}):
                target['invalid_columns']=True
            schemas.add(frozenset(COMPARISON_ALIASES.get(field.lower(), field) for field in fields))
            actual_days, seen_currencies = set(), set()
            date_column = next((name for name in DATE_COLUMNS if name in fields), None)
            count_column = next((name for name in COUNT_COLUMNS if name in fields), None)
            observed_days = None
            rows = 0
            for row in reader:
                rows += 1
                if None in row or any(value is None for value in row.values()):
                    target['invalid_columns']=True
                if rows==1 and samples is not None:
                    samples[len(targets)-1]=row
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
        if actual_days:
            target.update(first_day=min(actual_days).isoformat(),last_day=max(actual_days).isoformat())
            target['date_signature']=hashlib.sha256(','.join(day.isoformat() for day in sorted(actual_days)).encode()).hexdigest()
        if expected_days and observed_days is not None and observed_days < expected_days:
            issues.append(dict(code='coverage', target=scope, message=f'实际覆盖 {observed_days} 天，目标窗口为 {expected_days} 天。'))
        if expected_days and observed_days is None and rows:
            issues.append(dict(code='coverage_unknown', target=scope, message='结果未声明实际有数据的天数。'))
    if len(schemas) > 1:
        issues.append(dict(code='columns', message='部分子查询的字段结构不同。'))
    if len(currencies) > 1:
        issues.append(dict(code='currency', message='收入涉及多种币种：'+'、'.join(sorted(currencies))+'。'))
    return dict(issues=issues, targets=targets, window=[d.isoformat() for d in window] if window else None)


def _numeric(value):
    try:
        return value not in (None,'') and Decimal(value).is_finite()
    except (InvalidOperation,TypeError,ValueError):
        return False


def _monthly_values(row, contract):
    row={COMPARISON_ALIASES.get(key.lower(),key.lower()):value for key,value in row.items()}
    def pick(*names):
        return next((row[name] for name in names if row.get(name)), '')
    start,end=contract['start'],contract['end']
    first=pick('observed_from','first_day_with_data','first_observed_date')
    last=pick('observed_through','last_day_with_data','last_observed_date')
    days=pick(*COUNT_COLUMNS)
    expected=(date.fromisoformat(end)-date.fromisoformat(start)).days+1
    requested_start=pick('start_date','window_start','period_start')
    requested_end=pick('end_date','window_end','period_end')
    if requested_start!=start or requested_end!=end:
        return None,'窗口不符','无法确认声明的起止日期与目标窗口一致。'
    if not days.isdigit() or int(days)!=expected or first!=start or last!=end:
        return None,'覆盖不足','实际覆盖起止日期或天数未达到目标窗口，或缺少覆盖凭证。'
    values=dict(start_date=start,end_date=end,observed_from=first,observed_through=last,observed_days=days)
    for metric in contract['metrics']:
        if metric=='revenue':
            candidates=[(value,(match[1] or match[2] or '').upper()) for key,value in row.items()
                        if (match:=REVENUE_FIELD.fullmatch(key)) and _numeric(value)]
            if len(candidates)!=1:
                return None,'指标不完整','收入缺失，或同时返回了多个收入指标。'
            amount,unit=candidates[0]
            reported=pick('revenue_currency','currency').upper()
            if (unit and reported and unit!=reported) or (unit or reported) not in CURRENCIES:
                return None,'币种不符','收入币种缺失或口径冲突。'
            currency=unit or reported
            if contract['currency'] and currency!=contract['currency']:
                return None,'币种不符',f'实际币种为 {currency}，目标币种为 {contract["currency"]}。'
            values.update(revenue=amount,revenue_currency=currency)
        elif not _numeric(row.get(metric)):
            return None,'指标不完整',f'缺少可比较的 {metric}。'
        else:
            values[metric]=row[metric]
    return values,'可比较',''


def assess_comparison(queries,run,contract):
    samples={}
    checks=inspect_comparison(queries,run,samples)
    outcomes=[]
    for index,target in enumerate(checks['targets']):
        values=None
        if target['status']=='skipped':
            label,reason='未发起','本轮已因模型连续超时提前结束。'
        elif target['status']!='completed':
            label,reason='取数失败','该目标未完成取数。'
        elif target.get('invalid_columns'):
            label,reason='字段不符','子查询包含重复列名。'
        elif not target.get('rows'):
            label,reason='暂无结果','未取得可核对的数据行。'
        elif contract['grain']=='month_summary':
            if target['rows']!=1:
                label,reason='粒度不符',f'每个项目应返回一行汇总，实际返回 {target["rows"]} 行。'
            else:
                values,label,reason=_monthly_values(samples[index],contract)
        elif contract['grain']=='daily':
            start,end=contract['start'],contract['end']
            expected=(date.fromisoformat(end)-date.fromisoformat(start)).days+1
            if target.get('observed_days')!=target['rows'] or not target.get('first_day'):
                label,reason='粒度不符','按日明细必须每天一行，且日期可识别。'
            elif target['observed_days']!=expected or (target['first_day'],target['last_day'])!=(start,end):
                label,reason='覆盖不足',f'实际日期未完整覆盖 {start} 至 {end}。'
            elif contract.get('metric_column') and {DAILY_ALIASES.get(c.lower(),c) for c in target['columns']}!={
                    'stat_date',contract['metric_column']}:
                label,reason='字段不符','结果没有严格遵守本轮统一的日期与指标列。'
            else:
                label,reason='可比较',''
        else:
            label,reason='可并列查看',''
        outcomes.append(dict(label=label,reason=reason,include=label in ('可比较','可并列查看'),values=values))
    included=[i for i,o in enumerate(outcomes) if o['include']]
    if contract['grain']!='month_summary':
        aliases={**COMPARISON_ALIASES,**(DAILY_ALIASES if contract['grain']=='daily' else {})}
        schemas={frozenset(aliases.get(name.lower(),name) for name in checks['targets'][i]['columns']) for i in included}
        if len(schemas)>1:
            for i in included:
                outcomes[i].update(label='字段不符',reason='各目标返回结构不同，请查看原结果。',include=False)
        else:
            signatures={checks['targets'][i].get('date_signature') for i in included}
            if len(signatures)>1:
                for i in included:
                    outcomes[i].update(label='窗口不符',reason='各目标实际返回的日期集合不同。',include=False)
    currencies={currency for i in included for currency in checks['targets'][i]['currencies']}
    if contract['grain']=='month_summary':
        currencies={outcomes[i]['values'].get('revenue_currency') for i in included}-{None}
    if len(currencies)>1:
        for i in included:
            if outcomes[i]['include']:
                outcomes[i].update(label='币种不符',reason='结果含多种币种，无法直接合并。',include=False)
    if contract['grain']!='month_summary' and currencies:
        for i in included:
            target=checks['targets'][i]
            if outcomes[i]['include'] and not target['currencies'] and any(REVENUE_FIELD.fullmatch(c.lower()) for c in target.get('columns',[])):
                outcomes[i].update(label='币种不明',reason='存在其他有明确币种的收入，当前结果未标明币种。',include=False)
    for target,outcome in zip(checks['targets'],outcomes):
        target['report_status']=outcome['label']
        if outcome['reason']:
            checks['issues'].append(dict(code='excluded',target={key:target[key] for key in ('game','version','source','project')},
                                         message=outcome['label']+'：'+outcome['reason']))
    return checks,outcomes
