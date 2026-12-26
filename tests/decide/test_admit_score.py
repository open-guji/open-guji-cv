# -*- coding: utf-8 -*-
"""证据计分一期：trail 记录、按表重放、LOCKED、untracked。"""
from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit
from open_guji_cv.steps import admit_score as S
from open_guji_cv.steps.admit_rules import RISKS, LOCKED, rules_for


def _page(*recs):
    return [ColumnAdmit(col=1, chars=list(recs))]


def _rec(i, admit=True, char="日", channel="iron"):
    return AdmitRec(id=f"b:1:1:{i}", slot=i, admit=admit, char=char, channel=channel)


def _demote_pass(out, ids):
    for col in out:
        for r in col.chars:
            if r.id in ids:
                r.admit, r.channel = False, None
    return len(ids)


def test_trail_and_identity():
    out = _page(_rec(1), _rec(2), _rec(3, admit=False, char=None, channel=None))
    S.traced("iron_near_pair", _demote_pass)(out, {"b:1:1:1"})

    def up(out):
        r = out[0].chars[2]
        r.admit, r.char, r.channel = True, "曰", "context"
    S.traced("review_lanes", up)(out)
    r1, r2, r3 = out[0].chars
    assert r1.evidence[S.TRAIL] == [["iron_near_pair", "-", "日", None]]
    assert r1.evidence[S.TRAIL_BASE] == [True, "日", "iron"]
    assert S.TRAIL not in r2.evidence
    assert r3.evidence[S.TRAIL] == [["review_lanes", "+", "曰", "context"]]
    rules = rules_for()
    n = S.final_gate([r for c in out for r in c.chars], rules, identity=S.all_hold(rules))
    assert not n                                  # 全 hold：与现行逐格同
    assert (r1.admit, r3.admit) == (False, True)


def test_pass_restores_and_locked():
    out = _page(_rec(1), _rec(2))
    S.traced("iron_near_pair", _demote_pass)(out, {"b:1:1:1"})
    S.traced("human_skip", _demote_pass)(out, {"b:1:1:2"})
    recs = [r for c in out for r in c.chars]
    rules = rules_for({"iron_near_pair": "pass", "human_skip": "pass"})
    n = S.final_gate(recs, rules, identity=S.all_hold(rules_for()))
    assert n["changed"] == 1
    assert (recs[0].admit, recs[0].char, recs[0].channel) == (True, "日", "iron")
    assert recs[1].admit is False                 # 人裁 LOCKED，不放开


def test_untracked_detected():
    out = _page(_rec(1))
    S.traced("iron_near_pair", _demote_pass)(out, {"b:1:1:1"})
    out[0].chars[0].admit = True                  # 没经过 traced 的改动
    rules = rules_for()
    n = S.final_gate(out[0].chars, rules, identity=S.all_hold(rules))
    assert n["untracked"] == 1 and out[0].chars[0].admit is True


def test_unknown_gate_holds():
    out = _page(_rec(1))
    S.traced("brand_new_gate", _demote_pass)(out, {"b:1:1:1"})
    n = S.final_gate(out[0].chars, rules_for())
    assert n["unknown:brand_new_gate"] == 1 and out[0].chars[0].admit is False


def test_table_covers_installed_passes():
    import open_guji_cv.steps.seed_admit as m
    import open_guji_cv.steps.seed_admit_post as p
    import open_guji_cv.steps.admit_gate as g
    names = {getattr(v, "_admit_traced") for mod in (m, p, g) for v in vars(mod).values()
             if getattr(v, "_admit_traced", None)}
    assert names and not (names - set(RISKS))
    assert LOCKED <= set(RISKS)


def test_review_cell_change_recorded_and_replayed():
    out = _page(_rec(1, admit=False, char="日", channel=None))

    def recharacter(out):
        out[0].chars[0].char = "曰"
    S.traced("pair_form", recharacter)(out)
    r = out[0].chars[0]
    assert r.evidence[S.TRAIL] == [["pair_form", "r", "曰", None]]
    assert S.replay(r, rules_for()) == (False, "曰", None)


