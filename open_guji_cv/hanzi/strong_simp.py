# -*- coding: utf-8 -*-
"""待审候选里的强简体字过滤（CV4 2026-12-22，GM4 报：待审单 alt 候选自带简体，点票点出 75 格强简体票字）。

只改**候选**（待审卡的 `alt`／近似字池），不碰放行：cv 放行步骤不调这里。

规则（协调者 12-22 定，缺省关（验收后改缺省开、全书生效）：

* 候选里的字落在强简体字清单（`config/dicts/simplified_strong.txt`，126 字）时：
  * 本书「刻本确有此形」（`config/dicts/simplified_book_allowed.tsv`，各书线看原图后给）→ 保留；
  * 否则换成对应繁体（`ref_s2t.tsv`，缺的查 `simplified_strong_extra_s2t.tsv`）；繁体已在候选里就把简体条去掉；没有对应繁体直接去掉。
* 不降权、不改排序方式；池子阶段换（`scrub_pool`），繁体照样按字块图排序，分数是繁体自己的。
  已经排好分的列表（库候选 `scrub_alt`）换字时分数沿用原条（它是库里该简体标签刻例的相似度，仅作排序参考）。
* 「待定」的污染格（`simplified_ticket_cells.tsv`）不算本书真刻；该表只给评测与核对用（`polluted_cells()`）。

名单文件会变，读 cv 仓里带版本的这份，更新由 CV4 同步。总开关：环境变量 `GUJI_STRONG_SIMP_FILTER=on／off`，缺省看 `DEFAULT_ON`（现为关）。
"""
from __future__ import annotations

import os
import re
from functools import lru_cache

from ..cv_root import cv_root

_D = ("config", "dicts")


def _rows(name: str) -> list[list[str]]:
    p = cv_root().joinpath(*_D, name)
    if not p.exists():
        return []
    return [ln.rstrip("\n").split("\t") for ln in p.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.startswith("#")]


@lru_cache(maxsize=1)
def strong_set() -> frozenset[str]:
    p = cv_root().joinpath(*_D, "simplified_strong.txt")
    if not p.exists():
        return frozenset()
    return frozenset(ln.split("\t")[0].strip() for ln in p.read_text(encoding="utf-8").splitlines()
                     if ln.strip() and not ln.startswith("#"))


@lru_cache(maxsize=1)
def to_trad_map() -> dict[str, str]:
    """强简体 → 首个对应繁体（`ref_s2t.tsv`，缺的查 `simplified_strong_extra_s2t.tsv`）。"""
    m = {}
    for r in _rows("ref_s2t.tsv") + _rows("simplified_strong_extra_s2t.tsv"):     # 不 import utils（hanzi 分层守卫）
        if len(r) >= 2 and r[0] in strong_set() and r[0] not in m:
            m[r[0]] = r[1]
    return m


@lru_cache(maxsize=1)
def to_trads() -> dict[str, tuple[str, ...]]:
    """强简体 → 全部对应繁体（一简多繁都给，GM2/GM4 12-22 定；尽→盡儘、赞→贊讚、汇→匯彙…）。
    首个同 `to_trad_map`，其余读 `simplified_strong_s2t_multi.tsv`。"""
    out = {c: (t,) for c, t in to_trad_map().items()}
    for r in _rows("simplified_strong_s2t_multi.tsv"):
        if len(r) >= 2 and r[0] in strong_set():
            seen = list(out.get(r[0], ()))
            out[r[0]] = tuple(seen + [t for t in r[1].split() if t and t not in seen and t != r[0]])
    return out


def missing_tables() -> list[str]:
    """缺了的字表（旧版 cv 没有）：调用方照旧出候选，打一行告警（缺 `simplified_strong.txt` 就等于不过滤）。"""
    names = ("simplified_strong.txt", "ref_s2t.tsv", "simplified_strong_extra_s2t.tsv",
             "simplified_strong_s2t_multi.tsv", "simplified_book_allowed.tsv", "simplified_ticket_cells.tsv")
    return [n for n in names if not cv_root().joinpath(*_D, n).exists()]


@lru_cache(maxsize=1)
def _allowed() -> dict[str, frozenset[str]]:
    d: dict[str, set[str]] = {}
    for r in _rows("simplified_book_allowed.tsv"):
        if len(r) >= 2:
            d.setdefault(r[0].strip(), set()).add(r[1].strip())
    return {k: frozenset(v) for k, v in d.items()}


#: 污染清单「书」一栏写书名时对到书 id（清单也可直接写书 id）。
BOOK_IDS = {"殿本": "96mid1ogzk", "后汉书": "988g25ri0x", "史記": "988g3f0wsu", "三国志": "988g44mdch",
            "汉书": "988g89tszv", "康熙字典": "988mhdsvsz", "康熙": "988mhdsvsz", "全唐文": "995ejelvk0",
            "脉经": "99k3i35yww", "朱楓林集": "98y6h42f41", "全上古": "98y4ks162q"}


