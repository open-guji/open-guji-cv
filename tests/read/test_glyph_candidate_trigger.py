"""3c 按需触发：规则纯函数、稀疏产物页头与读口状态（2026-12-21，CV3）。"""
import pytest

from open_guji_cv.products.kinds.read import CandRec, CandTrigger, ColumnCand, PageCand
from open_guji_cv.products.kinds.recog import AdmitRec
from open_guji_cv.steps.glyph_candidate_trigger import DEFAULT_RULE, WEAK_CHANNELS, build_trigger, triggered


def _rows():
    return [
        AdmitRec(id="b:1:1:1", slot=1, admit=True, channel="match_ref"),     # 强一致放行：不触发
        AdmitRec(id="b:1:1:2", slot=2, admit=False),                          # 待审：触发
        AdmitRec(id="b:1:1:3", slot=3, admit=True, channel="context"),        # 弱通道
        AdmitRec(id="b:1:1:4", slot=4, admit=True, channel="human"),          # 人裁（原待审）
        AdmitRec(id="b:1:1:5", slot=5, admit=True, channel="rare_ref"),
        AdmitRec(id="b:1:1:6", slot=6, admit=True, channel=None),             # 没有通道记录的放行：不触发
    ]


def test_unreleased_only():
    assert triggered(_rows(), "post_decide_unreleased_v1") == {"b:1:1:2"}


def test_weak_list_rule_v1():
    assert triggered(_rows(), "post_decide_v1") == {"b:1:1:2", "b:1:1:3", "b:1:1:4", "b:1:1:5"}


def test_reverse_list_is_default_and_new_channels_trigger():
    """v2：只列强通道，其余一律触发（含没有通道记录的、将来新加的通道）。"""
    assert DEFAULT_RULE == "post_decide_v2"
    assert triggered(_rows()) == {"b:1:1:2", "b:1:1:3", "b:1:1:4", "b:1:1:5", "b:1:1:6"}
    new = [AdmitRec(id="b:1:1:9", slot=9, admit=True, channel="some_future_channel")]
    assert triggered(new) == {"b:1:1:9"}
    assert triggered(new, "post_decide_v1") == set()


def test_strong_channel_not_in_weak():
    from open_guji_cv.steps.glyph_candidate_trigger import STRONG_CHANNELS
    assert "match_ref" not in WEAK_CHANNELS and not (STRONG_CHANNELS & WEAK_CHANNELS)


def test_unknown_rule_raises():
    with pytest.raises(ValueError):
        triggered(_rows(), "nope")


def _page(trigger=None):
    cols = [ColumnCand(col=1, chars=[CandRec(id="b:1:1:2", slot=2, cands=[["字", 0.9]])])]
    return PageCand(page=1, model="m", columns=cols, trigger=trigger)


def test_expects_full_product_always_true():
    p = _page()
    assert p.expects("b:1:1:1") and p.expects("b:1:1:99")            # 全格产物：每格都应有


def test_expects_sparse_only_in_ids():
    t = CandTrigger(rule="post_decide_v1", ids=["b:1:1:2"], alt_ids=["b:1:2:1"], n_cells=6)
    p = _page(t)
    assert p.expects("b:1:1:2") and not p.expects("b:1:1:1")          # 没触发的格不算缺
    assert p.expects("b:1:2:1", alt=True) and not p.expects("b:1:2:1")


def test_full_bytes_unchanged_and_old_product_readable():
    assert "trigger" not in _page().model_dump()                      # 全格跑：不落盘，旧包逐字节同
    old = {"page": 1, "model": "m", "columns": [{"col": 1, "chars": [{"id": "b:1:1:2", "slot": 2, "cands": [["字", 0.9]]}]}]}
    p = PageCand.model_validate(old)
    assert p.trigger is None and p.expects("b:1:1:9")


def test_empty_sparse_page_roundtrip_and_alt_ids_dropped():
    t = build_trigger([], 12)                                         # 0 触发页：ids [] 、columns []，仍写出文件
    d = PageCand(page=3, model="m", columns=[], trigger=t).model_dump()
    assert d["trigger"] == {"rule": "post_decide_v2", "ids": [], "n_cells": 12}   # alt_ids 空不落盘
    assert PageCand.model_validate(d).expects("b:3:1:1") is False


