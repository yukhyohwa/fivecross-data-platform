"""Explicit business route / provider identity contract, independent of defaults."""
import json
import re
from .core import Error

FIELDS = ('game', 'version', 'source', 'region')

def mappings(root):
    path = root / 'config.json'
    return json.loads(path.read_text(encoding='utf-8')).get('provider_routes', [])

def resolve(root, route):
    matches = [r for r in mappings(root) if all(r.get(k) == route.get(k) for k in FIELDS)]
    if len(matches) > 1:
        raise Error('Ambiguous provider route mapping', 409)
    return matches[0] if matches else None

def validate_identity(root, route):
    mapped = resolve(root, route)
    if mapped and str(route.get('project')) != str(mapped['project']):
        raise Error('Provider project differs from the registered game/version route', 409)
    if route.get('auto') and route.get('source') != 'local' and not mapped:
        raise Error('No verified provider mapping for this game/version/source/region', 409)
    return mapped

def validate_tables(sql, route, mapping=None):
    """Inspect parsed physical tables: comments and literals cannot satisfy a route."""
    if route.get('source') in ('odps','hologres') and (mapping or {}).get('product_schema'):
        import sqlglot
        from sqlglot import exp
        tree = sqlglot.parse_one(sql, read='hive' if route['source']=='odps' else 'postgres')
        product = mapping['product_schema']
        product_schemas = {table.db.lower() for table in tree.find_all(exp.Table)
                           if re.fullmatch(r'g\d{8}', table.db, re.I)}
        if product_schemas - {product}:
            raise Error('SQL 引用了其他游戏的阿里云产品表', 422)
        if route.get('auto') and route.get('category') in ('kpi','payment','event') and product not in product_schemas:
            raise Error(f'业务查询需要已验证的阿里云产品表 {product}', 422)
        return
    if route.get('source') != 'thinkingdata':
        return
    import sqlglot
    from sqlglot import exp
    expected = (mapping or {}).get('event_project')
    if expected is None and route.get('game') == 'jump_assemble' and route.get('version') == 'cn':
        expected = '4'  # event identity only, never an assumption about a provider UI route
    if expected is None:
        return
    tree = sqlglot.parse_one(sql, read='trino')
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    event_seen=False
    for table in tree.find_all(exp.Table):
        if not table.db and table.name.lower() in ctes:
            continue
        match = re.fullmatch(r'(?:v_event_|v_user_|user_result_cluster_)(\d+)', table.name, re.I)
        dim = re.match(r'dim_(\d+)_', table.name, re.I)
        identity = (match or dim)
        if identity and identity.group(1) != str(expected):
            raise Error('SQL physical table violates the registered project/version route', 422)
        if re.fullmatch(r'v_event_'+re.escape(str(expected)),table.name,re.I):event_seen=True
    if route.get('auto') and route.get('category') in ('payment','kpi','event') and not event_seen:
        raise Error('Business query has no physical event-table evidence; constant historical answers cannot be executed',422)
