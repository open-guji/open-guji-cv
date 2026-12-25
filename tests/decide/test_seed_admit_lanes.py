# -*- coding: utf-8 -*-
"""Step7 待审补放三通道（overview#433，R2 道）：R1 `witness3`、R4 `coord_fallback`、R5 `seal`。

直接测页末那一遍 `_review_lanes_pass`（只吃已写好的 AdmitRec ＋ 库/对齐/坐标/证人），证人逐格读法
测 `clustering.witness_cells`。数据全是自造的。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from tests.helpers import seed_admit_consts, split_seed_admit_consts
from open_guji_cv.clustering.align_eval import build_ngram_index
from open_guji_cv.clustering.variants import VariantMap
from open_guji_cv.clustering.witness_cells import witness_readings
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _review_lanes_pass

pytestmark = pytest.mark.usefixtures("no_cnn")   # CNN 通道开不开随环境变，钉成关（overview#407）

B = "tbook:1"
BODY = "天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽雲騰致雨露結爲霜"


def _vm():
    return VariantMap.load(None)


def _wit(name, text):
    return NS(name=name, text=text, index=build_ngram_index(text))


def _page(chars, pending: dict):
    """一列，`chars` 是整列的字；`pending={slot: dict(doubts=…, char=…, evidence=…)}` 的格待审，其余已放行。"""
    recs = []
    for i, ch in enumerate(chars, 1):
        if i in pending:
            pd = pending[i]
            recs.append(AdmitRec(id=f"{B}:1:{i}", slot=i, admit=False, char=pd.get("char", ch),
                                 doubts=list(pd.get("doubts", [])), evidence=dict(pd.get("evidence", {}))))
        else:
            recs.append(AdmitRec(id=f"{B}:1:{i}", slot=i, admit=True, channel="match_ref", char=ch))
    return [ColumnAdmit(col=1, chars=recs)]


def _mm(lib: dict, guard: dict | None = None, stage: dict | None = None):
    return {f"{B}:1:{s}": NS(char=None, candidates=list(c) if isinstance(c, list) else [(c, 0.95)],
                             guard=(guard or {}).get(s), stage=(stage or {}).get(s)) for s, c in lib.items()}


def _run(out, *, lib=None, amap=None, coord=None, wits=(), guard=None, canon=None, lib_n=None, stage=None,
         coord_conflict=frozenset(), **params):
    params.setdefault("witness3_top_oppose_hold", False)      # 旧测试守的是别的闸：缺省关，本闸的测试显式写 True
    params.setdefault("coord_fallback_top_oppose_hold", False)
    params, consts = split_seed_admit_consts(params)
    with seed_admit_consts(**consts):
        p = SeedAdmitParams(db_path="x", **params)
        n = _review_lanes_pass(p, out, _mm(lib or {}, guard, stage), amap or {}, coord or {}, _vm(),
                               (lambda: list(wits)) if wits else None, canon=canon, lib_n=lib_n,
                               coord_conflict=coord_conflict)
    return n, {r.slot: r for r in out[0].chars}


def _ids(d):
    return {f"{B}:1:{s}": v for s, v in d.items()}


# ── 证人逐格读法 ──────────────────────────────────────────────────────

def test_witness_readings_equal_and_replace():
    """锚上之后 equal 段逐位配；等长 replace 段（我们认错的那一位）配证人原字。"""
    seq = [(f"c{i}", ch) for i, ch in enumerate(BODY[:30])]
    seq[10] = ("c10", "口")                       # 我们这一位认成了別的字
    w = "序言若干字" + BODY + "跋尾"
    got = witness_readings(seq, w, build_ngram_index(w))
    assert got["c0"] == "天" and got["c29"] == BODY[29]
    assert got["c10"] == BODY[10]


def test_witness_readings_unanchored_is_empty():
    seq = [(f"c{i}", ch) for i, ch in enumerate(BODY[:30])]
    w = "毫不相干的一段文字" * 5
    assert witness_readings(seq, w, build_ngram_index(w)) == {}


# ── 类别镜像 ──────────────────────────────────────────────────────────


# ── R1 三证人一致 ──────────────────────────────────────────────────────

def _r1_setup(lib_char="大", wit_char=None, coord_char="天"):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["replace_align", "库 unsure(cov=0.93)"], char="天")})
    chars5 = chars[:4] + (wit_char or "天") + chars[5:]
    wits = [_wit("d.txt", "前" + chars5 + "後"), _wit("w.txt", "前" + chars5 + "後"),
            _wit("y.txt", "前" + chars5 + "後")]
    return out, dict(lib={5: lib_char}, amap=_ids({5: ("天", "replace")}), coord=_ids({5: coord_char}), wits=wits)


def test_r1_off_by_default():
    out, kw = _r1_setup()
    n, rs = _run(out, **kw)
    assert n == 0 and not rs[5].admit


def test_r1_all_agree_admits_ref_char_text_only():
    out, kw = _r1_setup()
    n, rs = _run(out, lane_witness3=True, **kw)
    r = rs[5]
    assert n == 1 and r.admit and r.char == "天" and r.channel == r.provenance == "witness3"
    assert r.doubts == ["lane_witness3"] and r.evidence["no_glyph_lib"] is True
    assert r.evidence["lane"]["prev_doubts"][0] == "replace_align"
    assert set(r.evidence["lane"]["witnesses"].values()) == {"天"}


def test_r1_one_witness_differs_stays():
    out, kw = _r1_setup()
    kw["wits"][2] = _wit("y.txt", "前" + BODY[:4] + "夫" + BODY[5:30] + "後")
    n, rs = _run(out, lane_witness3=True, **kw)
    assert n == 0 and not rs[5].admit


def test_r1_coord_differs_stays():
    out, kw = _r1_setup(coord_char="夫")
    n, _ = _run(out, lane_witness3=True, **kw)
    assert n == 0


def test_r1_lib_variant_of_ref_stays():
    """刻本原字（库首位）与整理本字是已知异体对：不改刻本形，送审。"""
    vm = _vm()
    a, b = next((x, y) for x, y in (("獘", "弊"), ("峯", "峰"), ("羣", "群")) if vm.semantic(x) == vm.semantic(y))
    chars = BODY[:4] + b + BODY[5:30]
    out = _page(chars, {5: dict(doubts=["replace_align"], char=b)})
    wits = [_wit(f"{k}.txt", "前" + chars + "後") for k in "dwy"]
    n, rs = _run(out, lane_witness3=True, lib={5: a}, amap=_ids({5: (b, "replace")}),
                 coord=_ids({5: b}), wits=wits)
    assert n == 0 and not rs[5].admit and rs[5].evidence["lane_skip"]["why"] == "lib_variant"


def test_r1_needs_replace_op_and_r1_class():
    out, kw = _r1_setup()
    kw["amap"] = _ids({5: ("天", "equal")})
    assert _run(out, lane_witness3=True, **kw)[0] == 0
    out, kw = _r1_setup()
    out[0].chars[4].doubts = ["replace_align", "variant_indirect", "库里没有这个字"]   # 归「库里没有」
    assert _run(out, lane_witness3=True, **kw)[0] == 0


def test_lanes_skip_ji_yi_si_family():
    chars = BODY[:4] + "已" + BODY[5:30]
    out = _page(chars, {5: dict(doubts=["replace_align"], char="已")})
    wits = [_wit(f"{k}.txt", "前" + chars + "後") for k in "dwy"]
    n, _ = _run(out, lane_witness3=True, lane_coord=True, lib={5: "已"},
                amap=_ids({5: ("已", "replace")}), coord=_ids({5: "已"}), wits=wits)
    assert n == 0


def test_garbled_column_skipped_whole():
    """同列有一格被 #427 乱码护栏拦过，整列不走 R1/R4。"""
    out, kw = _r1_setup()
    out[0].chars[20].admit = False
    out[0].chars[20].doubts = ["ctx_garble_shape"]
    n, rs = _run(out, lane_witness3=True, **kw)
    assert n == 0 and not rs[5].admit