def test_build_trigger_sorted_unique():
    rows = _rows() + [AdmitRec(id="b:1:1:2", slot=2, admit=False)]
    t = build_trigger(rows, 6, alt_rows=[AdmitRec(id="b:1:3:1", slot=1, admit=False)])
    assert t.ids == sorted(set(t.ids)) and t.alt_ids == ["b:1:3:1"] and t.n_cells == 6


def test_late_alt_columns_trigger_only_chosen_alt_cols(monkeypatch):
    """备选列（定字挑中的 `alt_cols`）里的触发格进 `alt_ids`、用备选版字块算 3c，写进 `PageCand.alt_columns`；没挑中的备选列不算。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps import glyph_candidate_late as late
    from open_guji_cv.products.kinds.read import ColumnCand, CandRec

    def rec(i, adm=False, ch=None):
        return NS(id=i, admit=adm, channel=ch)
    ch = lambda i: NS(id=i, cell_type="char")
    chars = NS(columns=[NS(col=1, ok=True, chars=[ch("b:1:1:1")]), NS(col=2, ok=True, chars=[ch("b:1:2:1")])],
               alt_columns=[NS(col=2, ok=True, alt_id=None, chars=[ch("b:1:2:1"), ch("b:1:2:2")],
                               model_copy=lambda update, _s=None: NS(col=2, ok=True, alt_id=None, **update)),
                            NS(col=3, ok=True, alt_id=None, chars=[ch("b:1:3:1")],
                               model_copy=lambda update: NS(col=3, ok=True, alt_id=None, **update))])
    chars.columns = [NS(col=c.col, ok=True, chars=c.chars, model_copy=(lambda col, chs: lambda update: NS(col=col, ok=True, **update))(c.col, c.chars)) for c in chars.columns]
    admit = NS(columns=[NS(col=1, chars=[rec("b:1:1:1", True, "match_ref")]),
                        NS(col=2, chars=[rec("b:1:2:1", False), rec("b:1:2:2", True, "match_ref")])], alt_cols=[2])
    ctx = NS(params_for=lambda step: late.GlyphCandidateLateParams(enabled=True, ocr_fuse=0),
             product=lambda kind, page: chars if kind == "char_index" else admit)
    seen = []
    def fake(self, ctx_, p, columns, ocr_by=None):
        seen.append([(c.col, [r.id for r in c.chars]) for c in columns])
        return [ColumnCand(col=c.col, chars=[CandRec(id=r.id, slot=1, sub="") for r in c.chars]) for c in columns]
    monkeypatch.setattr(late.GlyphCandidateLateStep, "_cands", fake)
    out = late.GlyphCandidateLateStep().run_page(ctx, 1)["glyph_candidate_late"]
    assert out.trigger.ids == [] and out.trigger.alt_ids == ["b:1:2:1"]
    assert out.alt_ran and out.columns == []
    assert [(c.col, [r.id for r in c.chars]) for c in out.alt_columns] == [(2, ["b:1:2:1"])]   # 备选列 3 没被挑中：不算
    assert out.expects("b:1:2:1", alt=True) and not out.expects("b:1:2:2", alt=True) and not out.expects("b:1:1:1")


def test_table_cells_are_always_triggered_by_default_rule():
    """表格格从不自动放行（table_hold_pass 退回待审，只有人裁能放）：未放行或人裁通道（不在强通道）都触发，不用另加「表格格一律触发」。"""
    from types import SimpleNamespace as NS
    rows = [NS(id="t:1:100001:1", admit=False, channel=None), NS(id="t:1:100001:2", admit=True, channel="human")]
    assert triggered(rows, "post_decide_v2") == {"t:1:100001:1", "t:1:100001:2"}


def test_glyph_final_remerges_only_alt_cells_with_late_cands(monkeypatch):
    """glyph_final 备选列：按需 3c 对备选格有记录的用 merge_cell 重合，没记录的取收尾的备选记录；3c 没跑备选时原样取收尾的。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps import glyph_final as gf
    from open_guji_cv.core.step import STEPS

    monkeypatch.setattr(gf, "match_algo", lambda p: "algo")
    monkeypatch.setattr(gf, "_lib_counts", lambda p: {})
    from open_guji_cv.products.kinds.read import FinalRec
    monkeypatch.setattr(gf, "merge_cell", lambda r, near, cal, topk, algo, cand, **kw: FinalRec(id=r.id, slot=1, p_src="merged"))
    rec = lambda i: NS(id=i)
    fin = lambda i: FinalRec(id=i, slot=1, p_src="base")
    col = lambda c, ids: NS(col=c, alt_id=None, chars=[rec(i) for i in ids])

    class Match(NS):
        def with_alt(self, cols, aid=None):
            return NS(columns=[c for c in self.alt_columns if c.col in cols])
    match = Match(columns=[col(1, ["b:1:1:1"]), col(2, ["b:1:2:1"])], alt_columns=[col(2, ["b:1:2:1", "b:1:2:2"])])
    base = NS(columns=[NS(col=1, chars=[fin("b:1:1:1")]), NS(col=2, chars=[fin("b:1:2:1")])],
              alt_columns=[NS(col=2, alt_id=None, chars=[fin("b:1:2:1"), fin("b:1:2:2")])], alt_ran=True)
    late_alt = NS(col=2, alt_id=None, chars=[rec("b:1:2:1")])

    def product(kind, page):
        if kind == "glyph_match":
            return match
        if kind == "glyph_analyzer":
            return base
        if kind == "glyph_candidate_late":
            return NS(by_id=lambda: {}, alt_columns=[late_alt], alt_ran=True)
        raise KeyError(kind)
    ctx = NS(product=product, params_for=lambda step: NS(fuse=None))
    out = gf.GlyphFinalStep().run_page(ctx, 1)["glyph_final"]
    ids = {r.id: r for c in out.alt_columns for r in c.chars}
    assert ids["b:1:2:1"].p_src == "merged"        # 触发格：带 3c 重合
    assert ids["b:1:2:2"].p_src == "base"          # 没触发：收尾原记录


