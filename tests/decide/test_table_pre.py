"""table_pre：表格格放行前筛证据（只出证据、不放行）。条件逐位对应 ai-team 汉书表通道 v3 冻结（v2＋C10）。"""
from __future__ import annotations

import numpy as np

import open_guji_cv.steps  # noqa: F401  —— 注册步骤
from open_guji_cv.impl.table import table_pre as TP
from tests.helpers import make_book, make_ctx, page_chars

GROUPS = {"己": {"g1"}, "已": {"g1"}}


def _cell(i, slot, ch, box, *, sim=0.99, lead=0.05, c3=None, a3=None, traits=None, strip=0, row=1, incol=1, **kw):
    return {"id": f"b:1:{1000000 + (strip + 1) * 10000 + row * 100 + incol}:{slot}", "strip": strip, "row": row, "incol": incol, "slot": slot,
            "bbox_page": list(box), "a3": a3 or [[ch, sim], ["甲", 0.5], ["乙", 0.4]], "c3": {"ch": c3 or ch, "sim": 0.9},
            "fin": {"ch": ch, "sim": sim, "lead": lead}, "traits": traits or {}, "touch": False, "cross": False, "sig": None, **kw}


def _page():
    """两格同列、间距大，字都是「王」「大」之外的普通字，通道应全过。"""
    return [_cell(0, 1, "國", (100, 100, 150, 150)), _cell(1, 2, "朝", (100, 200, 150, 250))]


GRAY = np.full((400, 300), 255, np.uint8)


def _eval(cells, match=lambda img: (None, 0.0), gray=GRAY):
    return TP.evaluate_page(cells, gray, GROUPS, match)


def test_clean_cells_pass_and_codes_empty():
    out = _eval(_page())
    assert all(v["pass_v3"] and v["abstain"] == [] for v in out.values())
    assert out[_page()[0]["id"]]["cand"] == "國" and out[_page()[0]["id"]]["src"] == "glyph_analyzer"


def test_each_code_reported_not_just_first():
    cells = _page()
    cells[0]["fin"] = {"ch": "國", "sim": 0.90, "lead": 0.01}          # C1
    cells[0]["c3"] = {"ch": "園"}                                      # C2
    out = _eval(cells)
    assert out[cells[0]["id"]]["abstain"] == ["C1", "C2"] and not out[cells[0]["id"]]["pass_v3"]
    assert out[cells[1]["id"]]["abstain"] == []


def test_one_stroke_group_and_numeral_grammar():
    a = _cell(0, 1, "二", (100, 100, 150, 150))                        # C3 一两笔字
    b = _cell(1, 2, "已", (100, 200, 150, 250))                        # C4 字组
    c = _cell(2, 1, "五", (200, 100, 250, 150), row=2)                 # 数字串「五五五」语法 OK；单独「五」过
    d = _cell(3, 1, "十", (200, 200, 250, 250), row=3)                 # 一两笔字
    out = _eval([a, b, c, d])
    assert "C3" in out[a["id"]]["abstain"] and "C4" in out[b["id"]]["abstain"] and "C3" in out[d["id"]]["abstain"]
    x = _cell(4, 1, "百", (50, 50, 90, 90), row=5)
    y = _cell(5, 2, "三", (50, 100, 90, 140), row=5)
    z = _cell(6, 3, "四", (50, 150, 90, 190), row=5)                   # 「百三四」不是合法数字串 → C6
    out2 = _eval([x, y, z])
    assert all("C6" in out2[k["id"]]["abstain"] for k in (x, y, z))


def test_neighbour_frame_c8_and_merge_c10():
    top = _cell(0, 1, "口", (100, 100, 150, 120), traits={})
    bot = _cell(1, 2, "口", (100, 130, 150, 152))                      # 上下间距 10：C8 不拦（>4/6），C10 合并识别要拦
    out = _eval([top, bot], match=lambda img: ("吕", 0.99) if img.shape[0] > 40 else ("口", 0.99))
    assert "C8" not in out[bot["id"]]["abstain"] and "C10" in out[bot["id"]]["abstain"]
    assert out[bot["id"]]["merge"] == {"nb": "口", "char": "吕", "cov": 0.99}
    out2 = _eval([top, bot], match=lambda img: ("口", 0.99))           # 合并后读成本格／邻格字：不拦
    assert "C10" not in out2[bot["id"]]["abstain"]
    left = _cell(0, 1, "斤", (100, 200, 120, 250), row=2)
    right = _cell(1, 1, "栗", (125, 200, 170, 250), row=2, incol=2)    # 左右间距 5 ≤ 8：C8a
    out3 = _eval([left, right])
    assert "C8" in out3[left["id"]]["abstain"] and out3[left["id"]]["c8"] == "C8a"


