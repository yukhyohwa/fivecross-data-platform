"""Reviewable SQL and methodology extracted from completed runs."""
from pathlib import Path
import uuid

from .core import Error, digest, now, safe_bytes

DIALECTS = {'thinkingdata': 'trino', 'odps': 'maxcompute', 'hologres': 'hologres', 'local': 'duckdb'}
PARSE_DIALECTS = {**DIALECTS, 'odps': 'hive', 'hologres': 'postgres'}
TRIAL_ROUTE_FIELDS = ('source','region','project','game','version','category','asset_id','worksheet','sqlite_table')


def sql_trial(store, review_id):
    item=store.record(review_id,'promotion')
    if item.get('curation')!='sql' or item['state']!='approved':
        raise Error('只有审核通过的 SQL 才能通过知识库试跑。',409)
    source_run=store.record(item['executed_run_id'],'run')
    entry,raw=store.promotion_files(item)[0]
    route={key:source_run.get(key) or '' for key in TRIAL_ROUTE_FIELDS}
    return dict(review_id=review_id,title=item['title'],revision=item.get('revision',1),route=route,
                sql=raw.decode('utf-8-sig'),sha256=entry['sha256'])


def _run_pair(queries, run_id):
    original = queries.get(run_id)
    if original['state'] != 'completed':
        raise Error('请选择一条已完成的查询记录', 409)
    executed, _ = queries.result(original.get('query_run_id') or run_id)
    return original, executed


def _sql_evidence(sql, source):
    """Describe query structure without copying filter values or result rows."""
    if not sql or source not in PARSE_DIALECTS:
        return {}
    from sqlglot import exp, parse_one
    from sqlglot.errors import SqlglotError

    try:
        tree = parse_one(sql, read=PARSE_DIALECTS[source])
    except SqlglotError:
        return {}
    aliases = {expression.alias_or_name.casefold() for expression in tree.find_all(exp.CTE)}
    tables = ['.'.join(part.name for part in table.parts) for table in tree.find_all(exp.Table)
              if isinstance(table.this, exp.Identifier)
              and (table.db or table.name.casefold() not in aliases)]
    dimensions = []
    for group in tree.find_all(exp.Group):
        for field in group.expressions:
            projection = field
            if isinstance(field, exp.Literal) and field.is_int and isinstance(group.parent, exp.Select):
                position = int(field.this)
                if 1 <= position <= len(group.parent.expressions):
                    projection = group.parent.expressions[position - 1]
            dimensions.extend(column.name for column in projection.find_all(exp.Column))
    filters = [column.name for predicate in tree.find_all(exp.Where, exp.Having)
               for column in predicate.find_all(exp.Column)]
    join_fields = []
    for join in tree.find_all(exp.Join):
        if join.args.get('on') is not None:
            join_fields.extend(column.name for column in join.args['on'].find_all(exp.Column))
        join_fields.extend(field.name for field in join.args.get('using', []))
    aggregates = []
    for aggregate in tree.find_all(exp.AggFunc):
        function = aggregate.sql_name()
        if isinstance(aggregate.this, exp.Distinct):
            function += ' DISTINCT'
        fields = ', '.join(dict.fromkeys(column.name for column in aggregate.find_all(exp.Column)))
        aggregates.append(f'{function}({fields})' if fields else function)
    return {
        key: list(dict.fromkeys(values))[:12]
        for key, values in (
            ('tables', tables), ('dimensions', dimensions), ('filters', filters),
            ('join_fields', join_fields), ('aggregates', aggregates),
        ) if values
    }


