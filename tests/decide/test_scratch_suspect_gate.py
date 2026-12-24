# -*- coding: utf-8 -*-
"""细长竖条旗闸（CV4 2026-12-24，CV0 定）：cell_shrink 打了 scratch_suspect 的已放行格退待审（seg_defect／scratch_suspect），
只有用户裁定的人裁钉（evidence.pin_level == human）不动；AI 钉、级别未知的库 human、没有级别的都退。"""
from __future__ import annotations

from types import SimpleNamespace as NS

from open_guji_cv.steps.seed_admit_cell_state import SCRATCH_FLAG, _scratch_pin_exempt, _scratch_suspect_pass


def _ctx(flags: dict[str, list[str]]):
    chars = [{"id": i, "cell_type": "char", "flags": f} for i, f in flags.items()]
    return NS(product=lambda kind, page: {"columns": [{"col": 1, "chars": chars}]}, log=lambda m: None)


def _rec(i, ch, admit=True, prov="match", channel="match_ref", ev=None):
    return NS(id=i, char=ch, admit=admit, provenance=prov, channel=channel, evidence=dict(ev or {}), doubts=[])


def test_flagged_admitted_goes_to_review_unflagged_and_unadmitted_untouched():
    ctx = _ctx({"a": [SCRATCH_FLAG], "b": [], "c": [SCRATCH_FLAG], "d": ["wide_gap"]})
    ra, rb, rc, rd = _rec("a", "十"), _rec("b", "十"), _rec("c", "卜", admit=False, prov="", channel=None), _rec("d", "中")
    n = _scratch_suspect_pass(ctx, 1, [NS(chars=[ra, rb, rc, rd])])
    assert n == 1
    assert not ra.admit and ra.channel is None and ra.provenance == ""
    assert ra.doubts == ["seg_defect", "scratch_suspect"] and ra.evidence["scratch_suspect"] is True
    assert ra.evidence["demoted_from"] == {"channel": "match_ref", "by": "scratch_suspect"}
    assert rb.admit and rd.admit and not rc.admit and rc.doubts == []       # 没旗的、本来就待审的不碰


def test_non_char_admit_also_demoted():
    """放成非字（空／○，char=None）的带旗格同样退：竖条可能是字的半边。"""
    r = _rec("a", None, prov="blank_ink", channel="blank_ink")
    assert _scratch_suspect_pass(_ctx({"a": [SCRATCH_FLAG]}), 1, [NS(chars=[r])]) == 1 and not r.admit


def test_only_user_level_human_pin_is_exempt():
    flags = {i: [SCRATCH_FLAG] for i in "uaglm"}
    user = _rec("u", "中", prov="human", channel="human", ev={"pin_level": "human"})
    ai = _rec("a", "中", prov="human", channel="human", ev={"pin_level": "ai"})
    lib = _rec("l", "中", prov="human", channel="human", ev={"pin_level": "library"})
    nolevel = _rec("g", "中", prov="human", channel="human", ev={})
    machine = _rec("m", "中")
    n = _scratch_suspect_pass(_ctx(flags), 1, [NS(chars=[user, ai, lib, nolevel, machine])])
    assert n == 4 and user.admit and not ai.admit and not lib.admit and not nolevel.admit and not machine.admit
    assert _scratch_pin_exempt(user) and not _scratch_pin_exempt(ai) and not _scratch_pin_exempt(machine)


def test_no_char_index_is_noop():
    def boom(kind, page):
        raise KeyError(kind)
    r = _rec("a", "十")
    assert _scratch_suspect_pass(NS(product=boom, log=lambda m: None), 1, [NS(chars=[r])]) == 0 and r.admit


def test_named_cases_from_cv2():
    """CV2 12-24 给的三格：024:108:6:2（真字「三」末笔，title_bar 路留框打旗）→ 退待审；脉经 2:23:5:12b 有人裁钉（level=human）→ 不动；
    024:40:6:8（邻列大字顶横左端，不是字，放成非字）→ 退待审。"""
    flags = {i: [SCRATCH_FLAG] for i in ("024:108:6:2", "2:23:5:12b", "024:40:6:8")}
    san = _rec("024:108:6:2", "三")
    pinned = _rec("2:23:5:12b", "中", prov="human", channel="human", ev={"pin_level": "human"})
    notchar = _rec("024:40:6:8", None, prov="blank_ink", channel="blank_ink")
    assert _scratch_suspect_pass(_ctx(flags), 1, [NS(chars=[san, pinned, notchar])]) == 2
    assert not san.admit and not notchar.admit and pinned.admit


def test_alt_cut_column_reads_flag_from_alt_columns():
    """收尾选了备选切法的列：格号与主切重复，旗读 alt_columns 同列；主切的旗不算，没选备选的列读主切（不误拦）。"""
    main = [{"col": 1, "chars": [{"id": "x:1:1:1", "flags": [SCRATCH_FLAG]}, {"id": "x:1:1:2", "flags": []}]},
            {"col": 2, "chars": [{"id": "x:1:2:1", "flags": [SCRATCH_FLAG]}]}]
    altc = [{"col": 1, "chars": [{"id": "x:1:1:1", "flags": []}, {"id": "x:1:1:2", "flags": [SCRATCH_FLAG]}]}]
    from open_guji_cv.products.alt_id import AltCols
    ctx = NS(product=lambda kind, page: {"columns": main, "alt_columns": altc}, log=lambda m: None, alt_cols=lambda page: AltCols([1]))
    r11, r12, r21 = _rec("x:1:1:1", "甲"), _rec("x:1:1:2", "乙"), _rec("x:1:2:1", "丙")
    assert _scratch_suspect_pass(ctx, 1, [NS(chars=[r11, r12, r21])]) == 2
    assert r11.admit and not r12.admit and not r21.admit             # 第 1 列选了备选：看备选的旗（只有 2 号），主切 1 号的旗不算；第 2 列读主切


