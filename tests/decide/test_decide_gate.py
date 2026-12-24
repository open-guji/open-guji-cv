"""4 定字出口 gate decide_gate（2026-11-28，CV4）：只检测、不判断；不改任何格、不影响别的步骤的指纹。"""
from __future__ import annotations

import copy

import open_guji_cv.steps  # noqa: F401  —— 注册 Step 与闸
from open_guji_cv.core.pipeline import load_pipeline
from open_guji_cv.core.step import STEPS
from open_guji_cv.gates.decide_gate import DecideGateParams, detect_page
from open_guji_cv.products.kinds.decide_gate import PageDecideGate
from open_guji_cv.products.kinds.recog import (AdmitRec, AlignRec, ColumnAdmit, CoordRec, MatchRec, ColumnMatch,
                                               PageAdmit, PageAlignRef, PageMatch)

PAGE = 7
TEXT = "天地玄黃宇宙洪荒日月盈昃"


def _rec(i: int, ch: str, *, admit=True, channel="match_ref", evidence=None, provenance="match") -> AdmitRec:
    return AdmitRec(id=f"v:{PAGE}:1:{i}", slot=i, admit=admit, channel=channel, char=ch, provenance=provenance,
                    evidence=evidence if evidence is not None else {})


def _page(chars: list[AdmitRec], **kw) -> PageAdmit:
    return PageAdmit(page=PAGE, n_auto=sum(1 for c in chars if c.admit),
                     columns=[ColumnAdmit(col=1, chars=chars)], **kw)


def _align(text: str = TEXT, **kw) -> PageAlignRef:
    return PageAlignRef(page=PAGE, anchored=True,
                        coord=[CoordRec(id=f"v:{PAGE}:1:{i + 1}", col=1, slot=i + 1, ref_char=c) for i, c in enumerate(text)],
                        chars=[AlignRec(id=f"v:{PAGE}:1:{i + 1}", col=1, slot=i + 1, align_char=c, align_op="equal")
                               for i, c in enumerate(text)], **kw)


def _match(text: str = TEXT) -> PageMatch:
    return PageMatch(page=PAGE, columns=[ColumnMatch(col=1, chars=[
        MatchRec(id=f"v:{PAGE}:1:{i + 1}", slot=i + 1, verdict="same", char=c, candidates=[(c, 0.99)])
        for i, c in enumerate(text)])])


def _names(res: PageDecideGate, level=None):
    return sorted({c.name for c in res.checks if level in (None, c.level)})


def test_clean_page_passes():
    recs = [_rec(i + 1, c) for i, c in enumerate(TEXT)]
    res = detect_page(PAGE, _page(recs), align=_align(), match=_match())
    assert res.passed and res.checks == []
    assert res.metrics["n_admit"] == len(TEXT) and res.metrics["admit_rate"] == 1.0


def test_ref_shift_fails_on_consecutive_shifted_chars():
    # 放行字恰是参校本后一位的字（对位错开一位）：连续 4 格
    recs = [_rec(i + 1, TEXT[i + 1] if 2 <= i + 1 <= 5 else TEXT[i]) for i in range(len(TEXT) - 1)]
    res = detect_page(PAGE, _page(recs), align=_align(), match=_match(), params=DecideGateParams())
    shifts = [c for c in res.checks if c.name == "ref_shift"]
    assert len(shifts) == 1 and shifts[0].level == "fail" and shifts[0].unit == "col"
    assert shifts[0].metrics["shift"] == 1 and shifts[0].metrics["run"] == 4
    assert not res.passed


