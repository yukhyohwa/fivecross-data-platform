"""Copy SQL-library rule snapshots and record reproducible source versions."""
import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, encoding="utf-8"
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    return result.stdout.strip()


def main():
    skill = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=skill.parents[2] / "fivecross-sql-lib")
    parser.add_argument("--check", action="store_true", help="Check for drift without writing")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    target = skill / "references" / "sql-lib"
    manifest_path = skill / "references" / "rules-manifest.json"
    previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    old = {item["path"]: item for item in previous.get("files", [])}
    paths = sorted(p for p in source.rglob("*") if p.is_file() and p.name.lower() == "game_logic_rules.md" and ".git" not in p.parts)
    if not paths:
        raise RuntimeError("No GAME_LOGIC_RULES.md files found")
    paths = [source / "README.md", source / "DATA_SOURCES.md", *paths]
    entries, drift, conflicts = [], [], []
    tz = timezone(timedelta(hours=8))
    for path in paths:
        relative = path.relative_to(source).as_posix()
        snapshot = target / relative
        file_hash = digest(path)
        snapshot_hash = digest(snapshot) if snapshot.exists() else None
        if snapshot_hash != file_hash:
            drift.append(relative)
        if snapshot_hash is not None and snapshot_hash != file_hash and snapshot_hash != old.get(relative, {}).get("sha256"):
            conflicts.append(relative)
        last_commit = git(source, "log", "-1", "--format=%H|%cI", "--", relative)
        commit, _, commit_time = last_commit.partition("|")
        entries.append({
            "path": relative,
            "sha256": file_hash,
            "source_modified_at": datetime.fromtimestamp(path.stat().st_mtime, tz).isoformat(timespec="seconds"),
            "source_last_commit": commit or None,
            "source_last_commit_at": commit_time or None,
            "source_has_uncommitted_changes": bool(git(source, "status", "--porcelain", "--", relative)),
        })
    current_paths = {item["path"] for item in entries}
    removed = sorted(set(old) - current_paths)
    if args.check:
        print(json.dumps({"up_to_date": not drift and not removed, "changed_or_missing": drift, "removed_in_source": removed, "local_conflicts": conflicts}, ensure_ascii=False, indent=2))
        return 1 if drift or removed else 0
    if conflicts:
        raise RuntimeError("Snapshot locally edited; reconcile before sync: " + ", ".join(conflicts))
    for path in paths:
        snapshot = target / path.relative_to(source)
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_bytes(path.read_bytes())
    synced_at = datetime.now(tz).isoformat(timespec="seconds")
    combined = "\n".join(f"{item['path']}:{item['sha256']}" for item in entries)
    version = hashlib.sha256(combined.encode("utf-8")).hexdigest()[:12]
    manifest = {
        "schema_version": 1, "synced_at": synced_at, "timezone": "Asia/Shanghai",
        "snapshot_version": version, "source_root": str(source),
        "source_git_head": git(source, "rev-parse", "HEAD"),
        "rule_count": len(paths) - 2, "files": entries,
        "retained_obsolete_paths": sorted(set(previous.get("retained_obsolete_paths", []) + removed) - current_paths),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 游戏规则快照索引", "", f"同步时间：{synced_at}（北京时间）。", "",
             f"内容版本：`{version}`；源仓库 HEAD：`{manifest['source_git_head']}`。", "",
             f"来源：`{source}`。共 {manifest['rule_count']} 份规则，另附 README 与数据源对照表。", "",
             "这是原文件的逐字节副本，不是单独注册的 Skill。版本及时间记录在本索引和 rules-manifest.json，原文件内容保持不变。", "",
             "| 文档 | 源文件修改时间（北京时间） | 最近 Git 提交 | 未提交修改 | SHA-256 前12位 |",
             "|---|---|---|---|---|"]
    for item in entries:
        name = item["path"]
        commit = (item["source_last_commit"] or "未提交")[:12]
        dirty = "有" if item["source_has_uncommitted_changes"] else "无"
        lines.append(f"| [{name}](sql-lib/{name}) | {item['source_modified_at']} | `{commit}` | {dirty} | `{item['sha256'][:12]}` |")
    lines += ["", "更新原件后运行：", "", "```powershell",
              r"cd C:\Users\5xgames\Desktop\github\thinkingdata-cli",
              r"python .\skills\fivecross-data-routing\scripts\sync_game_rules.py --check",
              r"python .\skills\fivecross-data-routing\scripts\sync_game_rules.py", "```", "",
              "源仓库仍是维护入口；不要直接编辑快照。--check 只检查内容，存在新增、修改或删除时返回退出码 1。同步会保护手工修改过的副本；源文件删除时保留旧副本并在清单标记为过期，不再列入当前索引。", "",
              "只复制规则与两个入口文档，未复制 SQL、维表或其他附件。文档中的这类链接请到源仓库相同相对路径读取。"]
    (skill / "references" / "rules-index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Synced {len(paths) - 2} rule files + 2 entry documents; version={version}; time={synced_at}")
    if manifest["retained_obsolete_paths"]:
        print("Retained obsolete copies: " + ", ".join(manifest["retained_obsolete_paths"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