# ── R4 坐标对位兜底 ────────────────────────────────────────────────────

def _r4(lib_char, coord_char, wit_chars, guard=None, **params):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.95)", "上下文 margin 不足(0.10)"], char=lib_char)})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + c + chars[5:] + "後") for k, c in zip("dwy", wit_chars)]
    return _run(out, lib={5: lib_char}, coord=_ids({5: coord_char}), wits=wits,
                guard=({5: guard} if guard else None), **params)


def test_r4_lib_coord_primary_agree():
    n, rs = _r4("天", "天", "天夫夫", lane_coord=True)
    assert n == 1 and rs[5].char == "天" and rs[5].channel == "coord_fallback"
    assert rs[5].evidence["lane"]["via"] == "lib_coord_primary" and rs[5].doubts == ["lane_coord_fallback"]


def test_r4_all_witnesses_and_coord_agree_without_lib():
    n, rs = _r4("夫", "天", "天天天", lane_coord=True)
    assert n == 1 and rs[5].char == "天" and rs[5].evidence["lane"]["via"] == "witnesses_coord"


def test_r4_non_han_ref_and_few_stroke_not_taken():
    """史記 r12：坐标对位字非汉字、库首位是别的字 → 不取参校字（少笔画名单 lane_coord_few_stroke 无书用，2026-11-23 删）。"""
    n, rs = _r4("夫", "ခ", "ခခခ", lane_coord=True)
    assert n == 0 and not rs[5].admit and rs[5].evidence["lane_skip"]["why"] == "ref_non_han"
    n, rs = _r4("三", "一", "一一一", lane_coord=True)                       # 缺省：照旧取参校字
    assert n == 1 and rs[5].char == "一"


def _blind(cands, coord_char, lib_n, **params):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.99)", "上下文 margin 不足(0.10)"], char=cands[0][0])})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + coord_char + chars[5:] + "後") for k in "dwy"]
    return _run(out, lib={5: cands}, coord=_ids({5: coord_char}), wits=wits, lib_n=lib_n, lane_coord=True, **params)


def test_r4_blind_guard_holds_ref_far_behind_lib():
    """A23 回放（殿本 飲→餘、二→三）：库首位 cov≥0.98、参校字在候选里但低≥0.05、刻例≥3 → 留审。缺省关＝照放；不在候选不拦。"""
    cands = [("飮", 0.985), ("餘", 0.60)]
    n, rs = _blind(cands, "餘", {"餘": 5})
    n, rs = _blind(cands, "餘", {"餘": 5}, lane_coord_blind_guard=False)
    assert n == 1 and rs[5].char == "餘"                                       # 关＝照放（缺省已开，12-21）
    n, rs = _blind(cands, "餘", {"餘": 5}, lane_coord_blind_guard=True)
    assert n == 0 and not rs[5].admit and rs[5].evidence["lane_skip"]["why"] == "ref_blind"
    n, rs = _blind(cands, "餘", {"餘": 2}, lane_coord_blind_guard=True)        # 刻例太少
    assert n == 1
    n, rs = _blind([("飮", 0.985), ("餘", 0.95)], "餘", {"餘": 5}, lane_coord_blind_guard=True)   # 差不到 0.05
    assert n == 1
    n, rs = _blind([("飮", 0.985), ("飲", 0.60)], "餘", {"餘": 5}, lane_coord_blind_guard=True)   # 不在候选：不拦
    assert n == 1


@pytest.mark.parametrize("doubt", ["ctx_guard_ref", "group_flow_ref_dissent", "group_flow_coord_dissent"])
def test_r4_keeps_ref_review_cells(doubt):
    """护栏拿整理本字拦下的格（vol20 45:5:18 諸→諧）不再按整理本字放回（`lane_keep_ref_review`，恒开）。"""
    chars = BODY[:30]
    def run(**params):
        out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.95)", doubt], char="夫")})
        wits = [_wit(f"{k}.txt", "前" + chars[:4] + "天" + chars[5:] + "後") for k in "dwy"]
        return _run(out, lib={5: "夫"}, coord=_ids({5: "天"}), wits=wits, lane_coord=True, **params)
    n, rs = run()
    assert n == 0 and not rs[5].admit


def test_r4_lib_guard_blocks_witness_branch():
    n, _ = _r4("夫", "天", "天天天", guard="conflict", lane_coord=True)
    assert n == 0


def test_r4_partial_agreement_stays():
    n, _ = _r4("夫", "天", "天天夫", lane_coord=True)
    assert n == 0


def test_r4_only_other_class():
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["near_form"], char="天")})
    wits = [_wit(f"{k}.txt", "前" + chars + "後") for k in "dwy"]
    n, _ = _run(out, lane_coord=True, lib={5: "天"}, coord=_ids({5: "天"}), wits=wits)
    assert n == 0


# ── R5 印章区 ─────────────────────────────────────────────────────────

def _seal(cells, coord=None, **params):
    """`cells={slot: (默认字, via)}` 是遮挡格。"""
    chars = BODY[:20]
    pend = {s: dict(doubts=["occluded"], char=c,
                    evidence={"occluded": {"density": 9.0, "via": via, **({"ref_blank": True} if via == "coord_blank" else {})}})
            for s, (c, via) in cells.items()}
    return _run(_page(chars, pend), coord=_ids(coord or {}), **params)


def test_r5_coord_char_admitted_and_blank_is_nonchar():
    n, rs = _seal({3: ("黃", "coord"), 4: (None, "coord_blank"), 5: ("宇", "align"), 6: (None, "none")},
                  coord={3: "黃", 4: ""}, lane_seal=True, lane_seal_via="coord")
    assert n == 2
    assert rs[3].admit and rs[3].char == "黃" and rs[3].channel == "seal" and rs[3].doubts == ["lane_seal"]
    assert rs[4].admit and rs[4].char is None and rs[4].evidence["lane"]["nonchar"] is True
    assert not rs[5].admit and not rs[6].admit


def test_r5_align_via_opt_in():
    n, rs = _seal({5: ("宇", "align")}, lane_seal=True, lane_seal_via="coord,align")
    assert n == 1 and rs[5].char == "宇"


def test_r5_align_via_on_by_default():
    """2026-10-26 起 `lane_seal_via` 缺省 coord,align（A32 印章格研究）。"""
    n, rs = _seal({5: ("宇", "align")}, lane_seal=True)
    assert n == 1 and rs[5].char == "宇"


def _title_col(text, cells, lib=None, **params):
    """第 1 列坐标对位整串是 `text`；`cells={slot: 默认字}` 是遮挡格（via=coord）。"""
    chars = text + BODY[len(text):20]
    pend = {s: dict(doubts=["occluded"], char=c, evidence={"occluded": {"density": 9.0, "via": "coord"}})
            for s, c in cells.items()}
    coord = {i: ch for i, ch in enumerate(text, 1)}
    coord.update({i: "" for i in range(len(text) + 1, 21)})
    return _run(_page(chars, pend), coord=_ids(coord), lib=lib, lane_seal=True, **params)


