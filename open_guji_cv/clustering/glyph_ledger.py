# -*- coding: utf-8 -*-
"""字形库总账：一本书「收了哪些字形」的只读口径 + 字头维护。

> **已搬 guji-manager**（`guji_manager.clustering.glyph_ledger`，2026-12-08，拆分收尾第三批）：manager 新版用自带的那份。cv 这份只为「新 cv＋旧 manager」留着，**下个 MINOR 删**；在此之前只修 bug、不加功能，修了同步改 manager 那份。

## 为什么要单列一个模块

`GlyphDB.stats()` 只数表行数。可用户要问的是「这本书收了哪些字」，而库里
一本书的刻例天然分在好几个 `edition_tag` 里：

- 机器准入（整理本对齐/库匹配/上下文）按实例 id 前缀落 `vol01` / `bxgb`；
- 人裁（`glyphdb_admit`）一律加 `v2:` 前缀落 `v2`——那是**实例 id 命名空间**
  （v1 的 `idx` 与 v2 的 `slot` 长得一样但不是同一格，见 consumers.glyphdb_admit），
  不是另一套书；
- 字体渲染落 `font:*`。

一个 glyph.db 只属于一个工作区（一本书），所以**本书套 = 库里全部非字体来源**。
这里在读的一侧把它们并成一套（按字聚合、按来路细分），不去改写 `glyphs` 的
`(edition_tag, char)` 键——匹配器对刻本链本来就不按 edition 过滤
（`seeding.load_matcher_from_db(edition=None)`），并套只影响「怎么数」，
不影响「怎么配」。真要在 schema 层并，得先做 v1→v2 的实例重键（B2），
那是另一件事。

CLI `glyph-db stats`、控制台字形库页、体检共用这一份口径，别各算各的。

## 影子副本

同一格可能在库里有两份：播种（`seed_witness`，id = `<book>:p:c:s`）与人裁
（id = `v2:<book>:p:c:s`）。两者都是 v2 的 slot 坐标、指的是同一格。只有来源的
`pipeline_version = 'v1'`（四庫 vol01，idx 坐标）时同名 id 才**不是**同一格。
`shadow_duplicates()` 找出前者；人裁到来时 `glyphdb_admit` 会撤掉机器那份。
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from ..core.decide_names import final_dir, final_page_dict

#: CJK 部首补充区起点。semantic/reading 低于它的单字（拉丁字母、数字）都是
#: 输入法没转出汉字的脏值（2026-09-04 前的事件里有「l」「m」这类）。
_CJK_MIN = 0x2E80


def _valid_char(s: str | None) -> bool:
    """单个汉字，或登记过的特殊符号（○□△…，`hanzi.symbols`；人定成符号的格照样进库）。"""
    from ..hanzi.symbols import is_symbol
    return bool(s) and len(s) == 1 and (ord(s) >= _CJK_MIN or is_symbol(s))


def connect_ro(db_path: str | Path) -> sqlite3.Connection:
    """只读打开，别跟跑批抢写锁。"""
    return sqlite3.connect(f"file:{Path(db_path)}?mode=ro", uri=True)


def _font_editions(c: sqlite3.Connection) -> set[str]:
    return {r[0] for r in c.execute(
        "SELECT edition_tag FROM sources WHERE kind='font'")} | {
        r[0] for r in c.execute(
            "SELECT DISTINCT edition_tag FROM glyphs WHERE edition_tag LIKE 'font:%'")}


def _v1_sources(c: sqlite3.Connection) -> set[str]:
    """v1（idx 坐标）刻例的**实例 id** 集合。

    按实例所属来源判，不按 id 前缀判：四庫 v1 刻例按形状重键到现格号之后
    （`scripts/glyph_v1_rekey.py`），`vol01:页:列:格` 这个前缀下既有已重键的（格号坐标，
    来源 `vol01`）也有没对上、仍是 idx 坐标的（挪到来源 `vol01v1`，id 不动）——
    前缀已分不出来。"""
    return {r[0] for r in c.execute(
        "SELECT i.instance_id FROM instances i JOIN sources s ON s.source_id = i.source_id "
        "WHERE s.pipeline_version='v1'")}


def cell_key(instance_id: str, v1_ids: set[str] = frozenset()) -> str:
    """实例 id → 格键。`v2:<x>` 与 `<x>` 是同一格，除非 `<x>` 是 v1（idx 坐标）刻例。"""
    if instance_id.startswith("v2:"):
        return instance_id[3:]
    if instance_id.startswith("v1:"):
        return instance_id
    if instance_id in v1_ids:
        return "v1:" + instance_id
    return instance_id


def _book_rows(c: sqlite3.Connection) -> list[tuple]:
    """本书套全部刻例：(char, instance_id, edition, provenance, semantic)。"""
    fe = _font_editions(c)
    rows = c.execute(
        "SELECT g.char, e.instance_id, g.edition_tag, a.provenance, i.semantic "
        "FROM exemplars e JOIN glyphs g ON g.glyph_id = e.glyph_id "
        "LEFT JOIN admissions a ON a.instance_id = e.instance_id "
        "LEFT JOIN instances i ON i.instance_id = e.instance_id").fetchall()
    return [r for r in rows if r[2] not in fe]


def _prov_class(p: str | None) -> str:
    """来路归类：human_stale_* 这类历史标记并回 human；human_revoked_*（撤库只改来路、行留着，GM4 12-23）不是人裁，归 revoked。"""
    if not p:
        return "unknown"
    if p.startswith("human_revoked"):
        return "revoked"
    return "human" if p.startswith("human") else p


def shadow_duplicates(c: sqlite3.Connection) -> list[tuple[str, str]]:
    """同一格的两份刻例：[(机器那份 id, 人裁那份 id)]。"""
    v1 = _v1_sources(c)
    out = []
    for (iid,) in c.execute(
            "SELECT instance_id FROM exemplars WHERE instance_id LIKE 'v2:%'"):
        twin = iid[3:]
        if twin in v1:
            continue
        if c.execute("SELECT 1 FROM exemplars WHERE instance_id=?", (twin,)).fetchone():
            out.append((twin, iid))
    return out


#: v1 与 v2 同一格的形状闸：同页同列、v1 idx = v2 slot − 1、且归一图弹性覆盖率到这档
#: 才认作同一格。四庫实测同形的 177 对几乎都是 0.999–1.0；不同形的（重切后错位）远低于此。
V1_TWIN_COV = 0.98


def v1_twin_id(v2_id: str) -> str | None:
    """`v2:<book>:p:c:s` → v1 口径下同一格的候选 id `<book>:p:c:(s-1)`。

    v1 的 idx 从 0 数、v2 的 slot 从 1 数（`glyphdb_admit` 文档串：同名 id 170 例
    0 个一致——因为整体差一格）。带 a/b 子格后缀的 v1 没有对应，返回 None。
    v1 重键之后没对上现格的那部分改名成 `v1:<book>:p:c:idx`，见 `v1_twin_ids`。"""
    parts = v2_id.split(":")
    if len(parts) != 5 or parts[0] != "v2" or not parts[4].isdigit():
        return None
    return f"{parts[1]}:{parts[2]}:{parts[3]}:{int(parts[4]) - 1}"


def v1_twin_ids(v2_id: str) -> list[str]:
    """同 `v1_twin_id`，但两种写法都给：重键后留在 idx 坐标的 v1 刻例带 `v1:` 前缀
    （`scripts/glyph_v1_rekey.py`），重键前是裸的 `<book>:p:c:idx`。调用方再按来源
    （`pipeline_version='v1'`）认——裸写法重键后已是格号坐标，不再是 v1。"""
    t = v1_twin_id(v2_id)
    return [] if t is None else ["v1:" + t, t]


def v1_shadow_duplicates(c: sqlite3.Connection, th: float = V1_TWIN_COV) -> list[dict]:
    """v1 来源里与人裁 v2 刻例是同一格的那份：[{v1, v2, v1_char, v2_char, cov}]。

    四庫 vol01 的机器准入（v1 管线）与后来的人裁（v2）各存一份，同形同字的是重复，
    同形异字的是 **v1 标错**（淮/准、廣/蹟、機/棧、易/身…，以及 v1 把字形记成
    读法：即/卽、歷/厯）——人裁那份才是对的。只认形状对得上的，重切后错位的不动。"""
    from .glyph_db import _unpng
    from .verify import verify_pair_elastic
    v1 = _v1_sources(c)
    if not v1:
        return []
    ex = {r[0] for r in c.execute("SELECT instance_id FROM exemplars")}
    lab = dict(c.execute("SELECT instance_id, label FROM instances"))
    out = []
    for iid in sorted(ex):
        t = next((x for x in v1_twin_ids(iid) if x in ex and x in v1), None)
        if not t:
            continue
        rows = dict(c.execute("SELECT instance_id, data FROM derived WHERE kind='norm' "
                              "AND instance_id IN (?,?)", (iid, t)))
        if len(rows) < 2:
            continue
        cov = float(verify_pair_elastic(_unpng(rows[iid]), _unpng(rows[t])).f1)
        if cov >= th:
            out.append({"v1": t, "v2": iid, "v1_char": lab.get(t), "v2_char": lab.get(iid),
                        "cov": round(cov, 4)})
    return out


def store_drift(c: sqlite3.Connection, store_dir: str | Path | None) -> dict:
    """db 与真源 store 的刻例数差。db 不进 git，差额就是只在本机的数据。"""
    fe = _font_editions(c)
    n_db = sum(1 for r in c.execute(
        "SELECT g.edition_tag FROM exemplars e JOIN glyphs g ON g.glyph_id=e.glyph_id")
        if r[0] not in fe)
    out = {"db_exemplars": n_db, "store": str(store_dir) if store_dir else None}
    p = Path(store_dir) / "exemplars.jsonl" if store_dir else None
    if not p or not p.exists():
        out.update(store_exemplars=None, ok=False,
                   message="没有 glyph_store 真源：db 不进 git，这份库只在本机")
        return out
    with open(p, encoding="utf-8") as f:
        n_store = sum(1 for l in f if l.strip())
    out.update(store_exemplars=n_store, ok=n_store == n_db,
               message=None if n_store == n_db else
               f"store 与 db 差 {n_db - n_store:+d} 例，先 `glyph-db export` 再提交")
    return out


def head_anomalies(c: sqlite3.Connection) -> list[dict]:
    """字头行的脏数据：semantic 不是汉字、unicode_cp 缺失或与字不符。"""
    out = []
    for gid, ed, ch, sem, cp in c.execute(
            "SELECT glyph_id, edition_tag, char, semantic, unicode_cp FROM glyphs "
            "WHERE edition_tag NOT LIKE 'font:%'"):
        why = []
        if sem is not None and not _valid_char(sem) and len(sem) <= 1:
            why.append("semantic_not_cjk")
        if len(ch) == 1 and cp != ord(ch):
            why.append("unicode_cp_missing" if cp is None else "unicode_cp_mismatch")
        if why:
            out.append({"glyph_id": gid, "edition": ed, "char": ch,
                        "semantic": sem, "unicode_cp": cp, "issues": why})
    return out


FIDELITY = ("exact", "variant_encoded", "nearest", "unencoded")


def _has_col(c: sqlite3.Connection, table: str, col: str) -> bool:
    return any(r[1] == col for r in c.execute(f"PRAGMA table_info({table})"))


def _has_table(c: sqlite3.Connection, name: str) -> bool:
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def approx_exemplars(c: sqlite3.Connection, char: str | None = None) -> list[dict]:
    """近似例（overview#276）：`approx_labels` JOIN 刻例——哪些**当模板用着的**刻例是「无匹配（近似字）」。

    `char` 给了就只查这个字头（「某字有没有近似例」）；不给就全库。字体域不算（字体字形不会是近似例）。
    库里没有近似字侧表（老库）→ 空列表。
    """
    if not _has_table(c, "approx_labels"):
        return []
    sql = ("SELECT g.char, g.edition_tag, x.instance_id, x.label, x.ids, x.note, x.reviewer, x.created_at "
           "  FROM approx_labels x JOIN exemplars e ON e.instance_id = x.instance_id "
           "  JOIN glyphs g ON g.glyph_id = e.glyph_id "
           " WHERE g.edition_tag NOT LIKE 'font:%'")
    args: tuple = ()
    if char is not None:
        sql += " AND g.char = ?"
        args = (char,)
    keys = ("char", "edition", "instance_id", "label", "ids", "note", "reviewer", "created_at")
    return [dict(zip(keys, r)) for r in c.execute(sql + " ORDER BY g.char, x.instance_id", args)]


def has_approx(db_path: str | Path, char: str) -> bool:
    """某字有没有近似例（seed_admit 的近似字闸、控制台角标用同一口径）。"""
    c = connect_ro(db_path)
    try:
        return bool(approx_exemplars(c, char))
    finally:
        c.close()


def fidelity_of(label: str | None, semantic: str | None, stored: str | None) -> str | None:
    """实例的一致程度：人标的优先；没标但字形≠读法的，就是「有码异体」。"""
    if stored:
        return stored
    if label and semantic and label != semantic:
        return "variant_encoded"
    return None


def fidelity_counts(c: sqlite3.Connection) -> dict:
    """本书套刻例的一致程度分布（按实例）。"""
    fe = _font_editions(c)
    col = "i.fidelity" if _has_col(c, "instances", "fidelity") else "NULL"
    out: Counter = Counter()
    for ed, lab, sem, fid in c.execute(
            f"SELECT g.edition_tag, i.label, i.semantic, {col} FROM exemplars e "
            "JOIN glyphs g ON g.glyph_id=e.glyph_id JOIN instances i ON i.instance_id=e.instance_id"):
        if ed in fe:
            continue
        out[fidelity_of(lab, sem, fid) or "unrated"] += 1
    return dict(out)


def edition_problems(c) -> list[str]:
    """字形库 edition 体检（2026-11-01：edition 一律是书 ID，见 glyph_db.admit_instance）。

    ``c`` 是已连上的只读 sqlite 连接。返回人话告警列表，空 = 干净：
    - 没有 meta.book_edition；
    - 刻本字形（非 font:/modern:）的 edition_tag 有不等于 book_edition 的。
    借来的库（meta.borrowed_editions）的 edition 不算。"""
    out: list[str] = []
    if not _has_col(c, "meta", "key"):
        return ["库里没有 meta 表，没有 book_edition"]
    r = c.execute("SELECT value FROM meta WHERE key='book_edition'").fetchone()
    be = r[0] if r and r[0] else None
    if be is None:
        out.append("meta.book_edition 缺失：edition 必须是书 ID（`guji glyph-db set-edition --edition <书ID> --apply`）")
    borrowed: set[str] = set()
    r = c.execute("SELECT value FROM meta WHERE key='borrowed_editions'").fetchone()
    if r and r[0]:
        try:
            borrowed = set(json.loads(r[0]))
        except ValueError:
            pass
    for tbl in ("glyphs", "sources"):
        for ed, n in c.execute(
                f"SELECT edition_tag, COUNT(*) FROM {tbl} WHERE edition_tag NOT LIKE 'font:%' "
                "AND edition_tag NOT LIKE 'modern:%' GROUP BY edition_tag"):
            if ed in borrowed or ed == be:
                continue
            out.append(f"{tbl}.edition_tag={ed!r} 共 {n} 行，不是本书 edition {be!r}")
    return out


def library_summary(db_path: str | Path, store_dir: str | Path | None = None) -> dict:
    """一本书字形库的总账（控制台字形库页 / `glyph-db stats` 共用）。"""
    c = connect_ro(db_path)
    try:
        fe = _font_editions(c)
        v1 = _v1_sources(c)
        sources = [dict(zip(("source_id", "edition_tag", "kind", "title", "volume",
                             "pipeline_version"), r)) for r in c.execute(
            "SELECT source_id, edition_tag, kind, title, volume, pipeline_version "
            "FROM sources ORDER BY source_id")]
        editions = []
        for ed, n_rows, n_stable, n_ex in c.execute(
                "SELECT g.edition_tag, COUNT(*), SUM(g.status='stable'), "
                "  (SELECT COUNT(*) FROM exemplars e JOIN glyphs g2 "
                "     ON g2.glyph_id=e.glyph_id WHERE g2.edition_tag=g.edition_tag) "
                "FROM glyphs g GROUP BY g.edition_tag ORDER BY g.edition_tag"):
            editions.append({"edition": ed, "kind": "font" if ed in fe else "woodblock",
                             "chars": n_rows, "stable": n_stable or 0, "exemplars": n_ex})

        rows = _book_rows(c)
        per_char: dict[str, dict] = defaultdict(lambda: {"cells": set(), "prov": Counter(),
                                                        "editions": set()})
        prov = Counter()
        cells: set[str] = set()
        for ch, iid, ed, p, _sem in rows:
            k = cell_key(iid, v1)
            d = per_char[ch]
            d["cells"].add(k)
            d["prov"][_prov_class(p)] += 1
            d["editions"].add(ed)
            prov[_prov_class(p)] += 1
            cells.add(k)
        n_chars = len(per_char)
        singles = sum(1 for d in per_char.values() if len(d["cells"]) == 1)
        human_chars = sum(1 for d in per_char.values() if d["prov"].get("human"))
        split = sum(1 for d in per_char.values() if len(d["editions"]) > 1)
        font_chars = {}
        for ed in sorted(fe):
            have = {r[0] for r in c.execute(
                "SELECT char FROM glyphs WHERE edition_tag=?", (ed,))}
            if have:
                font_chars[ed] = {"chars": len(have),
                                  "book_chars_not_in_font": sum(
                                      1 for ch in per_char if ch not in have)}
        # 每个实例来源的刻例数与来路：v2 / vol01 / bxgb 是坐标命名空间
        # （v2 slot 从 1、v1 idx 从 0），不是版本；版本看 book_edition。
        # 按 instances.source_id 数：v1 重键后 `vol01:` 前缀下分属两个来源
        by_src: dict[str, Counter] = defaultdict(Counter)
        for src_id, p in c.execute(
                "SELECT i.source_id, a.provenance FROM exemplars e "
                "JOIN glyphs g ON g.glyph_id=e.glyph_id "
                "JOIN instances i ON i.instance_id=e.instance_id "
                "LEFT JOIN admissions a ON a.instance_id=e.instance_id "
                "WHERE g.edition_tag NOT LIKE 'font:%'"):
            by_src[src_id][_prov_class(p)] += 1
        for src in sources:
            cnt = by_src.get(src["source_id"], Counter())
            src["exemplars"] = sum(cnt.values())
            src["provenance"] = dict(cnt.most_common())
        book_edition = None
        if _has_col(c, "meta", "key"):
            r = c.execute("SELECT value FROM meta WHERE key='book_edition'").fetchone()
            book_edition = r[0] if r else None
        return {
            "db": str(db_path),
            "book_edition": book_edition,
            "edition_problems": edition_problems(c),
            "sources": sources,
            "editions": editions,
            "book": {
                "chars": n_chars,
                "exemplars": len(rows),
                "cells": len(cells),
                "shadow_duplicates": len(rows) - len(cells),
                "provenance": dict(prov.most_common()),
                "human_share": round(prov.get("human", 0) / len(rows), 4) if rows else 0,
                "chars_with_human": human_chars,
                "singleton_chars": singles,
                "chars_split_across_editions": split,
            },
            "fonts": font_chars,
            "fidelity": fidelity_counts(c),
            "store": store_drift(c, store_dir),
            "head_anomalies": len(head_anomalies(c)),
        }
    finally:
        c.close()


def char_table(db_path: str | Path) -> list[dict]:
    """本书套按字一行：刻例数（按格去重）、来路分布、是否在字体里。"""
    c = connect_ro(db_path)
    try:
        v1 = _v1_sources(c)
        fe = _font_editions(c)
        in_font = {r[0] for r in c.execute(
            "SELECT DISTINCT char FROM glyphs WHERE edition_tag IN (%s)"
            % ",".join("?" * len(fe)), tuple(fe))} if fe else set()
        heads = defaultdict(dict)
        for ed, ch, sem, cp in c.execute(
                "SELECT edition_tag, char, semantic, unicode_cp FROM glyphs"):
            if ed not in fe:
                heads[ch][ed] = (sem, cp)
        per = defaultdict(lambda: {"cells": set(), "prov": Counter(), "semantic": Counter()})
        fcol = "fidelity" if _has_col(c, "instances", "fidelity") else "NULL"
        fid_of = {iid: f for iid, f in c.execute(
            f"SELECT instance_id, {fcol} FROM instances WHERE {fcol} IS NOT NULL")}
        n_apx = Counter(r["char"] for r in approx_exemplars(c))
        for ch, iid, ed, p, sem in _book_rows(c):
            d = per[ch]
            if fid_of.get(iid):
                d.setdefault("fid", Counter())[fid_of[iid]] += 1
            d["cells"].add(cell_key(iid, v1))
            d["prov"][_prov_class(p)] += 1
            if sem:
                d["semantic"][sem] += 1
        out = []
        for ch, d in per.items():
            sem = d["semantic"].most_common(1)[0][0] if d["semantic"] else ch
            out.append({
                "char": ch,
                "cp": ord(ch) if len(ch) == 1 else None,
                "n": len(d["cells"]),
                "prov": dict(d["prov"]),
                "semantic": sem,
                "editions": sorted(heads.get(ch, {})),
                "in_font": ch in in_font if fe else None,
                "fidelity": dict(d.get("fid") or {}),
                "approx": n_apx.get(ch, 0),      # 近似例个数（overview#276）
            })
        out.sort(key=lambda r: (-r["n"], r["char"]))
        return out
    finally:
        c.close()


def char_detail(db_path: str | Path, char: str) -> dict:
    """一个字在本书套里的全部刻例（按来路）＋ 字体里有没有这个字。"""
    c = connect_ro(db_path)
    try:
        v1 = _v1_sources(c)
        fe = _font_editions(c)
        ex = []
        seen: set[str] = set()
        apx = {r["instance_id"]: {k: r[k] for k in ("ids", "note", "reviewer", "created_at")}
               for r in approx_exemplars(c, char)}
        fcol = "i.fidelity, i.ids" if _has_col(c, "instances", "fidelity") else "NULL, i.ids"
        for iid, ed, p, sem, page, col, idx, ev, at, lab, fid, ids in c.execute(
                "SELECT e.instance_id, g.edition_tag, a.provenance, i.semantic, "
                "  i.page, i.col, i.idx, a.evidence, a.admitted_at, i.label, " + fcol + " "
                "FROM exemplars e JOIN glyphs g ON g.glyph_id=e.glyph_id "
                "JOIN instances i ON i.instance_id=e.instance_id "
                "LEFT JOIN admissions a ON a.instance_id=e.instance_id "
                "WHERE g.char=? ORDER BY e.instance_id", (char,)):
            if ed in fe:
                continue
            k = cell_key(iid, v1)
            try:
                evd = json.loads(ev) if ev else {}
            except ValueError:
                evd = {}
            ex.append({"instance_id": iid, "cell": k, "edition": ed,
                       "provenance": _prov_class(p), "provenance_raw": p,
                       "semantic": sem, "page": page, "col": col, "idx": idx,
                       "duplicate": k in seen, "admitted_at": at,
                       "fidelity": fidelity_of(lab, sem, fid), "ids": ids,
                       "approx": apx.get(iid),
                       "event": evd.get("event") if isinstance(evd, dict) else None})
            seen.add(k)
        fonts = []
        for ed in sorted(fe):
            r = c.execute(
                "SELECT e.instance_id FROM glyphs g JOIN exemplars e "
                "ON e.glyph_id=g.glyph_id WHERE g.edition_tag=? AND g.char=? LIMIT 1",
                (ed, char)).fetchone()
            if r:
                fonts.append({"edition": ed, "instance_id": r[0]})
        heads = [dict(zip(("edition", "semantic", "unicode_cp", "status", "n_confirmed"), r))
                 for r in c.execute(
                     "SELECT edition_tag, semantic, unicode_cp, status, n_confirmed "
                     "FROM glyphs WHERE char=? AND edition_tag NOT LIKE 'font:%'", (char,))]
        from .ids_guard import ids_of
        return {"char": char, "cp": ord(char) if len(char) == 1 else None,
                "ids": ids_of(char) or None, "n_approx": len(apx),
                "heads": heads, "exemplars": ex, "fonts": fonts}
    finally:
        c.close()


# ── 维护（写库）────────────────────────────────────────


def repair_glyph_heads(db_path: str | Path, dry_run: bool = True) -> dict:
    """修字头行的脏数据（`head_anomalies` 报的那些）。

    - `unicode_cp`：直接由 `char` 算；
    - `semantic` 不是汉字：取该字头下刻例 `instances.semantic` 的多数值
      （实例层 2026-09-04 起有输入法护栏，字头层是首次插入时冻结的旧值）；
      刻例里也没有像样的值就退回字头本身。

    `semantic` 是汉字但与实例不一致的（如 曰→日）不在这里自动改——那是读法
    判断，交给体检出卡由人裁。

    另把字头行空着的 `ids` 用 `config/ids/ids_lv1.txt` 回填——那是**所定码位的
    通行结构**，体检与「最近似码位」卡对照用；刻例自己的实际结构记在实例的 `ids`。
    """
    c = sqlite3.connect(str(db_path))
    fixes = []
    try:
        for a in head_anomalies(c):
            upd = {}
            if "unicode_cp_missing" in a["issues"] or "unicode_cp_mismatch" in a["issues"]:
                upd["unicode_cp"] = ord(a["char"])
            if "semantic_not_cjk" in a["issues"]:
                votes = Counter(r[0] for r in c.execute(
                    "SELECT i.semantic FROM exemplars e JOIN instances i "
                    "ON i.instance_id=e.instance_id WHERE e.glyph_id=?", (a["glyph_id"],))
                    if _valid_char(r[0]))
                upd["semantic"] = votes.most_common(1)[0][0] if votes else a["char"]
            fixes.append({**a, "set": upd})
            if not dry_run and upd:
                c.execute("UPDATE glyphs SET %s WHERE glyph_id=?"
                          % ",".join(f"{k}=?" for k in upd),
                          (*upd.values(), a["glyph_id"]))
        from .ids_guard import ids_of
        n_ids = 0
        for gid, ch in c.execute(
                "SELECT glyph_id, char FROM glyphs WHERE (ids IS NULL OR ids='') "
                "AND edition_tag NOT LIKE 'font:%'").fetchall():
            seq = ids_of(ch)
            if seq:
                n_ids += 1
                if not dry_run:
                    c.execute("UPDATE glyphs SET ids=? WHERE glyph_id=?", (seq, gid))
        if not dry_run:
            c.commit()
    finally:
        c.close()
    return {"dry_run": dry_run, "n": len(fixes), "fixes": fixes, "ids_filled": n_ids}


def label_mismatches(db_path: str | Path, apply: bool = False) -> dict:
    """刻例挂在字头 X 下、实例自己的 label 却是 Y（库内两处真相）。

    匹配器按字头出字（`load_matcher_from_db` 读 glyphs.char），人裁计数、单字页按
    instances.label——两处不一致时各说各话。四庫 2026-09-26 实测 97 例：内/內 57、
    别/別 22、眞/真 8、戸/戶 4、注/註 3…，是 09-16 一轮把字头改成刻本字形（09-16
    那批定字事件的意图，事件本身乱码没消费成）时实例没跟着改。看图核过：字头那边
    是刻本字形。`apply` 时把 label / unicode_cp 对齐到字头；semantic（读法）不动。
    """
    c = sqlite3.connect(str(db_path))
    try:
        rows = c.execute(
            "SELECT e.instance_id, g.char, i.label FROM exemplars e JOIN glyphs g USING(glyph_id) "
            "JOIN instances i ON i.instance_id=e.instance_id "
            "WHERE g.edition_tag NOT LIKE 'font:%' AND g.char != i.label").fetchall()
        if apply:
            for iid, gc, _lab in rows:
                c.execute("UPDATE instances SET label=?, unicode_cp=? WHERE instance_id=?",
                          (gc, ord(gc) if len(gc) == 1 else None, iid))
            c.commit()
    finally:
        c.close()
    pairs = Counter((gc, lab) for _i, gc, lab in rows)
    return {"n": len(rows), "applied": apply,
            "pairs": {f"{gc}←{lab}": n for (gc, lab), n in pairs.most_common()}}


def semantic_disagreements(db_path: str | Path) -> list[dict]:
    """字头 semantic 是汉字、却与刻例多数读法不同的（如 曰 字头记成 日）。"""
    c = connect_ro(db_path)
    try:
        out = []
        for gid, ed, ch, sem in c.execute(
                "SELECT glyph_id, edition_tag, char, semantic FROM glyphs "
                "WHERE edition_tag NOT LIKE 'font:%' AND semantic IS NOT NULL"):
            if not _valid_char(sem):
                continue
            votes = Counter(r[0] for r in c.execute(
                "SELECT i.semantic FROM exemplars e JOIN instances i "
                "ON i.instance_id=e.instance_id WHERE e.glyph_id=?", (gid,))
                if _valid_char(r[0]))
            if votes and sem not in votes:
                out.append({"glyph_id": gid, "edition": ed, "char": ch,
                            "head_semantic": sem, "instance_semantic": dict(votes)})
        return out
    finally:
        c.close()


def evict_shadow_duplicates(db_path: str | Path, dry_run: bool = True) -> dict:
    """撤掉同一格的机器副本（人裁那份留下）。"""
    from .glyph_db import GlyphDB
    from .audit import evict_instance
    c = connect_ro(db_path)
    try:
        pairs = shadow_duplicates(c)
        v1pairs = v1_shadow_duplicates(c)
        prov = {iid: p for iid, p in c.execute("SELECT instance_id, provenance FROM admissions")}
    finally:
        c.close()
    pairs = pairs + [(d["v1"], d["v2"]) for d in v1pairs]
    # 机器那份才撤；两份都是人裁（v1 时代也有人裁）而字不同的，是人与人的分歧，留给体检
    todo = [(m, h) for m, h in pairs if not _prov_class(prov.get(m)).startswith("human")]
    if not dry_run and todo:
        db = GlyphDB(str(db_path))
        try:
            for m, _h in todo:
                evict_instance(db, m)
            db.conn.commit()
        finally:
            db.close()
    kept = [d for d in v1pairs if _prov_class(prov.get(d["v1"])).startswith("human")
            and d["v1_char"] != d["v2_char"]]
    return {"dry_run": dry_run, "pairs": len(pairs), "evicted": len(todo),
            "v1_pairs": len(v1pairs),
            "v1_conflicts": [d for d in v1pairs if d["v1_char"] != d["v2_char"]],
            "human_vs_human_kept": kept,
            "ids": [m for m, _ in todo]}


# ── 对账：库 × 裁决 / 排除名单 / 管线 / 字块（2026-09-26，H 人裁单写者任务书件 3）─────
#
# 原是一次性脚本 `scripts/glyph_crosscheck.py`（`b162e64` 2026-09-26 首次跑），
# 挪进来做成 `guji check ledger <book>` 常规命令，`scripts/glyph_crosscheck.py`
# 改薄成兼容外壳（见该文件），行为不变、只是从「跑一次的脚本」变成「随时能跑的口径」。

def _cell_of(iid: str, v1_ids: set[str], v1_map: dict[str, str]) -> str | None:
    """实例 id → 现在的字位编号。`v1_map` 是按形状确认过的现格（`glyph_v1_rekey.py`
    一类工具的输出），没给就按 `slot = idx + 1` 猜（`v1_guess`，见调用方）。"""
    if iid in v1_map:
        return v1_map[iid]
    p = iid.split(":")
    if p[0] == "v2" and len(p) == 5:
        return ":".join(p[1:])
    if p[0] == "v1" and len(p) == 5:            # 重键后留在 idx 坐标的 v1（glyph_v1_rekey.py）
        p = p[1:]
        return f"{p[0]}:{p[1]}:{p[2]}:{int(p[3]) + 1}" if p[3].isdigit() else None
    if len(p) == 4:
        if iid in v1_ids and p[3].isdigit():
            return f"{p[0]}:{p[1]}:{p[2]}:{int(p[3]) + 1}"
        return iid
    return None


def _latest_confirms(root: Path) -> dict[str, dict]:
    """每格最新一条定字类裁决（confirm 事件，含 v=not_a_char / skip / damaged / seg_defect）。"""
    out: dict[str, dict] = {}
    from ..core.event_files import iter_event_dicts
    for e in iter_event_dicts(root / "events"):              # 换图源的页表 rev 判据在这里一并生效
        if e.get("kind") != "confirm":
            continue
        k = e["target"]["key"]
        if k.startswith("v2:"):
            k = k[3:]
        p = e.get("payload") or {}
        v = p.get("v") or "confirm"
        if v == "seg_defect" and k in out:
            # 切分缺陷与定字是两件事：只补记，不盖掉定字
            out[k].setdefault("seg_defect", p.get("quality"))
            continue
        prev = out.get(k)
        if prev is None or (e.get("ts") or "") >= prev["ts"]:
            out[k] = {"ts": e.get("ts") or "", "v": v, "shape": p.get("shape") or p.get("char"),
                      "event": e["id"], "note": p.get("note")}
    return out


def _pipeline_decisions(book_dirs: list[Path]) -> dict[str, dict]:
    out = {}
    for d in book_dirs:
        f_dir = final_dir(d.parent, d.name)               # char_decide/ 优先，其次 seed_admit/
        if f_dir is None:
            continue
        for f in sorted(f_dir.glob("p*.json")):
            doc = final_page_dict(json.load(open(f, encoding="utf-8")))
            for c in doc.get("columns", []):
                for ch in c.get("chars", []):
                    out[ch["id"]] = {"admit": ch.get("admit"), "char": ch.get("char"),
                                     "channel": ch.get("channel"), "provenance": ch.get("provenance"),
                                     "doubts": ch.get("doubts")}
    return out


def crosscheck(db_path: str | Path, *, book: str | None = None, drift: bool = False,
              v1_map: dict[str, str] | None = None) -> dict:
    """库里的刻例，与这一格现在的裁决 / 排除名单 / 管线决定 / 字块图是否还对得上。

    读当前 `GUJI_WORKSPACE`（或其覆盖）下的 `feedback/`、`config/crop_exclusions.jsonl`、
    `products/`——所以是**只读体检**，不改任何东西。`book` 给了就只留该书前缀的发现
    （一个工作区常常挂着好几本书，如四庫 vol01–vol10 共用一个 `glyph.db`）。

    返回 `{"n_lib": 库里非字体来源的刻例数（给了 book 就只数这本书的）, "findings": [...],
    "counts": Counter, "drift_missing": --drift 时缓存里找不到字块图的条数（None 表示没跑 --drift）}`。
    """
    from ..core.volume_alias import alias_map, key_to_book
    from ..core.workspace import exclusions_path, feedback_root, products_root
    try:
        _amap = alias_map(None)
    except (OSError, ValueError):
        _amap = {}

    c = connect_ro(db_path)
    try:
        v1 = _v1_sources(c)
        lib = c.execute(
            "SELECT e.instance_id, g.char, i.semantic, a.provenance, a.admitted_at "
            "FROM exemplars e JOIN glyphs g USING(glyph_id) JOIN instances i ON i.instance_id=e.instance_id "
            "LEFT JOIN admissions a ON a.instance_id=e.instance_id "
            "WHERE g.edition_tag NOT LIKE 'font:%'").fetchall()

        v1_map = v1_map or {}
        excl: dict[str, dict] = {}
        ep = exclusions_path()
        if ep.exists():
            for ln in open(ep, encoding="utf-8"):
                if ln.strip():
                    d = json.loads(ln)
                    excl[d["instance_id"]] = d
        conf = _latest_confirms(feedback_root())
        pr = products_root()
        pipe = _pipeline_decisions([d for d in pr.iterdir() if d.is_dir()]) if pr.exists() else {}

        findings = []
        n_lib = 0
        for iid, ch, sem, prov, at in lib:
            cell = _cell_of(iid, v1, v1_map)
            if not cell:
                continue
            if book and key_to_book(cell, book, _amap) is None:
                continue
            n_lib += 1
            human = _prov_class(prov) == "human"
            base = {"instance_id": iid, "cell": cell, "char": ch, "provenance": prov, "admitted_at": at,
                    "v1_guess": iid in v1 and iid not in v1_map}
            x = excl.get(cell)
            if x and x.get("origin") == "human" and x.get("reason") in ("not_a_char", "damaged", "figure", "unrec"):
                findings.append({**base, "check": "excluded", "why": x.get("reason"),
                                 "evidence": x.get("source_event") or x.get("note")})
            v = conf.get(cell)
            if human and v and (x is None or x.get("origin") != "human"):
                if v["v"] in ("not_a_char", "damaged", "skip", "figure", "unrec"):
                    findings.append({**base, "check": "verdict", "why": f"latest:{v['v']}",
                                     "evidence": v["event"]})
                elif v["v"] == "confirm" and v["shape"] and v["shape"] != ch and (v["ts"] or "") > (at or ""):
                    findings.append({**base, "check": "verdict", "why": f"latest:{v['shape']}",
                                     "evidence": v["event"], "note": v.get("note")})
            if v and v.get("seg_defect"):
                findings.append({**base, "check": "excluded", "why": f"seg_defect:{v['seg_defect']}",
                                 "evidence": v["event"]})
            if not human and cell in pipe and not base["v1_guess"]:
                d = pipe[cell]
                if not d["admit"]:
                    findings.append({**base, "check": "pipeline", "why": "no_longer_admitted",
                                     "evidence": {k: d[k] for k in ("channel", "doubts")}})
                elif d["char"] and d["char"] != ch:
                    findings.append({**base, "check": "pipeline", "why": f"now:{d['char']}",
                                     "evidence": {k: d[k] for k in ("channel", "provenance")}})

        drift_missing = None
        if drift:
            import cv2
            from .canonical import to_canonical
            from .glyph_db import _unpng
            from .normalize import normalize_patch
            from .verify import verify_pair_elastic
            from ..products.cache import ImageCache
            from ..utils.binarized import binarize_page
            from ..utils.image_io import imread
            from ..products.alt_view import resolve_patch_key
            cache = ImageCache()
            drift_missing = 0
            for iid, ch, sem, prov, at in lib:
                cell = _cell_of(iid, v1, v1_map)
                if not cell or iid in v1:
                    continue
                if book and key_to_book(cell, book, _amap) is None:
                    continue
                b, pg, col, slot = cell.split(":")
                from ..utils.cellkey import split_slot
                s, sub = split_slot(slot)         # 子列 0–2 个字母（嵌套小注 ba／bb）
                key = resolve_patch_key(b, f"p{int(pg):04d}c{int(col):02d}s{s}{sub}")   # alt_cut 换列
                path = cache.get(b, "char_patch", key)
                if path is None:
                    drift_missing += 1
                    continue
                img = imread(str(path), cv2.IMREAD_GRAYSCALE)
                if img is None:
                    continue
                cur = normalize_patch(to_canonical(binarize_page(img, edge_margin=0)))
                row = c.execute("SELECT data FROM derived WHERE instance_id=? AND kind='norm'",
                                (iid,)).fetchone()
                if not row:
                    continue
                f1 = float(verify_pair_elastic(_unpng(row[0]), cur).f1)
                if f1 < 0.80:
                    findings.append({"instance_id": iid, "cell": cell, "char": ch, "provenance": prov,
                                     "admitted_at": at, "check": "drift", "why": f"cov={f1:.3f}"})
    finally:
        c.close()

    return {"n_lib": n_lib, "findings": findings,
            "counts": dict(Counter(x["check"] for x in findings)),
            "drift_missing": drift_missing}
