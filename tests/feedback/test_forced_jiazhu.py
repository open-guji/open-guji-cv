# -*- coding: utf-8 -*-
"""人裁「小注当正文」→ Step3 强制按雙行小注从中间拆（2026-09-30）。

提要末尾 2~3 行的短版本小注，判据（`jiazhu_split.gap_center`）常落空：缝只有 2px、缝偏出窗口、
搭档量不出缝凑不成段。人指认的格不看判据直接拆。"""
from __future__ import annotations

import numpy as np

from open_guji_cv.impl.keben import jiazhu_split as jz
from open_guji_cv.impl.keben import row_boundaries as fit_mod

COL_W, SLOT_H, N_SLOTS, GRID_Y0, RULE_W = 185, 110, 21, 10, 4


def _column(thin_seam_slots=(), seam_x=98, seam_w=2, tail_slots=()):
    """正文列；`thin_seam_slots` 里的格画成两个小字、中缝只有 `seam_w`px（< GAP_MIN，判据认不出）。"""
    h = GRID_Y0 + N_SLOTS * SLOT_H + 20
    img = np.full((h, COL_W), 255, dtype=np.uint8)
    img[:, :RULE_W] = 0
    img[:, -RULE_W:] = 0
    img[0:4, :] = 0
    img[h - 4:, :] = 0
    for k in range(N_SLOTS):
        y0 = GRID_Y0 + k * SLOT_H + 10
        y1 = y0 + 90
        if (k + 1) in tail_slots:                      # 奇数字末行：只有右半一个小字
            img[y0:y1, 110:COL_W - 15] = 0
        elif (k + 1) in thin_seam_slots:
            img[y0:y1, 15:seam_x] = 0
            img[y0:y1, seam_x + seam_w:COL_W - 15] = 0
        else:
            img[y0:y1, 37:148] = 0
    return img


def _cells(r):
    out = {}
    for c in r.cells:
        out.setdefault(c.slot, {})[c.sub or ""] = c
    return out


def test_gap_center_misses_a_two_pixel_seam():
    patch = _column(thin_seam_slots=(8,))[GRID_Y0 + 7 * SLOT_H:GRID_Y0 + 8 * SLOT_H, 4:-4]
    assert jz.gap_center(patch, COL_W) is None          # 前提：判据真的认不出


def test_forced_split_center_picks_the_valley_near_the_middle():
    patch = _column(thin_seam_slots=(8,))[GRID_Y0 + 7 * SLOT_H:GRID_Y0 + 8 * SLOT_H, 4:-4]
    cx = jz.forced_split_center(patch)
    assert cx is not None and abs(cx - (98 + 1 - 4)) <= 1.5     # 缝在整图 x=98..100 → patch 局部 95
    assert jz.forced_split_center(np.full((50, 50), 255, np.uint8)) is None    # 没墨量不出


def _pair_patch(frame: bool = False) -> np.ndarray:
    """左「古」右「師」样：右边的字是左右两部，部首缝干净、在 0.65 附近；两字之间有一撇横过正中（2027-01-01 漢書 36:100:4:21）。"""
    g = np.full((120, 200), 255, np.uint8)
    g[20:90, 15:80] = 0                       # 左字
    g[80:86, 80:100] = 0                      # 左字的捺伸过来
    g[78:84, 100:112] = 0                     # 右字的撇迎上去
    g[20:90, 112:126] = 0                     # 右字左部
    g[20:90, 134:185] = 0                     # 右字右部
    if frame:
        g[110:118, :] = 0                     # 版框横线
    return g


def test_settle_forced_center_leaves_radical_gap_of_a_left_right_char():
    for frame in (False, True):
        p = _pair_patch(frame)
        old = jz.forced_split_center(p)
        assert 126 <= old <= 134                                  # 前提：只挑墨最少的线，落进右字的部首缝
        assert 80 <= jz.settle_forced_center(p, old) <= 112       # 挪回两字之间


def test_settle_forced_center_keeps_a_good_seam_and_blank():
    p = np.full((120, 200), 255, np.uint8)
    p[20:90, 15:60] = 0                       # 窄字挨宽字，缝净、偏左：不动
    p[20:90, 75:185] = 0
    cx = jz.forced_split_center(p)
    assert jz.settle_forced_center(p, cx) == cx
    assert jz.settle_forced_center(np.full((50, 50), 255, np.uint8), 20.0) == 20.0


def test_forced_settle_param_default_on_without_changing_fingerprint():
    from open_guji_cv.steps.row_segment import RowSegmentParams
    a, off, on = RowSegmentParams(), RowSegmentParams(jiazhu_forced_settle=False), RowSegmentParams(jiazhu_forced_settle=True)
    assert a.jiazhu_forced_settle and "jiazhu_forced_settle" not in a.model_dump()
    assert type(off)(**off.model_dump()).jiazhu_forced_settle is False
    assert on.model_dump()["jiazhu_forced_settle_rev"] == jz.FORCED_SETTLE_REV


