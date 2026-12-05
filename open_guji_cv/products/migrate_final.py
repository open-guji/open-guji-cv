"""收尾步产物原地改名迁移：`seed_admit/` → `char_decide/`（CV4 P3a-1，2026-11-28；命令 `guji-cv decide migrate-name`）。

给各册**不重跑**用：改名那一版发出后，旧产物用本命令原地改名，close-check、看板、冻结比对不报坏账。纪律：

- **只改名不删**：目录 `os.rename`；每页 JSON 只把顶层键 `seed_admit` 换成 `char_decide`（内层数据逐字不动，迁移时核对
  解析后相等）；`_prev/` 里上一代同样处理；原 `_manifest.jsonl` 留一份 `_manifest.jsonl.pre-rename`；
- **指纹按新名换算**：manifest 每条的 `sha256` 换成新文件的 sha，`fingerprint`／`self_hash`／`params_hash`／`upstream` 由调用方给的
  `convert(step_id, key, entry)` 算（命令行默认用引擎对新名 Step 重算，只有「上游与参数都没变」的页才换，别的页保持原样、照常过期）；
  下游各步 manifest 里 `upstream` 的 `seed_admit` 键也一起换名换 sha；
- **留 sha 清单存档**：`<产物根>/<册>/_migrate_char_decide.json`，记迁移前后每个文件的 sha256（页、`_prev` 页、manifest）与核对结果；
- **新旧目录并存（`char_decide/` 里已有页，12-05 起不再拒绝，改逐页合并）**：老册没迁就在改名版 cv 上局部重跑几页，新页落 `char_decide/`、
  其余仍在 `seed_admit/`。合并规矩：同一页两边都有 → **新目录的为准**（它是新跑的）；只有旧目录有的页 → 迁入新目录（改顶层键、
  manifest 条目与 `_prev/` 一并搬、指纹按 `convert` 换算，同上）；旧目录剩下的（被新页覆盖的旧页、旧 manifest 等）整体挪到
  `<册>/_seed_admit_pre_merge/` 留档（迁入页的旧页也在里面），不删。下游 manifest 只改**迁入页**的 `upstream`（被新页覆盖的页，下游当初是照旧页算的，
  保持原样、照常过期，不能因为改名把它们说成新鲜）。同一件事重复做是空操作；中途断了再跑接着做；
- 已经迁完 → 空操作。

本模块不在任何 Step 的 `code_deps` 里。
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

from ..core.decide_names import LEGACY_ADMIT_STEP, NEW_ADMIT_STEP
from .manifest import Manifest, ManifestEntry
from .store import sha256_bytes, sha256_file

ARCHIVE_NAME = "_migrate_char_decide.json"
PRE_MANIFEST = "_manifest.jsonl.pre-rename"
MERGE_ARCHIVE_DIR = "_seed_admit_pre_merge"

#: `convert(step_id, key, entry) -> {字段: 新值}`：算这一条 manifest 换名后该有的 fingerprint／self_hash／params_hash／upstream。
#: 返回空 dict ＝ 这条只换 sha／upstream 键名，指纹不动。
Convert = Callable[[str, str, ManifestEntry], dict]


def _dumps(payload: dict) -> bytes:
    """同 `ProductStore.write` 的确定性序列化。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _inventory(step_dir: Path) -> dict[str, str]:
    inv: dict[str, str] = {}
    for p in sorted(step_dir.glob("p*.json")):
        inv[p.name] = sha256_file(p)
    prev = step_dir / "_prev"
    if prev.is_dir():
        for p in sorted(prev.glob("p*.json")):
            inv[f"_prev/{p.name}"] = sha256_file(p)
    m = step_dir / "_manifest.jsonl"
    if m.exists():
        inv["_manifest.jsonl"] = sha256_file(m)
    return inv


def _rename_page(path: Path) -> tuple[bool, bool]:
    """改一个页 JSON 的顶层键。返回 (改了, 迁移前就是确定性序列化)。已是新键 → (False, True)。"""
    raw = path.read_bytes()
    doc = json.loads(raw.decode("utf-8"))
    if NEW_ADMIT_STEP in doc and LEGACY_ADMIT_STEP not in doc:
        return False, True
    if LEGACY_ADMIT_STEP not in doc or NEW_ADMIT_STEP in doc:
        raise ValueError(f"{path}：顶层键不是 {LEGACY_ADMIT_STEP}（{sorted(doc)}），不迁")
    new = {(NEW_ADMIT_STEP if k == LEGACY_ADMIT_STEP else k): v for k, v in doc.items()}
    if json.loads(_dumps(new).decode("utf-8"))[NEW_ADMIT_STEP] != doc[LEGACY_ADMIT_STEP]:
        raise ValueError(f"{path}：改键后内层数据对不上，停")
    canonical = _dumps(doc) == raw
    tmp = path.with_suffix(".json.tmp")
    tmp.write_bytes(_dumps(new))
    tmp.replace(path)
    return True, canonical