def test_ref_shift_needs_min_run_and_skips_human():
    recs = [_rec(i + 1, TEXT[i + 1] if 2 <= i + 1 <= 3 else TEXT[i]) for i in range(len(TEXT) - 1)]     # 只错 2 格 < k=3
    res = detect_page(PAGE, _page(recs), align=_align(), match=_match())
    assert "ref_shift" not in _names(res)
    hum = [_rec(i + 1, TEXT[i + 1] if 2 <= i + 1 <= 5 else TEXT[i], channel="human", provenance="human",
                evidence={"human": True}) for i in range(len(TEXT) - 1)]
    assert "ref_shift" not in _names(detect_page(PAGE, _page(hum), align=_align(), match=_match()))


def test_char_not_in_evidence():
    recs = [_rec(1, TEXT[0]), _rec(2, "龘")]           # 第 2 格放的字不在候选、参校本、证据里
    res = detect_page(PAGE, _page(recs), align=_align(), match=_match())
    bad = [c for c in res.checks if c.name == "char_not_in_evidence"]
    assert [c.key for c in bad] == [f"v:{PAGE}:1:2"] and bad[0].level == "fail"
    # 证据里（如字组留痕）出现过就算有出处；人裁不查
    ok = [_rec(1, TEXT[0]), _rec(2, "龘", evidence={"form": {"forms": ["龘"]}})]
    assert "char_not_in_evidence" not in _names(detect_page(PAGE, _page(ok), align=_align(), match=_match()))
    hum = [_rec(1, TEXT[0]), _rec(2, "龘", channel="human", provenance="human", evidence={"human": True})]
    assert "char_not_in_evidence" not in _names(detect_page(PAGE, _page(hum), align=_align(), match=_match()))


def test_rare_codepoint_flag():
    # 参校本作常用的「變」，放行了罕用码位「𬽠」（變／𬽠 在边表里是异体）
    al = PageAlignRef(page=PAGE, anchored=True, coord=[CoordRec(id=f"v:{PAGE}:1:1", col=1, slot=1, ref_char="變")])
    mt = PageMatch(page=PAGE, columns=[ColumnMatch(col=1, chars=[MatchRec(id=f"v:{PAGE}:1:1", slot=1, verdict="same",
                                                                           char="𬽠", candidates=[("𬽠", 0.99)])])])
    res = detect_page(PAGE, _page([_rec(1, "𬽠")]), align=al, match=mt)
    fl = [c for c in res.checks if c.name == "rare_codepoint"]
    assert len(fl) == 1 and fl[0].level == "flag" and fl[0].metrics["ref"] == "變" and res.passed
    # 放行字等于参校本字，或参校本字也不常用：不标
    al2 = PageAlignRef(page=PAGE, anchored=True, coord=[CoordRec(id=f"v:{PAGE}:1:1", col=1, slot=1, ref_char="𬽠")])
    assert "rare_codepoint" not in _names(detect_page(PAGE, _page([_rec(1, "𬽠")]), align=al2, match=mt))


def test_rare_codepoint_not_for_same_meaning_variants():
    """含义相同的异体（刊刋、即卽……）不标罕用码位：字频表只来自殿本一书，不能说别的书放的另一形「罕用」（12-24，GUJI-869）。"""
    for ch, ref in (("刊", "刋"), ("既", "旣"), ("虚", "虛")):
        al = PageAlignRef(page=PAGE, anchored=True, coord=[CoordRec(id=f"v:{PAGE}:1:1", col=1, slot=1, ref_char=ref)])
        mt = PageMatch(page=PAGE, columns=[ColumnMatch(col=1, chars=[MatchRec(id=f"v:{PAGE}:1:1", slot=1, verdict="same",
                                                                               char=ch, candidates=[(ch, 0.99)])])])
        assert "rare_codepoint" not in _names(detect_page(PAGE, _page([_rec(1, ch)]), align=al, match=mt)), (ch, ref)


def test_review_cells_are_not_checked():
    recs = [_rec(1, TEXT[0]), _rec(2, "龘", admit=False, channel=None).model_copy(update={"doubts": ["no_top"]})]
    assert detect_page(PAGE, _page(recs), align=_align(), match=_match()).checks == []


