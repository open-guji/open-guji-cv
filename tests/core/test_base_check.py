"""底包预检（base_check）：上游闭包与尺寸比较的纯逻辑；整条链路在真包上手核（CV2 12-23）。"""
from types import SimpleNamespace as NS

from open_guji_cv import base_check


class _Pl:
    def __init__(self, edges):
        self.edges = edges
        self.steps = list(edges)

    def upstream(self, sid):
        return self.edges[sid]


def test_upstream_closure_transitive_and_ordered():
    pl = _Pl({"a": [], "b": ["a"], "c": ["a", "b"], "d": ["c"], "e": ["b"]})
    assert base_check.upstream_closure(pl, "d") == ["a", "b", "c"]
    assert base_check.upstream_closure(pl, "e") == ["a", "b"]
    assert base_check.upstream_closure(pl, "a") == []


def test_real_pipeline_char_decide_upstream_has_column_warp():
    from open_guji_cv.core.pipeline import load_pipeline
    pl = load_pipeline("guji_default@grid")
    ups = base_check.upstream_closure(pl, "char_decide")
    assert "column_warp" in ups and "border_detect" in ups and "char_decide" not in ups
    assert ups.index("border_detect") < ups.index("column_warp")


def test_predicted_sizes_matches_warp_column_shape():
    """ColumnMapper 的 out_w／out_h 与 warp_column 输出同尺寸（预检不渲染、靠这条等式）。"""
    import numpy as np
    from open_guji_cv.seg.frame_types import VLine
    from open_guji_cv.seg.warp import warp_column
    from open_guji_cv.steps._warpmap import ColumnMapper
    gray = np.full((1200, 900), 255, np.uint8)
    left, right = VLine(x_at_top=300.0, slope=0.01), VLine(x_at_top=460.0, slope=0.004)
    img = warp_column(gray, left, right, 100.0, 1000.0)
    m = ColumnMapper(900, left, right, 100.0, 1000.0)
    assert (m.out_w, m.out_h) == (img.shape[1], img.shape[0])


def test_predicted_sizes_skip_page_has_no_columns():
    """闸 1 判 skip 的页（封面、书签、无正文）column_warp 产出空列表，预检也该预测 0 列，不报「多出来的列」。"""
    from open_guji_cv.steps.column_warp import ColumnWarpStep

    class _Ctx:
        def params_for(self, step):
            return step.Params() if hasattr(step, "Params") else NS(ruled_warp=False)

        def product(self, kind, page):
            assert kind == "border_detect_gate_manifest"
            return NS(page_type_policy="skip")

    called = []
    orig = ColumnWarpStep._windows
    ColumnWarpStep._windows = lambda self, ctx, page: called.append(page) or orig(self, ctx, page)
    try:
        assert base_check.predicted_sizes(_Ctx(), 7) == {}
    finally:
        ColumnWarpStep._windows = orig
    assert called == []


def test_slice_steps_keeps_everything_before_from_step_but_not_downstream():
    pl = _Pl({"a": [], "side": [], "b": ["a"], "gate_up": ["a"], "c": ["b"], "d": ["c"], "e": ["d"]})
    ups = base_check.upstream_closure(pl, "d")                     # a b c
    got = base_check.slice_steps(pl, "d", ups)
    assert got == ["a", "side", "b", "gate_up", "c"]               # 不在上游闭包里的前序步（side、gate_up）也在
    assert "d" not in got and "e" not in got                        # from_step 与下游不在
    assert set(ups) <= set(got)
    assert base_check.slice_steps(pl, "nope", ups) == ["a", "b", "c"]   # from_step 不在管线里：退回上游闭包


def test_real_pipeline_slice_has_gate_optional_upstream_and_excludes_downstream():
    """出口闸 border_detect_gate 的可选上游 page_survey 不在 column_warp／char_decide 的上游闭包里，切片必须带上它。"""
    from open_guji_cv.core.pipeline import load_pipeline
    pl = load_pipeline("guji_default@grid")
    for frm in ("column_warp", "char_decide"):
        ups = base_check.upstream_closure(pl, frm)
        got = base_check.slice_steps(pl, frm, ups)
        assert "page_survey" in got and set(ups) <= set(got)
        assert frm not in got
        idx = pl.steps.index(frm)
        assert not (set(got) & set(pl.steps[idx:]))                # 没有 from_step 起的任何下游步
        assert got == [s for s in pl.steps if s in set(got)]       # 保持管线序
