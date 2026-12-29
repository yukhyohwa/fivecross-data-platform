"""Registered forecast models and validation for verified SQL results."""
import calendar
import csv
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Callable
from pathlib import Path

from .conversation import calendar_context
from .core import Error


@dataclass(frozen=True)
class ForecastModel:
    id: str
    label: str
    metric: re.Pattern
    columns: tuple[str, ...]
    prepare: Callable[[str, 'ForecastModel', re.Match], dict]
    sql_policy: str
    run: Callable[[Path, dict], dict]


def _cohort_ltv(path, parameters):
    start, end, cutoff, history_start = (
        date.fromisoformat(parameters[key]) for key in
        ('target_start', 'target_end', 'observed_through', 'history_start')
    )
    days = parameters['horizon_days']
    cohorts = {}
    try:
        with path.open(encoding='utf-8-sig', newline='') as file:
            rows = csv.DictReader(file)
            if not set(MODELS['cohort_ltv'].columns).issubset(rows.fieldnames or ()):
                raise Error('预测输入缺少注册日期、生命周期日、注册人数或收入列。', 422)
            for row in rows:
                cohort = date.fromisoformat(row['cohort_date'])
                age, size = int(row['cohort_day']), int(row['cohort_size'])
                amount = Decimal(row['revenue_usd'])
                if (not history_start <= cohort <= end or size <= 0 or not amount.is_finite()
                        or not 0 <= age < days or cohort + timedelta(days=age) > cutoff):
                    raise ValueError()
                previous_size, values = cohorts.setdefault(cohort, (size, {}))
                if size != previous_size or age in values:
                    raise ValueError()
                values[age] = amount
    except (ValueError, TypeError, InvalidOperation) as exc:
        raise Error('预测输入存在无效数值、缺失收入（请核对汇率）、重复日龄或不完整业务日。', 422) from exc

    target = [(day, size, values) for day, (size, values) in cohorts.items() if start <= day <= end]
    if not target:
        raise Error('目标窗口未返回新增 cohort，无法计算预测。', 422)
    for day, _, values in target:
        if set(values) != set(range(min(days, (cutoff - day).days + 1))):
            raise Error('目标 cohort 的已观察日期有缺口，不能当作零收入。', 422)
    history = sorted((day, size, values) for day, (size, values) in cohorts.items()
                     if day < start and len(values) == days)
    reference = history[-30:]
    missing = any(len(values) < days for _, _, values in target)
    if missing and len(history) < 7:
        raise Error(f'仅有 {len(history)} 个完整的历史注册日；至少需要 7 个才能使用历史曲线预测。', 422)

    def rate(training, age):
        return sum(values[age] for _, _, values in training) / sum(size for _, size, _ in training)

    people = sum(size for _, size, _ in target)
    actual = projected = Decimal(0)
    curve = []
    for age in range(days):
        observed = sum((values[age] for _, _, values in target if age in values), Decimal(0))
        observed_people = sum(size for _, size, values in target if age in values)
        actual += observed
        projected += observed
        if observed_people < people:
            projected += (people - observed_people) * rate(reference, age)
        curve.append(dict(day=age, observed_coverage=observed_people / people,
                          observed_ltv=round(float(actual / people), 6),
                          forecast_ltv=round(float(projected / people), 6)))
    backtest = []
    for observed_days in (7, 14, 28):
        if observed_days >= days:
            continue
        errors = []
        for day, size, values in history:
            as_of = day + timedelta(days=observed_days - 1)
            training = [item for item in history if item[0] < day
                        and item[0] + timedelta(days=days - 1) <= as_of][-30:]
            if len(training) < 7:
                continue
            predicted_tail = sum(rate(training, age) for age in range(observed_days, days))
            actual_tail = sum(values[age] for age in range(observed_days, days)) / size
            errors.append(abs(predicted_tail - actual_tail))
        if errors:
            backtest.append(dict(observed_days=observed_days, cohorts=len(errors),
                                 mae_usd=round(float(sum(errors) / len(errors)), 6)))
    return dict(**parameters, **curve[-1], curve=curve, cohort_count=len(target),
                history_cohorts=len(reference), population=people,
                observed_revenue_usd=round(float(actual), 2),
                estimated_remaining_usd=round(float(projected - actual), 2),
                forecast=missing, backtest=backtest)


