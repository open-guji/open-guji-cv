# -*- coding: utf-8 -*-
"""Step7 看图判裁定无组入口（`vis_rulings`，通道 `vis_ruling`）。直接测 `_vis_ruling_pass`，数据自造，裁定库用临时目录。"""
from __future__ import annotations

from open_guji_cv.feedback.rulings import RulingStore
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps.seed_admit import SeedAdmitParams, _vis_ruling_pass

B = "tbook:1"


def _store(tmp_path, left, right, **kw):
    st = RulingStore(tmp_path)
    d = dict(char="說", conf="high", why="x", model="m", cell=f"{B}:1:2")
    d.update(kw)
    p = st.put("O", "vis-o1", left, right, char=d.pop("char"), conf=d.pop("conf"), why=d.pop("why"), model=d.pop("model"), cell=d.pop("cell"))
    p.update({"admit_ok": kw.get("admit_ok", True), "subclass": kw.get("subclass", "A68"), "ref": kw.get("ref", "說"), "machine": "誤"})
    return st


def _run(cells, amap, st):
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=c.get("admit", False), char=c.get("char"), doubts=list(c.get("doubts", [])),
                     channel=c.get("channel"), provenance=c.get("provenance", ""), evidence=c.get("evidence") or {})
            for s, c in cells.items()]
    n = _vis_ruling_pass(SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches="*"), [ColumnAdmit(col=1, chars=recs)], {f"{B}:1:{s}": (c, None) for s, c in amap.items()}, st)
    return n, {r.slot: r for r in recs}


CELLS = {1: {"admit": True, "char": "甲"}, 2: {"char": "誤"}, 3: {"admit": True, "char": "乙"}}
AMAP = {1: "甲", 2: "說", 3: "乙"}


def _cells_with(ch):
    """第 2 格的机器首选＝ch 的 CELLS（放行闸：整理本无字时 AI 字须等于机器首选才放）。"""
    return {**CELLS, 2: {"char": ch}}


def test_hit_lifts(tmp_path):
    n, r = _run(CELLS, AMAP, _store(tmp_path, "甲", "乙"))
    assert n == 1 and (r[2].admit, r[2].char, r[2].channel, r[2].provenance) == (True, "說", "vis_ruling", "match")
    assert r[2].evidence["vis_ruling"]["char"] == "說" and r[2].evidence["lifted_from"]["char"] == "誤"


def test_miss_conf_ref_subclass_hard_human(tmp_path):
    assert _run(CELLS, AMAP, _store(tmp_path, "甲", "丙"))[0] == 0                      # 窗口不同
    assert _run(CELLS, AMAP, _store(tmp_path, "甲", "乙", conf="mid"))[0] == 0
    assert _run(CELLS, AMAP, _store(tmp_path, "甲", "乙", admit_ok=False))[0] == 0
    assert _run(CELLS, AMAP, _store(tmp_path, "甲", "乙", subclass="C240"))[0] == 0     # 非 A24 名下子类
    assert _run(CELLS, {**AMAP, 2: "他"}, _store(tmp_path, "甲", "乙"))[0] == 0         # 整理本对位字变了
    for c in ({"char": "誤", "doubts": ["occluded"]}, {"char": "誤", "provenance": "human"}):
        assert _run({**CELLS, 2: c}, AMAP, _store(tmp_path, "甲", "乙"))[0] == 0


def test_adjacent_blank_cells_use_pre_pass_windows(tmp_path):
    """相邻两个漏字格：窗口按改字前算，第一格放行不改第二格的键。"""
    st = RulingStore(tmp_path)
    for cell, left, right, ch in (("a", "甲", "□乙", "靑"), ("b", "甲□", "乙", "時")):
        p = st.put("O", "vis-o1", left, right, char=ch, conf="high", why="", model="m", cell=cell)
        p.update({"admit_ok": True, "subclass": "B99", "ref": ""})
    # 放行闸（#2593）：整理本无字时 AI 字须等于机器首选（B 档），所以格里的机器首选就是裁定字
    cells = {1: {"admit": True, "char": "甲"}, 2: {"char": "靑"}, 3: {"char": "時"}, 4: {"admit": True, "char": "乙"}}
    n, r = _run(cells, {1: "甲", 2: "", 3: "", 4: "乙"}, st)
    assert n == 2 and (r[2].char, r[3].char) == ("靑", "時")


