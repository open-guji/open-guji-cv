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
    m = {}
    for r in _rows("ref_s2t.tsv") + _rows("simplified_strong_extra_s2t.tsv"):     # 不 import utils（hanzi 分层守卫）
        if len(r) >= 2 and r[0] in strong_set() and r[0] not in m:
            m[r[0]] = r[1]
    return m


@lru_cache(maxsize=1)
def _allowed() -> dict[str, frozenset[str]]:
    d: dict[str, set[str]] = {}
    for r in _rows("simplified_book_allowed.tsv"):
        if len(r) >= 2:
            d.setdefault(r[0].strip(), set()).add(r[1].strip())
    return {k: frozenset(v) for k, v in d.items()}


def book_allowed(book: str | None) -> frozenset[str]:
    """本书刻本确有此形的强简体字。"""
    return _allowed().get(book or "", frozenset())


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


def _fix(c: str, book: str | None) -> str | None:
    """一个候选字 → 保留（原字）、换成繁体、或去掉（None）。"""
    if c not in strong_set() or c in book_allowed(book):
        return c
    return to_trad_map().get(c)


def scrub_pool(pool: dict[str, dict], book: str | None) -> dict[str, dict]:
    """近似字池 `{字: {"p","src"}}`：强简体字换繁体（繁体已在池里就并来源、不重复）。"""
    if _off() or not pool or not (strong_set() & pool.keys()):
        return pool
    out: dict[str, dict] = {}
    simp: list[tuple[str, dict]] = []
    for c, e in pool.items():
        f = _fix(c, book)
        if f == c:
            out[c] = e
        elif f is not None:
            simp.append((f, e))
    for f, e in simp:                              # 先放原有的繁体，换来的后并，已有就合来源
        if f in out:
            src = out[f]["src"].split(",")
            out[f] = {**out[f], "src": ",".join(src + [t for t in e["src"].split(",") if t not in src])}
        else:
            out[f] = e
    return out


def scrub_alt(alt: list[dict], book: str | None) -> list[dict]:
    """已排好的候选列表 `[{c, s, p, src}]`：强简体字换繁体（繁体已在列表里就去掉简体条），顺序不动。"""
    if _off() or not alt or not any(a.get("c") in strong_set() for a in alt):
        return alt
    have = {a["c"] for a in alt if _fix(a["c"], book) == a["c"]}
    out: list[dict] = []
    for a in alt:
        f = _fix(a["c"], book)
        if f == a["c"]:
            out.append(a)
        elif f is not None and f not in have:
            have.add(f)
            out.append({**a, "c": f})
    return out
