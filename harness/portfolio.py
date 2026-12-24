"""Read-only ThinkingData overseas monthly KPI report, executed per provider project."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import re

from .conversation import calendar_context
from .core import Error

REPORT = 'overseas-monthly-kpi'
CASE = 'platforms/kpi_overview_v2/all_games_monthly_kpi.sql'
SOURCE_MAP = 'DATA_SOURCES.md'
MONTH = re.compile(r'(?<!\d)(20\d{2})(?:-|年)(0?[1-9]|1[0-2])(?:月|(?!\d))')
TOTAL_SCOPE = re.compile(r'(?:全量|全部|所有|全[部量]?在线|全部上[线線]|所有上[线線]|全|跨)\s*(?:正式|目前在线|在线|上[线線]|游戏|遊戲|项目|項目|各服)')
AU = ('日活', '活跃', '活躍', 'dau', 'au')
NU = ('新增', '日新', 'dnu', 'nuu', 'nu')


@dataclass(frozen=True)
class Target:
    label: str
    project: int
    family: str
    user: str
    active: tuple[str, ...]
    new: str
    product: str = ''
    zone: int | None = None
    first: bool = False


TARGETS = (
    Target('街头篮球 · 日本', 5, 'street', '#user_id', ('login',), 'register', first=True),
    Target('黑子的篮球 · 日本', 9, 'kuroko', 'uuid', ('login',), 'new_role', first=True),
    Target('黑子的篮球 · 台湾', 10, 'kuroko', 'uuid', ('login',), 'new_role', first=True),
    Target('黑子的篮球 · 韩国', 12, 'kuroko', 'uuid', ('login',), 'login', first=True),
    Target('蜡笔小新 · 台湾', 18, 'shinchan', 'fc_id', ('login',), 'new_role', first=True),
    Target('圣斗士星矢 2 · 台湾', 19, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU', '23000113'),
    Target('圣斗士星矢 2 · 东南亚', 19, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU', '60000001'),
    Target('新三国 · 全球', 19, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU', '65002004'),
    Target('队长小翼 · 全球', 19, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU', '65002005'),
    Target('灌篮高手 · 台湾', 20, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU'),
    Target('灌篮高手 · 全球', 21, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU'),
    Target('灌篮高手 · 韩国', 22, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU'),
    Target('漫画群星大集结 · 台湾', 23, 'payload', '#account_id', ('NUU', 'LOGIN_SUCCESS'), 'NUU'),
    Target('蜡笔小新 · 韩国', 24, 'shinchan', 'fc_id', ('login',), 'new_role', zone=9, first=True),
)
COLUMNS = ('项目', '数数项目', '产品 ID', '已观测天数', '缺源天数', '收入 USD', '加权日均 AU', '加权日均 NU', '状态')
DAILY = ('metric_day', 'au', 'nu', 'revenue_usd', 'invalid_payments', 'missing_identity')
SCOPE_NOTE = '数数海外 11 个查询项目、14 个游戏版本；项目 19 按产品拆分。按要求纳入小新韩国 24（小新_KR_CB），小新繁体排除迁入的新加坡数据。项目 1 为测试、13 已废弃，项目 25（烏龍_TC_TT）未核实为正式上线。'
METRIC_NOTE = '收入统一为 USD；AU 与 NU 先按项目日和各自身份去重，再分别用人日之和除以已观测项目日之和。黑子按 UUID；韩国黑子 NU 沿用历史首次登录代理。以完整自然日为止，缺源、缺身份或无效汇率会标在结果里。'


def overseas_all(question):
    return bool(re.search(r'(?:数数|數數)\s*(?:海外|国际|國際)|thinkingdata\s*(?:global|海外)', question, re.I)
                and TOTAL_SCOPE.search(question))


def infer(question):
    """Keep explicit portfolio scope ahead of per-game alias detection."""
    if not overseas_all(question):
        return None
    base = dict(report=REPORT, game='跨项目月报', version='海外', category='kpi', source='thinkingdata',
                region='global', project='跨项目', projects=sorted({t.project for t in TARGETS}))
    lower = question.lower()
    months = {(int(match[1]), int(match[2])) for match in MONTH.finditer(lower)}
    calendar = calendar_context(lower)
    monthly = months or calendar.get('inferred_month') or any(
        word in lower for word in ('当月', '本月', '这个月', '月报', '月度', '上月', '上个月'))
    metrics = any(word in lower for word in ('收入', '营收', '充值', 'revenue'))
    metrics = metrics and any(_mentions(lower, word) for word in AU) and any(_mentions(lower, word) for word in NU)
    if not monthly or not metrics:
        return {**base, 'inferred': False, 'clarification': {
            'message': '已识别为数数海外跨项目范围。请指定要查的月份，或说明是否使用收入、日均 AU 和日均 NU 这套月报口径。'}}
    if len(months) > 1 or re.search(r'20\d{2}-\d{1,2}-\d{1,2}|20\d{2}年\d{1,2}月\d{1,2}日', lower):
        return {**base, 'inferred': False, 'clarification': {
            'message': '跨项目月报一次核算一个月份。请指定要查的月份。'}}
    if any(word in lower for word in ('人民币', '台币', '新台幣', '韩元', '日元', '港币', 'cny', 'twd', 'krw', 'jpy')):
        if not any(word in lower for word in ('美元', 'usd')):
            return {**base, 'inferred': False, 'clarification': {
                'message': '现有海外跨项目月报统一输出美元。可以按 USD 出这份月报吗？'}}
    return {**base, 'inferred': True, 'evidence': {'method': CASE, 'scope': SCOPE_NOTE}}


def _mentions(text, term):
    if not term.isascii():
        return term in text
    return bool(re.search(r'(?<![a-z])' + term + r'(?![a-z])', text))


def window(question, today=None):
    today = today or date.fromisoformat(calendar_context(question)['current_date'])
    start = today.replace(day=1)
    requested = list(MONTH.finditer(question))
    if requested:
        start = date(int(requested[-1][1]), int(requested[-1][2]), 1)
    elif '上月' in question or '上个月' in question:
        start = (start - timedelta(days=1)).replace(day=1)
    else:
        supplied = calendar_context(question, today).get('inferred_month')
        if supplied:
            start = date.fromisoformat(supplied['start'])
    next_month = (start + timedelta(days=32)).replace(day=1)
    end = min(next_month, today)
    if end <= start:
        raise Error('该月份还没有可查询的完整自然日。')
    return start, end


def references(repo):
    inputs = (
        (repo / 'fivecross-analysis-cases' / CASE, CASE, '海外跨项目 KPI 案例'),
        (repo / 'fivecross-sql-lib' / SOURCE_MAP, SOURCE_MAP, '项目与产品对照'),
        (repo / 'fivecross-sql-lib/games/kurokos_basketball/GAME_LOGIC_RULES.md',
         'games/kurokos_basketball/GAME_LOGIC_RULES.md', '黑子 UUID 与充值口径'),
        (repo / 'fivecross-sql-lib/games/crayon_shinchan/GAME_LOGIC_RULES.md',
         'games/crayon_shinchan/GAME_LOGIC_RULES.md', '小新地区分流与收入口径'),
    )
    return [
        dict(path=rel, source=str(path), layer='cases' if rel == CASE else 'database',
             role=role, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        for path, rel, role in inputs if path.is_file()
    ]


def _payload(field):
    return f"TRY(JSON_EXTRACT_SCALAR(CAST(v.payload AS JSON), '$.{field}'))"


def _quoted(values):
    return ', '.join(f"'{value}'" for value in values)


def _product_scope(product):
    # Same ordered classification as the case: a log resolves to at most one product.
    clauses = []
    for product_id in ('23000113', '60000001', '65002004', '65002005'):
        aliases = _quoted((product_id, 'seiya30tw') if product_id == '23000113' else (product_id,))
        match = rf"""v.applicationid IN ({aliases}) OR v.productid IN ({aliases})
            OR REGEXP_EXTRACT(v.lcxproductid, 'g(\d+)', 1) = '{product_id}'
            OR SUBSTRING(v.affcode, -8) = '{product_id}'
            OR {_payload('productid')} IN ({aliases})
            OR REGEXP_EXTRACT({_payload('productid')}, 'g(\d+)', 1) = '{product_id}'"""
        clauses.append(f"WHEN {match} THEN '{product_id}'")
    return "(CASE " + ' '.join(clauses) + f" END) = '{product}'"


def _payments(target):
    event = 'v."$part_event"'
    sandbox = 'NOT COALESCE(v.sandbox, FALSE)'
    if target.family == 'street':
        return ('order_finish',), f"{event} = 'order_finish'", 'v.order_balance_price', "'JPY'"
    if target.family == 'payload':
        pay = f"{event} = 'PURCHASE' AND {_payload('validationtype')} <> 'SANDBOX_RECEIPT'"
        return ('PURCHASE',), pay, _payload('curamt'), _payload('cur')
    if target.family == 'shinchan':
        pay = f"{event} = 'charge' AND {sandbox} AND NOT COALESCE(v.is_freebuy, FALSE)"
        pay += " AND COALESCE(UPPER(TRIM(v.pay_currency)), '') <> 'COIN'"
        return ('charge',), pay, 'v.pay_amount', 'v.pay_currency'
    payment_events = ('charge',) if target.project == 9 else ('charge', 'scroin_buy', 'srcoin_buy')
    charge = f"{event} = 'charge' AND LOWER(v.pay_currency) <> 'kuroko_pay' AND {sandbox}"
    pay = f"({charge})"
    if len(payment_events) > 1:
        pay = f"({pay} OR {event} IN ('scroin_buy', 'srcoin_buy'))"
    pay += " AND (v.order_id IS NULL OR CAST(v.order_id AS VARCHAR) <> '11')"
    return payment_events, pay, 'v.pay_amount', 'v.pay_currency'


def daily_sql(target, start, end):
    table = f'ta.v_event_{target.project}'
    event = 'v."$part_event"'
    day = 'v."$part_date"'
    user = f'NULLIF(TRIM(CAST(v."{target.user}" AS VARCHAR)), \'\')'
    payment_events, payment, amount, currency = _payments(target)
    events = _quoted(tuple(dict.fromkeys((*target.active, target.new, *payment_events))))
    scope = ''
    history_start = ''
    if target.product:
        scope = 'AND ' + _product_scope(target.product)
    if target.project == 18:
        scope = "AND v.data_transfer IS DISTINCT FROM 'shin-sg-obt'"
        history_start = f"AND {day} >= '2026-10-14'"
    active = f"{event} IN ({_quoted(target.active)})"
    new_condition = 'e.is_new'
    history = ''
    join = ''
    if target.first:
        history = f""", NewCandidates AS (
          SELECT DISTINCT person FROM Events WHERE is_new AND person IS NOT NULL
        ), FirstNew AS (
          SELECT c.person, MIN({day}) AS first_day
          FROM {table} v JOIN NewCandidates c ON {user} = c.person
          WHERE {event} = '{target.new}' AND {day} < '{end}' {history_start} {scope}
          GROUP BY c.person
        )"""
        join = 'LEFT JOIN FirstNew n ON e.person = n.person'
        new_condition = 'e.is_new AND n.first_day = e.metric_day'
    return f"""WITH Rates AS (
      SELECT ex_date, UPPER(TRIM(currency)) AS currency,
             CASE WHEN COUNT(DISTINCT exchange) = 1 AND MIN(exchange) > 0
                  THEN MIN(exchange) END AS rate
      FROM ta_dim.ta_exchange
      WHERE ex_date >= '{start}' AND ex_date < '{end}'
      GROUP BY 1, 2
    ), Events AS (
      SELECT {day} AS metric_day, {user} AS person, {active} AS is_active,
             {event} = '{target.new}' AS is_new,
             CASE WHEN {payment} THEN TRUE ELSE FALSE END AS is_pay,
             CASE WHEN {event} IN ({_quoted(payment_events)}) THEN TRY_CAST({amount} AS DOUBLE) END AS amount,
             CASE WHEN {event} IN ({_quoted(payment_events)}) THEN UPPER(TRIM({currency})) END AS currency
      FROM {table} v
      WHERE {day} >= '{start}' AND {day} < '{end}' AND {event} IN ({events})
            {history_start} {scope}
    ){history}, Amounts AS (
      SELECT e.metric_day, e.person, e.is_active, e.is_new, e.is_pay,
             CASE WHEN {new_condition} THEN e.person END AS new_person,
             CASE WHEN e.is_pay THEN CASE WHEN e.currency = 'USD' THEN e.amount
                                         ELSE e.amount / NULLIF(r.rate, 0) END END AS cash
      FROM Events e
      {join}
      LEFT JOIN Rates r ON r.ex_date = e.metric_day AND r.currency = e.currency
    )
    SELECT metric_day, COUNT(DISTINCT CASE WHEN is_active THEN person END) AS au,
           COUNT(DISTINCT new_person) AS nu,
           CASE WHEN COUNT_IF(is_pay AND cash IS NULL) = 0
                THEN COALESCE(SUM(CASE WHEN is_pay THEN cash ELSE 0 END), 0) END AS revenue_usd,
           COUNT_IF(is_pay AND cash IS NULL) AS invalid_payments,
           COUNT_IF((is_active OR is_new) AND person IS NULL) AS missing_identity
    FROM Amounts
    WHERE is_active OR is_new OR is_pay
    GROUP BY metric_day ORDER BY metric_day"""


def _summarize(columns, rows, start, end):
    if len(columns) != len(DAILY) or {name.lower() for name in columns} != set(DAILY):
        raise Error('项目结果字段与月报契约不符')
    positions = [columns.index(next(name for name in columns if name.lower() == key)) for key in DAILY]
    dates = set()
    au = nu = invalid = missing = 0
    revenue = Decimal(0)
    for row in rows:
        metric_day, count_au, count_nu, cash, bad, no_user = (row[i] for i in positions)
        day = date.fromisoformat(metric_day)
        if not start <= day < end or day in dates:
            raise Error('项目结果有重复日期或超出查询窗口')
        dates.add(day)
        counts = [int(value) for value in (count_au, count_nu, bad, no_user)]
        if min(counts) < 0:
            raise Error('项目结果含负数人数或记录数')
        au += counts[0]
        nu += counts[1]
        invalid += counts[2]
        missing += counts[3]
        if not counts[2]:
            value = Decimal(cash)
            if not value.is_finite():
                raise Error('项目结果收入不是有限金额')
            revenue += value
    return len(dates), au, nu, None if invalid else revenue, invalid, missing


def _format(value):
    return '' if value is None else str(Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def collect(store, run, query):
    """Run each validated project independently and keep its scoped receipt."""
    from .query import validate_sql
    from .routing import validate_tables

    start, end = (date.fromisoformat(run['portfolio'][key]) for key in ('start', 'end_exclusive'))
    calendar_days = (end - start).days
    if not 1 <= calendar_days <= 31 or start.month != (end - timedelta(days=1)).month:
        raise Error('月报只能执行一个月内的完整自然日')
    results, errors, receipts, output = [], [], [], []
    for index, target in enumerate(TARGETS, start=1):
        mapping = {'project': str(target.project), 'event_project': str(target.project)}
        if target.zone is not None:
            mapping['zone_offset'] = target.zone
        project = dict(run, project=mapping['project'], product=target.product, category='kpi', auto=True,
                       path=f"{run['path']}/projects/{index:02d}-{target.project}", provider_route=mapping,
                       sql=daily_sql(target, start, end))
        label = [target.label, str(target.project), target.product]
        validate_sql(project['sql'], 'thinkingdata', portfolio=True)
        validate_tables(project['sql'], project, mapping)
        try:
            columns, rows, receipt = query(store, project)
            days, au, nu, revenue, invalid, missing = _summarize(columns, rows, start, end)
        except Exception as ex:
            error = str(ex) if isinstance(ex, Error) else type(ex).__name__
            errors.append({'project': target.label, 'error': error})
            output.append([*label, '', '', '', '', '', f'取数失败：{error}'])
            continue
        receipts.append({'project': target.label, 'receipt': receipt})
        if not days:
            output.append([*label, 0, calendar_days, '', '', '', '窗口无可验证记录'])
            continue
        status = []
        if days < calendar_days:
            status.append('部分日期无源')
        if invalid:
            status.append(f'{invalid} 笔交易缺有效金额或汇率')
        if missing:
            status.append(f'{missing} 条活跃或新增事件缺身份')
        if target.project == 12:
            status.append('NU 为 UUID 历史首次登录')
        results.append((days, au, nu, revenue, missing))
        output.append([*label, days, calendar_days - days, _format(revenue),
                       _format(Decimal(au) / days), _format(Decimal(nu) / days), '；'.join(status) or '覆盖完整'])
    if not results and errors:
        raise Error('所有海外项目均未返回可用结果。' + errors[0]['error'])
    total_days = sum(row[0] for row in results)
    missing_days = len(TARGETS) * calendar_days - total_days - len(errors) * calendar_days
    revenue = sum(row[3] for row in results) if results and all(row[3] is not None for row in results) else None
    partial = len(results) != len(TARGETS) or missing_days or revenue is None or any(row[4] for row in results)
    output.append(['已取数项目合计' if partial else '全部项目合计', '', '', total_days, missing_days,
                   _format(revenue), _format(Decimal(sum(row[1] for row in results)) / total_days) if total_days else '',
                   _format(Decimal(sum(row[2] for row in results)) / total_days) if total_days else '',
                   '存在未取得或不完整的项目数据，按项目检查状态' if partial else '覆盖完整'])
    return COLUMNS, output, {'engine': 'thinkingdata-cli', 'report': REPORT, 'projects': receipts,
                             'errors': errors, 'partial': bool(partial), 'scope': SCOPE_NOTE, 'metric_policy': METRIC_NOTE}