def test_r5_title_formula_admits_and_normalizes_juan():
    """题列套语「欽定四庫全書總目卷N」：整列印章格放行，「巻」写成「卷」，库否决、异体护栏都不管。"""
    text = "欽定四庫全書總目巻十四"
    cells = {i: ch for i, ch in enumerate(text, 1)}
    n, rs = _title_col(text, cells, lib={1: "藏", 9: "卷"})
    assert n == len(text)
    assert rs[1].admit and rs[1].char == "欽" and rs[1].evidence["lane"]["title_formula"] is True
    assert rs[9].char == "卷" and rs[9].evidence["lane"]["norm_from"] == "巻"
    n, rs = _title_col(text, cells, lane_seal_title_norm="")
    assert rs[9].char == "巻"


def test_r5_title_formula_needs_whole_column_match():
    """坐标对位只对上半列（vol36 p2：錄····書總目卷七十一）不是套语，仍按题列整列拦。"""
    n, _ = _title_col("錄書總目卷七十一", {1: "錄", 2: "書"})
    assert n == 0
    n, _ = _title_col("欽定四庫全書總目卷十四", {1: "欽"}, lane_seal_title_formula="")
    assert n == 0


def test_r5_title_formula_tolerance():
    """整理本把「欽」误作「錠」（vol77 p119）：开容错时其余字位放、错字位留审；缺省关＝整列照旧不放。"""
    text = "錠定四庫全書總目卷一百"
    cells = {i: ch for i, ch in enumerate(text, 1)}
    n, rs = _title_col(text, cells)
    assert n == 0
    n, rs = _title_col(text, cells, lane_seal_title_tolerance=1)
    assert n == len(text) - 1 and not rs[1].admit
    assert rs[1].evidence["lane_skip"]["why"] == "title_mismatch"
    assert rs[2].admit and rs[2].char == "定"
    n, rs = _title_col("錠定四庫全書總目卷一百", cells, lane_seal_title_tolerance=0)
    assert n == 0
    bad = "錠定四庫全書總目巻一百"
    n, rs = _title_col(bad, {i: c for i, c in enumerate(bad, 1)}, lane_seal_title_tolerance=1)
    assert rs[9].char == "卷" and not rs[1].admit
    two = "錠定四庫全書總曰卷一百"
    n, _ = _title_col(two, {i: c for i, c in enumerate(two, 1)}, lane_seal_title_tolerance=1)
    assert n == 0                      # 差 2 字超容错
    tail = "欽定四庫全書總目卷一百"[:9] + "X"
    n, _ = _title_col("錠定四庫全書總目卷X", {1: "錠"}, lane_seal_title_tolerance=1)
    assert n == 0                      # 尾部不符套语


def test_r5_body_column_with_zongmu_not_title():
    """正文里的「崇文總目」不再让整列不走 R5。"""
    n, rs = _title_col("所註存崇文總目稱其", {4: "崇", 5: "文"})
    assert n == 2 and rs[4].char == "崇"


def test_r5_lib_veto():
    """库首位覆盖度 ≥0.95、与默认字不同 → 不放，记 lane_skip。"""
    n, rs = _seal({3: ("兀", "coord")}, coord={3: "兀"}, lane_seal=True, lib={3: "元"})
    assert n == 0 and rs[3].evidence["lane_skip"]["why"] == "lib_veto"
    n, rs = _seal({3: ("兀", "coord")}, coord={3: "兀"}, lane_seal=True, lib={3: "元"}, lane_seal_lib_veto=0)
    assert n == 1
    n, rs = _seal({3: ("兀", "coord")}, coord={3: "兀"}, lane_seal=True, lib={3: "元"}, lane_seal_lib_veto=0.99)
    assert n == 1                     # 覆盖度 0.95 < 0.99


def test_r5_lib_veto_spares_second_place():
    """默认字正是库第二名 → 不否决（印泥下近形两字分不开）。"""
    lib = {3: [("木", 0.97), ("本", 0.968)]}
    n, rs = _seal({3: ("本", "coord")}, coord={3: "本"}, lane_seal=True, lib=lib)
    assert n == 1 and rs[3].char == "本"
    n, rs = _seal({3: ("水", "coord")}, coord={3: "水"}, lane_seal=True, lib={3: [("本", 0.98), ("木", 0.97)]})
    assert n == 0                     # 默认字不在库前二：照旧否决


def test_r5_lib_veto_needs_default_char_in_lib():
    """1.31：默认字在库里刻例 < lane_seal_lib_veto_min_n（2）→ 库认不得这个字，不否决；刻例够就照旧否决。"""
    lib = {3: [("洞", 0.96), ("涵", 0.95)]}
    n, rs = _seal({3: ("涓", "coord")}, coord={3: "涓"}, lane_seal=True, lib=lib, lib_n={"涓": 1, "洞": 40})
    assert n == 1 and rs[3].char == "涓"
    n, rs = _seal({3: ("涓", "coord")}, coord={3: "涓"}, lane_seal=True, lib=lib, lib_n={"涓": 2})
    assert n == 0 and rs[3].evidence["lane_skip"]["why"] == "lib_veto"
    n, rs = _seal({3: ("涓", "coord")}, coord={3: "涓"}, lane_seal=True, lib=lib, lib_n={},
                  lane_seal_lib_veto_min_n=0)
    assert n == 0                     # 关掉：旧行为
    n, rs = _seal({3: ("涓", "coord")}, coord={3: "涓"}, lane_seal=True, lib=lib)
    assert n == 0                     # 读不到库刻例数：不放宽


def test_r5_codepoint_variant_admits_canonical():
    """默认字与库候选是异体对、本书 codepoints 归一到同一码位 → 放归一后的字。"""
    cp = {"𩔖": "類"}
    canon = lambda c: cp.get(c, c)    # noqa: E731
    lib = {3: [("類", 0.9)]}
    n, rs = _seal({3: ("𩔖", "coord")}, coord={3: "𩔖"}, lane_seal=True, lib=lib, canon=canon)
    assert n == 1 and rs[3].char == "類"
    assert rs[3].evidence["lane"]["variant_norm"] == "codepoint"
    n, rs = _seal({3: ("𩔖", "coord")}, coord={3: "𩔖"}, lane_seal=True, lib=lib)     # 本书没定码位：走暂归一组
    assert n == 1 and rs[3].char == "類" and rs[3].evidence["lane"]["variant_norm"] == "provisional"


def test_r5_provisional_variant_admits_group_form():
    """两形同在暂归一组（PROVISIONAL）→ 放组定的字，记 provisional。"""
    n, r = _seal_variant([("㫖", 0.97), ("旨", 0.96)])       # 旨㫖 暂归一到 㫖
    assert n == 1 and r.char == "㫖" and r.evidence["lane"]["variant_norm"] == "provisional"


def test_r5_page_shift_guard():
    """默认字整体错一格（库读出的字都等于下一格的默认字）→ 本页印章格一律不放。"""
    text = "漢官舊儀一卷補遺一卷"
    cells = {i: (ch, "coord") for i, ch in enumerate(text, 1)}
    lib = {i: text[i] for i in range(1, len(text))}        # 第 i 格图上是第 i+1 个字
    n, rs = _seal(cells, coord={i: ch for i, ch in enumerate(text, 1)}, lane_seal=True, lib=lib)
    assert n == 0 and rs[1].evidence["lane_skip"]["why"] == "page_shift"
    lib_ok = {i: ch for i, ch in enumerate(text, 1)}
    n, _ = _seal(cells, coord={i: ch for i, ch in enumerate(text, 1)}, lane_seal=True, lib=lib_ok)
    assert n == len(text)


