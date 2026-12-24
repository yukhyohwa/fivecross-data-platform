"""Bounded metadata for a selected local backup. Never pass sample rows to the model."""
import csv
import hashlib
import re
from datetime import date, timedelta
from pathlib import Path

from .core import Error, safe_path

DICTIONARY = '备份数据说明与样例.md'
DOCUMENT_LIMIT = 4 * 1024 * 1024
CSV_PROFILE_LIMIT = 1024 * 1024
HEADINGS = re.compile(r'(?m)^(#{1,6})\s+([^\r\n]+)')
FIELD = re.compile(r'^\|\s*`([^`]+)`\s*\|\s*([^|\r\n]+)\|\s*$')
GROUP_FIELDS = ('period_type', 'dimension_type', 'dimension_value', 'cohort_phase')
GROUP_VALUES = (
    {'day', 'week', 'month', 'launch30'}, {'overall', 'os', 'country', 'system_country'},
    {'ALL'}, {'test', 'formal'},
)
LAUNCH_PERIOD = re.compile(
    r'(?:上线|上線|开服|開服|公测|公測|OBT)\s*(?:的\s*)?'
    r'([前后後])(?![前后後]|\s*[/／、]\s*[前后後])'
    r'(?:\s*(?:的\s*)?(?:前面?|头|頭|首)?\s*(\d{1,3})\s*(?:个?自然)?[天日])?',
    re.I,
)


def launch_period(question):
    """Read the latest explicit launch phase and the retained day count."""
    matches = list(LAUNCH_PERIOD.finditer(question))
    if not matches:
        return None, None
    phase = 'pre' if matches[-1][1] == '前' else 'post'
    days = next((int(match[2]) for match in reversed(matches) if match[2] and int(match[2]) > 0), None)
    return phase, days


def daily_operating_phase(filename):
    """The backup inventory distinguishes test and formal daily operating reports."""
    name = Path(filename).name.lower()
    if '交叉' in name or not re.search(r'每日(?:整体)?经营kpi(?:_|\.csv)', name):
        return None
    return 'pre' if '测试期间' in name else 'post'


def _section(text, headings, index):
    heading = headings[index]
    end = next((h.start() for h in headings[index + 1:] if len(h[1]) <= len(heading[1])), len(text))
    return text[heading.end():end]


def _dictionary(store, asset, columns, check_text):
    source = store.source(asset['source'])
    relative = Path(asset['path']).with_name(DICTIONARY)
    try:
        path = safe_path(source['root'], relative, exists=False)
        if not path.is_file():
            return None, None
        with path.open('rb') as handle:
            raw = handle.read(DOCUMENT_LIMIT + 1)
        if len(raw) > DOCUMENT_LIMIT:
            return None, None
        text = raw.decode('utf-8-sig')
    except (Error, OSError, UnicodeDecodeError):
        return None, None
    headings = list(HEADINGS.finditer(text))
    name = Path(asset['path']).name
    dataset = next((i for i, h in enumerate(headings) if h[2].strip().endswith(name)), None)
    if dataset is None:
        return None, None

    intro = text[:next((h.start() for h in headings if len(h[1]) == 2), 0)]
    launch_lines = [line.strip() for line in intro.splitlines() if 0 < len(line) <= 260 and re.search(r'\bOBT\b|公测', line)]
    date_candidates = set(re.findall(r'(?:\bOBT\b|公测)\s*[:：]?\s*(\d{4}-\d{2}-\d{2})', '\n'.join(launch_lines)))
    anchor = None
    if len(date_candidates) == 1:
        try:
            anchor = date.fromisoformat(next(iter(date_candidates)))
        except ValueError:
            pass
    rules = []
    for i, h in enumerate(headings[:dataset]):
        if h[2].strip() not in ('统计口径', '测试与正式人口分离'):
            continue
        prose = re.sub(r'(?ms)^\x60\x60\x60[^\n]*\n.*?^\x60\x60\x60[^\n]*$', '', _section(text, headings, i))
        rules.extend(line.strip() for line in prose.splitlines()
                     if 0 < len(line) <= 420 and not line.startswith(('|', '>', '#')))

    fields = []
    for line in _section(text, headings, dataset).splitlines():
        if '真实记录' in line or '全量列Summary' in line:
            break
        field = FIELD.fullmatch(line)
        if field and field[1] in columns and len(field[2]) <= 280:
            fields.append(f'{field[1]}: {field[2].strip()}')
    body = '\n'.join([name, *launch_lines[:3], *rules[:16], *fields[:48]])
    try:
        check_text(body)
    except Error:
        return None, None
    fingerprint = hashlib.sha256(raw).hexdigest()
    return dict(layer='backup', path=relative.as_posix(), source=str(path), sha256=fingerprint,
                source_sha256=fingerprint, excerpted=True, untrusted_definition=body,
                role='Verified documentation adjacent to the selected historical backup file',
                version_basis='当前所选备份的同目录数据字典'), anchor