def _method_text(question, scope, plan, evidence):
    syntax = (
        ('tables', '取数表'), ('columns', '结果列'), ('dimensions', '分组字段'),
        ('aggregates', '聚合与去重'), ('filters', '筛选字段'), ('join_fields', '关联字段'),
    )
    confirmed = [f'- {label}为 ' + '、'.join(f'`{value}`' for value in evidence[key])
                 for key, label in syntax if evidence.get(key)]
    if evidence.get('file'):
        sheet = f"的「{evidence['worksheet']}」工作表" if evidence.get('worksheet') else ''
        confirmed.insert(0, f"- 本地查询的输入来自「{evidence['file']}」{sheet}。")
    if evidence.get('targets'):
        confirmed.append('- 分别沿用各目标的数据源和版本口径，再按相同指标与日期粒度比较。')
        confirmed.extend('- ' + target for target in evidence['targets'])
    if plan.get('grain_identity'):
        confirmed.append('- 计划口径为 ' + plan['grain_identity'])
    if plan.get('currency') or plan.get('exclusions'):
        confirmed.append('- 币种与排除规则为 ' + '。'.join(str(plan[key]) for key in ('currency','exclusions') if plan.get(key)))
    analysis = evidence.get('analysis', {})
    steps = []
    if evidence.get('targets'):
        steps.append('逐个核对目标的取数状态与日期覆盖。比较时区分取数失败、缺数据和数值为零。')
    if evidence.get('dimensions'):
        dims = '、'.join(f'`{field}`' for field in evidence['dimensions'])
        steps.append(f'按 {dims} 核对分组粒度，抽查分组结果能否回溯到来源数据。')
    if analysis.get('composition'):
        steps.append('对齐分母与分组后，比较各组贡献及占比。')
    if analysis.get('declines'):
        steps.append('对齐比较窗口，结合绝对变化和变化率排查下滑。')
    if analysis.get('findings'):
        steps.append('回查发现对应的分组明细，核对样本覆盖和例外情况。')
    if not steps:
        steps.append('核对日期覆盖与结果粒度，再从汇总指标回查对应明细。')
    steps.insert(0, '复跑时按新问题重新设定统计窗口，确认来源版本和覆盖日期。')
    if plan.get('currency'):
        steps.append('涉及金额比较时，先确认各结果的币种与换算口径一致。')
    sections = [
        ('适用场景', question),
        ('数据范围', '\n'.join(piece for piece in (scope, f"来源查询的统计窗口为 {plan['date_window']}" if plan.get('date_window') else '') if piece)
         or '从来源查询核对游戏、版本与统计窗口。'),
        ('取数口径', '\n'.join(confirmed) or '核对来源查询中实际使用的表、字段及筛选规则。'),
        ('分析与复核步骤', '\n'.join(f'{index}. {step}' for index, step in enumerate(steps, 1))),
    ]
    if plan.get('caveats'):
        sections.append(('适用限制', plan['caveats']))
    return '\n\n'.join(f'## {heading}\n{value}' for heading, value in sections)


def draft(queries, run_id, kind):
    if kind not in ('sql', 'method'):
        raise Error('请选择 SQL 或分析方法')
    original, executed = _run_pair(queries, run_id)
    route = {key: executed.get(key, '') or '' for key in ('source', 'region', 'game', 'version', 'project')}
    if original.get('comparison_results'):
        route.update(source='mixed', game='', version='')
    data = executed.get('ai') or {}
    revisions = data.get('revisions') or []
    plan = revisions[0].get('plan', {}) if revisions else {}
    plan = {} if data.get('manually_edited') else {**plan, **(original.get('interpretation') or {})}
    title = original.get('title') or executed.get('title') or '查询经验'
    scope = ' / '.join(str(route[k]) for k in ('game', 'version', 'source', 'project') if route[k])
    evidence = _sql_evidence(executed.get('sql'), route['source'])
    evidence['columns'] = executed.get('columns', [])[:12]
    evidence['row_count'] = executed.get('row_count')
    provenance = executed.get('provenance') or {}
    if provenance.get('path'):
        evidence['file'] = Path(provenance['path']).name
        if executed.get('worksheet'):
            evidence['worksheet'] = executed['worksheet']
    validation = executed.get('validation') or {}
    if validation.get('result_sha256') == executed['sha256']:
        evidence['validation'] = validation.get('note','')
    if original.get('comparison_results'):
        evidence['targets'] = [' / '.join(str(child['route'][key]) for key in ('game','version','edition','source','project')
                                          if child['route'].get(key))
                               for child in original['comparison_results'] if child.get('status')=='completed']
        evidence['comparison_issues'] = (original.get('comparison_checks') or {}).get('issues', [])[:15]
    if kind == 'sql':
        if not executed.get('sql'):
            raise Error('这条记录没有单条执行 SQL。可从查询记录选择对应的子查询。', 409)
        text = executed['sql']
    else:
        question = original.get('question') or data.get('question') or title
        analysis = executed.get('analysis') or original.get('analysis') or {}
        if analysis:
            evidence['analysis'] = {key: analysis[key] for key in ('summary','caveats') if analysis.get(key)}
            evidence['analysis'].update({key: len(analysis.get(key) or []) for key in ('composition','declines','findings')})
        text = _method_text(question, scope, plan, evidence)
    return dict(kind=kind, title=title[:180], text=text, route=route, run_id=run_id,
                executed_run_id=executed['id'], result_sha256=executed['sha256'],
                date_window=plan.get('date_window',''), currency=plan.get('currency',''), evidence=evidence)


