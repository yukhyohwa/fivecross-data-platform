"""Read project explanations and published validation deliverables."""
import json
from pathlib import Path
import re

from .core import Error, blocked, safe_bytes, safe_path

MAX_WORKBOOK_BYTES = 16 * 1024 * 1024
MARKET_VERSIONS = {'cn', 'tc', 'tw', 'kr', 'jp', 'sg', 'sea', 'gl', 'global', 'overseas'}
DATED_DELIVERABLES = ('acceptance.md', 'tracking_review.xlsx')


def documents(source):
    root = Path(source['root'])
    for folder, game in source['games'].items():
        prefix = Path('game') / folder
        project = safe_path(root, prefix, False)
        if not project.is_dir():
            continue
        readme = prefix / 'README.md'
        if safe_path(root, readme, False).is_file():
            yield dict(path=readme.as_posix(), game=game, artifact='project-readme', version='unversioned')

        profiles = {'': {}}
        for path in sorted((project / 'config').glob('*.json')):
            if not blocked(path.name):
                profiles[path.stem] = json.loads(safe_bytes(root, prefix / 'config' / path.name))
        outputs = prefix / 'outputs'
        output_root = safe_path(root, outputs, False)
        for version in sorted(MARKET_VERSIONS):
            if (output_root / version).is_dir():
                profiles.setdefault(version, {})
        for version, profile in profiles.items():
            output = outputs / version
            directory = safe_path(root, output, False)
            candidates = list(directory.glob('*'))
            for child in candidates.copy():
                if child.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}', child.name):
                    dated = safe_path(root, output / child.name, False)
                    candidates.extend(dated / name for name in DATED_DELIVERABLES)
            for path in sorted(candidates):
                if (path.suffix.lower() not in ('.md', '.xlsx') or blocked(path.name)
                        or path.name.startswith('~$') or not path.is_file()):
                    continue
                relative = output / path.relative_to(directory)
                safe_path(root, relative)
                sheets = profile.get('sheets', {})
                yield dict(path=relative.as_posix(), game=game, artifact='validation-output',
                           version=version or 'unversioned',
                           sheets=[sheets[key] for key in ('events','common') if sheets.get(key)])


def workbook_bytes(root, relative):
    path = safe_path(root, relative)
    if path.stat().st_size > MAX_WORKBOOK_BYTES:
        raise Error('埋点工作簿超过 16 MiB 上限', 409)
    with path.open('rb') as stream:
        raw = stream.read(MAX_WORKBOOK_BYTES + 1)
    if len(raw) > MAX_WORKBOOK_BYTES:
        raise Error('埋点工作簿超过 16 MiB 上限', 409)
    return raw


def workbook_preview(path, selected):
    from .excel import open_excel

    with open_excel(path) as book:
        visible = [sheet.title for sheet in book.worksheets if sheet.sheet_state == 'visible']
        preview_sheets = [name for name in selected if name in visible] or visible[:2]
        sections = ['工作表：' + '、'.join(visible), '以下预览所列工作表的前 12 行。']
        for name in preview_sheets:
            rows = book[name].iter_rows(max_row=12, max_col=14, values_only=True)
            lines = ['\t'.join(' '.join(str(cell).split())[:180] if cell is not None else ''
                               for cell in row).rstrip() for row in rows]
            sections.extend([f'## {name}', '\n'.join(line for line in lines if line)])
    return '\n\n'.join(sections), visible