def test_src_text_ruling_lifts_and_subclass_isolated(tmp_path):
    """新图源文本层／码表裁定（prompt_ver=src-1，子类 PUA）：整理本此位无字（ref 空）也放行；子类串到别的版本不放。"""
    st = RulingStore(tmp_path)
    p = st.put("O", "src-1", "甲", "乙", char="洶", conf="high", why="x", model="src-text-text_layer", cell=f"{B}:1:2")
    p.update({"admit_ok": True, "subclass": "PUA", "ref": "", "route": "text_layer"})
    cs = _cells_with("洶")                                    # 放行闸：整理本无字时 AI 字须等于机器首选（B 档）
    n, r = _run(cs, {1: "甲", 2: "", 3: "乙"}, st)
    assert n == 1 and (r[2].char, r[2].channel) == ("洶", "vis_ruling") and r[2].evidence["vis_ruling"]["route"] == "text_layer"
    p["subclass"] = "A68"                                     # src-1 只收 PUA
    assert _run(cs, {1: "甲", 2: "", 3: "乙"}, st)[0] == 0


def test_code_conflict_demotes_admitted_not_human(tmp_path):
    st = _store(tmp_path, "甲", "乙", char="垂", ref="", admit_ok=False, subclass="PUA")
    st.put("O", "src-1", "甲", "乙", char="垂", conf="high", why="码表", model="m", cell=f"{B}:1:2")
    p = st.put("O", "src-1", "甲", "乙", char="垂", conf="high", why="码表", model="m", cell=f"{B}:1:2")
    p.update({"admit_ok": False, "subclass": "PUA", "ref": "", "route": "code_conflict", "src": "x"})
    cells = {1: {"admit": True, "char": "甲"}, 2: {"admit": True, "char": "埀", "channel": "match_solo", "provenance": "match"},
             3: {"admit": True, "char": "乙"}}
    n, r = _run(cells, {1: "甲", 2: "", 3: "乙"}, st)
    assert n == -1 and not r[2].admit and r[2].channel is None and "src_code_conflict" in r[2].doubts
    assert r[2].evidence["demoted_from"]["channel"] == "match_solo" and r[2].evidence["src_code_conflict"]["char"] == "垂"
    cells[2].update(provenance="human", channel="human")                                 # 人裁格不碰
    assert _run(cells, {1: "甲", 2: "", 3: "乙"}, st)[1][2].admit
    cells[2].update(provenance="match", channel="match_solo", char="垂")                  # 字已一致不降
    assert _run(cells, {1: "甲", 2: "", 3: "乙"}, st)[1][2].admit


def test_src_gb_subclass_lifts(tmp_path):
    st = RulingStore(tmp_path)
    p = st.put("O", "src-1", "甲", "乙", char="說", conf="high", why="文本层同", model="m", cell=f"{B}:1:2")
    p.update({"admit_ok": True, "subclass": "GB", "ref": "說", "route": "text_ref"})
    n, r = _run({**CELLS, 2: {"char": "誤", "doubts": ["ctx_garble_shape"]}}, AMAP, st)
    assert n == 1 and r[2].char == "說" and r[2].channel == "vis_ruling" and not r[2].doubts


def test_ruling_override_groups_gate(tmp_path):
    """ctx-m1 裁定越过整理本（字≠整理本）：书级白名单核同属字组；None 不核；src-1 等不受影响。"""
    def run(groups, ch="日", ref="曰"):
        st = RulingStore(tmp_path / str(groups))
        p = st.put("O", "ctx-m1", "甲", "乙", char=ch, conf="high", why="x", model="m", cell=f"{B}:1:2")
        p.update({"admit_ok": True, "subclass": "Z", "ref": ref})
        recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=s != 2, char={1: "甲", 2: "誤", 3: "乙"}[s], doubts=[], channel=None, provenance="match" if s != 2 else "", evidence={}) for s in (1, 2, 3)]
        n = _vis_ruling_pass(SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches="*", ruling_override_groups=groups), [ColumnAdmit(col=1, chars=recs)],
                             {f"{B}:1:{s}": (c, None) for s, c in {1: "甲", 2: ref, 3: "乙"}.items()}, st)
        return n
    from open_guji_cv.groups.registry import FLOW_GROUPS
    gid = next(g for g, s in FLOW_GROUPS.items() if "日" in s.members and "曰" in s.members)
    assert run(None) == 1                       # 缺省不核
    assert run((gid,)) == 1                     # 同属白名单组
    assert run(()) == 0                         # 空名单＝不许越过
    assert run(("nonexistent",)) == 0
    assert run((), ch="曰", ref="曰") == 1      # 字＝整理本，不算越过
    assert "ruling_override_groups" not in SeedAdmitParams(db_path="x").model_dump()


