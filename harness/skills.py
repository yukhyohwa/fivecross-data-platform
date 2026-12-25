"""Project skills selected by the local user for SQL planning."""
import hashlib
import json
import re

from .core import Error

LIBRARY = '.agents/skills'
SELECTION = '.harness/config/skills.json'
ROOTS = (LIBRARY, '.cline/skills', '.clinerules/skills', '.claude/skills')
MAX_SKILL_BYTES = 32 * 1024
MAX_CONTEXT_BYTES = 48 * 1024
NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SECRET = re.compile(
    r'(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[\w-]{16,}|\bBearer [A-Za-z0-9._~+/-]{16,})'
)


def valid_name(name):
    return isinstance(name, str) and len(name) <= 64 and NAME.fullmatch(name) is not None


class SkillLibrary:
    def __init__(self, store):
        self.store = store

    def _catalog(self):
        items = {}
        for root in ROOTS:
            try:
                directory = self.store.local(root)
            except Error:
                continue
            if not directory.is_dir():
                continue
            for child in sorted(directory.iterdir()):
                if not valid_name(child.name) or child.name in items:
                    continue
                path = f'{root}/{child.name}/SKILL.md'
                try:
                    file = self.store.local(path)
                except Error:
                    continue
                if file.is_file():
                    items[child.name] = dict(id=child.name, path=path)
        return items

    def _selected(self):
        path = self.store.local(SELECTION)
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else []

    def list(self):
        return dict(items=list(self._catalog().values()), selected=self._selected())

    def _read(self, item):
        path = self.store.local(item['path'])
        with path.open('rb') as file:
            raw = file.read(MAX_SKILL_BYTES + 1)
        if len(raw) > MAX_SKILL_BYTES:
            raise Error(f"Skill {item['id']} exceeds 32 KiB")
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError as ex:
            raise Error(f"Skill {item['id']} must be UTF-8") from ex
        return dict(item, sha256=hashlib.sha256(raw).hexdigest(), text=text)

    def detail(self, name):
        item = self._catalog().get(name)
        if item is None:
            raise Error('Skill not found', 404)
        return self._read(item)

    def _context(self, selected):
        catalog = self._catalog()
        snapshots = []
        size = 0
        for name in selected:
            if name not in catalog:
                raise Error(f'Skill {name} is missing. Update the selection in AI 配置.', 409)
            snapshot = self._read(catalog[name])
            if SECRET.search(snapshot['text']):
                raise Error(f'Skill {name} contains credential-like text')
            size += len(snapshot['text'].encode('utf-8'))
            if size > MAX_CONTEXT_BYTES:
                raise Error('Selected Skills exceed 48 KiB. Select fewer Skills.')
            snapshots.append(snapshot)
        return snapshots

    def context(self, question='', skill_ids=None):
        if skill_ids is not None:
            if not isinstance(skill_ids,list) or not all(valid_name(name) for name in skill_ids):
                raise Error('请通过技能目录名称指定技能')
            selected = list(dict.fromkeys(skill_ids))
        else:
            named = [name for name in self._catalog()
                     if re.search(r'(?<![a-z0-9-])'+re.escape(name)+r'(?![a-z0-9-])',question,re.I)]
            selected = named or self._selected()
        return self._context(selected) if selected else []

    def select(self, selected):
        if not isinstance(selected, list) or not all(valid_name(name) for name in selected):
            raise Error('Select Skills by their directory names')
        selected = list(dict.fromkeys(selected))
        with self.store.lock:
            self._context(selected)
            path = self.store.local(SELECTION)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.store.local(SELECTION + '.tmp')
            temp.write_text(json.dumps(selected, ensure_ascii=False), encoding='utf-8')
            temp.replace(path)
            return self.list()

    def import_markdown(self, name, text):
        if not valid_name(name):
            raise Error('Skill name must use lowercase letters, numbers and hyphens')
        if not isinstance(text, str) or not text.strip() or '\0' in text:
            raise Error('A UTF-8 SKILL.md is required')
        try:
            content = text.encode('utf-8')
        except UnicodeEncodeError as ex:
            raise Error('A UTF-8 SKILL.md is required') from ex
        if len(content) > MAX_SKILL_BYTES:
            raise Error('SKILL.md exceeds 32 KiB')
        with self.store.lock:
            if name in self._catalog():
                raise Error('This Skill already exists', 409)
            target = self.store.local(f'{LIBRARY}/{name}/SKILL.md')
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open('xb') as file:
                    file.write(content)
            except FileExistsError as ex:
                raise Error('This Skill already exists', 409) from ex
            return self.list()
