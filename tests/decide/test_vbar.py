# -*- coding: utf-8 -*-
"""竖条残段（CV4 12-24）：放行字是 十／卜 而字框宽高比 <0.3（只剩一竖）→ 退待审（并在扁条闸里，flat_bar_veto 管）。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import _flat_bar_pass, vbar_defects


def _cell(cid, w, h, sub=None):
    return {"id": cid, "cell_type": "char", "sub": sub, "height": float(h), "width": float(w), "bbox_page": [0, 0, w, h]}


def _rec(cid, ch, admit=True, prov="match", channel="match_ref", evidence=None):
    return NS(id=cid, char=ch, admit=admit, provenance=prov, channel=channel, doubts=[], evidence=dict(evidence or {}))


# 全库回放里必拦的真例（宽×高，来自各册 cell_shrink）
MUST_BLOCK = {"三国志 03:197:8:16a 卜": (12, 122), "三国志 03:197:8:20a 十": (14, 69), "三国志 14:85:8:16b 卜": (9, 131),
              "汉书 30:97:5:1a 十": (17, 65), "全上古文 008:50:8:23a 卜": (11, 43), "全上古文 009:159:12:5a 十": (20, 184),
              "全上古文 009:164:2:12a 十": (14, 176), "全上古文 023:150:2:13a 卜": (17, 58), "全上古文 023:150:2:19a 十": (22, 150)}


def test_vbar_defects_geometry():
    cols = [{"col": 1, "chars": [_cell(f"v:1:1:{i}", w, h) for i, (w, h) in enumerate(MUST_BLOCK.values(), 1)]}]
    got = vbar_defects(cols, {f"v:1:1:{i}" for i in range(1, len(MUST_BLOCK) + 1)})
    assert set(got) == {f"v:1:1:{i}" for i in range(1, len(MUST_BLOCK) + 1)} and all(v == ["vbar"] for v in got.values())


def test_normal_shapes_pass():
    """正常的十（约方）、卜（宽高比约 0.5）、窄字不拦；不在 id 集里的不管。"""
    cols = [{"col": 1, "chars": [_cell("a", 100, 100), _cell("b", 50, 100), _cell("c", 31, 100), _cell("d", 10, 100)]}]
    assert vbar_defects(cols, {"a", "b", "c"}) == {}                    # 0.31 过线
    assert vbar_defects(cols, {"d"}) == {"d": ["vbar"]}


def test_pass_demotes_only_non_human_shi_bu():
    cells = [_cell("v:1:1:1", 14, 120), _cell("v:1:1:2", 14, 120), _cell("v:1:1:3", 14, 120), _cell("v:1:1:4", 15, 124), _cell("v:1:1:5", 60, 120)]
    ctx = NS(product=lambda kind, page: {"columns": [{"col": 1, "chars": cells}]}, log=lambda m: None)
    shi, human, bu, shang, ok = (_rec("v:1:1:1", "十"), _rec("v:1:1:2", "十", prov="human", channel="human", evidence={"pin_level": "human"}),
                                  _rec("v:1:1:3", "卜"), _rec("v:1:1:4", "上"), _rec("v:1:1:5", "十"))
    n = _flat_bar_pass(ctx, 1, [NS(chars=[shi, human, bu, shang, ok])])
    assert n == 2 and not shi.admit and not bu.admit
    assert shi.doubts == ["seg_defect", "flat_bar"] and shi.evidence["flat_bar"] == ["vbar"] and shi.channel is None
    assert human.admit and shang.admit and ok.admit                       # 人裁、上（真「上」本来就窄）、正常十 都不动