def test_forced_jiazhu_splits_the_cell_otherwise_it_stays_a_char():
    img = _column(thin_seam_slots=(8,))
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    assert base is not None and set(_cells(base)[8]) == {""} and _cells(base)[8][""].kind == "char"

    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W,
                               forced_jiazhu={8})
    assert r is not None
    halves = _cells(r)[8]
    assert sorted(halves) == ["a", "b"]
    a, b = halves["a"], halves["b"]
    assert a.kind == "jiazhu_a" and b.kind == "jiazhu_b"
    assert a.x0 > b.x0 and a.x0 == b.x1                  # a = 右子列、b = 左子列，中缝相接
    assert abs(a.gap_center - (98 + 1)) <= 1.5
    # 别的格一字不动
    for slot, cs in _cells(base).items():
        if slot != 8:
            assert {k: (c.kind, c.y0, c.y1) for k, c in cs.items()} == \
                {k: (c.kind, c.y0, c.y1) for k, c in _cells(r)[slot].items()}


def test_forced_cell_lets_the_following_right_half_char_be_adopted_as_tail():
    img = _column(thin_seam_slots=(8,), tail_slots=(9,))
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    assert _cells(base)[9][""].kind == "jiazhu_solo"            # 没人指认：自成單行小注
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W,
                               forced_jiazhu={8})
    assert {sub: c.kind for sub, c in _cells(r)[9].items()} == {"a": "jiazhu_a"}   # 段尾收编，只发 a 半


def test_forced_on_blank_or_unforced_columns_changes_nothing():
    img = _column()
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    same = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W,
                                  forced_jiazhu=set())
    assert [(c.slot, c.sub, c.kind) for c in base.cells] == [(c.slot, c.sub, c.kind) for c in same.cells]


def test_half_note_cell_emits_only_the_inked_half():
    """格位表说只有一半有字的夹注格（行内空格：右行空、左行有字）：按段的缝拆，只发墨多的那半；不给就整格当正文。"""
    img = _column(thin_seam_slots=(7, 9))
    y0 = GRID_Y0 + 7 * SLOT_H + 10
    img[y0:y0 + 90, 37:148] = 255
    img[y0:y0 + 90, 15:96] = 0                        # 第 8 格：只有左半（b）一个小字
    img[y0 + 40:y0 + 44, 96:104] = 0                  # 一笔伸过中缝
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, forced_jiazhu={7, 9})
    assert set(_cells(base)[8]) == {""}
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, forced_jiazhu={7, 9},
                               half_notes={8})
    assert {sub: c.kind for sub, c in _cells(r)[8].items()} == {"b": "jiazhu_b"}
    # 列里没有雙行段：不管
    plain = _column()
    assert [(c.slot, c.sub, c.kind) for c in fit_mod.segment_column(
        plain, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, half_notes={8}).cells] == \
        [(c.slot, c.sub, c.kind) for c in fit_mod.segment_column(plain, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W).cells]


# ── 数据源：事件日志里最新一条定字裁决是 seg_defect+reason=jiazhu_as_main ──

def _ev(batch, seq, key, payload, ts):
    from open_guji_cv.feedback.events import EventTarget, make_event
    from helpers import make_event_h as make_event
    _, pg, col, slot = key.split(":")
    e = make_event(batch, seq, "confirm",
                   EventTarget(step="seed_admit", unit="cell", key=key, book="vol01",
                               page=int(pg), col=int(col), slot=0), payload, source_format="server")
    e.ts = ts
    return e


def test_resolved_forced_jiazhu_latest_wins(tmp_path):
    from open_guji_cv.feedback.events import EventLog
    from open_guji_cv.feedback.lookup import resolved_forced_jiazhu
    jzp = {"v": "seg_defect", "quality": "truncated", "reason": "jiazhu_as_main"}
    log = EventLog(tmp_path)
    log.append([
        _ev("b", 1, "vol01:12:7:9", jzp, "2026-10-01T00:00:01Z"),
        _ev("b", 2, "vol01:20:7:3", jzp, "2026-10-01T00:00:02Z"),
        _ev("b", 3, "vol01:20:7:3", {"v": "confirm", "shape": "引"}, "2026-10-01T00:00:03Z"),   # 后来改判了
        _ev("b", 4, "vol01:97:9:19", {"v": "seg_defect", "quality": "truncated"}, "2026-10-01T00:00:04Z"),  # 普通截断
        _ev("b", 5, "vol01:97:9:20", jzp, "2026-10-01T00:00:05Z"),
        _ev("b", 6, "vol01:97:9:21", jzp, "2026-10-01T00:00:06Z"),
    ])
    got = resolved_forced_jiazhu("vol01", log)
    assert got == {(12, 7): {9}, (97, 9): {20, 21}}
    assert resolved_forced_jiazhu("vol02", log) == {}