def test_nested_pass_recorded_once_under_inner_name():
    inner = S.traced("foreign_hold", _demote_pass)

    def outer(out, ids):
        return inner(out, ids)
    out = _page(_rec(1))
    S.traced("alt_hold", outer)(out, {"b:1:1:1"})
    assert out[0].chars[0].evidence[S.TRAIL] == [["foreign_hold", "-", "日", None]]
    rules = rules_for({"alt_hold": "pass"})
    S.final_gate(out[0].chars, rules)
    assert out[0].chars[0].admit is False         # 放开 alt_hold 不连带外来墨


def test_untracked_without_trail_seen_via_base():
    out = _page(_rec(1), _rec(2))
    S.mark_base(out)
    out[0].chars[1].admit = False                 # 没走 traced、也没有 trail
    rules = rules_for()
    n = S.final_gate([r for c in out for r in c.chars], rules, identity=S.all_hold(rules))
    assert n["untracked"] == 1 and not S._BASE


def test_ref_only_form_u1_and_auto(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    monkeypatch.setattr(R, "_pairs", lambda: (frozenset({frozenset("為爲"), frozenset("增増")}), frozenset({frozenset("為爲")})))
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_replace"),     # U1：库首位爲
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="為", channel="match_ref"),         # 库首位為但靠 auto 刻例、次选爲
            AdmitRec(id="b:1:1:3", slot=3, admit=True, char="為", channel="human"),             # 人裁不动
            AdmitRec(id="b:1:1:4", slot=4, admit=True, char="為", channel="iron"),              # 不看整理本的通道不动
            AdmitRec(id="b:1:1:5", slot=5, admit=True, char="為", channel="match_ref")]         # 库首位為、人裁刻例：不拦
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    align = {"chars": [{"id": r.id, "align_char": "為"} for r in recs]}
    gm = {"columns": [{"chars": [
        {"id": "b:1:1:1", "candidates": [["爲", 0.9], ["為", 0.89]]},
        {"id": "b:1:1:2", "candidates": [["為", 0.9], ["爲", 0.89]], "matched_id": "x2"},
        {"id": "b:1:1:3", "candidates": [["爲", 0.9]]},
        {"id": "b:1:1:4", "candidates": [["爲", 0.9]]},
        {"id": "b:1:1:5", "candidates": [["為", 0.9], ["爲", 0.89]], "matched_id": "x5"}]}]}
    n = S.traced("ref_only_form", R.ref_only_form_pass)(res, align, gm, {"x2": "auto", "x5": "human"}, source="hold")
    assert n == 2 and [r.admit for r in recs] == [False, False, True, True, True]
    assert R.count_why(res) == {"lib_other_form": 1, "auto_exemplar": 1}
    off = rules_for({"ref_only_form": "pass"})                    # 关掉这条：恢复原放行
    S.final_gate(recs, off)
    assert recs[0].admit and recs[0].char == "為" and recs[0].channel == "match_replace"


def test_ref_only_form_lib_tie_and_ref_only_cache(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    monkeypatch.setattr(R, "_pairs", lambda: (frozenset({frozenset("擊撃"), frozenset("為爲")}), frozenset({frozenset("擊撃"), frozenset("為爲")})))
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="擊", channel="match_ref"),   # 人裁刻例但分差 0.002
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="擊", channel="match_ref"),   # 分差 0.05：放
            AdmitRec(id="b:1:1:3", slot=3, admit=True, char="為", channel="match_ref")]   # 来源不明但标了 cand_ref_only
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    align = {"chars": [{"id": r.id, "align_char": r.char} for r in recs]}
    gm = {"columns": [{"chars": [
        {"id": "b:1:1:1", "candidates": [["擊", 0.902], ["撃", 0.900]], "matched_id": "h1"},
        {"id": "b:1:1:2", "candidates": [["擊", 0.95], ["撃", 0.90]], "matched_id": "h2"},
        {"id": "b:1:1:3", "candidates": [["為", 0.95], ["爲", 0.90]], "matched_id": "a1"}]}]}
    n = R.ref_only_form_pass(res, align, gm, {"h1": "human", "h2": "human", "a1": "auto"}, min_weight=0.4, source="hold")
    assert n == 2 and [r.admit for r in recs] == [False, True, False]
    assert R.count_why(res) == {"lib_tie": 1, "auto_exemplar": 1}