def _daily_profile(path):
    if path.suffix.lower() != '.csv' or path.stat().st_size > CSV_PROFILE_LIMIT:
        return None
    try:
        with path.open(encoding='utf-8-sig', newline='') as handle:
            rows = csv.DictReader(handle)
            columns = set(rows.fieldnames or [])
            if not {'period_start', *GROUP_FIELDS[:3]} <= columns:
                return None
            filters = None
            days = set()
            for row in rows:
                if tuple(row[field] for field in GROUP_FIELDS[:3]) != ('day', 'overall', 'ALL'):
                    continue
                if 'cohort_phase' in columns and row['cohort_phase'] not in GROUP_VALUES[3]:
                    return None
                current = {key: row[key] for key, values in zip(GROUP_FIELDS, GROUP_VALUES)
                           if key in columns and row[key] in values}
                if filters is not None and filters != current:
                    return None
                filters = current
                days.add(date.fromisoformat(row['period_start']))
    except (OSError, csv.Error, ValueError, TypeError, KeyError):
        return None
    if not days:
        return None
    return filters, days


def describe_backup(store, asset, path, columns, question, check_text):
    file_format = 'csv' if path.name.lower().endswith(('.csv', '.csv.gz')) else path.suffix[1:].lower()
    metadata = dict(file=asset['path'], format=file_format, sql_table='input')
    reference, anchor = _dictionary(store, asset, columns, check_text)
    if anchor:
        metadata['documented_obt_date'] = anchor.isoformat()
    profile = _daily_profile(path)
    if profile:
        filters, days = profile
        metadata['daily_overall'] = dict(observed_filters=filters, first_observed=min(days).isoformat(),
                                         last_observed=max(days).isoformat(), observed_days=len(days))
    phase, count = launch_period(question)
    file_phase = daily_operating_phase(asset['path'])
    if reference and file_phase and set(GROUP_FIELDS[:3]) <= set(columns):
        daily = metadata.setdefault('daily_overall', {})
        daily['documented_filters'] = dict(period_type='day',dimension_type='overall',dimension_value='ALL')
        if file_phase == 'pre' and 'cohort_phase' in columns:
            daily['documented_filters']['cohort_phase'] = 'test'
    if anchor and count:
        start = anchor - timedelta(days=count) if phase == 'pre' else anchor
        end = start + timedelta(days=count)
        basis = ('Days immediately before documented OBT; OBT day is excluded' if phase == 'pre'
                 else 'First days from documented OBT; OBT day is D1')
        window = dict(start=start.isoformat(),end_exclusive=end.isoformat(),calendar_days=count,basis=basis)
        if profile:
            missing = [start + timedelta(days=i) for i in range(count) if start + timedelta(days=i) not in days]
            window['observed_days'] = count - len(missing)
            window['missing_days'] = [day.isoformat() for day in missing[:35]]
            window['missing_days_count'] = len(missing)
        metadata[f'requested_{phase}_obt_window'] = window
    return metadata, reference