def test_ruling_glyph_params_default_off_and_in_dump_when_set():
    d0 = SeedAdmitParams(db_path="x").model_dump()
    assert "ruling_glyph_min_score" not in d0 and "ruling_glyph_min_margin" not in d0
    d1 = SeedAdmitParams(db_path="x", ruling_glyph_min_score=0.98, ruling_glyph_min_margin=0.02).model_dump()
    assert d1["ruling_glyph_min_score"] == 0.98 and d1["ruling_glyph_min_margin"] == 0.02


def test_ruling_ref_lead_params_default_off_and_in_dump_when_set():
    d0 = SeedAdmitParams(db_path="x").model_dump()
    assert "ruling_ref_lead_min_unseen" not in d0 and "ruling_ref_lead_min_oov" not in d0
    d1 = SeedAdmitParams(db_path="x", ruling_ref_lead_min_unseen=0.01, ruling_ref_lead_min_oov=0.02).model_dump()
    assert d1["ruling_ref_lead_min_unseen"] == 0.01 and d1["ruling_ref_lead_min_oov"] == 0.02
    d2 = SeedAdmitParams(db_path="x", ruling_ref_lead_min_oov=0.02).model_dump()
    assert "ruling_ref_lead_min_unseen" not in d2 and d2["ruling_ref_lead_min_oov"] == 0.02


def test_skip_half_blocks_ruling_on_half_cells(tmp_path):
    st = _store(tmp_path, "甲", "乙")
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=1, admit=a, char=c, doubts=[], channel=None, provenance="match" if a else "", evidence={})
            for s, a, c in (("1", True, "甲"), ("2a", False, "誤"), ("3", True, "乙"))]
    amap = {f"{B}:1:{s}": (c, None) for s, c in (("1", "甲"), ("2a", "說"), ("3", "乙"))}
    run = lambda on: _vis_ruling_pass(SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches="*", group_flow_llm_skip_half=on), [ColumnAdmit(col=1, chars=recs)], amap, st)  # noqa: E731
    assert run(True) == 0 and not recs[1].admit
    assert run(False) == 1 and recs[1].admit


def test_vis_ruling_half_lets_ruled_half_cells_through(tmp_path):
    """vis_ruling_half：skip_half 开着也放行有裁定事件的半格（格号须一致、字＝整理本字、无切分疑点）；缺省关、不进 dump。"""
    def go(sub, cell=f"{B}:1:2a", doubts=(), **kw):
        st = _store(tmp_path / sub, "甲", "乙", cell=cell)
        recs = [AdmitRec(id=f"{B}:1:{s}", slot=1, admit=a, char=c, doubts=list(doubts) if s == "2a" else [], channel=None,
                         provenance="match" if a else "", evidence={})
                for s, a, c in (("1", True, "甲"), ("2a", False, "誤"), ("3", True, "乙"))]
        amap = {f"{B}:1:{s}": (c, None) for s, c in (("1", "甲"), ("2a", "說"), ("3", "乙"))}
        p = SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches="*", group_flow_llm_skip_half=True, **kw)
        return _vis_ruling_pass(p, [ColumnAdmit(col=1, chars=recs)], amap, st), recs[1]
    assert go("a")[0] == 0
    n, r = go("b", vis_ruling_half=True)
    assert n == 1 and r.admit and r.evidence["half"] is True
    assert go("c", cell=f"{B}:1:2", vis_ruling_half=True)[0] == 0          # 格号对不上
    assert go("d", doubts=["clipped"], vis_ruling_half=True)[0] == 0       # 切分疑点
    assert go("e", doubts=["jiazhu_uneven"], vis_ruling_half=True)[0] == 0
    assert "vis_ruling_half" not in SeedAdmitParams(db_path="x").model_dump()
    assert SeedAdmitParams(db_path="x", vis_ruling_half=True).model_dump()["vis_ruling_half"] is True