def _cell_norm(vol: str, page, col, idx) -> tuple:
    """格号比对用：册名按数值（006／06／vol06 同）、去掉小注半格后缀（a／b，宽一点：同格两半都按清单算）。"""
    v = re.sub(r"\D", "", str(vol))
    try:
        v = int(v)
    except ValueError:
        v = str(vol)
    return (v, str(page), str(col), re.sub(r"[a-z]+$", "", str(idx)))


@lru_cache(maxsize=1)
def _confirmed_not() -> dict[str, frozenset[tuple]]:
    """`{书 id: {格}}`：污染清单里看图「确认非此形」的格（这些格上的人裁刻例是简体票带进库的，不算真刻）。「待定」不算污染（协调者 12-22 定）。"""
    d: dict[str, set[tuple]] = {}
    for r in _rows("simplified_ticket_cells.tsv")[1:]:
        if len(r) >= 6 and r[5].startswith("确认非此形"):
            bid = BOOK_IDS.get(r[0].strip(), r[0].strip())
            if not re.fullmatch(r"[0-9a-z]{10}", bid):
                # 新书名不在 BOOK_IDS：这行对不上任何书，它的刻例会被当真刻；告警，请在清单里直接写书 id 或补 BOOK_IDS
                import sys
                print(f"⚠ simplified_ticket_cells.tsv：认不出书「{r[0]}」（写书 id 或补 strong_simp.BOOK_IDS），这行 {r[2]} 不生效",
                      file=sys.stderr)
                continue
            parts = r[2].split(":")
            if len(parts) >= 4:
                d.setdefault(bid, set()).add(_cell_norm(parts[0], parts[1], parts[2], parts[3]))
    return {k: frozenset(v) for k, v in d.items()}


@lru_cache(maxsize=1)
def _not_human() -> dict[str, frozenset[tuple]]:
    """`{书 id: {(格, 字)}}`：库里记 human、事件来源却不是人裁的刻例（`simplified_exemplar_not_human.tsv`，GM4 12-22 核），
    库改标前不算人裁刻例。"""
    d: dict[str, set[tuple]] = {}
    for r in _rows("simplified_exemplar_not_human.tsv")[1:]:     # 首行是表头
        if len(r) >= 3:
            parts = r[1].split(":")
            if len(parts) >= 4:
                d.setdefault(r[0].strip(), set()).add((_cell_norm(*parts[:4]), r[2].strip()))
    return {k: frozenset(v) for k, v in d.items()}


def codepoint_targets(config_dir) -> frozenset[str]:
    """本书码位表（书仓 `config/codepoints.yaml` 的 `codepoints:`，另一码位 → 本书码位，Sheldon 逐对定）里的目标字：
    本书规范就记这个码位（如全唐文 侶→侣），是强简体也不过滤（CV4 12-22 补2、协调者定）。没有表返回空集。"""
    from pathlib import Path
    f = Path(config_dir) / "codepoints.yaml" if config_dir else None
    if f is None or not f.is_file():
        return frozenset()
    import yaml
    raw = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("codepoints") or {}
    return frozenset(str(v) for k, v in raw.items() if k and v and str(v) in strong_set())


_CARVED: dict[tuple[str, str], tuple[tuple, frozenset[str]]] = {}


def carved_chars(book: str | None, glyph_db) -> frozenset[str]:
    """本书字形库（`glyph.db`）里人裁级刻例（`label_status='human'`）选过的强简体字，≥1 条即算真刻过（协调者 12-22 定），
    刻例所在格在污染清单「确认非此形」的不算，`simplified_exemplar_not_human.tsv` 列的（AI 来路）也不算。
    读不到库返回空集。按库文件 (大小, mtime) 缓存。"""
    import sqlite3
    from pathlib import Path
    if not glyph_db or not Path(glyph_db).is_file() or not strong_set():
        return frozenset()
    st = Path(glyph_db).stat()
    sig = (st.st_size, st.st_mtime_ns)
    key = (book or "", str(glyph_db))
    hit = _CARVED.get(key)
    if hit and hit[0] == sig:
        return hit[1]
    bad = _confirmed_not().get(book or "", frozenset())
    not_human = _not_human().get(book or "", frozenset())
    got: set[str] = set()
    try:
        with sqlite3.connect(f"file:{glyph_db}?mode=ro", uri=True) as c:
            q = ("SELECT i.label, s.volume, i.page, i.col, i.idx FROM instances i LEFT JOIN sources s ON s.source_id = i.source_id "
                 f"WHERE i.label_status = 'human' AND i.label IN ({','.join('?' * len(strong_set()))})")
            for lab, vol, page, col, idx in c.execute(q, sorted(strong_set())):
                cell = _cell_norm(vol or "", page, col, idx)
                if cell not in bad and (cell, str(lab)) not in not_human:
                    got.add(str(lab))
    except sqlite3.Error:
        return frozenset()
    out = frozenset(got)
    _CARVED[key] = (sig, out)
    return out