# ── 一框吞两字闸（合框扫 A1 档）────────────────────────────────────────────────
from open_guji_cv.steps.seed_admit_cell_state import _tall_box_pass, tall_box_defects


def _cell(i, y, h, ct="char"):
    return {"id": f"v:1:1:{i}", "cell_type": ct, "bbox_page": [0.0, y, 100.0, y + h]}


def _col(hs, **kw):
    out, y = [], 0.0
    for i, h in enumerate(hs, 1):
        out.append(_cell(i, y, h, **kw)); y += h + 10
    return [{"col": 1, "chars": out}]


def test_tall_box_defects_ratio_and_ref():
    cols = _col([100, 100, 160, 100, 100, 100])
    ids = {"v:1:1:3"}
    assert tall_box_defects(cols, ids, lambda i: False) == {"v:1:1:3": {"ratio": 1.6, "local": 1.6, "med": 100.0, "h": 160.0}}
    assert tall_box_defects(cols, ids, lambda i: True) == {}                       # 整理本有字：不判
    assert tall_box_defects(_col([100, 100, 149, 100, 100, 100]), ids, lambda i: False) == {}     # <1.5 倍不判
    assert tall_box_defects(_col([100, 100, 160, 100]), ids, lambda i: False) == {}                # 列里不足 5 格不判
    assert tall_box_defects(_col([100, 100, 160, 100, 100, 100], ct="empty"), ids, lambda i: False) == {}   # 非 char


def test_tall_box_median_drops_first_and_last():
    """列首列尾格不进中位数（列首抬头大字、列尾短格）：头尾很高不拉高中位。"""
    cols = _col([300, 100, 100, 100, 160, 100, 300])
    got = tall_box_defects(cols, {"v:1:1:5"}, lambda i: False)
    assert got["v:1:1:5"]["ratio"] == 1.6


def _ar(chars=(), coord=()):
    return {"chars": [{"id": i, "align_char": c} for i, c in chars], "coord": [{"id": i, "ref_char": c} for i, c in coord]}


def test_tall_box_pass_demotes_unless_ref_or_user_pin():
    hs = [100] * 20
    for k in (3, 6, 9, 12):                       # 隔开的 4 个高框，局部比≥1.12
        hs[k - 1] = 160
    cols = _col(hs)
    chars = {"columns": cols}
    ar = _ar(chars=[("v:1:1:6", "甲")], coord=[("v:1:1:9", "乙")])
    ctx = NS(product=lambda kind, page: chars if kind == "char_index" else ar, log=lambda m: None)
    r3, r6, r9 = _rec("v:1:1:3", "吞"), _rec("v:1:1:6", "甲"), _rec("v:1:1:9", "乙")
    r12 = _rec("v:1:1:12", "吞", prov="human", channel="human", ev={"pin_level": "human"})
    n = _tall_box_pass(ctx, 1, [NS(chars=[r3, r6, r9, r12])])
    assert n == 1 and not r3.admit and r3.doubts == ["seg_defect", "tall_box"] and r3.evidence["tall_box"]["ratio"] == 1.6
    assert r3.evidence["seg_kind"] == "merged" and r3.evidence["demoted_from"]["by"] == "tall_box"
    assert r6.admit and r9.admit and r12.admit                # 整理本（文字／坐标）有字、用户级人裁钉都不动
    ai = _rec("v:1:1:12", "吞", prov="human", channel="human", ev={"pin_level": "ai"})
    assert _tall_box_pass(ctx, 1, [NS(chars=[ai])]) == 1 and not ai.admit        # AI 钉不豁免


def test_tall_box_pass_unreadable_is_noop():
    def boom(kind, page):
        raise KeyError(kind)
    r = _rec("v:1:1:3", "吞")
    assert _tall_box_pass(NS(product=boom, log=lambda m: None), 1, [NS(chars=[r])]) == 0 and r.admit


def test_tall_box_local_gate_skips_run_of_big_cells():
    """整串大字（卷题）：列中位被小字拉低，但这格不比邻格高 → 不判。"""
    cols = _col([100, 100, 100, 100, 100, 100, 100, 100, 160, 160, 160, 160, 160, 160, 160, 160])
    assert tall_box_defects(cols, {"v:1:1:11"}, lambda i: False) == {}


def test_tall_box_run_of_merged_boxes_all_caught():
    """连着 4 个吞两字的高框（夹注 a/b 连着切坏）：任一侧邻格矮就算，4 个都拦；比 3 格宽的整串大字不拦。"""
    cols = _col([100] * 8 + [160] * 4 + [100] * 8)
    got = tall_box_defects(cols, {f"v:1:1:{i}" for i in range(9, 13)}, lambda i: False)
    assert set(got) == {"v:1:1:9", "v:1:1:10", "v:1:1:11", "v:1:1:12"}
    big = _col([100] * 8 + [160] * 8)
    assert tall_box_defects(big, {"v:1:1:12", "v:1:1:13"}, lambda i: False) == {}