def test_r5_coord_only_seal_blocked_on_conflicted_page():
    """本页坐标对位与现役对位冲突格≥20 时，只靠坐标位置（无逐字对位）的章格不放；有逐字对位的、冲突不够多的照放。"""
    conf = frozenset(f"{B}:1:{i}" for i in range(1, 21))
    n, rs = _seal({3: ("宜", "coord")}, coord={3: "宜"}, lane_seal=True, coord_conflict=conf)
    assert n == 0 and rs[3].evidence["lane_skip"]["why"] == "coord_conflict_page" and not rs[3].admit
    n, rs = _seal({3: ("宜", "coord")}, coord={3: "宜"}, lane_seal=True, amap={f"{B}:1:3": ("宜", "equal")},
                  coord_conflict=conf)
    assert n == 1 and rs[3].char == "宜"                  # 有逐字对位：位置有第二路背书
    n, rs = _seal({3: ("宜", "coord")}, coord={3: "宜"}, lane_seal=True, coord_conflict=frozenset(list(conf)[:19]))
    assert n == 1                                          # 冲突不到 20：不动


def test_r5_title_column_blocked():
    """卷端／版心题列（坐标对位连起来含「總目」）整列不放。"""
    n, _ = _seal({1: ("書", "coord"), 2: ("總", "coord")}, coord={1: "書", 2: "總", 3: "目"}, lane_seal=True)
    assert n == 0


def test_human_and_excluded_untouched():
    out, kw = _r1_setup()
    out[0].chars[4].channel = "human"
    assert _run(out, lane_witness3=True, **kw)[0] == 0
    out, kw = _r1_setup()
    out[0].chars[4].doubts = ["excluded"]
    assert _run(out, lane_witness3=True, **kw)[0] == 0


# ── 开关与指纹 ────────────────────────────────────────────────────────

def test_params_off_not_in_dump():
    d = SeedAdmitParams(db_path="x", lane_seal=False).model_dump()
    assert not any(k.startswith("lane_") for k in d)
    d = SeedAdmitParams(db_path="x", lane_seal=True).model_dump()
    assert d["lane_seal"] is True and "lane_witness_fingerprint" in d


def test_slots_skip_seal_nonchar():
    from open_guji_cv.report.slots import _to_slot
    rec = AdmitRec(id=f"{B}:1:4", slot=4, admit=True, channel="seal", char=None, doubts=["lane_seal"],
                   evidence={"occluded": {"via": "coord_blank", "ref_blank": True}})
    s = _to_slot("tbook", 1, 1, rec, None)
    assert s.excluded and not s.unreadable


# ── 三通道统一异体护栏（#433 vol04：coord_fallback 把刻本「㫖」放成「旨」）──────────────

def test_lane_variant_guard_blocks_when_candidate_is_variant():
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.95)", "上下文 margin 不足(0.10)"], char="旨")})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + "旨" + chars[5:] + "後") for k in "dwy"]
    p = SeedAdmitParams(db_path="x", lane_coord=True)
    mm = {f"{B}:1:5": NS(char=None, candidates=[("旨", 0.95), ("㫖", 0.94)], guard=None)}
    n = _review_lanes_pass(p, out, mm, {}, _ids({5: "旨"}), _vm(), lambda: wits)
    r = out[0].chars[4]
    assert n == 0 and not r.admit
    assert r.evidence["lane_skip"]["why"] == "cand_variant" and r.evidence["lane_skip"]["form"] == "㫖"


def test_lane_variant_guard_off_restores_old_behaviour():
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.95)", "上下文 margin 不足(0.10)"], char="旨")})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + "旨" + chars[5:] + "後") for k in "dwy"]
    p = SeedAdmitParams(db_path="x", lane_coord=True, lane_variant_guard=False)
    mm = {f"{B}:1:5": NS(char=None, candidates=[("旨", 0.95), ("㫖", 0.94)], guard=None)}
    n = _review_lanes_pass(p, out, mm, {}, _ids({5: "旨"}), _vm(), lambda: wits)
    assert n == 1 and out[0].chars[4].char == "旨"


# ── lane_variant_keep_rare（A24 10-24，vol11–20：整理本照录刻本异体、库首位同形，却被异体护栏拦）──────

def _keep_rare(char, cands, **params):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.95)", "上下文 margin 不足(0.10)"], char=char)})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + char + chars[5:] + "後") for k in "dwy"]
    p = SeedAdmitParams(db_path="x", lane_coord=True, **params)
    mm = {f"{B}:1:5": NS(char=None, candidates=cands, guard=None)}
    n = _review_lanes_pass(p, out, mm, {}, _ids({5: char}), _vm(), lambda: wits)
    return n, out[0].chars[4]


def test_keep_rare_admits_rare_variant_agreed_by_lib_and_coord():
    n, r = _keep_rare("䘮", [("䘮", 0.989), ("喪", 0.955)])
    assert n == 1 and r.admit and r.char == "䘮" and r.channel == "coord_fallback"
    assert r.evidence["lane"]["keep_rare"] == "喪"


def test_keep_rare_does_not_turn_rare_variant_into_common_form():
    # 放的是通用字（喪）、候选里有刻本异体（䘮）：照旧拦——这正是 #433 护栏要防的
    n, r = _keep_rare("喪", [("喪", 0.95), ("䘮", 0.94)])
    assert n == 0 and not r.admit and r.evidence["lane_skip"]["why"] == "cand_variant"


def test_keep_rare_skips_group_members():
    # 㫖 属字组 zhi，由字组按刻形判，不走这条
    n, r = _keep_rare("㫖", [("㫖", 0.99), ("旨", 0.97)])
    assert n == 0 and r.evidence["lane_skip"]["why"] == "cand_variant"


pytestmark = pytest.mark.usefixtures("seed_admit_switches_off")   # 老测试按「放行开关缺省全关」造的数据，见 conftest


@pytest.mark.parametrize("doubt", ["group_flow_disagree", "group_flow_ctx_contra"])
def test_r4_never_lifts_group_flow_contra(doubt):
    """字组流程里文意给了别的字而留审的格（vol11 18:5:11 顧炎武日知錄被 witness3 按整理本放成曰）：
    补放通道不按整理本字放回。"""
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=[doubt], char="夫")})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + "天" + chars[5:] + "後") for k in "dwy"]
    n, rs = _run(out, lib={5: "天"}, coord=_ids({5: "天"}), wits=wits, lane_coord=True)
    assert n == 0 and not rs[5].admit


# ── 异体形近规则先于印章（occluded_variant_first，A31 10-28）──────────────────

def _seal_variant(cands, **params):
    """第 5 格遮挡、默认字＝坐标对位字「旨」；库候选 `cands`。"""
    chars = BODY[:20]
    out = _page(chars, {5: dict(doubts=["occluded"], char="旨",
                                evidence={"occluded": {"density": 9.0, "via": "coord"}})})
    p = SeedAdmitParams(db_path="x", lane_seal=True, **params)
    mm = {f"{B}:1:5": NS(char=None, candidates=cands, guard=None)}
    n = _review_lanes_pass(p, out, mm, {}, _ids({5: "旨"}), _vm(), None)
    return n, out[0].chars[4]


def test_seal_variant_first_admits_when_lib_top_is_default():
    """库首位＝默认字、候选里有它的异体：异体护栏不拦，R5 放默认字。"""
    n, r = _seal_variant([("旨", 0.97), ("㫖", 0.96)])
    assert n == 1 and r.admit and r.char == "旨" and r.channel == "seal"
    assert r.evidence["lane"]["variant_first"] == "㫖"


def test_seal_variant_first_needs_lib_top_equal_and_cov():
    # 库首位是异体（㫖）：本规则不放；旨㫖 同在暂归一组，由 `lane_seal_codepoint_variant` 放组定的字（另测）
    n, r = _seal_variant([("㫖", 0.97), ("旨", 0.96)])
    assert n == 1 and r.char == "㫖" and "variant_first" not in r.evidence["lane"]
    n, r = _seal_variant([("旨", 0.85), ("㫖", 0.84)])  # 覆盖度 < seal_lib_cov：本规则不放（落到暂归一）
    assert n == 1 and r.char == "㫖" and "variant_first" not in r.evidence["lane"]