def test_half_note_solo_cell_without_runs_is_emitted_as_a_half():
    """列里没有雙行段、表说只有一半有字的格，判据认成單行小注（小字靠右）→ 按半格发 jiazhu_a；表不说就仍是單行小注。"""
    img = _column(tail_slots=(15,))
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    assert {sub: c.kind for sub, c in _cells(base)[15].items()} == {"": "jiazhu_solo"}
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, half_notes={15})
    assert {sub: c.kind for sub, c in _cells(r)[15].items()} == {"a": "jiazhu_a"}



def test_forced_jz_net_veto_drops_forced_split_when_net_says_big(monkeypatch):
    """`forced_jz_net_veto`（2026-12-14，汉书 23 p5–7：格位表错一列，正文大字被表按夹注拆成 a/b）：
    表说夹注、单格判据量不出缝、分类器判大字 ≥0.9 的格不走强制拆；分类器没判大字的照拆；关着逐字节不变。"""
    from open_guji_cv.impl.keben import jiazhu_net as jn
    big = np.array([0.99, 0.005, 0.005], dtype=np.float32)
    pair = np.array([0.05, 0.9, 0.05], dtype=np.float32)

    def fake_classify(name, col, bounds):
        return {pos: (big if pos in (3, 4) else pair) for pos in bounds}
    monkeypatch.setattr(jn, "classify", fake_classify)
    img = _column()                                     # 全是整宽大字块（判据量不出缝）
    kw = dict(period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, forced_jiazhu={3, 4, 5}, jiazhu_net="x")
    off = fit_mod.segment_column(img, **kw)
    on = fit_mod.segment_column(img, forced_jz_net_veto=True, **kw)
    assert off is not None and on is not None
    c_off, c_on = _cells(off), _cells(on)
    assert sorted(c_off[3]) == ["a", "b"] and sorted(c_off[4]) == ["a", "b"]      # 关：照旧强制拆
    assert sorted(c_on[3]) == [""] and sorted(c_on[4]) == [""]                    # 开：分类器判大字的两格并回整格
    assert sorted(c_on[5]) == ["a", "b"]                                          # 分类器没判大字的仍强制拆
    assert [c.slot for c in on.cells if c.slot not in (3, 4, 5)] == [c.slot for c in off.cells if c.slot not in (3, 4, 5)]


def test_forced_jz_net_veto_spares_a_small_pair_at_column_end(monkeypatch):
    """`forced_jz_net_veto` 不否决列尾那一格的并排小字对（汉书 22:5:1、24:37:6 列尾「劉｜○」，2026-12-15 WYG）：
    分类器把它判成大字，但表说夹注、墨框扁、中缝白，仍强制拆；列尾若是整块大字、或中间格是小字对，照旧否决。"""
    from open_guji_cv.impl.keben import jiazhu_net as jn
    big = np.array([0.99, 0.005, 0.005], dtype=np.float32)
    monkeypatch.setattr(jn, "classify", lambda name, col, bounds: {pos: big for pos in bounds})
    last_y0 = GRID_Y0 + (N_SLOTS - 1) * SLOT_H

    def with_pair(img, y0):                              # 该格改画成并排两个小字（只占格高一半），中缝 6px（判据认不出：小字太矮）
        img[y0:y0 + SLOT_H, 4:-4] = 255
        img[y0 + 30:y0 + 75, 40:94] = 0
        img[y0 + 30:y0 + 75, 100:156] = 0
        return img

    kw = dict(period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_net="x", forced_jz_net_veto=True)
    pair_last = fit_mod.segment_column(with_pair(_column(), last_y0), forced_jiazhu={4, N_SLOTS}, **kw)
    assert sorted(_cells(pair_last)[N_SLOTS]) == ["a", "b"]                       # 列尾小字对：不否决，照表拆
    assert sorted(_cells(pair_last)[4]) == [""]                                   # 中间的大字块：仍否决
    pair_mid = fit_mod.segment_column(with_pair(_column(), GRID_Y0 + 3 * SLOT_H), forced_jiazhu={4}, **kw)
    assert sorted(_cells(pair_mid)[4]) == [""]                                    # 小字对不在列尾：仍否决（只管列尾）
    block_last = fit_mod.segment_column(_column(), forced_jiazhu={N_SLOTS}, **kw)
    assert sorted(_cells(block_last)[N_SLOTS]) == [""]                            # 列尾是整块大字：仍否决