def forecast_request(question):
    if not re.search(r'预估|預估|预测|預測|外推|forecast|predict', question, re.I):
        return None
    if re.search(r'不(?:用|要|需要)?(?:预估|預估|预测|預測)|只看实测|只看實測', question):
        return None
    for model in MODELS.values():
        match = model.metric.search(question)
        if match:
            return model.prepare(question, model, match)
    return None


def _ltv_parameters(question, model, match):
    calendar_info = calendar_context(question)
    today = date.fromisoformat(calendar_info['current_date'])
    cutoff = today - timedelta(days=1)
    digits = match.group(1) or re.search(r'(\d+)\s*[天日]\s*(?:的\s*)?LTV', question, re.I)
    days = int(digits if isinstance(digits, str) else digits.group(1)) if digits else 0
    request = dict(model=model.id)
    if not 1 <= days <= 365:
        return dict(request, clarification='请指定 LTV 的预测周期，例如 LTV90（D0 到 D89）。')
    dates = re.findall(r'(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)', question)
    explicit_month = re.search(r'(\d{4})\s*年\s*(1[0-2]|0?[1-9])\s*月', question)
    try:
        if len(dates) in (1, 2):
            start, end = date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
        else:
            if explicit_month:
                year, month = map(int, explicit_month.groups())
            elif 'inferred_month' in calendar_info:
                year, month = (calendar_info['inferred_month'][k] for k in ('year', 'month'))
            elif re.search(r'本月|这个月|這個月|上月|上个月|上個月', question):
                base = today.replace(day=1)
                if re.search(r'上月|上个月|上個月', question):
                    base -= timedelta(days=1)
                year, month = base.year, base.month
            else:
                return dict(request, clarification='请指定新用户的注册月份或起止日期，预测会按该批用户计算。')
            start, end = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    except ValueError:
        return dict(request, clarification='请核对注册日期范围。')
    end = min(end, cutoff)
    if not start <= end or (end - start).days > 365:
        return dict(request, clarification='请选择截至昨日已有完整业务日、且不超过一年的注册窗口。')
    history_start = start - timedelta(days=min(540, days + 120))
    return dict(request, label=model.label, horizon_days=days, target_start=start.isoformat(),
                target_end=end.isoformat(), observed_through=cutoff.isoformat(),
                history_start=history_start.isoformat(), required_columns=list(model.columns))


LTV_SQL_POLICY = '''
Forecast input contract: SQL only extracts observed daily cohorts. Read forecast_request for exact parameters.
Use verified rules for one selected game/version and the consistent identity and exclusion policy for all cohorts.
Return exactly cohort_date (ISO registration date), cohort_day (integer D0..horizon_days-1),
cohort_size (positive registration cohort count, constant per cohort), revenue_usd (daily cash USD, not cumulative).
Include target registrations target_start..target_end and historical registrations history_start..day before target_start.
Include every fully observed age through observed_through for each cohort, zero on observed no-payment days only.
In Trino, generate the age grid using UNNEST(SEQUENCE(0, <literal horizon_days minus one>)), with the actual integer bound.
Omit future ages. Preserve missing FX or unverifiable cash amounts as NULL, never replace them with zero.
Do not forecast in SQL; a registered model computes estimates after result validation.
If cohort identity, verified currency conversion, or observed-day coverage is not supportable, return clarification.
'''

MODELS = {
    'cohort_ltv': ForecastModel(
        id='cohort_ltv', label='历史成熟 cohort 曲线',
        metric=re.compile(r'(?<![a-z])LTV\s*(\d+)?(?![a-z])', re.I),
        columns=('cohort_date', 'cohort_day', 'cohort_size', 'revenue_usd'),
        prepare=_ltv_parameters, sql_policy=LTV_SQL_POLICY, run=_cohort_ltv,
    ),
}