def test_follow_ref_decide_allows_occluded_only_when_variant_first():
    from open_guji_cv.steps.seed_admit import follow_ref_decide
    kw = dict(admit=False, channel=None, char="盖", doubts=["occluded"], ref="盖", cands=[("蓋", 0.97), ("善", 0.5)],
              verdict=None, guard=None, ctx_char=None, rules={"盖": "蓋"}, cov_min=0.92, gap_min=0.005)
    assert follow_ref_decide(**kw) is None
    assert follow_ref_decide(**kw, allow_occluded=True) == "admit"


def _flow_occluded(monkeypatch, lifted_char, **params):
    """字组流程在遮挡格上放行 `lifted_char` 时，`_group_flow_pass` 的核对（`occluded_variant_first` ③）。"""
    from types import SimpleNamespace as _NS
    import open_guji_cv.groups.flow as flow
    from open_guji_cv.steps.seed_admit import _group_flow_pass
    out = _page(BODY[:10], {3: dict(doubts=["occluded"], char="黃", evidence={"occluded": {"density": 9.0, "via": "coord"}})})

    def fake(seq, amap, cands_of, blocked, cfg, **kw):
        rec = next(r for r in seq if r.slot == 3)
        assert not blocked(rec)
        rec.admit, rec.channel, rec.provenance, rec.char, rec.doubts = True, "group_flow", "context", lifted_char, []
        return _NS(lifted=1, demoted=0)
    monkeypatch.setattr(flow, "group_flow_pass", fake)
    p = SeedAdmitParams(db_path="x", **params)
    net = _group_flow_pass(p, out, {}, {}, None, 1, {})
    return net, out[0].chars[2]


def test_group_flow_occluded_admits_only_when_char_is_default(monkeypatch):
    net, r = _flow_occluded(monkeypatch, "黃")
    assert net == 1 and r.admit and r.char == "黃" and r.evidence["occluded_variant_first"] == "group_flow"
    net, r = _flow_occluded(monkeypatch, "黄")            # 给了别的字：退回待审，字和疑问原样
    assert net == 0 and not r.admit and r.char == "黃" and r.doubts == ["occluded"] and r.channel is None


def _flow_form_open(monkeypatch, **params):
    """写法待定格（`form_open`）在 `_group_flow_pass` 里是不是硬护栏（`group_flow_form_open`，A24 Z06 深挖 2026-11-06）。"""
    from types import SimpleNamespace as _NS
    import open_guji_cv.groups.flow as flow
    from open_guji_cv.steps.seed_admit import _group_flow_pass
    out = _page(BODY[:10], {3: dict(doubts=["form_open"], char=None)})
    seen = {}

    def fake(seq, amap, cands_of, blocked, cfg, **kw):
        seen["blocked"] = blocked(next(r for r in seq if r.slot == 3))
        return _NS(lifted=0, demoted=0)
    monkeypatch.setattr(flow, "group_flow_pass", fake)
    _group_flow_pass(SeedAdmitParams(db_path="x", **params), out, {}, {}, None, 1, {})
    return seen["blocked"]


def test_group_flow_form_open_default_on(monkeypatch):
    assert _flow_form_open(monkeypatch) is False       # 恒开（sheldon 11-07 定缺省开，11-23 起不再是参数）


# ── R4 本书 codepoints 已归一的异体对（lane_coord_codepoint_variant）──────────────

def _r4cp(cands, coord_char, **params):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.94)", "上下文 margin 不足(0.08)"], char=cands[0][0])})
    cp = {"清": "淸"}
    canon = lambda c: cp.get(c, c)    # noqa: E731
    return _run(out, lib={5: cands}, coord=_ids({5: coord_char}), canon=canon, lane_coord=True, **params)


def test_r4_codepoint_variant_off_by_default_stays():
    n, rs = _r4cp([("淸", 0.94), ("精", 0.80)], "清")
    assert n == 0 and not rs[5].admit and rs[5].evidence["lane_skip"]["why"] == "lib_variant"


def test_r4_codepoint_variant_admits_book_codepoint():
    n, rs = _r4cp([("淸", 0.94), ("清", 0.93), ("精", 0.80)], "清", lane_coord_codepoint_variant=True)
    assert n == 1 and rs[5].char == "淸" and rs[5].channel == "coord_fallback"
    assert rs[5].evidence["lane"]["via"] == "lib_coord_codepoint"
    assert rs[5].evidence["lane"]["variant_norm"] == "codepoint"


def test_r4_codepoint_variant_needs_gap_over_other_chars():
    n, rs = _r4cp([("淸", 0.94), ("精", 0.938)], "清", lane_coord_codepoint_variant=True)
    assert n == 0 and not rs[5].admit


def test_r4_codepoint_variant_params_out_of_fingerprint_when_off():
    """缺省关时三个参数不进指纹（别的书不因此重跑）。"""
    d = SeedAdmitParams(db_path="x").model_dump(mode="json")
    assert not {"lane_coord_codepoint_variant", "lane_coord_codepoint_gap", "lane_coord_codepoint_skip"} & set(d)


# ── 字组图像判官否决（lane_group_img_veto，A23 11-08，殿本 r7 人／入 2 格）──────────

def _img_group(img_char, p_img, solver="rr_img"):
    return {"decision": "review", "id": "rr", "why": "weak",
            "solvers": [{"solver": "ctx", "char": None, "why": "abstain:llm_pending"},
                        {"solver": solver, "char": img_char, "probs": {img_char: p_img, "天": 1 - p_img}, "why": "agree"}]}


@pytest.mark.parametrize("veto,img,p_img,admit", [
    (None, "夭", 0.77, True),      # 缺省关：照旧放
    (0.6, "夭", 0.77, False),      # 图像判官反对、把握够：不放
    (0.8, "夭", 0.77, True),       # 把握不够：放
    (0.6, "天", 0.90, True),       # 图像判官同意：放
])
def test_lane_group_img_veto(veto, img, p_img, admit):
    out, kw = _r1_setup()
    out[0].chars[4].evidence = {"group": _img_group(img, p_img)}
    params = {} if veto is None else {"lane_group_img_veto": veto}
    n, rs = _run(out, lane_witness3=True, **kw, **params)
    r = rs[5]
    assert r.admit is admit and n == int(admit)
    if not admit:
        assert r.evidence["lane_skip"] == {"lane": "witness3", "why": "group_img", "solver": "rr_img", "img": img, "p": p_img}
        assert "lane_group_img" in r.doubts


def test_lane_group_img_veto_ignores_non_image_solvers():
    """ids／ry_shape／bars 等非图像判官反对不算（r7 殿本 119 格看图几乎全是放行字对）。"""
    out, kw = _r1_setup()
    g = _img_group("夭", 0.9, solver="ids")
    out[0].chars[4].evidence = {"group": g}
    n, rs = _run(out, lane_witness3=True, lane_group_img_veto=0.6, **kw)
    assert n == 1 and rs[5].admit


def test_lane_group_img_veto_off_not_in_dump():
    assert "lane_group_img_veto" not in SeedAdmitParams(db_path="x").model_dump()
    assert SeedAdmitParams(db_path="x", lane_group_img_veto=0.6).model_dump()["lane_group_img_veto"] == 0.6


# ── 书级钩子 follow_ref_hooks.variant_norm（2026-11-15，史記 r68：本书已归一的异体不再被 cand_variant 拦）──────