def plan(root: str | Path, book: str) -> dict:
    """迁移前的状态：`state` = nothing（没有 seed_admit/）｜ready｜mixed（两个目录并存且都有页，合并迁；附 new_pages／old_only／overlap 页数）｜
    done（只有 char_decide/）。"""
    base = Path(root) / book
    old, new = base / LEGACY_ADMIT_STEP, base / NEW_ADMIT_STEP
    has_old, has_new = old.is_dir(), new.is_dir()
    if has_old and has_new and any(new.glob("p*.json")) and any(old.glob("p*.json")):
        state = "mixed"
    elif has_old and any(old.glob("p*.json")):
        state = "ready"
    elif has_new:
        state = "done"
    else:
        state = "nothing"
    out = {"book": book, "state": state, "pages": len(list(old.glob("p*.json"))) if has_old else 0}
    if state == "mixed":
        nk, ok = {f.stem for f in new.glob("p*.json")}, {f.stem for f in old.glob("p*.json")}
        out.update(new_pages=len(nk), old_only=len(ok - nk), overlap=len(ok & nk))
    if has_old:
        out["sha_before"] = _inventory(old)
    downstream = []
    if base.is_dir():
        for d in sorted(p for p in base.iterdir() if p.is_dir() and p.name not in (LEGACY_ADMIT_STEP, NEW_ADMIT_STEP, MERGE_ARCHIVE_DIR)):
            m = d / "_manifest.jsonl"
            if m.exists() and any(LEGACY_ADMIT_STEP in (e.upstream or {}) for e in Manifest(m).all().values()):
                downstream.append(d.name)
    out["downstream"] = downstream
    return out


def migrate(root: str | Path, book: str, convert: Convert | None = None, dry_run: bool = False,
            now: Callable[[], float] = time.time) -> dict:
    """做迁移，返回报告（同时落 `ARCHIVE_NAME`；`dry_run` 只返回计划、什么都不动）。"""
    base = Path(root) / book
    p = plan(root, book)
    if p["state"] == "mixed" and not dry_run:
        return _merge(base, book, p, convert, now)
    if p["state"] != "ready" or dry_run:
        return p
    old, new = base / LEGACY_ADMIT_STEP, base / NEW_ADMIT_STEP
    before = p["sha_before"]
    if new.is_dir():                                  # 只剩空壳（没有页）：让位
        for f in new.iterdir():
            raise RuntimeError(f"{new} 非空（{f.name}），不迁")
        new.rmdir()
    os.rename(old, new)
    pages_changed = 0
    non_canonical = []
    for pg in sorted([*new.glob("p*.json"), *((new / "_prev").glob("p*.json") if (new / "_prev").is_dir() else [])]):
        changed, canon = _rename_page(pg)
        pages_changed += changed
        if not canon:
            non_canonical.append(str(pg.relative_to(new)))
    page_sha = {p_.name: sha256_file(p_) for p_ in new.glob("p*.json")}
    n_conv = _migrate_manifest(new, base, book, convert, page_sha)
    n_down = {}
    for d in p["downstream"]:
        n_down[d] = _migrate_downstream(base / d, convert, page_sha)
    after = _inventory(new)
    report = {"book": book, "state": "migrated", "ts": now(), "pages": p["pages"], "pages_changed": pages_changed,
              "fingerprint_converted": n_conv, "downstream": n_down, "non_canonical_pages": non_canonical,
              "sha_before": before, "sha_after": after}
    (base / ARCHIVE_NAME).write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return report


def _apply(entry: ManifestEntry, sha: str | None, upstream_rename: bool, fields: dict) -> ManifestEntry:
    d = asdict(entry)
    if sha is not None:
        d["sha256"] = sha
    if upstream_rename:
        d["upstream"] = {(NEW_ADMIT_STEP if k == LEGACY_ADMIT_STEP else k): v for k, v in (entry.upstream or {}).items()}
    d.update({k: v for k, v in fields.items() if k in ManifestEntry.__dataclass_fields__})
    return ManifestEntry(**d)


def _migrate_manifest(new_dir: Path, base: Path, book: str, convert: Convert | None, page_sha: dict[str, str]) -> int:
    path = new_dir / "_manifest.jsonl"
    if not path.exists():
        return 0
    (new_dir / PRE_MANIFEST).write_bytes(path.read_bytes())
    entries = Manifest(path).all()
    n = 0
    out = Manifest(path)
    for key, e in entries.items():
        fields = convert(NEW_ADMIT_STEP, key, e) if convert else {}
        n += bool(fields)
        # 新页 sha 取实际文件；没产物文件的条目（failed／skipped）sha256 本来就是 None，保持
        sha = page_sha.get(f"{key}.json") if e.sha256 else None
        out.put(_apply(e, sha, True, fields))
    out.compact()
    return n


