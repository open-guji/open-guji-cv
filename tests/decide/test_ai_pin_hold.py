from types import SimpleNamespace as NS

from open_guji_cv.feedback.lookup import PinTexts
from open_guji_cv.steps.seed_admit_cell import ai_pin_hold


def _texts(ch, payload, batch="MJ-ai"):
    t = PinTexts({"1:1:1": ch})
    t.ai_pins = {"1:1:1": (ch, payload, batch)}
    return t


def _p(**kw):
    return NS(**{"ai_pin_variant_hold": True, "ai_pin_require_basis": False, "ai_pin_exempt_batches": "", **kw})


def _hold(t, ch, p=None, **kw):
    return ai_pin_hold(p or _p(), t, "1:1:1", ch, **kw)


def test_variant_needs_contest_in_cell():
    t = _texts("宜", {})
    assert _hold(t, "宜", cands=["冝", "宜"])["doubt"] == "variant_tie"
    assert _hold(t, "宜", cands=["且"], ref="冝")["rival"] == ["冝"]
    assert _hold(t, "宜", cands=["且"], ref="宜") is None          # 三处都没出现另一形
    assert _hold(t, "宜", cands=["宜", "冝"]) is None              # 首选就是钉字
    assert _hold(t, "宜", _p(ai_pin_exempt_batches="MJ-ai"), cands=["冝"]) is None
    assert _hold(_texts("宜", {"basis_class": "用户定口径"}), "宜", cands=["冝"]) is None


def test_look_alike_not_variant():
    assert _hold(_texts("畫", {}), "畫", cands=["晝"], ref="晝") is None     # 晝／畫 是两个字，不是异体


def test_canon_same_partner_ignored():
    assert _hold(_texts("别", {}), "别", canon=lambda c: "别" if c == "別" else c, cands=["別"]) is None


def test_tongjia_needs_machine_top():
    t = _texts("懈", {})
    assert _hold(t, "懈", cands=["解"])["rival"] == ["解"]
    assert _hold(t, "懈", cands=["懈"]) is None


def test_basis_class():
    on = _p(ai_pin_require_basis=True)
    assert _hold(_texts("之", {}), "之", cands=["之"]) is None
    assert _hold(_texts("之", {}), "之", on, cands=["之"])["doubt"] == "ai_no_basis"
    assert _hold(_texts("之", {"basis": "wenyi"}), "之", on, cands=["之"])["doubt"] == "ai_no_basis"
    assert _hold(_texts("之", {"basis_class": "文意"}), "之", on) is None
    assert _hold(_texts("之", {"basis_class": "整理本同字"}), "之", on, ref="之") is None
    assert _hold(_texts("之", {"basis_class": "整理本同字"}), "之", on, ref="乏")
    assert _hold(_texts("之", {"basis_class": "机器首选同字"}), "之", on, cands=["之"]) is None


def test_missing_data_holds_only_when_both_missing():
    t = _texts("宜", {})
    assert _hold(t, "宜")["doubt"] == "variant_tie"                        # 两样都缺
    assert _hold(t, "宜", cands=["且"]) is None                            # 只缺整理本，按候选判
    assert _hold(t, "宜", cands=["冝"])["doubt"] == "variant_tie"
    assert _hold(t, "宜", ref="宜") is None                                # 只缺候选，按整理本判
    assert _hold(t, "宜", ref="冝")["doubt"] == "variant_tie"
    assert _hold(_texts("之", {}), "之") is None                            # 没有异体伴字


def test_exempt_cell_by_u_and_batch():
    t = PinTexts({"1:1:1": "嵗"})
    t.ai_pins = {"1:1:1": ("嵗", {}, "SJ-sui-revert-1202", 1168)}
    assert _hold(t, "嵗", cands=["歲"]) is None
    t.ai_pins = {"1:1:1": ("嵗", {}, "other", 1168)}
    assert _hold(t, "嵗", cands=["歲"])["doubt"] == "variant_tie"


def test_landed_only_keeps_while_machine_top_agrees():
    on = _p(ai_pin_require_basis=True)
    t = _texts("之", {"landed_only": True})
    assert _hold(t, "之", on, cands=["之"]) is None
    assert _hold(t, "之", on, cands=["乏"])["doubt"] == "ai_no_basis"