def _hooked(hook, cands=(("旨", 0.95), ("㫖", 0.94))):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.95)", "上下文 margin 不足(0.10)"], char="旨")})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + "旨" + chars[5:] + "後") for k in "dwy"]
    p = SeedAdmitParams(db_path="x", lane_coord=True)
    mm = {f"{B}:1:5": NS(char=None, candidates=list(cands), guard=None)}
    n = _review_lanes_pass(p, out, mm, {}, _ids({5: "旨"}), _vm(), lambda: wits, variant_hook=hook)
    return n, out[0].chars[4]


def test_variant_norm_hook_default_none():
    from open_guji_cv.impl.keben import follow_ref_hooks
    assert follow_ref_hooks.variant_norm is None


def test_variant_norm_hook_admits_and_records():
    seen = {}

    def hook(**kw):
        seen.update(kw)
        return "旨"
    n, r = _hooked(hook)
    assert n == 1 and r.admit and r.char == "旨"
    assert seen["lane"] == "coord_fallback" and seen["char"] == "旨" and seen["form"] == "㫖" and seen["lib"] == "旨"
    assert r.evidence["lane"]["variant_norm"] == "hook" and r.evidence["lane"]["variant_from"] == "㫖"


def test_variant_norm_hook_none_keeps_guard():
    n, r = _hooked(lambda **kw: None)
    assert n == 0 and not r.admit and r.evidence["lane_skip"]["why"] == "cand_variant"


def test_variant_norm_hook_must_stay_same_semantic():
    n, r = _hooked(lambda **kw: "天")         # 钩子给了语义不同的字：忽略，照旧拦
    assert n == 0 and r.evidence["lane_skip"]["why"] == "cand_variant"


# ── 书级钩子 follow_ref_hooks.variant_rank（2026-11-16，史記：异体只排库后几名时按书放行，不靠码位归一）──────

def _ranked(hook, cands=(("旨", 0.95), ("㫖", 0.94)), vhook=None):
    chars = BODY[:30]
    out = _page(chars, {5: {"doubts": ["库 unsure(cov=0.95)", "上下文 margin 不足(0.10)"], "char": "旨"}})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + "旨" + chars[5:] + "後") for k in "dwy"]
    p = SeedAdmitParams(db_path="x", lane_coord=True)
    mm = {f"{B}:1:5": NS(char=None, candidates=list(cands), guard=None)}
    n = _review_lanes_pass(p, out, mm, {}, _ids({5: "旨"}), _vm(), lambda: wits, variant_hook=vhook, rank_hook=hook)
    return n, out[0].chars[4]


def test_variant_rank_hook_default_none():
    from open_guji_cv.impl.keben import follow_ref_hooks
    assert follow_ref_hooks.variant_rank is None


def test_variant_rank_hook_admits_and_records():
    seen = {}

    def hook(**kw):
        seen.update(kw)
        return kw["char"] if all(r >= 2 for r, _, _ in kw["forms"]) else None
    n, r = _ranked(hook)
    assert n == 1 and r.admit and r.char == "旨"
    assert seen["lane"] == "coord_fallback" and seen["forms"] == ((2, "㫖", 0.94),) and seen["lib"] == "旨"
    assert seen["cands"] == (("旨", 0.95), ("㫖", 0.94))
    lane = r.evidence["lane"]
    assert lane["variant_rank"] == "hook" and lane["variant_from"] == "㫖" and lane["variant_ranks"] == [[2, "㫖", 0.94]]


def test_variant_rank_hook_top_variant_stays():
    def hook(**kw):
        return kw["char"] if all(r >= 2 for r, _, _ in kw["forms"]) else None
    n, r = _ranked(hook, cands=(("㫖", 0.95), ("旨", 0.94)))     # 异体是库首位：前面 lib_variant 一支就拦了，钩子也不放
    assert n == 0 and not r.admit


def test_variant_rank_hook_after_variant_norm():
    calls = []
    n, r = _ranked(lambda **kw: calls.append("rank") or None, vhook=lambda **kw: calls.append("norm") or "旨")
    assert n == 1 and calls == ["norm"] and r.evidence["lane"]["variant_norm"] == "hook"


def test_variant_rank_hook_must_stay_same_semantic():
    n, r = _ranked(lambda **kw: "天")
    assert n == 0 and r.evidence["lane_skip"]["why"] == "cand_variant"


# ── 书级 semantic_extra（2026-11-16，史記：VariantMap 没有 圗／圖，异体护栏认不出、variant_rank 不起作用）──────

def test_semantic_extra_default_empty_not_dumped():
    assert "semantic_extra" not in SeedAdmitParams(db_path="x").model_dump()
    assert SeedAdmitParams(db_path="x", semantic_extra="圗=圖").model_dump()["semantic_extra"] == "圗=圖"


def test_semantic_extra_map():
    import pytest

    from open_guji_cv.steps.seed_admit import _ExtraSemanticMap, _parse_semantic_extra
    vm = _ExtraSemanticMap(_vm(), _parse_semantic_extra("圗=圖, 兾=冀"))
    assert vm.semantic("圗") == vm.semantic("圖") and vm.semantic("兾") == vm.semantic("冀")
    assert vm.semantic("天") == "天"
    with pytest.raises(ValueError):
        _parse_semantic_extra("圗圖")


# ── 库否决（witness3／coord_fallback，lane_lib_veto，全唐文 11-19）─────────────

def test_lane_lib_veto_witness3_and_coord():
    """库首位 cov ≥ 阈值、与要放的字不同（非异体）→ 不放、送审；缺省 0 照旧放；cov 不够照旧放。"""
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.99)]}
    n, rs = _run(out, lane_witness3=True, **kw)                       # 缺省关：照旧放整理本字
    assert n == 1 and rs[5].char == "天"
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.99)]}
    n, rs = _run(out, lane_witness3=True, lane_lib_veto=0.98, **kw)
    assert n == 0 and not rs[5].admit
    assert rs[5].evidence["lane_skip"] == {"lane": "witness3", "why": "lib_veto", "lib": "大", "cov": 0.99}
    assert "lane_lib_veto" in rs[5].doubts
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.97)]}
    assert _run(out, lane_witness3=True, lane_lib_veto=0.98, **kw)[0] == 1    # cov 不够：照放
    def r4(lib_char, wit_chars):
        chars = BODY[:30]
        out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.99)", "上下文 margin 不足(0.10)"], char=lib_char)})
        wits = [_wit(f"{k}.txt", "前" + chars[:4] + c + chars[5:] + "後") for k, c in zip("dwy", wit_chars)]
        return _run(out, lib={5: [(lib_char, 0.99)]}, coord=_ids({5: "天"}), wits=wits, lane_coord=True, lane_lib_veto=0.98)
    n, rs = r4("夫", "天天天")
    assert n == 0 and rs[5].evidence["lane_skip"]["why"] == "lib_veto"
    n, rs = r4("天", "天夫夫")                                         # 放的就是库首位：不受影响
    assert n == 1 and rs[5].evidence["lane"]["via"] == "lib_coord_primary"


def test_lane_lib_veto_off_not_in_dump():
    assert "lane_lib_veto" not in SeedAdmitParams(db_path="x", lane_witness3=True).model_dump()
    assert SeedAdmitParams(db_path="x", lane_witness3=True, lane_lib_veto=0.98).model_dump()["lane_lib_veto"] == 0.98