def test_ref_only_form_no_level_and_probe(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("擊撃")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    def run(**kw):
        recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="擊", channel="match_ref"),   # 没 level 的人裁刻例
                AdmitRec(id="b:1:1:2", slot=2, admit=True, char="擊", channel="match_ref")]   # 人裁，分差 0.007
        res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
        align = {"chars": [{"id": r.id, "align_char": "擊"} for r in recs]}
        gm = {"columns": [{"chars": [
            {"id": "b:1:1:1", "candidates": [["擊", 0.95], ["撃", 0.90]], "matched_id": "u1"},
            {"id": "b:1:1:2", "candidates": [["擊", 0.907], ["撃", 0.90]], "matched_id": "h1"}]}]}
        R.ref_only_form_pass(res, align, gm, {"u1": "unknown", "h1": "human"}, **kw, source="hold")
        return recs
    a = run(no_level="hold", min_weight=0.4)
    assert [r.admit for r in a] == [False, True] and a[0].evidence["ref_only_form"]["why"] == "no_level"
    assert a[1].evidence["ref_only_probe"] == {"why": "lib_tie", "gap": 0.007, "band": "0.005-0.02", "w": 0.4}
    b = run(min_weight=0.5, no_level="pass")
    assert [r.admit for r in b] == [True, False] and b[0].evidence["ref_only_probe"]["why"] == "no_level"


def test_gap_weight_bands():
    from open_guji_cv.steps.admit_risks import gap_band, gap_weight
    assert [gap_weight(g) for g in (0.001, 0.005, 0.019, 0.02, 0.029, 0.03, None)] == [0, 0.4, 0.4, 0.8, 0.8, 1, 1]
    assert [gap_band(g) for g in (0.001, 0.01, 0.025, 0.2)] == ["<0.005", "0.005-0.02", "0.02-0.03", ">=0.03"]


def test_ref_only_form_guarantees(monkeypatch):
    """CV4 12-23 三点保证：①只放→审，不改字、不新放行、不动候选；②一个遍名一个疑问码、再跑一次不再动；③免疫通道不退审。"""
    import copy
    import random
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("為爲"), frozenset("擊撃")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    immune = ["human", "iron", "vis_ruling", "context", "consensus_lib", "code_table", "pua_code"]
    rnd = random.Random(1223)
    for _ in range(300):
        recs, gmc = [], []
        for i in range(12):
            ch = rnd.choice("為爲擊撃")
            ch2 = rnd.choice("為爲擊撃")
            ch_ = rnd.choice(R.REF_CHANNELS + tuple(immune)) if isinstance(R.REF_CHANNELS, tuple) else rnd.choice(sorted(R.REF_CHANNELS) + immune)
            recs.append(AdmitRec(id=f"b:1:1:{i}", slot=i, admit=rnd.random() < 0.8, char=ch, channel=ch_))
            s1 = rnd.uniform(0.85, 0.99)
            gmc.append({"id": f"b:1:1:{i}", "candidates": [[rnd.choice((ch, ch2)), s1], [ch2, s1 - rnd.uniform(0, 0.05)]],
                        "matched_id": f"m{i}"})
        res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
        align = {"chars": [{"id": r.id, "align_char": rnd.choice((r.char, "爲"))} for r in recs]}
        gm = {"columns": [{"chars": gmc}]}
        gm0 = copy.deepcopy(gm)
        origins = {f"m{i}": rnd.choice(("human", "auto", "ai", "unknown", "voided")) for i in range(12)}
        before = [(r.admit, r.char, r.channel) for r in recs]
        src = rnd.choice(("hold", "probe"))
        n = R.ref_only_form_pass(res, align, gm, origins, min_weight=rnd.choice((0.0, 0.4, 0.8)), source=src)
        assert gm == gm0                                          # 不动候选
        changed = 0
        for (a0, c0, ch0), r in zip(before, recs):
            assert r.char == c0                                   # 不改字
            assert not (r.admit and not a0)                       # 不新放行
            if (r.admit, r.channel) != (a0, ch0):
                changed += 1
                assert a0 and not r.admit and ch0 not in immune   # 只放→审，免疫通道不动
                assert "ref_only_form" in r.doubts and r.evidence["ref_only_form"]["why"]
        assert changed == n
        assert R.ref_only_form_pass(res, align, gm, origins, source=src) == 0  # 一格只执行一次