def test_ref_lead_via_kept_and_fail_recorded(tmp_path):
    """终审 ref_lead：放行格证据带 via=ref_lead；没过的格（gate=ref_lead_fail）留审，证据记 ref_lead_fail。"""
    st = RulingStore(tmp_path / "ok")
    p = st.put("O", "ctx-m1", "甲", "乙", char="說", conf="high", why="x", model="m", cell=f"{B}:1:2")
    p.update({"admit_ok": True, "subclass": "N", "ref": "說", "gate": "ok", "via": "ref_lead", "ref_lead": {"layer": "unseen", "lead": 0.03}})
    n, r = _run(CELLS, AMAP, st)
    assert n == 1 and r[2].evidence["vis_ruling"]["via"] == "ref_lead" and r[2].evidence["vis_ruling"]["ref_lead"]["layer"] == "unseen"
    st2 = RulingStore(tmp_path / "fail")
    p = st2.put("O", "ctx-m1", "甲", "乙", char="說", conf="high", why="x", model="m", cell=f"{B}:1:2")
    p.update({"admit_ok": False, "subclass": "N", "ref": "說", "gate": "ref_lead_fail", "ref_lead": {"layer": "oov", "lead": 0.005}})
    n, r = _run(CELLS, AMAP, st2)
    assert n == 0 and not r[2].admit and r[2].evidence["ref_lead_fail"]["layer"] == "oov"
    n, r = _run(CELLS, {**AMAP, 2: "他"}, st2)                                            # 整理本字变了不记
    assert "ref_lead_fail" not in r[2].evidence
    n, r = _run(CELLS, AMAP, _store(tmp_path / "plain", "甲", "乙"))                       # 普通裁定不带 via
    assert "via" not in r[2].evidence["vis_ruling"]


def test_non_han_ruling_char_not_admitted(tmp_path):
    """裁定字须是汉字：超出汉字区的码位、私用码、符号一律不放（A31 11-05）；扩展区（含 Ext J，U+32BC1 等）汉字照放。"""
    for bad in ("\U00033480", "\ue123", "〓", "○", "ခ"):
        st = RulingStore(tmp_path / ("b" + str(ord(bad))))
        p = st.put("O", "src-1", "甲", "乙", char=bad, conf="high", why="x", model="src-text-text_layer", cell=f"{B}:1:2")
        p.update({"admit_ok": True, "subclass": "PUA", "ref": "", "route": "text_layer"})
        assert _run(_cells_with(bad), {1: "甲", 2: "", 3: "乙"}, st)[0] == 0, bad
    st = RulingStore(tmp_path / "ok")
    p = st.put("O", "src-1", "甲", "乙", char="\U00020000", conf="high", why="x", model="src-text-text_layer", cell=f"{B}:1:2")
    p.update({"admit_ok": True, "subclass": "PUA", "ref": "", "route": "text_layer"})
    assert _run(_cells_with("\U00020000"), {1: "甲", 2: "", 3: "乙"}, st)[0] == 1
    st = RulingStore(tmp_path / "extj")                      # Unicode 17 的 Ext J（U+323B0–3347F）是真汉字，py3.12 的 unicodedata 还不认
    p = st.put("O", "src-1", "甲", "乙", char="\U00032BC1", conf="high", why="x", model="src-text-text_layer", cell=f"{B}:1:2")
    p.update({"admit_ok": True, "subclass": "PUA", "ref": "", "route": "text_layer"})
    assert _run(_cells_with("\U00032BC1"), {1: "甲", 2: "", 3: "乙"}, st)[0] == 1


def test_l04_subclass_admitted(tmp_path):
    """L04（A23 11-06，库认不出的高把握看图裁定）收进 vis-o1 无组入口。"""
    n, r = _run(CELLS, AMAP, _store(tmp_path, "甲", "乙", subclass="L04"))
    assert n == 1 and r[2].char == "說" and r[2].channel == "vis_ruling" and r[2].evidence["vis_ruling"]["subclass"] == "L04"
    assert _run(CELLS, AMAP, _store(tmp_path, "甲", "乙", subclass="XXX"))[0] == 0


def test_ctx_extra_subclasses_book_switch(tmp_path):
    """`vis_ruling_ctx_subclasses`：ctx-m1 在 Z/N 外再收书级指定的子类；缺省空＝不收、不进 dump；不影响 vis-o1 等其它版本。"""
    st = RulingStore(tmp_path)
    p = st.put("O", "ctx-m1", "甲", "乙", char="說", conf="high", why="x", model="m", cell=f"{B}:1:2")
    p.update({"admit_ok": True, "subclass": "A", "ref": "說"})

    def run(**kw):
        recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=s != 2, char={1: "甲", 2: "誤", 3: "乙"}[s], doubts=[], channel=None,
                         provenance="match" if s != 2 else "", evidence={}) for s in (1, 2, 3)]
        return _vis_ruling_pass(SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches="*", **kw), [ColumnAdmit(col=1, chars=recs)],
                                {f"{B}:1:{s}": (c, None) for s, c in AMAP.items()}, st)
    assert run() == 0                                        # 缺省不收 A
    assert run(vis_ruling_ctx_subclasses="A") == 1
    assert run(vis_ruling_ctx_subclasses=" L, A ") == 1
    assert run(vis_ruling_ctx_subclasses="L") == 0
    assert "vis_ruling_ctx_subclasses" not in SeedAdmitParams(db_path="x").model_dump()
    assert SeedAdmitParams(db_path="x", vis_ruling_ctx_subclasses="A").model_dump()["vis_ruling_ctx_subclasses"] == "A"