def book_allowed(book: str | None, glyph_db=None, config_dir=None) -> frozenset[str]:
    """本书刻本确有此形的强简体字：各书线看原图给的名单（`simplified_book_allowed.tsv`）∪ 本书字形库人裁刻例选过的（给了 ``glyph_db`` 时）
    ∪ 本书码位表的目标字（给了书仓配置目录 ``config_dir`` 时）。"""
    out = _allowed().get(book or "", frozenset())
    if glyph_db:
        out = out | carved_chars(book, glyph_db)
    if config_dir:
        out = out | codepoint_targets(config_dir)
    return out


@lru_cache(maxsize=1)
def polluted_cells() -> dict[tuple[str, str], str]:
    """`{(书名, 格号): 状态}`：简体票字所在格（GM4 12-22 清单；状态＝确认非此形／待定）。只给评测核对。"""
    out: dict[tuple[str, str], str] = {}
    for r in _rows("simplified_ticket_cells.tsv")[1:]:     # 首行是表头（不以 # 开头）
        if len(r) >= 6:
            out[(r[0], r[2])] = r[5]
    return out


#: 总开关：缺省关（协调者 12-22 定：先缺省关合 dev，验收数出来再改缺省开）；`GUJI_STRONG_SIMP_FILTER=on` 打开。
DEFAULT_ON = False


def enabled() -> bool:
    v = os.environ.get("GUJI_STRONG_SIMP_FILTER", "").lower()
    if v in ("on", "1", "true"):
        return True
    if v in ("off", "0", "false"):
        return False
    return DEFAULT_ON


def _off() -> bool:
    return not enabled()


def _fix(c: str, book: str | None, keep=frozenset(), allowed: frozenset[str] | None = None) -> tuple[str, ...]:
    """一个候选字 → 保留（`(原字,)`）、换成繁体（一个或几个）、或去掉（空）。

    ``keep``：保留集，不滤不换（卡上机器字、读者已投的字、人裁选中的字；**不含整理本字**，协调者/GM2 12-22 定）。
    ``allowed``：本书真刻过的强简体字，缺省 `book_allowed(book)`（只读名单）。"""
    if c not in strong_set() or c in keep or c in (book_allowed(book) if allowed is None else allowed):
        return (c,)
    return to_trads().get(c, ())


def scrub_pool(pool: dict[str, dict], book: str | None, keep=frozenset(), glyph_db=None, config_dir=None) -> dict[str, dict]:
    """近似字池 `{字: {"p","src"}}`：强简体字换繁体（一简多繁都进池；繁体已在池里就并来源、不重复）。"""
    if _off() or not pool or not (strong_set() & pool.keys()):
        return pool
    allowed = book_allowed(book, glyph_db, config_dir)
    out: dict[str, dict] = {}
    simp: list[tuple[str, dict]] = []
    for c, e in pool.items():
        f = _fix(c, book, keep, allowed)
        if f == (c,):
            out[c] = e
        else:
            simp.extend((t, e) for t in f)
    for f, e in simp:                              # 先放原有的繁体，换来的后并，已有就合来源
        if f in out:
            src = out[f]["src"].split(",")
            out[f] = {**out[f], "src": ",".join(src + [t for t in e["src"].split(",") if t not in src])}
        else:
            out[f] = e
    return out


def scrub_alt(alt: list[dict], book: str | None, keep=frozenset(), glyph_db=None, config_dir=None) -> list[dict]:
    """已排好的候选列表 `[{c, s, p, src}]`：强简体字换繁体（一简多繁依次排在原位；繁体已在列表里就去掉简体条），其余顺序不动。
    换来的繁体分数沿用原条（库里该简体标签刻例的相似度，只作排序参考）。"""
    if _off() or not alt or not any(a.get("c") in strong_set() for a in alt):
        return alt
    allowed = book_allowed(book, glyph_db, config_dir)
    have = {a["c"] for a in alt if _fix(a["c"], book, keep, allowed) == (a["c"],)}
    out: list[dict] = []
    for a in alt:
        f = _fix(a["c"], book, keep, allowed)
        if f == (a["c"],):
            out.append(a)
            continue
        for t in f:
            if t not in have:
                have.add(t)
                out.append({**a, "c": t})
    return out
