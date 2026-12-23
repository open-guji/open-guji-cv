"""col_kind_pages 点名保险（open_guji_cv/core/col_kind_guard.py）：17 页已核点名全过、15 页无版心页误点全拦。"""
import json
from pathlib import Path

from open_guji_cv.core import col_kind_guard as G

FIX = json.loads((Path(__file__).parent / "fixtures" / "col_kind_guard_pages.json").read_text(encoding="utf-8"))["rows"]


def _cols(row):
    """用 fixture 的计数造 char_decide 列（只有计数，字内容用占位）。"""
    n, adm = row.get("n", 0), row.get("admit", 0)
    chars = [{"id": f"{row['book']}:{row['page']}:{row['col']}:{i + 1}", "char": "字", "admit": i < adm, "provenance": "match"} for i in range(n)]
    return [{"col": row["col"], "chars": chars, "error": None if n else "弹性 DP 无解"}]


def _run(rows, decisions=None, reasons=None):
    """每行单独查（页号会跨册重复，如 06:164 与 08:164）。"""
    out = []
    for r in rows:
        out += G.check({r["page"]: [r["col"]]}, lambda p, r=r: _cols(r), decisions, reasons)
    return out


def test_17_declared_pages_all_pass():
    rows = [r for r in FIX if r["grp"] == "decl17"]
    assert len(rows) == 17
    # 14:111 的「書」是 AI 级放行（事件 level=ai），provenance 写 human：不能误拦
    ai_event = [{"cell_key": "14:111:8:5", "level": "ai", "kind": "confirm", "value": "書"}]
    res = _run(rows, ai_event)
    assert [f.line() for f in res if f.blocked] == []
    assert max(r["admit"] for r in rows) < G.ADMIT_MIN


def test_15_no_banxin_pages_all_blocked():
    rows = [r for r in FIX if r["grp"] == "nobanxin"]
    assert len(rows) == 15
    res = _run(rows)
    assert all(f.blocked for f in res), [f.line() for f in res if not f.blocked]
    kinds = {tuple(f.why) for f in res}
    assert kinds == {("admitted",), ("no_cells",)}      # 6 页有 21–42 个已放行字，9 页是 0 格（弹性 DP 无解）


def test_human_event_blocks_even_with_few_admitted():
    rows = [r for r in FIX if r["grp"] == "decl17" and r["page"] == 34 and r["book"] == "14"][:1]
    human = [{"cell_key": "14:34:1:3", "level": "human", "kind": "confirm", "value": "甲"}]
    res = _run(rows, human)
    assert res[0].why == ["human"] and res[0].blocked


def test_ai_level_and_void_events_do_not_block():
    rows = [r for r in FIX if r["grp"] == "decl17"][:1]
    ev = [{"cell_key": "02:91:7:2", "level": "ai", "kind": "confirm"}, {"cell_key": "02:91:7:3", "level": "human", "kind": "void"}]
    assert not _run(rows, ev)[0].blocked


def test_reason_allows_but_is_still_listed():
    rows = [r for r in FIX if r["grp"] == "nobanxin"][:1]
    p = rows[0]["page"]
    assert _run(rows, reasons={f"{p}:1": "ok"})[0].blocked                       # 理由太短不算
    f = _run(rows, reasons={f"{p}:{rows[0]['col']}": "原图核过：该窗只有版心题字"})[0]
    assert not f.blocked and f.allowed_by
    assert f.why                                                               # 放行记录仍带原因，不静默


def test_missing_pack_page_is_no_evidence():
    res = G.check({5: [3]}, lambda p: None)
    assert res[0].why == ["no_cells"] and res[0].blocked


def test_parse_declared_shapes():
    assert G.parse_declared({"38": {"1": "banxin"}, 49: {8: "banxin", 2: "body"}}) == {38: [1], 49: [8]}
    assert G.parse_declared({"10-11": [8]}) == {10: [8], 11: [8]}
    rows = [{"book": "13", "step": "border_detect", "pages": [38], "set": {"col_kind_pages": {"38": {"1": "banxin"}}}},
            {"book": "13", "step": "border_detect", "pages": [49], "set": {"page_kinds": {"banxin_cols": {"49": [8]}}}}]
    assert G.parse_declared(rows) == {38: [1], 49: [8]}