def test_lane_lib_veto_pairs_follow_lib_form():
    """名单里的异体对：库否决不否，改放库首位的形（照刻形）；名单外的对照旧否决；缺省空不进 dump。"""
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.99)]}
    n, rs = _run(out, lane_witness3=True, lane_lib_veto=0.98, lane_lib_veto_pairs=["天大"], **kw)
    assert n == 1 and rs[5].admit and rs[5].char == "大"
    assert rs[5].evidence["lane"]["lib_form"] == {"from": "天", "cov": 0.99}
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.99)]}
    n, rs = _run(out, lane_witness3=True, lane_lib_veto=0.98, lane_lib_veto_pairs=["天太", "大"], **kw)
    assert n == 0 and not rs[5].admit and rs[5].evidence["lane_skip"]["why"] == "lib_veto"
    d = SeedAdmitParams(db_path="x", lane_witness3=True, lane_lib_veto=0.98).model_dump()
    assert "lane_lib_veto_pairs" not in d
    assert SeedAdmitParams(db_path="x", lane_witness3=True, lane_lib_veto=0.98, lane_lib_veto_pairs=["天大"]).model_dump()["lane_lib_veto_pairs"] == ["天大"]


def _shape_table(tmp_path, *pairs, variant=True):
    f = tmp_path / "pa.yaml"
    f.write_text("schema: pair_attribution/1\npairs:\n" + "".join(
        f"  {p}: {{attr: shape{', variant: true' if variant else ''}}}\n" for p in pairs), encoding="utf-8")
    return str(f)


def test_lane_shape_first_lib_variant_releases_lib_form(tmp_path):
    """lane_shape_first：库首位与整理本字是表里的刻形同字异形、库首位 cov ≥ lane_lib_veto → witness3 放库形；其余照旧送审。"""
    vm = _vm()
    a, b = next((x, y) for x, y in (("獘", "弊"), ("峯", "峰"), ("羣", "群")) if vm.semantic(x) == vm.semantic(y))
    chars = BODY[:4] + b + BODY[5:30]
    wits = [_wit(f"{k}.txt", "前" + chars + "後") for k in "dwy"]

    def go(cov=0.99, tier=3, lean=a, **kw):
        out = _page(chars, {5: dict(doubts=["replace_align"], char=b)})
        st = {5: {"pair": [{"pair": a + b, "tier": tier, "p": 0.9, "lean": lean}]}}
        return _run(out, lane_witness3=True, lane_lib_veto=0.98, lib={5: [(a, cov)]}, amap=_ids({5: (b, "replace")}),
                    coord=_ids({5: b}), wits=wits, stage=st, **kw)
    assert go()[0] == 0                                                         # 缺省关：送审
    n, rs = go(lane_shape_first=_shape_table(tmp_path, a + b))
    assert n == 1 and rs[5].admit and rs[5].char == a and rs[5].channel == "witness3"
    assert rs[5].evidence["lane"]["lib_form"] == {"from": b, "cov": 0.99, "via": "shape_first"}
    assert go(cov=0.9, lane_shape_first=_shape_table(tmp_path, a + b))[0] == 0   # 库首位把握不够
    assert go(lane_shape_first=_shape_table(tmp_path, a + b, variant=False))[0] == 0   # 表里没标同字异形
    assert go(lane_shape_first=_shape_table(tmp_path, "天地"))[0] == 0           # 表里没这一对
    assert go(tier=2, lane_shape_first=_shape_table(tmp_path, a + b))[0] == 0   # 分类器没到终判档（奥奧）
    assert go(lean=b, lane_shape_first=_shape_table(tmp_path, a + b))[0] == 0   # 分类器倾向整理本字


def test_lane_shape_first_feeds_lib_veto_pairs(tmp_path):
    """库否决要否的格，要放的字与库首位是表里的同字异形对 → 放库形（名单由表生成）；不是同字异形仍否决。"""
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.99)]}
    st = {5: {"pair": [{"pair": "天大", "tier": 3, "p": 0.9, "lean": "大"}]}}
    n, rs = _run(out, lane_witness3=True, lane_lib_veto=0.98, lane_shape_first=_shape_table(tmp_path, "天大"), stage=st, **kw)
    assert n == 1 and rs[5].char == "大"
    out, kw = _r1_setup()
    kw["lib"] = {5: [("大", 0.99)]}
    n, rs = _run(out, lane_witness3=True, lane_lib_veto=0.98, lane_shape_first=_shape_table(tmp_path, "天大", variant=False), stage=st, **kw)
    assert n == 0 and rs[5].evidence["lane_skip"]["why"] == "lib_veto"


def test_lane_shape_first_off_not_in_dump():
    assert "lane_shape_first" not in SeedAdmitParams(db_path="x").model_dump()


def _w3_edge(lib_cands, ref):
    """witness3 三证人都给 ref，库候选 lib_cands 首位是 ref 的异体（登记表直接边、语义字没并）。"""
    chars = BODY[:4] + ref + BODY[5:30]
    out = _page(chars, {5: dict(doubts=["replace_align", "库 unsure(cov=0.95)"], char=ref)})
    wits = [_wit(f"{k}.txt", "前" + chars + "後") for k in "dwy"]
    return out, dict(lib={5: lib_cands}, amap=_ids({5: (ref, "replace")}), coord=_ids({5: ref}), wits=wits)


def test_w3_carved_edge_default_off_then_switch_review_keep():
    """`lane_witness3_carved_gap`（全唐文 朢/望、遥/遙）：缺省关＝照放整理本字；开后库首位领先够多取刻形、近平手送审、整理本字不在候选不动。"""
    out, kw = _w3_edge([("遥", 0.9838), ("遙", 0.949)], "遙")
    n, rs = _run(out, lane_witness3=True, **kw)
    assert n == 1 and rs[5].char == "遙"                                         # 缺省关＝旧行为
    out, kw = _w3_edge([("遥", 0.9838), ("遙", 0.949)], "遙")
    n, rs = _run(out, lane_witness3=True, lane_witness3_carved_gap=0.02, **kw)
    assert n == 1 and rs[5].char == "遥" and rs[5].evidence["lane"]["lib_form"]["via"] == "carved_edge"
    out, kw = _w3_edge([("朢", 0.9532), ("望", 0.9516)], "望")
    n, rs = _run(out, lane_witness3=True, lane_witness3_carved_gap=0.02, **kw)
    assert n == 0 and not rs[5].admit and rs[5].evidence["lane_skip"]["why"] == "lib_variant_edge"
    out, kw = _w3_edge([("洏", 0.9323), ("扁", 0.8984)], "而")
    n, rs = _run(out, lane_witness3=True, lane_witness3_carved_gap=0.02, **kw)
    assert n == 1 and rs[5].char == "而"


# ── witness3 形近易混对不放（witness3_near_pair_hold，三国志 12-22 夫失／戸尸）─────────

def _near_setup(lib_char, ref_char, cov, **kw):
    out, k = _r1_setup()
    chars5 = BODY[:4] + ref_char + BODY[5:30]
    k["lib"] = {5: [(lib_char, cov)]}
    k["amap"] = _ids({5: (ref_char, "replace")})
    k["coord"] = _ids({5: ref_char})
    k["wits"] = [_wit("d.txt", "前" + chars5 + "後"), _wit("w.txt", "前" + chars5 + "後"), _wit("y.txt", "前" + chars5 + "後")]
    return out, k


def test_witness3_near_pair_hold_夫失_cov_high_held():
    """库首位 夫 cov 0.9966、整理本＋坐标＋证人都是 失（形近易混对）：不放，留待审（图上是夫）。"""
    out, kw = _near_setup("夫", "失", 0.9966)
    n, rs = _run(out, lane_witness3=True, **kw)
    assert n == 0 and not rs[5].admit
    assert rs[5].evidence["lane_skip"] == {"lane": "witness3", "why": "near_pair", "lib": "夫", "ref": "失", "cov": 0.9966}
    assert "witness3_near_pair" in rs[5].doubts


