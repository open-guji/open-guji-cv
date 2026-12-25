# -*- coding: utf-8 -*-
"""孤立「一」放行 lone_yi_juan（CV4 12-25）：未放行、读「一」的孤立扁条，本列下一格读「卷」、上一格是正常字框 → 放行（通道 lone_yi）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _lone_yi_juan_pass, _small_box_pass, lone_yi_juan_ids

SOFT = ["库 unsure(cov=1.000)", "上下文 margin 不足(0.00)", "护栏:conflict"]


def _cell(cid, w, h, ink=0.15, sub=None, flags=None):
    return {"id": cid, "cell_type": "char", "sub": sub, "height": float(h), "width": float(w), "ink_ratio": ink, "flags": flags or [],
            "bbox_page": [0, 0, w, h]}


def _rec(cid, ch, admit=False, doubts=None, cov=0.9999, channel=None, prov=""):
    return NS(id=cid, char=ch, admit=admit, provenance=prov, channel=channel, sub=None, doubts=list(doubts if doubts is not None else SOFT),
              evidence={"cov": cov})


def _col(cells, recs):
    return [{"col": 1, "chars": cells}], [NS(col=1, chars=recs)]


def _norm(n=4, w=150, h=170):
    return [_cell(f"b:1:1:{i}", w, h) for i in range(1, n + 1)]


def test_yi_then_juan_released():
    """「X 一 卷」：上一格正常字框、一是 5.7 倍扁条、下一格读卷 → 放。"""
    cells = _norm(2) + [_cell("b:1:1:3", 160, 28), _cell("b:1:1:4", 150, 170)]
    recs = [_rec("b:1:1:1", "唐", True, []), _rec("b:1:1:2", "代", True, []), _rec("b:1:1:3", "一"), _rec("b:1:1:4", "卷")]
    cc, out = _col(cells, recs)
    got = lone_yi_juan_ids(out, cc)
    assert set(got) == {"b:1:1:3"} and got["b:1:1:3"]["next"] == "卷"


def test_column_head_yi_juan_released():
    """列首「一 卷」（没有上一格）也放。"""
    cells = [_cell("b:1:1:1", 160, 28), _cell("b:1:1:2", 150, 170), _cell("b:1:1:3", 150, 170)]
    recs = [_rec("b:1:1:1", "一"), _rec("b:1:1:2", "卷"), _rec("b:1:1:3", "目")]
    cc, out = _col(cells, recs)
    assert set(lone_yi_juan_ids(out, cc)) == {"b:1:1:1"}


def test_not_released_when():
    base_cells = _norm(2) + [_cell("b:1:1:3", 160, 28), _cell("b:1:1:4", 150, 170)]

    def run(mod=None, cells=None, recs=None):
        cells = cells or [dict(c) for c in base_cells]
        recs = recs or [_rec("b:1:1:1", "唐", True, []), _rec("b:1:1:2", "代", True, []), _rec("b:1:1:3", "一"), _rec("b:1:1:4", "卷")]
        if mod:
            mod(cells, recs)
        cc, out = _col(cells, recs)
        return lone_yi_juan_ids(out, cc)
    assert run()                                                                   # 对照：放
    assert not run(lambda c, r: setattr(r[3], "char", "二"))                      # 下一格不是卷
    assert not run(lambda c, r: setattr(r[2], "char", "二"))                      # 机器字不是一
    assert not run(lambda c, r: setattr(r[2], "admit", True))                     # 已放行的不碰
    assert not run(lambda c, r: setattr(r[2], "provenance", "human"))             # 人裁不碰
    assert not run(lambda c, r: setattr(r[2], "doubts", SOFT + ["occluded"]))     # 别的疑问
    assert not run(lambda c, r: r[2].evidence.update(cov=0.97))                   # 库不是满分贴合
    assert not run(lambda c, r: c[2].update(height=100.0, width=150.0))           # 不够扁（1.5 倍）
    assert not run(lambda c, r: c[2].update(ink_ratio=0.5))                       # 黑条（墨比 ≥0.4）
    assert not run(lambda c, r: c[2].update(flags=["seal_region"]))               # 带标记
    assert not run(lambda c, r: c[1].update(width=160.0, height=28.0))            # 上一格也是扁条：二／三的上一横
    assert not run(lambda c, r: c[1].update(width=40.0, height=170.0))            # 上一格是细竖条碎片（上字拆开的竖）
    assert not run(lambda c, r: c[1].update(width=50.0, height=60.0))             # 上一格小得多（碎片）
    assert not run(lambda c, r: c[2].update(width=400.0, height=30.0))            # 通栏长线（宽高比 >9）扁条闸判长线
    assert not run(lambda c, r: c[2].update(height=10.0, width=100.0))            # 框高 <0.10×中位数（thin）


def test_jiazhu_half_cell_skipped():
    cells = _norm(2) + [_cell("b:1:1:3a", 160, 28, sub="a"), _cell("b:1:1:4", 150, 170)]
    recs = [_rec("b:1:1:1", "唐", True, []), _rec("b:1:1:2", "代", True, []), _rec("b:1:1:3a", "一"), _rec("b:1:1:4", "卷")]
    recs[2].sub = "a"
    cc, out = _col(cells, recs)
    assert lone_yi_juan_ids(out, cc) == {}


def test_pass_releases_and_small_box_exempt():
    cells = _norm(4) + [_cell("b:1:1:5", 160, 28), _cell("b:1:1:6", 150, 170)]
    recs = [_rec(f"b:1:1:{i}", "字", True, []) for i in range(1, 5)] + [_rec("b:1:1:5", "一"), _rec("b:1:1:6", "卷")]
    ctx = NS(product=lambda kind, page: {"columns": [{"col": 1, "chars": cells}]}, log=lambda m: None, alt_cols=lambda page: frozenset())
    n = _lone_yi_juan_pass(ctx, 1, [NS(col=1, chars=recs)])
    r = recs[4]
    assert n == 1 and r.admit and r.channel == "lone_yi" and r.provenance == "lone_yi" and r.char == "一"
    assert r.doubts == ["lane_lone_yi"] and r.evidence["lone_yi"]["next"] == "卷" and r.evidence["lone_yi"]["prev_doubts"] == SOFT
    assert not recs[5].admit                                                  # 卷 自己不动
    _small_box_pass(ctx, 1, [NS(col=1, chars=recs)])
    assert r.admit and r.channel == "lone_yi"                                  # 过小框闸对本通道不判