def test_no_image_or_matcher_never_counts_as_pass():
    cells = _page()
    assert not any(v["pass_v3"] for v in TP.evaluate_page(cells, None, GROUPS, None).values())
    out = TP.evaluate_page(cells, GRAY, GROUPS, None)
    assert all(v.get("no_matcher") and not v["pass_v3"] for v in out.values())


def test_step_registered_default_off_and_empty(tmp_path):
    from open_guji_cv.core.pipeline import list_pipelines, load_pipeline
    from open_guji_cv.core.step import STEPS
    assert "table_pre" in STEPS and STEPS["table_pre"].spec.produces == ("table_pre",)
    assert not any("table_pre" in load_pipeline(pid).steps for pid in list_pipelines())     # 不在任何缺省管线
    ctx = make_ctx(tmp_path, make_book("tp"), raw={1: GRAY})
    res = STEPS["table_pre"].run_page(ctx, 1)["table_pre"]
    assert res.page == 1 and res.cells == [] and "cells" not in res.model_dump()
    assert "enabled" not in STEPS["table_pre"].spec.params().model_dump()     # 关着不进参数 dump


def test_hold_pass_still_demotes_table_cells_whatever_table_pre_says():
    """table_hold_pass 与 table_pre 无关：表格格仍一律不放行（table_pre 只是证据）。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps.seed_admit_cell_state import table_hold_pass
    rec = NS(admit=True, provenance="auto", channel="iron", evidence={}, doubts=[], char="國")
    col = NS(col=1010101, chars=[rec])
    n = table_hold_pass(NS(log=lambda m: None), 1, NS(columns=[col]))
    assert n == 1 and not rec.admit


def test_rec_carries_bbox_and_img_sha_for_identity():
    """身份走 u 账，框只当配对位置串；金标存档要物理坐标与原图 sha（GM2 12-22）。"""
    from open_guji_cv.products.kinds.table_pre import PageTablePre, TablePreRec
    pg = PageTablePre(page=3, img_sha256="ab" * 32, cells=[TablePreRec(id="10:3:1010101:1", bbox_page=[133.0, 299.0, 194.0, 376.0])])
    d = PageTablePre.model_validate(pg.model_dump())
    assert d.img_sha256 == "ab" * 32 and d.cells[0].bbox_page == [133.0, 299.0, 194.0, 376.0]


def test_c11_half_gate_not_in_pass_v3_but_in_pass_v4():
    """C11 半字门：min(hr_row,hr_col)<0.7，或候选在小字集且 <0.85；不进 pass_v3，pass_v4＝pass_v3 且无 C11；sig 缺记 no_sig 且 pass_v4 不给过。"""
    cells = _page()
    cells[0]["sig"] = {"hr_row": 1.3, "hr_col": 1.4}                    # 整字
    cells[1]["sig"] = {"hr_row": 0.6, "hr_col": 1.2}                    # <0.7
    out = _eval(cells)
    a, b = out[cells[0]["id"]], out[cells[1]["id"]]
    assert a["pass_v3"] and a["pass_v4"] and "C11" not in a["abstain"]
    assert b["pass_v3"] and not b["pass_v4"] and b["abstain"] == ["C11"] and b["c11"] == {"min_hr": 0.6, "why": "low"}
    # 小字集：0.8 在 [0.7,0.85) → 口 触发、國 不触发
    c1 = _cell(0, 1, "口", (100, 100, 150, 150), sig={"hr_row": 0.8, "hr_col": None})
    c2 = _cell(1, 2, "國", (100, 200, 150, 250), sig={"hr_row": 0.8, "hr_col": None})
    o2 = _eval([c1, c2])
    assert o2[c1["id"]]["abstain"] == ["C11"] and o2[c1["id"]]["c11"]["why"] == "small_char"
    assert o2[c2["id"]]["pass_v4"] and o2[c2["id"]]["abstain"] == []
    # 没有 sig（_page 里 sig=None）：不判、记 no_sig、pass_v4 不给过，pass_v3 不受影响
    o3 = _eval(_page())
    assert all(v["pass_v3"] and not v["pass_v4"] and v["no_sig"] and v["abstain"] == [] for v in o3.values())


# ── 按需 3c（glyph_candidate_late／glyph_final）：缺产物报错，不静默打 C2（CV4 12-23，CV0 定转正条件）──────────

def _stub_ctx(prods: dict, late_on: bool):
    from types import SimpleNamespace as NS

    class _Ctx:
        def product(self, kind, page):
            if kind not in prods:
                raise KeyError(kind)
            return prods[kind]

        def params_for(self, step):
            return NS(enabled=late_on and step.spec.id == "glyph_candidate_late")
    return _Ctx()


def _prods(late: bool):
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.read import CandRec, CandTrigger, ColumnCand, PageCand
    from open_guji_cv.core.table_cols import TABLE_COL_BASE
    col = TABLE_COL_BASE + 10101
    ids = [f"b:1:{col}:1", f"b:1:{col}:2"]
    chars = [NS(id=i, slot=k + 1, bbox_page=[100, 100 + 100 * k, 150, 150 + 100 * k], flags=[], sig=None) for k, i in enumerate(ids)]
    ci = NS(columns=[NS(col=col, chars=chars)])
    fin = NS(columns=[NS(chars=[NS(id=i, cands=[NS(char=ch, evidence={"a": {"sim": 0.99}}), NS(char="甲", evidence={"a": {"sim": 0.5}})],
                                   traits={}) for i, ch in zip(ids, "國朝")])])
    fin.__dict__["by_id"] = lambda: {r.id: r for c in fin.columns for r in c.chars}
    gm = NS(columns=[NS(chars=[NS(id=i, candidates=[[ch, 0.99]]) for i, ch in zip(ids, "國朝")])])
    prods = {"char_index": ci, "glyph_analyzer": fin, "glyph_match": gm}
    if late:
        # 只触发第一格；第二格没触发
        pc = PageCand(page=1, columns=[ColumnCand(col=col, chars=[CandRec(id=ids[0], slot=1, cands=[["國", 0.9]])])],
                      trigger=CandTrigger(rule="post_decide_v2", ids=[ids[0]], n_cells=2))
        prods.update({"glyph_candidate_late": pc, "glyph_final": fin})
    return prods, ids


def test_late_3c_reads_final_and_marks_not_triggered_not_c2():
    from open_guji_cv.steps.table_pre import _cells
    prods, ids = _prods(late=True)
    cells = {c["id"]: c for c in _cells(_stub_ctx(prods, True), 1)}
    assert cells[ids[0]]["c3"] == {"ch": "國", "sim": 0.9}
    assert cells[ids[1]]["c3"] == {"ch": None, "not_triggered": True}
    out = _eval(list(cells.values()))
    assert out[ids[0]]["abstain"] == [] and out[ids[0]]["pass_v3"]
    assert "C2" not in out[ids[1]]["abstain"] and out[ids[1]]["c3_not_triggered"] and not out[ids[1]]["pass_v3"]   # 没有 3c 证据不算过


def test_late_3c_missing_products_raise_instead_of_silent_c2():
    import pytest
    from open_guji_cv.steps.table_pre import _cells
    prods, _ = _prods(late=True)
    for kind in ("glyph_candidate_late", "glyph_final"):
        bad = {k: v for k, v in prods.items() if k != kind}
        with pytest.raises(ValueError, match=kind):
            _cells(_stub_ctx(bad, True), 1)
    # 触发集合里的格却没有 3c 记录：产物不完整，也报错
    pc = prods["glyph_candidate_late"]
    pc.columns[0].chars.clear()
    with pytest.raises(ValueError, match="没有 3c 记录"):
        _cells(_stub_ctx(prods, True), 1)


def test_full_3c_book_without_glyph_candidate_raises():
    import pytest
    from open_guji_cv.steps.table_pre import _cells
    prods, _ = _prods(late=False)
    with pytest.raises(ValueError, match="glyph_candidate"):
        _cells(_stub_ctx(prods, False), 1)