def test_ref_only_form_lib_replaces_ref_and_alone(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("為爲")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_replace"),  # 整理本爲、库首位為（auto）
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="為", channel="match_replace"),  # 同上但人裁刻例：只记
            AdmitRec(id="b:1:1:3", slot=3, admit=True, char="為", channel="match_ref")]      # 没整理本字、auto：只记
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    align = {"chars": [{"id": "b:1:1:1", "align_char": "爲"}, {"id": "b:1:1:2", "align_char": "爲"}]}
    gm = {"columns": [{"chars": [{"id": r.id, "candidates": [["為", 0.95], ["爲", 0.945]], "matched_id": f"m{r.slot}"}
                                 for r in recs]}]}
    n = R.ref_only_form_pass(res, align, gm, {"m1": "auto", "m2": "human", "m3": "auto"}, source="hold")
    assert n == 1 and [r.admit for r in recs] == [False, True, True]
    assert recs[0].evidence["ref_only_form"]["why"] == "lib_replaces_ref" and recs[0].char == "為"
    assert recs[1].evidence["ref_only_probe"]["why"] == "lib_over_ref"
    assert recs[2].evidence["ref_only_probe"]["why"] == "lib_alone"


def test_ref_only_form_cand_ids_unsure(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("為爲")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_ref")
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
    align = {"chars": [{"id": rec.id, "align_char": "為"}]}
    gm = {"columns": [{"chars": [{"id": rec.id, "candidates": [["為", 0.95], ["爲", 0.94]], "cand_ids": ["a1", "h9"]}]}]}
    assert R.ref_only_form_pass(res, align, gm, {"a1": "auto"}, source="hold") == 1      # unsure 格没 matched_id，靠候选刻例号判来源
    assert rec.evidence["ref_only_form"]["why"] == "auto_exemplar"


def test_ref_only_form_cand_id_single(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("為爲")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_ref")
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
    gm = {"columns": [{"chars": [{"id": rec.id, "candidates": [["為", 0.95], ["爲", 0.94]], "cand_id": "a1"}]}]}
    assert R.ref_only_form_pass(res, {"chars": [{"id": rec.id, "align_char": "為"}]}, gm, {"a1": "auto"}, source="hold") == 1


def test_ref_only_form_source_probe_and_opp_absent(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("為爲"), frozenset("徳德")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_ref"),
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="德", channel="match_ref")]
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    align = {"chars": [{"id": "b:1:1:1", "align_char": "為"}, {"id": "b:1:1:2", "align_char": "德"}]}
    gm = {"columns": [{"chars": [{"id": "b:1:1:1", "candidates": [["為", 0.95], ["爲", 0.90]], "cand_id": "a1"},
                                 {"id": "b:1:1:2", "candidates": [["德", 0.95], ["悳", 0.90]], "cand_id": "h1"}]}]}
    n = R.ref_only_form_pass(res, align, gm, {"a1": "auto", "h1": "human"}, source="probe", counts={"德": 40, "徳": 0, "為": 9, "爲": 7})
    assert n == 0 and all(r.admit for r in recs)
    assert recs[0].evidence["ref_only_probe"]["only"] == "probe"
    assert recs[1].evidence["lib_rival_absent"] == {"opp": ["徳"], "n": [0], "n_self": 40}
    assert "lib_rival_absent" not in recs[0].evidence


def test_source_probe_keeps_gap_rule(monkeypatch):
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    pr = frozenset({frozenset("為爲")})
    monkeypatch.setattr(R, "_pairs", lambda: (pr, pr))
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_ref")
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
    gm = {"columns": [{"chars": [{"id": rec.id, "candidates": [["為", 0.902], ["爲", 0.900]], "cand_id": "a1"}]}]}
    n = R.ref_only_form_pass(res, {"chars": [{"id": rec.id, "align_char": "為"}]}, gm, {"a1": "auto"}, source="probe", min_weight=0.4)
    assert n == 1 and rec.evidence["ref_only_form"]["why"] == "lib_tie"      # 来源只记，分差照退


def test_ref_only_form_near_pair_only_probe(monkeypatch):
    """形近组（非异体）的库首位另一形只记 probe、不退（CV4 12-23 漢書40 盲看 20 格拦错 17）。"""
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    monkeypatch.setattr(R, "_pairs", lambda: (frozenset({frozenset("聞關"), frozenset("為爲")}), frozenset({frozenset("為爲")})))
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="聞", channel="match_ref"),
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="為", channel="match_ref")]
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    align = {"chars": [{"id": "b:1:1:1", "align_char": "聞"}, {"id": "b:1:1:2", "align_char": "為"}]}
    gm = {"columns": [{"chars": [
        {"id": "b:1:1:1", "candidates": [["關", 0.9], ["聞", 0.89]]},
        {"id": "b:1:1:2", "candidates": [["爲", 0.9], ["為", 0.89]]}]}]}
    n = R.ref_only_form_pass(res, align, gm, {}, source="hold")
    assert n == 1 and [r.admit for r in recs] == [True, False]
    assert recs[0].evidence["ref_only_probe"]["why"] == "lib_other_near"



