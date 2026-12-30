"""Resolve explicit game and version combinations in the ordinary question flow."""
import re

from .core import Error
from .routing import mappings

SOURCE_NAMES = {
    'odps': r'maxcompute[r]?|\bodps\b|阿里云(?!\s*holo)',
    'hologres': r'hologres|\bholo\b',
    'thinkingdata': r'数数|數數|thinkingdata|trino',
    'local': r'本地|备份|備份|\blocal\b',
}
SCOPE_WORDS = re.compile(r'(?:所有|全部|全量|各个|各|全)\s*(?:线[上網]|线上|在营)?\s*(?:游戏|遊戲|项目|項目)')
MARKET_SCOPE = re.compile(r'(?:所有|全部|全量|各个|各個|各)[^，,。；;\n]{0,20}(?:相关|相關|游戏|遊戲|项目|項目)')
SEPARATORS = re.compile(r'[、，,；;\n]|以及|还有|與|和|及|跟|对比|比較|比较')
EDITIONS = {'cbt':r'\bcbt\b|内测|內測|封测|封測', 'obt':r'\bobt\b|公测|公測|正式服'}


def sources(text):
    return [source for source, pattern in SOURCE_NAMES.items() if re.search(pattern, text, re.I)]


def editions(text):
    return [edition for edition, pattern in EDITIONS.items() if re.search(pattern, text, re.I)]


def portfolio_scope(question, detected):
    return bool(SCOPE_WORDS.search(question) or (
        detected['version'] and not detected['game'] and MARKET_SCOPE.search(question)))


def followup_targets(prior, detected, question):
    """Resolve a short follow-up within the previous comparison scopes."""
    targets = (prior.get('route') or {}).get('targets') or []
    games, versions = set(detected['game']), set(detected['version'])
    if not targets or games - {target['game'] for target in targets}:
        return []
    if versions - {target['version'] for target in targets}:
        return []
    selected = [target for target in targets
                if (not games or target['game'] in games)
                and (not versions or target['version'] in versions)]
    retry = re.search(r'继续|繼續|重试|重試|重跑|补查|補查|失败|失敗|没成功|沒成功', question)
    if retry and not (games or versions):
        pending = [item['route'] for item in prior.get('comparison_results', [])
                   if item['status'] in ('failed','skipped','stopped','needs_clarification')]
        if pending:
            selected = [target for target in selected if any(
                all(target.get(key)==route.get(key) for key in ('game','version','edition','source','region','project'))
                for route in pending)]
    keys = ('game','version','edition','source','region','project','asset_id','worksheet','sqlite_table')
    return [{key: target[key] for key in keys if target.get(key) and (key!='project' or target.get('inferred'))}
            for target in selected]


def infer(retrieval, question, detected, request):
    """Use clause-local qualifiers before sharing a qualifier across named games."""
    explicit = request.get('targets')
    if explicit is not None:
        if not isinstance(explicit, list) or not explicit or len(explicit) > 32:
            raise Error('targets 需要提供 1 至 32 个游戏与版本组合')
        targets = []
        for item in explicit:
            if not isinstance(item, dict) or not isinstance(item.get('game'), str) or not isinstance(item.get('version'), str):
                raise Error('每个查询目标都需要游戏和版本')
            game = item['game']
            if game not in retrieval.projects() or not item['version'].strip():
                raise Error('查询目标包含未知游戏或空版本')
            target = {key: item[key] for key in ('game', 'version', 'edition', 'source', 'region', 'project', 'asset_id', 'worksheet', 'sqlite_table') if item.get(key)}
            if any(not isinstance(value, str) for value in target.values()) or target.get('source', '') not in ('', *SOURCE_NAMES):
                raise Error('查询目标需要有效的数据源及资料标识')
            if target not in targets:
                targets.append(target)
        return targets
    if request.get('game') and request.get('version'):
        return None
    if portfolio_scope(question,detected):
        engines = sources(question)
        route_source = engines[0] if len(engines) == 1 else None
        region = 'global' if re.search(r'海外|国际|global', question, re.I) else None
        return [
            {key: route[key] for key in ('game', 'version', 'source', 'region', 'project')}
            for route in mappings(retrieval.store.root)
            if (not route_source or route['source'] == route_source)
            and (not region or route['region'] == region)
            and (not detected['version'] or route['version'] in detected['version'])
        ]
    games, versions = detected['game'], detected['version']
    engines = sources(question)
    requested_editions = editions(question)
    if len(games) < 2 and len(versions) < 2 and len(engines) < 2 and len(requested_editions) < 2:
        return None
    if not games:
        return []
    clauses = [(retrieval.detect(part), sources(part), editions(part)) for part in SEPARATORS.split(question)]
    targets = []
    for game in games:
        matches = [(detected_part['version'], engines_part, editions_part)
                   for detected_part, engines_part, editions_part in clauses
                   if game in detected_part['game'] and (detected_part['version'] or engines_part or editions_part)]
        if len(games) == 1:
            assigned = {version for by_version, _, _ in matches for version in by_version}
            if assigned:
                matches += [([version], [], []) for version in versions if version not in assigned]
            if len(versions) == 1 and requested_editions:
                assigned_editions = {edition for _, _, releases in matches for edition in releases}
                matches += [(versions, [], [edition]) for edition in requested_editions if edition not in assigned_editions]
        if not matches:
            # One common version can qualify every named game. Multiple unpaired
            # qualifiers are shared only when every game is in the same clause.
            if len(games) > 1 and len(versions) > 1 and any(part['version'] for part, _, _ in clauses if part['game']):
                return []
            matches = [(versions, engines, requested_editions)]
        for by_version, by_source, by_edition in matches:
            if not by_version and not versions:
                return []
            if len(by_version or versions) > 1 and len(games) > 1 and len(matches) == 1 and not by_version:
                return []
            for version in by_version or versions:
                for source in by_source or engines or ['']:
                    for edition in by_edition or requested_editions or ['']:
                        target = dict(game=game, version=version)
                        if source:
                            target['source'] = source
                        if edition:
                            target['edition'] = edition
                        if target not in targets:
                            targets.append(target)
    return targets