def test_page_and_col_flags():
    recs = [_rec(i + 1, c) for i, c in enumerate(TEXT)]
    # 参校本缺席
    res = detect_page(PAGE, _page(recs), match=_match())
    assert "no_align_ref" in _names(res, "flag") and res.passed and res.metrics["missing"][0] == "align_ref"
    # 没锚上也没坐标对位，却靠参校本通道放行
    un = PageAlignRef(page=PAGE, anchored=False)
    assert "unanchored_ref_admit" in _names(detect_page(PAGE, _page(recs), align=un, match=_match()), "flag")
    # 坐标退回、备选切法
    al = _align(coord_fallback={"1": "列内字数对不上"})
    res = detect_page(PAGE, _page(recs, alt_cols=[1]), align=al, match=_match())
    assert {"col_coord_fallback", "col_alt_cut"} <= set(_names(res, "flag"))


def test_step_error_and_human_unbound_and_group():
    recs = [_rec(1, TEXT[0], evidence={"human_unbound": {"char": "地", "event": "e1", "status": "review"}}),
            _rec(2, TEXT[1])]
    pg = _page(recs)
    pg.columns.append(ColumnAdmit(col=2, ok=False, error="boom"))
    res = detect_page(PAGE, pg, align=_align(), match=_match(), params=DecideGateParams())
    assert ("step_error", "fail") in {(c.name, c.level) for c in res.checks}
    flags = {c.name: c for c in res.checks if c.level == "flag"}
    hc = [c for c in res.checks if c.name == "human_conflict"]
    assert len(hc) == 1 and hc[0].level == "fail" and hc[0].metrics["human"] == "地"          # 绑丢的人裁字与放行字（天）不同
    assert not res.passed
    # 切字阶段就没过的列：不重复报 fail，只记 flag col_not_cut
    pg2 = _page([_rec(1, TEXT[0])])
    pg2.columns.append(ColumnAdmit(col=2, ok=False, error="未过交接闸: 页级未过 L1"))
    r2 = detect_page(PAGE, pg2, align=_align(), match=_match())
    assert r2.passed and "col_not_cut" in _names(r2, "flag") and "step_error" not in _names(r2)
    # 字组漏判检测（group_without_4d）2026-12-23 随 check_group 删，不再出
    assert "group_without_4d" not in _names(detect_page(PAGE, pg, align=_align(), match=_match()))


def test_detect_does_not_mutate_inputs():
    recs = [_rec(i + 1, TEXT[i + 1] if 2 <= i + 1 <= 5 else TEXT[i]) for i in range(len(TEXT) - 1)]
    pg, al, mt = _page(recs), _align(), _match()
    before = [copy.deepcopy(x.model_dump()) for x in (pg, al, mt)]
    detect_page(PAGE, pg, align=al, match=mt, params=DecideGateParams())
    assert [x.model_dump() for x in (pg, al, mt)] == before


def test_gate_attached_to_seed_admit_and_isolated():
    keben = load_pipeline("keben_body_v2")
    assert keben.gate_of("char_decide").id == "decide_gate"
    assert keben.producer_of("decide_gate").spec.id == "decide_gate"
    spec = STEPS["decide_gate"].spec
    assert spec.produces == ("decide_gate",) and "char_decide" in spec.consumes
    # 只检测：没有任何别的 Step 读它，也没有别的 Step 把它的模块列进 code_deps
    for sid, st in STEPS.items():
        if sid == "decide_gate":
            continue
        assert "decide_gate" not in st.spec.consumes + st.spec.optional_consumes, sid
        assert not any(m.endswith("decide_gate") for m in st.spec.code_deps), sid