def _migrate_downstream(step_dir: Path, convert: Convert | None, page_sha: dict[str, str], only: set[str] | None = None) -> int:
    """下游某步的 manifest：`upstream` 里的 `seed_admit` 键换名、值换成新页 sha；指纹同样交给 convert。
    `only`：只动这些页键（合并迁移时只动迁入页）；None＝全部。"""
    m = Manifest(step_dir / "_manifest.jsonl")
    n = 0
    for key, e in m.all().items():
        if LEGACY_ADMIT_STEP not in (e.upstream or {}) or (only is not None and key not in only):
            continue
        fields = convert(step_dir.name, key, e) if convert else {}
        ent = _apply(e, None, True, fields)
        up = dict(ent.upstream)
        sha = page_sha.get(f"{key}.json")
        if sha:
            up[NEW_ADMIT_STEP] = sha
        ent.upstream = up
        m.put(ent)
        n += 1
    m.compact()
    return n


def _renamed_bytes(path: Path) -> bytes:
    """旧页 JSON → 改顶层键后的确定性序列化字节（内层核对相等）；已是新键原样重序列化。"""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if NEW_ADMIT_STEP in doc and LEGACY_ADMIT_STEP not in doc:
        return _dumps(doc)
    if LEGACY_ADMIT_STEP not in doc or NEW_ADMIT_STEP in doc:
        raise ValueError(f"{path}：顶层键不是 {LEGACY_ADMIT_STEP}（{sorted(doc)}），不迁")
    new = {(NEW_ADMIT_STEP if k == LEGACY_ADMIT_STEP else k): v for k, v in doc.items()}
    data = _dumps(new)
    if json.loads(data.decode("utf-8"))[NEW_ADMIT_STEP] != doc[LEGACY_ADMIT_STEP]:
        raise ValueError(f"{path}：改键后内层数据对不上，停")
    return data


def _merge(base: Path, book: str, p: dict, convert: Convert | None, now: Callable[[], float]) -> dict:
    """新旧目录并存的逐页合并（见模块头）。顺序：先写 manifest 条目、再落页文件，每页如此；全部迁完才挪走旧目录残余，
    所以中途断了再跑，剩下的旧独有页接着迁。"""
    old, new = base / LEGACY_ADMIT_STEP, base / NEW_ADMIT_STEP
    new_keys = {f.stem for f in new.glob("p*.json")}
    old_keys = {f.stem for f in old.glob("p*.json")}
    only_old, overlap = sorted(old_keys - new_keys), sorted(old_keys & new_keys)
    before = {"seed_admit": _inventory(old), "char_decide": _inventory(new)}
    mpath = new / "_manifest.jsonl"
    if mpath.exists() and not (new / PRE_MANIFEST).exists():
        (new / PRE_MANIFEST).write_bytes(mpath.read_bytes())
    old_m = Manifest(old / "_manifest.jsonl").all() if (old / "_manifest.jsonl").exists() else {}
    out = Manifest(mpath)
    moved_sha: dict[str, str] = {}
    non_canonical: list[str] = []
    n_conv = 0
    for key in only_old:
        src = old / f"{key}.json"
        data = _renamed_bytes(src)
        if _dumps(json.loads(src.read_text(encoding="utf-8"))) != src.read_bytes():
            non_canonical.append(f"{key}.json")
        sha = sha256_bytes(data)
        e = old_m.get(key)
        if e is not None:
            fields = convert(NEW_ADMIT_STEP, key, e) if convert else {}
            n_conv += bool(fields)
            out.put(_apply(e, sha if e.sha256 else None, True, fields))
        dst = new / f"{key}.json"
        tmp = dst.with_suffix(".json.tmp")
        tmp.write_bytes(data)
        tmp.replace(dst)
        moved_sha[key] = sha
        prev_src, prev_dst = old / "_prev" / f"{key}.json", new / "_prev" / f"{key}.json"
        if prev_src.exists() and not prev_dst.exists():
            prev_dst.parent.mkdir(exist_ok=True)
            prev_dst.write_bytes(_renamed_bytes(prev_src))
        # 旧页留在 old/ 里，最后整目录挪去档案，不删；中途断了再跑，这几页会被当成「两边都有」（内容一致，新的为准）
    out.compact()
    n_down = {}
    kept_stale = {}
    for d in p["downstream"]:
        n_down[d] = _migrate_downstream(base / d, convert, {f"{k}.json": v for k, v in moved_sha.items()}, only=set(moved_sha))
        kept_stale[d] = sum(1 for k, e in Manifest(base / d / "_manifest.jsonl").all().items() if LEGACY_ADMIT_STEP in (e.upstream or {}))
    arch_dir = base / MERGE_ARCHIVE_DIR
    ts = int(now())
    if arch_dir.exists():
        arch_dir = base / f"{MERGE_ARCHIVE_DIR}.{ts}"
    os.rename(old, arch_dir)
    report = {"book": book, "state": "merged", "ts": now(), "pages": p["pages"], "new_pages": len(new_keys), "moved_in": len(only_old),
              "overlap_new_wins": overlap, "pages_changed": len(only_old), "fingerprint_converted": n_conv, "downstream": n_down,
              "downstream_legacy_upstream_kept": kept_stale, "non_canonical_pages": non_canonical, "old_dir_archived_to": arch_dir.name,
              "sha_before": before, "sha_after": _inventory(new)}
    ap = base / ARCHIVE_NAME
    if ap.exists():
        ap = base / f"_migrate_char_decide.{ts}.json"
    ap.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return report
