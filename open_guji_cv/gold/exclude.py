"""金标排除登记（`<dataset>/gold-exclude/*.tsv`）：登记在册的格，评测／训练／考题一律不用（2026-12-25，CV4）。

登记格式（制表符分隔，`#` 开头是注释）：
- 头部注释里写一行 `# ws: <工作区 id>`（整个文件都是这本书）；或者文件里加一列 `ws`，逐行写。
- 列：册、u（身份账号）、库刻例号（只作对照，没有 u 时用它的格号兜底）、字、处理。
- u 写不成数字的行（`?`）只靠刻例号兜底，刻例号写成「（不在库）…」的行不参与匹配。

匹配键：（ws，册，u）；条目没有 u 时退到（ws，册，格号）。条目里的书写法有两种：`anchor.ws`＋`anchor.book`＝册（decide-bench 小型／shiji-multi），
`anchor.book`＝ws＋`anchor.vol`＝册（human-rulings）。以后别的书登记照同一格式放进目录，所有走本模块的读取自动生效；
加回时把行从登记表里删掉。
"""
from __future__ import annotations

import csv
import re
from pathlib import Path


def find_root(path) -> Path | None:
    """从分片文件／目录往上找含 `gold-exclude/` 的目录（dataset 仓根）；分片被拷到工作目录（heldout 等）时读环境变量 `GUJI_DATASET_ROOT`。"""
    import os
    env = os.environ.get("GUJI_DATASET_ROOT")
    if env and (Path(env) / "gold-exclude").is_dir() and not any((q / "gold-exclude").is_dir() for q in Path(path).resolve().parents):
        return Path(env)
    p = Path(path).resolve()
    for q in [p, *p.parents]:
        if (q / "gold-exclude").is_dir():
            return q
    return None


def _vol(v) -> str:
    m = re.search(r"\d+", str(v))
    return str(int(m.group())) if m else str(v)


def _cellkey(s: str) -> str:
    """刻例号／格号 → 册:页:列:格（格尾用 utils.cellkey.split_slot 认，带 a/b 也行）。"""
    from ..utils.cellkey import split_slot
    s = re.sub(r"^v\d+:", "", str(s).strip())
    parts = s.split(":")
    if len(parts) != 4 or not re.fullmatch(r"(?:vol)?\d+", parts[0]) \
            or not re.fullmatch(r"-?\d+", parts[1]) or not re.fullmatch(r"\d+", parts[2]):
        return ""
    sl = split_slot(parts[3])
    if sl is None:
        return ""
    return f"{_vol(parts[0])}:{int(parts[1])}:{int(parts[2])}:{sl[0]}{sl[1]}"


def load(root) -> dict:
    """→ {"u": {(ws, vol, u): 行}, "key": {(ws, 格号): 行}}；root 为空或没有目录＝空表。"""
    out: dict = {"u": {}, "key": {}}
    if root is None:
        return out
    for f in sorted((Path(root) / "gold-exclude").glob("*.tsv")):
        ws_default = None
        lines = f.read_text(encoding="utf-8").splitlines()
        for ln in lines:
            m = re.match(r"^#\s*ws\s*[:：]\s*(\S+)", ln)
            if m:
                ws_default = m.group(1)
        rows = [ln for ln in lines if ln.strip() and not ln.startswith("#")]
        if not rows:
            continue
        rd = csv.DictReader(rows, delimiter="\t")
        for r in rd:
            ws = (r.get("ws") or ws_default or "").strip()
            vol = _vol(r.get("册", ""))
            u = str(r.get("u", "")).strip()
            ref = {"file": f.name, **{k: v for k, v in r.items() if k}}
            if not ws:
                continue
            if u.isdigit():
                out["u"][(ws, vol, int(u))] = ref
            k = _cellkey(r.get("库刻例号", ""))
            if k:
                out["key"][(ws, k)] = ref
    return out