def test_glyph_final_runs_with_real_analyzer_params_and_retired_constants(monkeypatch):
    """glyph_final 走按需路时拿的是**真的** glyph_analyzer 参数（不是只有 fuse 的假对象）：开关清理退役 topk／oog_norm／cand_src／carve
    之后，这里再读已退役的键就 AttributeError（12-23 dev 上出过）。merge_cell 收到的必须是退役前缺省值：TOPK=5、oog=True、cand_src=True、刻形表空。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.steps import glyph_final as gf
    from open_guji_cv.core.step import STEPS
    from open_guji_cv.products.kinds.read import FinalRec

    seen = []
    monkeypatch.setattr(gf, "match_algo", lambda p: "algo")
    monkeypatch.setattr(gf, "_lib_counts", lambda p: {})
    def fake_merge(r, near, cal, topk, algo, cand, **kw):
        seen.append((topk, kw["cand_src"], kw["oog"], kw["carve_map"]))
        return FinalRec(id=r.id, slot=1, p_src="merged")
    monkeypatch.setattr(gf, "merge_cell", fake_merge)
    rec = lambda i: NS(id=i)
    match = NS(columns=[NS(col=1, alt_id=None, chars=[rec("b:1:1:1"), rec("b:1:1:2")])], alt_columns=[])
    base = NS(columns=[NS(col=1, chars=[FinalRec(id="b:1:1:2", slot=2, p_src="base")])], alt_columns=[], alt_ran=False)
    late = NS(by_id=lambda: {"b:1:1:1": rec("b:1:1:1")}, alt_columns=[], alt_ran=False)
    prods = {"glyph_match": match, "glyph_analyzer": base, "glyph_candidate_late": late}
    def product(kind, page):
        if kind in prods:
            return prods[kind]
        raise KeyError(kind)
    real = {sid: STEPS[sid].spec.params() for sid in ("glyph_analyzer", "glyph_match", "glyph_near")}
    ctx = NS(product=product, params_for=lambda step: real[step.spec.id])
    out = gf.GlyphFinalStep().run_page(ctx, 1)["glyph_final"]
    assert [r.p_src for c in out.columns for r in c.chars] == ["merged", "base"]
    assert seen == [(5, True, True, {})]