def test_carve_pair_admit_fails_only_when_pair_configured():
    # 参校本字「觧」、放行字「解」同属刻形对：配了 carve_pairs 才报 fail（缺省不检）
    text = "天觧玄"
    recs = [_rec(1, "天"), _rec(2, "解"), _rec(3, "玄")]
    res0 = detect_page(PAGE, _page(recs), align=_align(text), match=_match("天解玄"))
    assert "carve_pair_admit" not in _names(res0)
    res = detect_page(PAGE, _page(recs), align=_align(text), match=_match("天解玄"),
                      params=DecideGateParams(carve_pairs=[["解", "觧"]]))
    hit = [c for c in res.checks if c.name == "carve_pair_admit"]
    assert len(hit) == 1 and hit[0].level == "fail" and hit[0].key.endswith(":2") and not res.passed
    # 人裁格不报
    recs[1] = _rec(2, "解", channel="human", provenance="human")
    res2 = detect_page(PAGE, _page(recs), align=_align(text), match=_match("天解玄"),
                       params=DecideGateParams(carve_pairs=[["解", "觧"]]))
    assert "carve_pair_admit" not in _names(res2)


def test_human_conflict_unanchored_is_flag_only():
    # 无锚旧人裁没绑上、字与放行字不同：flag human_conflict_unanchored，不是 fail；带锚的才 fail human_conflict
    recs = [_rec(1, TEXT[0], evidence={"human_unbound": {"char": "地", "event": "e1", "status": "unanchored"}}),
            _rec(2, TEXT[1], evidence={"human_unbound": {"char": "天", "event": "e2", "status": "review"}})]
    res = detect_page(PAGE, _page(recs), align=_align(), match=_match())
    by = {c.name: c for c in res.checks if c.name.startswith("human_conflict")}
    assert by["human_conflict_unanchored"].level == "flag" and by["human_conflict_unanchored"].key.endswith(":1")
    assert by["human_conflict"].level == "fail" and by["human_conflict"].key.endswith(":2")


def test_human_conflict_unanchored_with_u_is_fail():
    # 带 u 锚却没绑上（status=unanchored，事件在 u_events 里）：fail human_conflict（CV0 11-29）；无 u 的仍 flag
    recs = [_rec(1, TEXT[0], evidence={"human_unbound": {"char": "地", "event": "e1", "status": "unanchored"}}),
            _rec(2, TEXT[1], evidence={"human_unbound": {"char": "天", "event": "e2", "status": "unanchored"}})]
    res = detect_page(PAGE, _page(recs), align=_align(), match=_match(), u_events=frozenset({"e1"}))
    by = {c.name: c for c in res.checks if c.name.startswith("human_conflict")}
    assert by["human_conflict"].level == "fail" and by["human_conflict"].key.endswith(":1")
    assert by["human_conflict_unanchored"].level == "flag" and by["human_conflict_unanchored"].key.endswith(":2")


def test_pending_edge_stat_readonly(monkeypatch):
    """待核边只读统计：机器首选与整理本字落在待核边上的格记进 metrics，不改检测项与放行（CV4 12-04）。"""
    from open_guji_cv.gates import decide_gate as dg
    recs = [_rec(i + 1, c) for i, c in enumerate(TEXT)]
    base = detect_page(PAGE, _page(copy.deepcopy(recs)), align=_align(), match=_match())
    assert "pending_edge_cells" not in base.metrics                     # 没有待核边表＝无统计
    ref = TEXT[:4] + "宙" + TEXT[5:]                                      # 第 5 格整理本字 宙，机器首选 宇
    monkeypatch.setattr(dg, "_pending_edge_rows", lambda: {frozenset("宙宇"): "zibiao"})
    res = detect_page(PAGE, _page(copy.deepcopy(recs)), align=_align(ref), match=_match())
    cells = res.metrics["pending_edge_cells"]
    assert [c["id"] for c in cells] == [f"v:{PAGE}:1:5"] and cells[0]["machine"] == "宇" and cells[0]["ref"] == "宙"
    assert res.metrics["pending_edge_n"] == 1
    plain = detect_page(PAGE, _page(copy.deepcopy(recs)), align=_align(ref), match=_match())
    monkeypatch.setattr(dg, "_pending_edge_rows", lambda: {})
    nop = detect_page(PAGE, _page(copy.deepcopy(recs)), align=_align(ref), match=_match())
    assert [c.model_dump() for c in plain.checks] == [c.model_dump() for c in nop.checks]   # 检测项不受统计影响