def test_vis_ctx_recorded(tmp_path):
    """待审格当场记下本遍窗口（`evidence.vis_ctx`）：后面几遍改了邻格，manager 写键／补键仍按这遍的窗口（A33 11-20）。"""
    n, r = _run(CELLS, AMAP, _store(tmp_path, "甲", "丙"))     # 没命中，留审
    assert n == 0 and r[2].evidence["vis_ctx"] == {"left": "甲", "right": "乙", "ref": "說"}
    n, r = _run(CELLS, AMAP, _store(tmp_path, "甲", "乙"))     # 命中放行，也留着
    assert n == 1 and r[2].evidence["vis_ctx"]["right"] == "乙"
    assert "vis_ctx" not in r[1].evidence                      # 已放行格不记


def test_default_holds_blind_pick_when_machine_ne_ref(tmp_path):
    """ref_diff_blind_hold 缺省开（Sheldon 2026-12-10，QTW 金标回测）：机器首選 誤≠整理本 說、不同组，AI 取 說 只是盲二選一，不放。"""
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=c.get("admit", False), char=c.get("char")) for s, c in CELLS.items()]
    amap = {f"{B}:1:{s}": (c, None) for s, c in AMAP.items()}
    mmap = {f"{B}:1:2": type("M", (), {"candidates": [("誤", 0.9)]})()}
    n = _vis_ruling_pass(SeedAdmitParams(db_path="x", vis_o1_release_batches="*"), [ColumnAdmit(col=1, chars=recs)], amap, _store(tmp_path, "甲", "乙"), mmap=mmap)
    assert n == 0 and not recs[1].admit
    assert "盲二选一" in recs[1].evidence["release_gate_hold"]["why"]


def _gate(tmp_path, ver="vis-o1", batches="", level=None, sub="A68"):
    """按落盘重读走一遍（批次名由事件带出）。"""
    st = RulingStore(tmp_path)
    p = st.put("O", ver, "甲", "乙", char="說", conf="high", why="x", model="m", cell=f"{B}:1:2",
               **({"human_by": "u"} if level == "human" else {}))
    ev = next(st.log.iter_all(raw=True))
    ev.payload.update({"admit_ok": True, "subclass": sub, "ref": "說", "machine": "誤"})
    p.update(ev.payload)
    st._load()[("O", p["ctx"]["hash"], ver)] = {**p, "_batch": ev.batch}
    recs = [AdmitRec(id=f"{B}:1:{s}", slot=s, admit=s != 2, char=c, doubts=[], channel=None, provenance="", evidence={})
            for s, c in ((1, "甲"), (2, "誤"), (3, "乙"))]
    n = _vis_ruling_pass(SeedAdmitParams(db_path="x", ref_diff_blind_hold=False, vis_o1_release_batches=batches.replace("@", ev.batch)),
                         [ColumnAdmit(col=1, chars=recs)], {f"{B}:1:{s}": (c, None) for s, c in AMAP.items()}, st)
    return n, recs[1]


def test_vis_o1_only_candidate_by_default(tmp_path):
    n, r = _gate(tmp_path)
    assert n == 0 and not r.admit and r.char == "誤" and r.evidence["vis_candidate"]["char"] == "說"


def test_vis_o1_released_for_listed_batch_or_human(tmp_path):
    assert _gate(tmp_path / "batch", batches="别的批,@")[0] == 1
    assert _gate(tmp_path / "other", batches="别的批")[0] == 0
    assert _gate(tmp_path / "human", level="human")[0] == 1


def test_ctx_m1_not_affected(tmp_path):
    assert _gate(tmp_path, ver="ctx-m1", sub="Z")[0] == 1


def test_vis_o1_batch_recorded_on_load(tmp_path):
    RulingStore(tmp_path).put("O", "vis-o1", "甲", "乙", char="說", conf="high", why="x", model="m", cell=f"{B}:1:2")
    st = RulingStore(tmp_path)
    assert st.get("O", "vis-o1", "甲", "乙")["_batch"].startswith("llm-ctx-")
