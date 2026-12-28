# -*- coding: utf-8 -*-
"""笔画归属表（2026-12-25）：管线自己出的「这几条格界该挪」，第二遍切字时读。算法见 `seg/stroke_owner.py`，出表见 `ops/stroke_moves_gen.py`。

一横归上字还是归下字要看整理本（第四步对位），切字在第二步，所以管线跑两遍：第一遍照常到第四步，`guji-cv pipeline` 接着出本表，
再只把表变了的页从 `row_segment` 重跑一遍。

- 文件：`corpus/stroke_moves/<册>.jsonl`，一页一行 `{"page": 24, "in": 输入摘要, "rows": [备选行…]}`；看过、没有要挪的页也记一行（`rows` 空），
  输入没变下次就不重看。行的写法同 `row_segment.alt_cuts` 表的 `lines` 行。随 corpus 进中心库，换机器重跑不用重出。
- 指纹：有行的页在 `row_segment` 的指纹里多一个按页键 `stroke_moves`（那几行的摘要）；没有行的页、没有表的册，指纹逐位不变。
- 丢表防护（2026-12-28）：本页上一版产物带着笔画归属的备选列、现在的表里却没有本页的记录 → `row_segment` 本页报错停下
  （`check_not_lost`），不静默按没表重切。表进中心库之前换过机器、清过工作区都会这样。
- 开关：`row_segment.stroke_moves`（缺省开；写 false 则不出表、不读表）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

DIR = "stroke_moves"
_CACHE: dict = {}


def table_path(book_id: str) -> Path | None:
    """本册的表；没有工作区时 None。"""
    from .workspace import corpus_dir
    d = corpus_dir()
    return None if d is None else d / DIR / f"{book_id}.jsonl"


def load(book_id: str) -> dict[int, dict]:
    """`{页: {"page", "in", "rows"}}`；没有表 → 空。按文件签名缓存。"""
    p = table_path(book_id)
    if p is None or not p.is_file():
        return {}
    st = p.stat()
    key = (str(p), st.st_mtime_ns, st.st_size)
    if _CACHE.get("key") != key:
        rows = (json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip())
        _CACHE.update(key=key, table={int(r["page"]): r for r in rows})
    return _CACHE["table"]


def page_rows(book_id: str, page: int) -> dict[int, dict]:
    """本页要挪的列 `{列: 行}`。"""
    return {int(r["col"]): r for r in (load(book_id).get(page) or {}).get("rows") or []}


FLAG = "stroke_move："     # 备选列旗的开头（row_segment `ALT_STROKE_FLAG`）


def flagged_cols(product: dict | None) -> set[int]:
    """一页 `row_segment` 产物（原始 json）里带笔画归属备选列的列号。"""
    cells = (product or {}).get("cells") or {}
    return {int(c["col"]) for c in cells.get("alt_columns") or [] if any(str(f).startswith(FLAG) for f in c.get("flags") or [])}


def check_not_lost(book_id: str, page: int, previous: dict | None, other_cols: set[int] = frozenset()) -> None:
    """上一版读过表、这次表里没有本页记录 → 报错。`other_cols`：本页由 `alt_cuts` 表挪界的列（同一个旗，不算本表的）。
    表里有本页记录（含空 rows＝重看过、不用挪）就放行。"""
    cols = sorted(flagged_cols(previous) - set(other_cols))
    if not cols or page in load(book_id):
        return
    raise RuntimeError(
        f"笔画归属表丢了：{book_id} 第 {page} 页上一版按表出过备选列（列 {','.join(map(str, cols))}），现在的表里没有本页记录"
        f"（{table_path(book_id)}）。先把表拿回来（guji db pull），或 `guji stroke-moves {book_id} --pages {page}` 重出；"
        "确实不要这道修正，就在书配置写 row_segment.stroke_moves: false。")


def token(step_id: str, params, book_id: str, page: int) -> str | None:
    """进 `row_segment` 指纹的按页键；别的步、开关关着、本页没有行 → None（不写键）。"""
    if step_id != "row_segment" or not getattr(params, "stroke_moves", False):
        return None
    rows = page_rows(book_id, page)
    if not rows:
        return None
    return hashlib.sha256(json.dumps([rows[c] for c in sorted(rows)], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def update(book_id: str, pages: dict[int, dict]) -> list[int]:
    """把 `pages`（页 → 记录）并进本册的表，返回 `rows` 变了的页。"""
    p = table_path(book_id)
    if p is None:
        raise RuntimeError("笔画归属表要写进工作区的 corpus/：没有工作区（设 GUJI_WORKSPACE）")
    old = load(book_id)
    changed = [pg for pg, r in sorted(pages.items()) if ((old.get(pg) or {}).get("rows") or []) != r["rows"]]
    new = {**old, **pages}
    if new != old:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(new[pg], ensure_ascii=False) + "\n" for pg in sorted(new)), encoding="utf-8")
        tmp.replace(p)
    return changed