INV = DecideGateParams()


# ── 不变量（CV4 12-17 复盘：原因码／来源标记／强简体字／格号口径，金标指标量不到的几类）──
def test_invariant_review_without_reason_and_pending_reason():
    bare = _rec(1, "天", admit=False, channel=None, provenance="")
    bare2 = bare.model_copy(update={"doubts": ["x"]})
    pr = bare.model_copy(update={"pending_reason": "R05"})
    for rec, want in ((bare, True), (bare2, False), (pr, False)):
        res = detect_page(PAGE, _page([rec]), params=INV)
        assert ("review_without_reason" in _names(res)) is want, rec


def test_invariant_provenance_consistency():
    ok_h = _rec(1, "天", channel="human", provenance="human", evidence={"human": True})
    ok_s = _rec(2, "地", channel="seed", provenance="seed", evidence={"seed": True})
    bad_h = _rec(3, "玄", channel="human", provenance="seed")                # 种子被标成人裁通道
    bad_s = _rec(4, "黃", channel="seed", provenance="match")
    bad_seed_human = _rec(5, "宇", channel="match_ref", provenance="seed", evidence={"human": True})
    res = detect_page(PAGE, _page([ok_h, ok_s, bad_h, bad_s, bad_seed_human]), params=INV)
    bad = sorted(c.key for c in res.checks if c.name == "provenance_inconsistent")
    assert bad == [f"v:{PAGE}:1:{i}" for i in (3, 4, 5)]
    assert all(c.level == "fail" for c in res.checks if c.name == "provenance_inconsistent")
    assert not res.passed


def test_invariant_simplified_strong_admit_flags_non_human_only():
    from open_guji_cv.clustering.seeding import simplified_strong
    ch = sorted(simplified_strong())[0]
    res = detect_page(PAGE, _page([_rec(1, ch), _rec(2, ch, channel="human", provenance="human", evidence={"human": True})]), params=INV)
    hit = [c for c in res.checks if c.name == "simplified_strong_admit"]
    assert [c.key for c in hit] == [f"v:{PAGE}:1:1"] and hit[0].level == "flag"
    assert not [c for c in res.checks if c.level == "fail" and c.name == "simplified_strong_admit"]     # 只 flag，不拦


def test_invariant_slot_key_parse_nested_ok_and_garbage_flagged():
    ok = [AdmitRec(id=f"v:{PAGE}:1:{t}", slot=5, admit=True, channel="match_ref", char="天", provenance="match",
                   evidence={}) for t in ("5", "5a", "5b", "5ba", "5bb")]
    assert "slot_key_unparseable" not in _names(detect_page(PAGE, _page(ok), params=INV))
    bad = AdmitRec(id=f"v:{PAGE}:1:5x", slot=5, admit=True, channel="match_ref", char="天", provenance="match", evidence={})
    assert "slot_key_unparseable" in _names(detect_page(PAGE, _page([bad]), params=INV))


def test_invariants_always_on_and_retired_keys_gone():
    """2026-12-23 开关清理：check_invariants（恒开）、check_group（恒关）与四个门槛收成常量；参数里没有这些字段，指纹由 RETIRED 补回。"""
    bare = _rec(1, "天", admit=False, channel=None, provenance="")
    assert [c for c in detect_page(PAGE, _page([bare])).checks if c.name == "review_without_reason"]
    for k in ("check_invariants", "check_group", "shift_run_min", "unanchored_min", "rare_freq_max", "partner_freq_min"):
        assert k not in DecideGateParams.model_fields and k not in DecideGateParams().model_dump()