def test_ref_only_form_source_default_probe(monkeypatch):
    """缺省来源两条只记录（协调者 12-23 07:12Z）：auto 刻例撑的登记异体格不退，记 probe。"""
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    monkeypatch.setattr(R, "_pairs", lambda: (frozenset({frozenset("為爲")}), frozenset({frozenset("為爲")})))
    rec = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="為", channel="match_ref")
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec])])
    align = {"chars": [{"id": rec.id, "align_char": "為"}]}
    gm = {"columns": [{"chars": [{"id": rec.id, "candidates": [["為", 0.9], ["爲", 0.89]], "matched_id": "x"}]}]}
    assert R.ref_only_form_pass(res, align, gm, {"x": "auto"}) == 0 and rec.admit
    assert rec.evidence["ref_only_probe"]["only"] == "probe"

def test_model_ref_only_traced_and_in_table(tmp_path):
    """CV2 54a768c9 模型切法列那道遍：收进规则表、走记录器，退下的格记 trail，按表重放后结果不变（untracked 0）。"""
    import json
    import sqlite3
    from types import SimpleNamespace as NS

    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    from open_guji_cv.steps import char_decide_reasons as CR

    db = tmp_path / "glyph.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE admissions (instance_id TEXT, provenance TEXT, evidence TEXT)")
        c.executemany("INSERT INTO admissions VALUES (?,?,?)", [
            ("b:9:1:1", "human", json.dumps({"level": "human"})), ("b:9:1:2", "auto", None),
            ("b:9:1:3", "human", json.dumps({"level": "ai"})), ("b:9:1:4", "human", None)])

    def rec(i, ch="match_ref", char="甲"):
        return AdmitRec(id=f"b:1:3:{i}", slot=i, admit=True, channel=ch, provenance="human" if ch == "human" else "align", char=char)

    def chars(ys):
        return NS(columns=[NS(col=3, chars=[NS(slot=i, sub=None, bbox_page=(0, y, 90, y + 90)) for i, y in ys.items()])])
    # 1 人裁；2 框没变；3 框没变但主切法放的是别的字；4–9 框变了：刻例来源 human／auto／ai／没记 level／本格自己／没命中
    res = PageAdmit(page=1, n_auto=9, n_review=0, columns=[ColumnAdmit(col=3, chars=[rec(1, "human")] + [rec(i) for i in range(2, 10)])])
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[rec(5), rec(6, char="乙")])])
    hit = {4: "b:9:1:1", 5: "b:9:1:2", 6: "b:9:1:3", 7: "b:9:1:4", 8: "b:1:3:8", 9: None}
    gm = NS(columns=[NS(col=3, chars=[NS(id=f"b:1:3:{i}", char="甲" if m else None, matched_id=m) for i, m in hit.items()])])
    args = (gm, main, chars({5: 200, 6: 300}), chars({i: i * 100 + (40 if i > 3 else 2) for i in range(1, 10)}), str(db))
    from open_guji_cv.steps import seed_admit as SA
    assert SA.model_ref_only_pass._admit_traced == "model_ref_only" and "model_ref_only" in RISKS
    ctx = NS(log=lambda m: None)
    S.mark_base([res.columns[0]])
    assert SA.model_ref_only_pass(ctx, 1, res, {3}, *args) == 6
    got = {r.slot: r for r in res.columns[0].chars}
    assert got[9].evidence[S.TRAIL] == [["model_ref_only", "-", "甲", None]]
    rules = rules_for()
    n = S.final_gate(res.columns[0].chars, rules, identity=S.all_hold(rules))
    assert n["untracked"] == 0 and [i for i, r in got.items() if r.admit] == [1, 2, 4]


