"""出口闸选线（gates/line_trial）：判法、取数钩子、产物形状、TRIAL_REV 守卫。CV1 2026-12-24。"""

from __future__ import annotations

import pytest

from open_guji_cv.gates import line_trial as lt


def _m(n_adm=13, jz=10, cells=300, lost=(), gate=True, adm=True):
    return {"admitted": adm, "n_admitted": n_adm, "jiazhu": jz, "cells": cells, "edge_lost": list(lost), "gate_admitted": gate}


# ── 判法（CV0 12-24 写死） ───────────────────────────────────────────────
def test_decide_both_admitted_uses_new_when_not_worse():
    assert lt.decide(_m(), _m())[0] == "new"                          # 两边一样用新线
    assert lt.decide(_m(jz=12), _m(jz=10))[0] == "new"                # 新线夹注更多不算差（也不算好，整字误拆也会变多）
    assert lt.decide(_m(cells=280), _m(cells=300))[0] == "new"        # 只差空白格／总格不算


@pytest.mark.parametrize("new,why", [
    (_m(n_adm=12), "放行列"),
    (_m(jz=9), "夹注格"),
    (_m(lost=[1]), "首末正文列丢"),
])
def test_decide_new_worse_falls_back_to_orig(new, why):
    use, reason = lt.decide(new, _m())
    assert use == "orig" and why in reason


def test_decide_edge_lost_in_both_is_not_new_loss():
    assert lt.decide(_m(lost=[1]), _m(lost=[1, 13]))[0] == "new"       # 023:4：原线本来就丢得更多


def test_decide_gate_rules():
    assert lt.decide(_m(), _m(gate=False, n_adm=0, jz=0))[0] == "new"  # 只新线过闸（023:4、145 原线被拒）
    assert lt.decide(_m(gate=False, n_adm=0, jz=0), _m())[0] == "orig"  # 只原线过闸
    assert lt.decide(_m(gate=False), _m(gate=False))[0] == "new"        # 两臂都拒：用新线，保持原拒因


def test_arm_metrics_counts_body_admitted_jiazhu_and_edge_loss():
    geom = {"admitted": True, "columns": [
        {"col": 1, "col_kind": "banxin", "admitted": False},
        {"col": 2, "col_kind": "body", "admitted": True},
        {"col": 3, "col_kind": "body", "admitted": True}]}
    cells = {"columns": [
        {"col": 2, "cells": [{"kind": "char"}, {"kind": "jiazhu_a"}, {"kind": "jiazhu_b"}, {"kind": "blank"}]},
        {"col": 3, "cells": [{"kind": "blank"}]}]}
    m = lt.arm_metrics(geom, cells)
    assert m["n_admitted"] == 2 and m["jiazhu"] == 2 and m["cells"] == 3
    assert m["edge_lost"] == [1, 3]        # 首列判版心；末列只有空白格＝丢


# ── 产物形状：没改过线的页逐字节不变 ───────────────────────────────────────
def _borders(orig=None):
    from open_guji_cv.products.kinds.borders import Borders, HLineRec, VLineRec
    v = [VLineRec(x_at_top=100.0 * i, slope=0.0) for i in range(4)]
    return Borders(width=400, height=500, expected_cols=3, top=HLineRec(y_at_right=10, slope=0, kind="k"),
                   bottom=HLineRec(y_at_right=480, slope=0, kind="k"), verticals=v, orig=orig)


def test_borders_without_orig_dump_has_no_orig_key():
    assert "orig" not in _borders().model_dump(mode="json")
    assert _borders({"by": "recenter", "borders": {}, "lines": []}).model_dump(mode="json")["orig"]["by"] == "recenter"


def test_manifest_without_lines_use_dump_unchanged():
    from open_guji_cv.products.kinds.border_detect_gate import BorderDetectGateManifest
    d = BorderDetectGateManifest(page=1, admitted=True, n_cols=3, expected_cols=3).model_dump(mode="json")
    assert "lines_use" not in d and "lines_trial" not in d
    d2 = BorderDetectGateManifest(page=1, admitted=True, n_cols=3, expected_cols=3, lines_use="orig",
                                  lines_trial={"use": "orig"}).model_dump(mode="json")
    assert d2["lines_use"] == "orig"


# ── 取数钩子 ─────────────────────────────────────────────────────────────
class _Ctx:
    def __init__(self, borders, manifest=None, li=None):
        self._b, self._m, self._li = borders, manifest, li

    def raw_product(self, kind, page):
        if kind == "borders":
            return self._b
        if kind == "border_detect_gate_manifest":
            if self._m is None:
                raise FileNotFoundError(kind)
            return self._m
        if kind == "line_index":
            return self._li
        raise AssertionError(kind)


