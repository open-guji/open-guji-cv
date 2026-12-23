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
