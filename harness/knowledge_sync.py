"""Watch registered local knowledge inputs and refresh the working index."""
import hashlib
import json
import os
import threading
from pathlib import Path

from . import knowledge
from .core import Error, blocked, linked, now
from .tracking import documents

IGNORED_DIRECTORIES = {'output','outputs','data','artifacts','verification','backup','backups','results','tmp','temp'}
BACKUP_TYPES = {'.csv','.xlsx','.xls','.tsv','.parquet','.sqlite','.sqlite3','.db','.gz','.zip'}


def _files(root, matches, prune=()):
    if not root.is_dir() or linked(root):
        return
    for folder, directories, names in os.walk(root):
        directory = Path(folder)
        directories[:] = [name for name in directories
                          if name.lower() not in prune and not blocked(name) and not linked(directory/name)]
        for name in names:
            path = directory/name
            if not blocked(name) and matches(path) and not linked(path):
                yield path


def _signature(paths):
    stats = []
    for path in set(paths):
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        if path.is_file():
            stats.append((path.as_posix(), stat.st_size, stat.st_mtime_ns))
    return hashlib.sha256(json.dumps(sorted(stats),ensure_ascii=False).encode('utf-8')).hexdigest()


def fingerprints(store):
    config_path = store.root/'config.json'
    config = json.loads(config_path.read_text(encoding='utf-8')) if config_path.is_file() else {}
    registered = {source['id']:source for source in store.sources}
    local = [config_path, *store.root.glob('knowledge/games/*/*/*.md')]
    local.extend((knowledge.BASE/'fivecross-data-platform/knowledge/docs').glob('*.md'))
    groups = {source['id']:[] for source in store.sources if source.get('role') in
              ('sql-library','cases','backup','events','forecast-models','event-schedule')}

    for collection in config.get('knowledge_collections',[]):
        sid = collection.get('source')
        root = store.root / (registered[sid]['root'] if sid else collection['root'])
        inputs = groups.get(sid,local)
        inputs.extend(root/relative for relative in collection['documents'])
        if collection.get('discover_markdown'):
            inputs.extend(root.glob('*.md'))
    for schedule in config.get('event_schedules',[]):
        sid = schedule.get('source')
        root = store.root / (registered[sid]['root'] if sid else schedule['root'])
        groups.get(sid,local).append(root/schedule['path'])

    for sid, paths in groups.items():
        source = registered[sid]
        root = store.root/source['root']
        role = source['role']
        if role == 'sql-library':
            paths.extend((root/'README.md',root/'DATA_SOURCES.md'))
            paths.extend(_files(root/'games',lambda p:p.name in ('README.md','GAME_LOGIC_RULES.md') or p.suffix=='.sql',
                                IGNORED_DIRECTORIES))
        elif role == 'cases':
            paths.extend(_files(root,lambda p:p.name=='README.md' or p.suffix=='.sql',IGNORED_DIRECTORIES))
        elif role == 'backup':
            paths.extend((root/'README.md',root/'docs/BACKUP_RUNBOOK.md'))
            paths.extend(_files(root/'games',lambda p:p.suffix.lower() in BACKUP_TYPES))
        elif role == 'events' and source.get('games'):
            paths.extend(root/document['path'] for document in documents(source))
            for folder in source['games']:
                paths.extend((root/'game'/folder/'config').glob('*.json'))
    return {'local':_signature(local), **{sid:_signature(paths) for sid,paths in groups.items()}}


class KnowledgeSync:
    def __init__(self, store, interval=15):
        self.store, self.interval = store, interval
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.watched = None
        self.error = None
        self.phase = 'idle'
        self.last_checked_at = None
        self.published_revision = ''
        self.changes = {}
        self.manifest_path = store.local('.harness/knowledge/manifest.json')
        self.manifest = self._manifest()

    def _manifest(self):
        try:
            return json.loads(self.manifest_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def status(self):
        timestamp = self.manifest.get('built_at','')
        return dict(state=self.phase, error=self.error, built_at=timestamp, checked_at=self.last_checked_at,
                    revision=timestamp+'|'+self.published_revision, total=len(self.manifest.get('entries',[])),
                    changes=self.changes, interval_seconds=self.interval)

    def mark_reviewed(self):
        self.published_revision = now()

    def check(self, force=False):
        if not self.lock.acquire(blocking=force):
            return self.status()
        try:
            self.last_checked_at = now()
            signatures = fingerprints(self.store)
            previous = self.manifest.get('source_signature',{})
            if not force and previous==signatures:
                self.error, self.phase = None, 'idle'
                return self.status()
            if not force and self.manifest and self.watched != signatures:
                self.watched, self.phase = signatures, 'pending'
                return self.status()
            self.phase = 'syncing'
            changed = [source['id'] for source in self.store.sources
                       if force or (source['id'] in signatures and signatures[source['id']] != previous.get(source['id']))]
            if changed:
                self.store.scan(changed)
            old = self.manifest
            knowledge.build(self.store, source_signature=signatures)
            self.manifest = self._manifest()
            before = {(e['source'],e['layer'],e['game']):e['sha256'] for e in old.get('entries',[])}
            after = {(e['source'],e['layer'],e['game']):e['sha256'] for e in self.manifest['entries']}
            self.changes = dict(added=len(after.keys()-before.keys()),removed=len(before.keys()-after.keys()),
                                updated=sum(before[key]!=after[key] for key in before.keys() & after.keys()))
            self.phase, self.error, self.watched = 'idle', None, signatures
            return self.status()
        except Error as exc:
            self.phase,self.error = 'failed',str(exc)
            return self.status()
        except Exception:
            self.phase,self.error = 'failed','资料暂时无法读取或配置无效，保留上次成功的索引。'
            return self.status()
        finally:
            self.lock.release()

    def start(self):
        def loop():
            while not self.stop_event.is_set():
                self.check()
                self.stop_event.wait(self.interval)
        threading.Thread(target=loop,daemon=True,name='knowledge-sync').start()

    def stop(self):
        self.stop_event.set()