def is_excluded(item: dict, ex: dict) -> dict | None:
    """条目（统一信封）被登记排除就返回那一行，否则 None。"""
    an = item.get("anchor") or {}
    book, vol = str(an.get("book", "")), an.get("vol")
    if an.get("ws"):
        ws, v = str(an["ws"]), _vol(book)
    elif vol is not None:
        ws, v = book, _vol(vol)
    else:
        return None
    u = an.get("u")
    if u is not None and str(u).isdigit():
        return ex["u"].get((ws, v, int(u)))            # 有 u 只按 u：格号会随重切变，不拿格号去撞别的格
    k = _cellkey(an.get("key_at_freeze") or "")
    return ex["key"].get((ws, k)) if k else None      # 没 u 才退到格号（登记里 `<册>:<页>:<列>:<格>`）


def filter_items(items, shard_path) -> tuple[list, list]:
    """→ (留下的, 被排除的)；找不到登记目录就原样返回。"""
    ex = load(find_root(shard_path))
    if not (ex["u"] or ex["key"]):
        return list(items), []
    keep, drop = [], []
    for it in items:
        (drop if is_excluded(it, ex) else keep).append(it)
    return keep, drop


# ── not-gold：只在**计分**时跳过（训练照读），`<dataset>/not-gold/*.tsv`，格式同 gold-exclude（键 ws／册／u）；删掉文件即还原 ──
def load_not_gold(path) -> dict:
    """path＝分片文件或目录 → {(ws, 册, u): 清单文件名}。找不到 `not-gold/` 或 `GUJI_NOT_GOLD=0` ＝空表。"""
    import os
    if os.environ.get("GUJI_NOT_GOLD", "1") == "0":
        return {}
    env = os.environ.get("GUJI_DATASET_ROOT")
    roots = [*Path(path).resolve().parents, Path(path).resolve(), *([Path(env)] if env else [])]
    root = next((q for q in roots if (q / "not-gold").is_dir()), None)
    out: dict = {}
    for f in sorted((root / "not-gold").glob("*.tsv")) if root else []:
        rows = [ln for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
        for r in csv.DictReader(rows, delimiter="\t"):
            if r.get("ws") and str(r.get("u", "")).isdigit():
                out[(r["ws"], _vol(r.get("册", "")), int(r["u"]))] = f.name
    return out


def not_gold_reason(item: dict, table: dict, path="") -> str | None:
    """条目在清单里就返回清单文件名。认三种锚：anchor.ws＋book＝册；book＝ws＋vol；book＝册（ws 从分片路径认）。"""
    if not table:
        return None
    an = item.get("anchor") or {}
    u = next((x for x in (item.get("u"), an.get("u")) if str(x).isdigit()), None)
    if u is None:
        return None
    vol = next((x for x in (item.get("vol"), an.get("vol")) if x not in (None, "")), None)
    book = str(item.get("ws") or an.get("ws") or item.get("book") or an.get("book") or "")
    ws = item.get("ws") or an.get("ws")
    if ws is None and re.fullmatch(r"(?:vol)?\d+", book):
        m = re.search(r"(?<![0-9a-z])(9[0-9a-z]{9})(?![0-9a-z])", str(path))
        ws, vol = (m.group(1) if m else None), (vol if vol is not None else book)
    elif ws is None:
        ws = book
    elif vol is None:
        vol = an.get("book") or item.get("book")
    return table.get((str(ws), _vol(vol), int(u))) if ws and vol is not None else None


def split_not_gold(items, path, log=print) -> tuple[list, list]:
    """→ (计分的, 跳过的)；有跳过就打印条数（按清单分）。"""
    table = load_not_gold(path)
    keep, drop, why = [], [], {}
    for it in items:
        r = not_gold_reason(it, table, path)
        (drop if r else keep).append(it)
        if r:
            why[r] = why.get(r, 0) + 1
    if drop and log:
        log(f"not-gold：本次不计分 {len(drop)} 条（" + "、".join(f"{k} {v}" for k, v in sorted(why.items())) + "）")
    return keep, drop
