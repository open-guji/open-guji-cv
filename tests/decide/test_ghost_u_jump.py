# -*- coding: utf-8 -*-
"""U7: u 跳号幽灵格检测器（`ghost_u_jump`）。

覆盖：
1. QTW 087:112:5:7 日(21917) → 112:5:8 剖(37545) → 112:5:9 問(21918) → 命中 112:5:8；
2. QTW 107:1:1:9 十(9) → 1:1:10 一(29099) → 1:1:11 五(10) → 命中 1:1:10；
3. 正常双行夹注 `a/b` 子格（跨车道或分批顺排 u）绝不误报；
4. 边界条件：`|next.u - prev.u| <= 2` 且 `|cur.u - prev.u| > 100`；
5. 人裁钉（pin_level=human）、`anchored=True`、有参校 `equal`/coord 且不可疑 → 豁免；AI 钉或可疑格 → 照拦；
6. 已接进 `admit_gate.holds_downgrade_block`。
"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.admit_gate import holds_downgrade_block
from open_guji_cv.steps.seed_admit_cell_state import _ghost_u_jump_pass, ghost_u_jump_ids
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def _ctx():
    logs: list[str] = []
    return NS(
        logs=logs,
        log=logs.append,
        product=lambda kind, page: (_ for _ in ()).throw(KeyError(kind)),
        has_product=lambda kind, page: False,
    )


def _rec(book: str, page: int, col: int, slot: int, char: str, *, sub: str | None = None,
         u=None, admit: bool = True, channel: str | None = "match_ref", prov: str = "match",
         doubts=None, ev=None):
    evidence = dict(ev or {})
    if u is not None:
        evidence["u"] = u
    return AdmitRec(
        id=f"{book}:{page}:{col}:{slot}{sub or ''}",
        slot=slot,
        sub=sub,
        admit=admit,
        channel=channel if admit else None,
        char=char,
        provenance=prov if admit else "",
        doubts=list(doubts or []),
        evidence=evidence,
    )


def test_qtw_087_112_5_8_ghost_u_jump_flagged():
    """真实案例：087:112:5:7 日(21917) → 112:5:8 剖(37545) → 112:5:9 問(21918)。"""
    r7 = _rec("087", 112, 5, 7, "日", u=21917)
    r8 = _rec("087", 112, 5, 8, "剖", u=37545, channel="context", prov="context", ev={"cov": 0.79})
    r9 = _rec("087", 112, 5, 9, "問", u=21918)
    out = [ColumnAdmit(col=5, chars=[r7, r8, r9])]

    hits = ghost_u_jump_ids(out)
    assert list(hits) == ["087:112:5:8"]
    assert hits["087:112:5:8"]["gap"] == 1 and hits["087:112:5:8"]["jump"] == 15628

    n = _ghost_u_jump_pass(_ctx(), 112, out)
    assert n == 1
    assert r7.admit and r9.admit and not r8.admit
    assert "seg_defect" in r8.doubts and "ghost_u_jump" in r8.doubts
    assert r8.evidence["seg_kind"] == "ghost_u_jump"
    assert r8.evidence["ghost_u_jump"]["prev_u"] == 21917
    assert r8.evidence["ghost_u_jump"]["next_u"] == 21918
    assert r8.evidence["demoted_from"]["by"] == "ghost_u_jump"


def test_qtw_107_1_1_10_ghost_u_jump_flagged():
    """真实案例：107:1:1:9 十(9) → 1:1:10 一(29099) → 1:1:11 五(10)。"""
    r9 = _rec("107", 1, 1, 9, "十", u=9)
    r10 = _rec("107", 1, 1, 10, "一", u=29099, channel="match_solo", prov="match")
    r11 = _rec("107", 1, 1, 11, "五", u=10)
    out = [ColumnAdmit(col=1, chars=[r9, r10, r11])]

    n = _ghost_u_jump_pass(_ctx(), 1, out)
    assert n == 1
    assert r9.admit and r11.admit and not r10.admit
    assert "seg_defect" in r10.doubts and "ghost_u_jump" in r10.doubts
    assert r10.evidence["ghost_u_jump"]["u"] == 29099
    assert r10.evidence["ghost_u_jump"]["gap"] == 1
    assert r10.evidence["ghost_u_jump"]["jump"] == 29090


def test_valid_ab_subcells_never_falsely_flagged():
    """双行夹注 a/b 子格在身份账中分批顺排（如 10a=21396, 10b=37500），绝不跨车道误判。"""
    recs = [
        _rec("075", 109, 9, 8, "甲", u=21394),
        _rec("075", 109, 9, 9, "乙", sub="a", u=21395),
        _rec("075", 109, 9, 10, "丙", sub="a", u=21396),
        _rec("075", 109, 9, 11, "丁", sub="a", u=21397),
        _rec("075", 109, 9, 9, "戊", sub="b", u=37499),
        _rec("075", 109, 9, 10, "己", sub="b", u=37500),
        _rec("075", 109, 9, 11, "庚", sub="b", u=37501),
        _rec("075", 109, 9, 12, "辛", u=21395),
    ]
    out = [ColumnAdmit(col=9, chars=recs)]
    assert ghost_u_jump_ids(out) == {}
    assert _ghost_u_jump_pass(_ctx(), 109, out) == 0


def test_threshold_boundaries_and_non_numeric_u():
    # gap=2, jump=101 → 命中
    edge_hit = ColumnAdmit(col=1, chars=[
        _rec("b", 1, 1, 1, "甲", u=100),
        _rec("b", 1, 1, 2, "乙", u=201),
        _rec("b", 1, 1, 3, "丙", u=102),
    ])
    assert list(ghost_u_jump_ids([edge_hit])) == ["b:1:1:2"]

    # gap=3 → 不命中
    gap3 = ColumnAdmit(col=1, chars=[
        _rec("b", 1, 1, 1, "甲", u=100),
        _rec("b", 1, 1, 2, "乙", u=500),
        _rec("b", 1, 1, 3, "丙", u=103),
    ])
    # jump=100 → 不命中
    jump100 = ColumnAdmit(col=1, chars=[
        _rec("b", 1, 1, 1, "甲", u=100),
        _rec("b", 1, 1, 2, "乙", u=200),
        _rec("b", 1, 1, 3, "丙", u=101),
    ])
    # bool 值不算数字 u
    bool_u = ColumnAdmit(col=1, chars=[
        _rec("b", 1, 1, 1, "甲", u=100),
        _rec("b", 1, 1, 2, "乙", u=True),
        _rec("b", 1, 1, 3, "丙", u=101),
    ])
    assert ghost_u_jump_ids([gap3, jump100, bool_u]) == {}


def test_exemptions_human_pin_anchored_and_ref_aligned():
    r_prev = _rec("b", 1, 1, 1, "十", u=9)
    r_pin = _rec("b", 1, 1, 2, "一", u=9000, channel="human", prov="human", ev={"pin_level": "human"})
    r_next = _rec("b", 1, 1, 3, "五", u=10)
    assert ghost_u_jump_ids([ColumnAdmit(col=1, chars=[r_prev, r_pin, r_next])]) == {}

    r_ai = _rec("b", 1, 1, 2, "一", u=9000, channel="human", prov="human", ev={"pin_level": "ai"})
    assert list(ghost_u_jump_ids([ColumnAdmit(col=1, chars=[r_prev, r_ai, r_next])])) == ["b:1:1:2"]

    r_anc = _rec("b", 1, 1, 2, "一", u=9000, ev={"anchored": True})
    assert ghost_u_jump_ids([ColumnAdmit(col=1, chars=[r_prev, r_anc, r_next])]) == {}

    # 有参校 equal 且不可疑 → 豁免
    r_ref_ok = _rec("b", 1, 1, 2, "百", u=9000, channel="match_ref", ev={"cov": 0.98})
    assert ghost_u_jump_ids(
        [ColumnAdmit(col=1, chars=[r_prev, r_ref_ok, r_next])],
        amap={"b:1:1:2": ("百", "equal")},
    ) == {}

    # 即便有参校 equal，单画可疑字（一）或低 cov 仍命中
    r_ref_sus = _rec("b", 1, 1, 2, "一", u=9000, channel="match_ref", ev={"cov": 0.98})
    assert list(ghost_u_jump_ids(
        [ColumnAdmit(col=1, chars=[r_prev, r_ref_sus, r_next])],
        amap={"b:1:1:2": ("一", "equal")},
    )) == ["b:1:1:2"]


def test_wired_in_admit_gate_holds_downgrade_block_via_umap_str():
    r7 = _rec("087", 112, 5, 7, "日")
    r8 = _rec("087", 112, 5, 8, "剖", channel="context", prov="context")
    r9 = _rec("087", 112, 5, 9, "問")
    out = [ColumnAdmit(col=5, chars=[r7, r8, r9])]
    # 通过 evidence.u 验证 holds_downgrade_block；同时验证 umap 字符串格式解析
    r7.evidence["u"] = "u21917"
    r8.evidence["u"] = "u37545"
    r9.evidence["u"] = "u21918"
    p = SeedAdmitParams(iron_near_pair_gate=False, near_pair_noref_hold=False,
                        seg_box_check=False, flat_bar_veto=False, near_agree_veto=False)
    cstate = NS(uneven_spans=lambda: {}, seg_box={})
    n_auto, n_review = holds_downgrade_block(
        _ctx(), 112, p, out=out, mmap={}, mmap_raw={}, amap={}, dmap={}, cstate=cstate,
        coord_cache={"coord": {}}, n_auto=3, n_review=0, _coord_refs=lambda c, pg, cache: cache["coord"],
    )
    assert (n_auto, n_review) == (2, 1)
    assert not r8.admit and "ghost_u_jump" in r8.doubts