def _tie_fixture():
    from open_guji_cv.products.kinds.recog import PageAdmit
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="㑹", channel="match_ref"),      # 平局：退
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="會", channel="match_ref"),      # 反方向（R＝會、次位㑹）也退
            AdmitRec(id="b:1:1:3", slot=3, admit=True, char="㑹", channel="match_ref"),      # 分差够大：不动
            AdmitRec(id="b:1:1:4", slot=4, admit=True, char="㑹", channel="human"),          # 人裁不动
            AdmitRec(id="b:1:1:5", slot=5, admit=True, char="㑹", channel="match_ref", provenance="seed"),   # 种子格不动
            AdmitRec(id="b:1:1:6", slot=6, admit=True, char="㑹", channel="iron"),           # 不看整理本的通道不动
            AdmitRec(id="b:1:1:7", slot=7, admit=True, char="為", channel="match_ref")]      # 字对不在表里：不动
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    rc = {1: "㑹", 2: "會", 3: "㑹", 4: "㑹", 5: "㑹", 6: "㑹", 7: "為"}
    align = {"chars": [{"id": f"b:1:1:{i}", "align_char": c} for i, c in rc.items()]}
    pair = lambda a, b, g: [[a, 0.9], [b, round(0.9 - g, 4)]]
    gm = {"columns": [{"chars": [
        {"id": "b:1:1:1", "candidates": pair("㑹", "會", 0.003)}, {"id": "b:1:1:2", "candidates": pair("會", "㑹", 0.019)},
        {"id": "b:1:1:3", "candidates": pair("㑹", "會", 0.05)}, {"id": "b:1:1:4", "candidates": pair("㑹", "會", 0.003)},
        {"id": "b:1:1:5", "candidates": pair("㑹", "會", 0.003)}, {"id": "b:1:1:6", "candidates": pair("㑹", "會", 0.003)},
        {"id": "b:1:1:7", "candidates": pair("為", "爲", 0.003)}]}]}
    return res, recs, align, gm