def _prepare(queries, run_id, request):
    from .ai import safe_text
    from .query import validate_sql
    from .routing import resolve, validate_tables

    store = queries.store
    kind = request.get('kind')
    staged = draft(queries, run_id, kind)
    _, executed = _run_pair(queries, run_id)
    title = safe_text(store.text_field(request, 'title'))
    if len(title) > 180 or '\n' in title or '\r' in title:
        raise Error('名称请填写一行，最多 180 字')
    route = staged['route']
    if kind == 'sql':
        text = safe_text(validate_sql(request.get('text'), route['source']))
        mapping = executed.get('provider_route') or resolve(store.root, route)
        validate_tables(text, executed, mapping)
        filename = 'query.sql'
        target = 'sql-library'
        change = text.strip() != executed['sql'].strip()
        candidate_evidence = _sql_evidence(text, route['source'])
    else:
        text = '# ' + title + '\n\n' + safe_text(store.text_field(request, 'text'))
        filename = 'method.md'
        target = 'cases'
        change = False
        candidate_evidence = {}
    raw = (text.rstrip()+'\n').encode('utf-8')
    if b'\0' in raw:
        raise Error('正文含无效字符')
    return staged, title, filename, raw, target, change, candidate_evidence


def preflight(queries, run_id, request):
    staged, _, _, _, _, change, candidate_evidence = _prepare(queries, run_id, request)
    return dict(kind=staged['kind'], sql_changed=change, evidence=candidate_evidence,
                result_sha256=staged['result_sha256'])


def stage(queries, run_id, request):
    store = queries.store
    kind = request.get('kind')
    staged, title, filename, raw, target, change, candidate_evidence = _prepare(queries, run_id, request)
    route = staged['route']
    checksum = digest(raw)
    quality = dict(game=route['game'] or '通用资料', version=route['version'] or '未指定版本',
                   engine=route['source'] or '见来源查询',
                   table='、'.join((candidate_evidence if kind=='sql' else staged['evidence']).get('tables',[])) or '见候选正文',
                   date=staged['date_window'] or '见来源查询的日期范围',
                   currency=staged['currency'] or '见候选指标口径', exclusions='见候选正文',
                   verification_evidence='来源查询 ' + run_id)
    with store.lock:
        store.record(run_id, 'run')
        store.record(staged['executed_run_id'], 'run')
        revision_of = request.get('revision_of')
        previous = None
        if revision_of is not None:
            previous = store.record(store.text_field(request,'revision_of'), 'promotion')
            if previous['state'] != 'rejected' or previous.get('curation') != kind or previous.get('run_id') != run_id:
                raise Error('只能从同一来源、同一类型的已退回记录重新提交。', 409)
            if previous['provenance'][0]['sha256'] == checksum and previous['title'] == title:
                raise Error('请根据退回意见修改名称或正文后再提交。', 409)
        for item in store.records('promotion'):
            if previous and item.get('revision_of') == previous['id']:
                if item['title'] == title and item['provenance'][0]['sha256'] == checksum:
                    return item
                raise Error('这份退回记录已有后续版本，请打开后续版本处理。',409)
            if (not previous and item.get('curation') == kind and item.get('run_id') == run_id
                    and item['state'] != 'rejected' and item.get('title') == title and item['provenance'][0]['sha256'] == checksum):
                return item
        candidate_id = uuid.uuid4().hex
        location = f'workspace/promotions/{candidate_id}/candidate'
        store.local(location).mkdir(parents=True)
        store.local(f'{location}/{filename}').write_bytes(raw)
        safe_bytes(store.root, f'{location}/{filename}')
        source = dict(file=filename, sha256=checksum, size=len(raw), source='run', source_path=run_id)
        lineage = dict(revision_of=previous['id'], revision=previous.get('revision',1)+1) if previous else dict(revision=1)
        return store.save('promotion', dict(id=candidate_id, title=title, target=target, state='draft',
                          quality=quality, asset_ids=[], candidate_path=location, provenance=[source],
                          created_at=now(), updated_at=now(), review_note='', exports=[], curation=kind,
                          route=route, run_id=run_id, executed_run_id=staged['executed_run_id'],
                          result_sha256=staged['result_sha256'], evidence=staged['evidence'],
                          candidate_evidence=candidate_evidence, sql_changed=change, **lineage))


def published(store):
    from .knowledge import _entry

    for item in store.records('promotion'):
        if not item.get('curation') or item['state'] != 'approved':
            continue
        try:
            source, raw = store.promotion_files(item)[0]
        except (Error, OSError):
            continue
        route = item['route']
        path = store.local(item['candidate_path']+'/'+source['file'])
        sql = item['curation'] == 'sql'
        yield _entry(
            'sql' if sql else 'cases', str(path), Path(item['candidate_path'], source['file']).as_posix(), raw,
            game=route['game'] or '__shared__', version=route['version'] or 'unversioned',
            data_source=route['source'], dialect=DIALECTS.get(route['source'], ''), title=item['title'],
            kind='reviewed-sql' if sql else 'reviewed-method', review_id=item['id'], run_id=item['run_id'],
            reviewed=True, knowledge_category='sql' if sql else 'cases', revision=item.get('revision',1),
            sql_changed=bool(item.get('sql_changed')),
        )