def _orig_borders():
    ob = _borders().model_dump(mode="json")
    ob["verticals"][1]["x_at_top"] = 123.0
    return _borders({"by": "recenter", "borders": ob, "lines": []})


def test_view_passthrough_without_orig():
    b = _borders()
    assert lt._view_borders(_Ctx(b), 1, b) is b


def test_view_raises_when_orig_but_no_manifest():
    b = _orig_borders()
    with pytest.raises(RuntimeError, match="manifest"):
        lt._view_borders(_Ctx(b), 1, b)


def test_view_uses_orig_only_when_lines_use_orig():
    from open_guji_cv.products.kinds.border_detect_gate import BorderDetectGateManifest
    b = _orig_borders()
    mk = lambda use: BorderDetectGateManifest(page=1, admitted=True, n_cols=3, expected_cols=3, lines_use=use)  # noqa: E731
    assert lt._view_borders(_Ctx(b, mk("new")), 1, b) is b
    got = lt._view_borders(_Ctx(b, mk("orig")), 1, b)
    assert got.verticals[1].x_at_top == 123.0 and got.orig is None


def test_override_beats_manifest_during_gate_run():
    b = _orig_borders()
    ctx = _Ctx(b)
    ctx._lines_override = {1: "orig"}
    assert lt._view_borders(ctx, 1, b).verticals[1].x_at_top == 123.0
    lt.clear_override(ctx, 1)
    with pytest.raises(RuntimeError):
        lt._view_borders(ctx, 1, b)


def test_pick_lines_none_without_orig():
    b = _borders()
    assert lt.pick_lines(_Ctx(b), 1, object()) is None


def test_pick_lines_trial_error_falls_back_to_new_with_reason(monkeypatch):
    from open_guji_cv.products.kinds.line_index import LineIndex
    b = _orig_borders()
    li = LineIndex(page=1, width=400, height=500, em=None, pitch=None, n_body=0)

    def boom(*a, **k):
        raise ValueError("试跑炸了")
    monkeypatch.setattr(lt, "_run_arm", boom)
    out = lt.pick_lines(_Ctx(b, li=li), 1, object())
    assert out["use"] == "new" and "trial_error" in out["why"] and "试跑炸了" in out["why"]


def test_pick_lines_is_deterministic_given_arm_metrics(monkeypatch):
    """同一输入两次选线结果相同（续跑不翻转的前提）。"""
    from open_guji_cv.products.kinds.line_index import LineIndex
    b = _orig_borders()
    li = LineIndex(page=1, width=400, height=500, em=None, pitch=None, n_body=0)
    arms = iter([_m(jz=5), _m(jz=9)] * 2)
    monkeypatch.setattr(lt, "_run_arm", lambda *a, **k: next(arms))
    a = lt.pick_lines(_Ctx(b, li=li), 1, object())
    c = lt.pick_lines(_Ctx(b, li=li), 1, object())
    assert a == c and a["use"] == "orig"


# ── TRIAL_REV 守卫：试跑用到的几步判定代码变了，必须升 TRIAL_REV ──────────────
TRIAL_CODE_PINS = {
    "column_warp": "b002a170f83ad226",
    "column_band": "bcb5f8c6c81faad4",
    "column_end": "be820c757326c740",
    "column_geometry": "ef7da1536d04ba67",
    "row_segment": "a4ffb06d9560e4c7",
}
TRIAL_REV_PINNED = 1


def test_trial_rev_bumped_when_trial_step_code_changes():
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.engine import code_hash
    from open_guji_cv.core.step import STEPS
    now = {s: code_hash(STEPS[s]) for s in lt.TRIAL_STEPS}
    changed = {s: (TRIAL_CODE_PINS.get(s), h) for s, h in now.items() if TRIAL_CODE_PINS.get(s) != h}
    if changed:
        assert lt.TRIAL_REV != TRIAL_REV_PINNED, (
            f"试跑用到的步骤代码变了 {changed}，出口闸选线的结果可能随之变：升 gates/line_trial.TRIAL_REV，"
            "并把本文件的 TRIAL_CODE_PINS／TRIAL_REV_PINNED 更新成现值（带 orig 的页闸指纹因此过期重选）")
    else:
        assert lt.TRIAL_REV == TRIAL_REV_PINNED