def test_tie_pair_pass_hits_and_guards():
    from open_guji_cv.steps import admit_risks as R
    res, recs, align, gm = _tie_fixture()
    tp = [{"a": "㑹", "b": "會", "basis": "有真值"}]
    n = S.traced("lib_tie_pair", R.tie_pair_pass)(res, align, gm, tp)
    assert n == 2 and [r.admit for r in recs] == [False, False, True, True, True, True, True]
    assert recs[0].doubts == ["lib_tie_pair"] and recs[0].evidence["lib_tie_pair"]["gap"] == 0.003
    assert recs[0].evidence["demoted_from"] == {"channel": "match_ref", "by": "lib_tie_pair"}
    off = rules_for({"lib_tie_pair": "pass"})                    # 关掉这条：恢复原放行
    S.final_gate(recs, off)
    assert recs[0].admit and recs[0].channel == "match_ref"


def test_tie_pair_pass_empty_table_is_noop():
    from open_guji_cv.steps import admit_risks as R
    res, recs, align, gm = _tie_fixture()
    for tp in (None, [], [{"a": "㑹", "b": "㑹"}]):
        assert R.tie_pair_pass(res, align, gm, tp) == 0
    assert all(r.admit and not r.doubts and not r.evidence for r in recs)


def test_tie_pairs_param_default_not_in_dump():
    from open_guji_cv.steps.seed_admit_params import SeedAdmitParams
    p = SeedAdmitParams()
    assert p.tie_pairs == [] and "tie_pairs" not in p.model_dump()


def test_tie_pair_pass_gap_line_uses_unrounded_diff():
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R
    recs = [AdmitRec(id="b:1:1:1", slot=1, admit=True, char="㑹", channel="match_ref"),      # 差 0.01996：取整成 0.02 也要拦
            AdmitRec(id="b:1:1:2", slot=2, admit=True, char="㑹", channel="match_ref")]      # 差 0.02004：不拦
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=recs)])
    align = {"chars": [{"id": r.id, "align_char": "㑹"} for r in recs]}
    gm = {"columns": [{"chars": [{"id": "b:1:1:1", "candidates": [["㑹", 0.9], ["會", 0.88004]]},
                                 {"id": "b:1:1:2", "candidates": [["㑹", 0.9], ["會", 0.87996]]}]}]}
    assert R.tie_pair_pass(res, align, gm, [{"a": "㑹", "b": "會"}]) == 1
    assert [r.admit for r in recs] == [False, True] and recs[0].evidence["lib_tie_pair"]["gap"] == 0.02