def test_witness3_near_pair_hold_off_or_low_cov_or_far_pair_released():
    out, kw = _near_setup("夫", "失", 0.9966)
    assert _run(out, lane_witness3=True, witness3_near_pair_hold=False, **kw)[0] == 1     # 关＝旧行为
    out, kw = _near_setup("夫", "失", 0.95)
    assert _run(out, lane_witness3=True, **kw)[0] == 1                                    # 库首位 cov 不够：照放
    out, kw = _near_setup("口", "天", 0.9966)
    assert _run(out, lane_witness3=True, **kw)[0] == 1                                    # 不是形近对：照放
    out, kw = _near_setup("戸", "尸", 0.9973)
    n, rs = _run(out, lane_witness3=True, **kw)                                           # 戸尸 只在 near 字组（p:尸戸）里
    assert n == 0 and rs[5].evidence["lane_skip"]["why"] == "near_pair"


def test_witness3_near_pair_hold_exempt_pairs_released():
    """12-22 补判里 0 错的字对（太大 等）不退回；同形近的非豁免对（夫失）照退。"""
    out, kw = _near_setup("太", "大", 0.9966)
    assert _run(out, lane_witness3=True, **kw)[0] == 1
    out, kw = _near_setup("夫", "失", 0.9966)
    assert _run(out, lane_witness3=True, **kw)[0] == 0


def test_witness3_near_pair_hold_default_not_in_dump():
    d = SeedAdmitParams(db_path="x", lane_witness3=True).model_dump()
    assert "witness3_near_pair_hold" not in d and "witness3_near_pair_cov" not in d
    d2 = SeedAdmitParams(db_path="x", lane_witness3=True, witness3_near_pair_hold=False, witness3_near_pair_cov=0.9).model_dump()
    assert d2["witness3_near_pair_hold"] is False and d2["witness3_near_pair_cov"] == 0.9


# ── witness3 库首选反对（witness3_top_oppose_hold，殿本 12-25 回放）─────────────

def _top_setup(top_char, ref_char, cands):
    out, k = _near_setup(top_char, ref_char, 0.99)
    k["lib"] = {5: cands}
    return out, k


def test_witness3_top_oppose_ref_absent_held():
    """首选 口 cov .99、整理本字 天 不在候选（口天不是形近易混对，near_pair 不挡）：本闸挡，留待审。"""
    out, kw = _top_setup("口", "天", [("口", 0.99)])
    n, rs = _run(out, lane_witness3=True, witness3_top_oppose_hold=True, **kw)
    assert n == 0 and not rs[5].admit
    assert rs[5].evidence["lane_skip"] == {"lane": "witness3", "why": "top_oppose", "top": "口", "ref": "天",
                                           "cov": 0.99, "ref_cov": None, "basis": "ref_absent"}
    assert "witness3_top_oppose" in rs[5].doubts


def test_witness3_top_oppose_gap_and_released_cases():
    # 整理本字在候选、分差 0.03 ≥ 0.02：挡
    out, kw = _top_setup("口", "天", [("口", 0.99), ("天", 0.96)])
    n, rs = _run(out, lane_witness3=True, witness3_top_oppose_hold=True, **kw)
    assert n == 0 and rs[5].evidence["lane_skip"]["why"] == "top_oppose" and rs[5].evidence["lane_skip"]["ref_cov"] == 0.96 and rs[5].evidence["lane_skip"]["basis"] == "gap"
    # 分差 0.01、库没判同：照放
    out, kw = _top_setup("口", "天", [("口", 0.99), ("天", 0.98)])
    assert _run(out, lane_witness3=True, witness3_top_oppose_hold=True, **kw)[0] == 1
    # 首选 cov 不到 0.97：照放
    out, kw = _top_setup("口", "天", [("口", 0.96)])
    assert _run(out, lane_witness3=True, witness3_top_oppose_hold=True, **kw)[0] == 1
    # 关：旧行为
    out, kw = _top_setup("口", "天", [("口", 0.99)])
    assert _run(out, lane_witness3=True, witness3_top_oppose_hold=False, **kw)[0] == 1


def test_witness3_top_oppose_exempt_and_wenyi_pairs_released():
    """豁免对（太大）、只走文意的对（日曰）不管。"""
    out, kw = _top_setup("太", "大", [("太", 0.995)])
    assert _run(out, lane_witness3=True, witness3_top_oppose_hold=True, **kw)[0] == 1
    out, kw = _top_setup("日", "曰", [("日", 0.995)])          # 日曰 本就由 near_pair_hold 挡；关掉它只看本闸：不管
    assert _run(out, lane_witness3=True, witness3_top_oppose_hold=True, witness3_near_pair_hold=False, **kw)[0] == 1


def test_witness3_top_oppose_default_on_not_in_dump():
    p = SeedAdmitParams(db_path="x", lane_witness3=True)
    assert p.witness3_top_oppose_hold is True
    d = p.model_dump()
    assert not any(k.startswith("witness3_top_oppose") for k in d)
    d2 = SeedAdmitParams(db_path="x", lane_witness3=True, witness3_top_oppose_hold=False, witness3_top_oppose_gap=0.05).model_dump()
    assert d2["witness3_top_oppose_hold"] is False and d2["witness3_top_oppose_gap"] == 0.05


# ── coord_fallback 库首选反对（coord_fallback_top_oppose_hold，殿本 12-25 回放）──────────────

def _coord_top(cands, coord_char="天", **params):
    chars = BODY[:30]
    out = _page(chars, {5: dict(doubts=["库 unsure(cov=0.99)", "上下文 margin 不足(0.10)"], char=cands[0][0])})
    wits = [_wit(f"{k}.txt", "前" + chars[:4] + coord_char + chars[5:] + "後") for k in "dwy"]
    return _run(out, lib={5: cands}, coord=_ids({5: coord_char}), wits=wits, lane_coord=True, **params)


def test_coord_top_oppose_held_and_released():
    # 首选 口 cov .99、坐标＋证人 天 不在候选：挡
    n, rs = _coord_top([("口", 0.99)], coord_fallback_top_oppose_hold=True)
    assert n == 0 and not rs[5].admit
    assert rs[5].evidence["lane_skip"] == {"lane": "coord_fallback", "why": "top_oppose", "top": "口", "ref": "天",
                                           "cov": 0.99, "ref_cov": None, "basis": "ref_absent"}
    assert "coord_fallback_top_oppose" in rs[5].doubts
    # 分差 0.03：挡；分差 0.01：放；cov .96：放；关：放
    assert _coord_top([("口", 0.99), ("天", 0.96)], coord_fallback_top_oppose_hold=True)[0] == 0
    assert _coord_top([("口", 0.99), ("天", 0.98)], coord_fallback_top_oppose_hold=True)[0] == 1
    assert _coord_top([("口", 0.96)], coord_fallback_top_oppose_hold=True)[0] == 1
    assert _coord_top([("口", 0.99)], coord_fallback_top_oppose_hold=False)[0] == 1


def test_coord_top_oppose_lib_primary_and_exempt_released():
    # 库首位＝要放的字（lib_coord_primary）：不管
    n, rs = _coord_top([("天", 0.995)], coord_fallback_top_oppose_hold=True)
    assert n == 1 and rs[5].char == "天"
    # 豁免对 太大：不管
    n, rs = _coord_top([("太", 0.995)], coord_char="大", coord_fallback_top_oppose_hold=True)
    assert n == 1


def test_coord_top_oppose_default_on_not_in_dump():
    p = SeedAdmitParams(db_path="x", lane_coord=True)
    assert p.coord_fallback_top_oppose_hold is True
    assert not any(k.startswith("coord_fallback_top_oppose") for k in p.model_dump())
    assert SeedAdmitParams(db_path="x", lane_coord=True, coord_fallback_top_oppose_hold=False).model_dump()["coord_fallback_top_oppose_hold"] is False
