"""Render the configured weekly report calendar as project knowledge."""
from datetime import date

import yaml

from .core import Error


COLUMNS = (
    ('event_name', '活动'),
    ('start_date', '开始日期'),
    ('end_date', '结束日期'),
    ('event_type', '活动类型'),
    ('card_grade', '卡牌级别'),
    ('times', '期次'),
    ('gacha_id', '卡池 ID'),
    ('item_id', '活动道具 ID'),
    ('card_id', '角色 ID'),
    ('source_manga', '原作'),
    ('role_return', '角色返还'),
    ('participation_sql', '参与口径'),
    ('description', '备注'),
)
CONTEXT_FIELDS = {'event_name','start_date','end_date','event_type','card_grade','times',
                  'gacha_id','item_id','card_id','participation_sql'}


def render(raw, settings):
    try:
        config = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise Error('活动日程表的 YAML 无法解析',422) from exc
    events = config.get('events') if isinstance(config,dict) else None
    if not isinstance(events,list):
        raise Error('活动日程表需要 events 列表',422)

    rows = []
    notes = []
    for number, event in enumerate(events,1):
        try:
            if not isinstance(event,dict) or not str(event.get('event_name') or '').strip():
                raise ValueError
            start = date.fromisoformat(str(event['start_date']))
            end = date.fromisoformat(str(event['end_date']))
            if end < start:
                raise ValueError
        except (KeyError, ValueError) as exc:
            raise Error(f'活动日程表第 {number} 条缺少活动名称或有效的起止日期',422) from exc
        values = dict(event, start_date=start.isoformat(), end_date=end.isoformat())
        form = event.get('activity_form') or 'gacha'
        id_field = {'gacha':'gacha_id','other':'item_id'}.get(form)
        if id_field and values.get(id_field) is None:
            values[id_field] = event.get('activity_id')
        values['participation_sql'] = values.get('participation_sql') or ('active_gacha' if form=='gacha' else '')
        values['role_return'] = values.get('role_return') or '无'

        row = [str(values[key]) if values.get(key) is not None else '' for key,_ in COLUMNS]
        note = ' · '.join(f'{label} {value}' for (key,label),value in zip(COLUMNS,row) if key in CONTEXT_FIELDS and value)
        rows.append(row)
        notes.append((start,note))

    rows.sort(key=lambda row:row[1],reverse=True)
    notes.sort(key=lambda note:note[0],reverse=True)
    timezone = (config.get('project') or {}).get('timezone','')
    intro = f"周报配置日程 · 项目 {settings['provider_project']} · {settings['version']}"
    if timezone:
        intro += ' · '+str(timezone)
    text = '\n\n'.join([f"# {settings['title']}",intro,*(note for _,note in notes)])
    return text, {'columns':[label for _,label in COLUMNS],'rows':rows}