def test_model_marks_traced_and_in_table():
    """model_marks_pass 须包 _score.traced("model_marks", ...) 并登记进 RISKS，降级记 trail、untracked 为 0。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import seed_admit as SA

    assert SA.model_marks_pass._admit_traced == "model_marks"
    assert "model_marks" in RISKS

    r_new = AdmitRec(id="b:1:3:1", slot=1, admit=True, char="甲", channel="match_ref", provenance="align")
    res = PageAdmit(page=1, n_auto=1, n_review=0, columns=[ColumnAdmit(col=3, chars=[r_new])])
    r_old = AdmitRec(id="b:1:3:1", slot=1, admit=False, char=None, channel=None,
                     doubts=["excluded"], evidence={"excluded": "human:bad_cut"})
    main = PageAdmit(page=1, columns=[ColumnAdmit(col=3, chars=[r_old])])
    chars = lambda y: NS(columns=[NS(col=3, chars=[NS(slot=1, sub=None, bbox_page=(0, y, 90, y + 90))])])
    ctx = NS(log=lambda m: None)
    S.mark_base([res.columns[0]])
    n_dem, n_back = SA.model_marks_pass(ctx, 1, res, {3}, main, chars(0), chars(0))
    assert (n_dem, n_back) == (1, 0)
    assert r_new.evidence[S.TRAIL] == [["model_marks", "-", "甲", None]]
    rules = rules_for()
    cnt = S.final_gate(res.columns[0].chars, rules, identity=S.all_hold(rules))
    assert cnt["untracked"] == 0 and not r_new.admit


def test_keep_unmoved_preserves_base_tracking():
    """keep_unmoved 深拷贝替换 col.chars[i] 时须同步转挂 admit_score._BASE，确保后续漏记改动仍能被 final_gate 检出。"""
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps.seed_admit_altcut import keep_unmoved

    m = AdmitRec(id="b:1:3:1", slot=1, admit=True, char="甲", channel="match_ref")
    main = PageAdmit(page=1, n_auto=1, n_review=0, columns=[ColumnAdmit(col=3, chars=[m])])
    a = AdmitRec(id="b:1:3:1", slot=1, admit=False, char=None, channel=None)
    res = PageAdmit(page=1, n_auto=0, n_review=1, columns=[ColumnAdmit(col=3, chars=[a])])

    S.mark_base(main)
    assert keep_unmoved(res, main, {3: {"2"}}) == 1
    cloned = res.columns[0].chars[0]
    assert cloned is not m
    assert id(cloned) in S._BASE and S._BASE[id(cloned)][0] is cloned
    # 模拟后续未经 traced 的放行改动，final_gate 必须报 untracked == 1
    cloned.admit = False
    rules = rules_for()
    cnt = S.final_gate([cloned], rules, identity=S.all_hold(rules))
    assert cnt["untracked"] == 1 and not S._BASE


def test_probe_ai_pin_only_records(monkeypatch):
    """probe_ai_pin 只写 evidence['probe_ai_pin']，绝不改 admit/char/channel/doubts。"""
    from open_guji_cv.products.kinds.recog import PageAdmit
    from open_guji_cv.steps import admit_risks as R

    monkeypatch.setattr(R, "_pairs", lambda: (frozenset(), frozenset()))
    ai_both = AdmitRec(id="b:1:1:1", slot=1, admit=True, char="子", channel="human",
                       provenance="human", doubts=["d0"], evidence={"pin_level": "ai"})
    ai_ok = AdmitRec(id="b:1:1:2", slot=2, admit=True, char="予", channel="human",
                     provenance="human", doubts=[], evidence={"pin_level": "ai"})
    user_pin = AdmitRec(id="b:1:1:3", slot=3, admit=True, char="子", channel="human",
                        provenance="human", doubts=[], evidence={"pin_level": "human"})
    res = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[ai_both, ai_ok, user_pin])])
    align = {"chars": [{"id": "b:1:1:1", "align_char": "予"}, {"id": "b:1:1:2", "align_char": "予"},
                       {"id": "b:1:1:3", "align_char": "予"}]}
    gm = {"columns": [{"chars": [
        {"id": "b:1:1:1", "near_shape": {"pair": ["大", "太"]}, "candidates": [["予", 0.9]]},
        {"id": "b:1:1:2", "near_shape": {"pair": ["予", "子"]}, "candidates": [["予", 0.9]]},
        {"id": "b:1:1:3", "near_shape": {"pair": ["大", "太"]}, "candidates": [["予", 0.9]]},
    ]}]}
    assert R.probe_ai_pin(res, align, gm) == 1
    assert ai_both.evidence["probe_ai_pin"] == ["pair_check", "second_evidence_missing"]
    assert (ai_both.admit, ai_both.char, ai_both.channel, ai_both.doubts) == (True, "子", "human", ["d0"])
    assert "probe_ai_pin" not in ai_ok.evidence
    assert "probe_ai_pin" not in user_pin.evidence

