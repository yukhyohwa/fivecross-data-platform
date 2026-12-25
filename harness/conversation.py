"""Current-query conversation and explicit calendar assumptions for NL queries."""
import calendar
import re
from datetime import datetime, timedelta, timezone

def calendar_context(question, today=None):
    today=today or datetime.now(timezone(timedelta(hours=8))).date()
    context=dict(current_date=today.isoformat(),timezone='Asia/Shanghai')
    months=set(int(x) for x in re.findall(r'(?<!\d)(1[0-2]|0?[1-9])\s*月',question))
    if len(months)==1 and not re.search(r'(?<!\d)(?:19|20)\d{2}(?!\d)|去年|前年|明年|今年|上年|下年',question):
        month=next(iter(months));year=today.year-(month>today.month)
        context['inferred_month']=dict(year=year,month=month,start=f'{year:04}-{month:02}-01',
            end=f'{year:04}-{month:02}-{calendar.monthrange(year,month)[1]:02}',
            basis='未注明年份的月份按最近一次不在未来的该月份；有明确年份或相对年份时以用户为准。',
            in_progress=year==today.year and month==today.month)
    return context

ANALYSIS_WORDS = ('构成', '占比', '份额', '结构', '下滑', '下降', '增长', '趋势', '对比', '同比', '环比', '为什么', '分析', '解读', '哪些', '明显')


def analysis_intent(question):
    """Analysis-type requests need interpretation of the result, not just rows."""
    return any(w in str(question) for w in ANALYSIS_WORDS)


def starts_new_request(question, detected):
    """A complete new scope supersedes the prior query unless it refers back to it."""
    return (
        len(detected['game']) == len(detected['version']) == 1
        and bool(detected['category'])
        and re.search(r'今[天日]|昨[天日]|[本这這上][周週]|本月|上月|最近|[过過]去|近\s*\d+|\d{1,2}\s*月|\d{4}-\d{2}-\d{2}',question) is not None
        and not re.search(r'继[续續]|繼續|接[着著]|沿用|上一?[轮輪次]|[刚剛]才|按原口径|上述',question)
    )


def pending_clarification(run):
    value=run.get('clarification')
    if isinstance(value,dict):return value.get('message','')
    if isinstance(value,str):return value
    error=run.get('error','')
    return error.removeprefix('AI clarification: ') if error.startswith('AI clarification: ') else ''

def dialogue_for_reply(prior, reply):
    dialogue=list(prior.get('dialogue') or [dict(role='user',content=prior['question'])])
    pending=pending_clarification(prior)
    if pending and (not dialogue or dialogue[-1]!=dict(role='assistant',content=pending)):
        dialogue.append(dict(role='assistant',content=pending))
    dialogue.append(dict(role='user',content=reply))
    return dialogue

def bounded_dialogue(dialogue):
    selected=[];remaining=12000
    for turn in reversed(dialogue[-16:]):
        text=turn.get('content','')
        if len(text)>remaining:break
        selected.append(dict(role=turn['role'],content=text));remaining-=len(text)
    return list(reversed(selected))
