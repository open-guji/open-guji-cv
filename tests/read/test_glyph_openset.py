"""3a 库外反证（steps.glyph_openset）：纯函数口径、配置解析、关着时参数与产物不变。自造数据，不要权重。"""
import numpy as np
import pytest

from open_guji_cv.products.kinds.recog import MatchRec
from open_guji_cv.steps import glyph_openset as GO
from open_guji_cv.steps.glyph_match import GlyphMatchParams


def test_lib_mask_folds_wenyi_groups():
    m = GO.lib_mask(["己", "已", "巳", "巴", "日", "曰", "目"], ["已", "曰"])
    assert m.tolist() == [True, True, True, False, True, True, False]


def test_lead_of():
    chars = ["已", "巴", "色", "邑"]
    in_lib = np.array([False, True, True, False])
    ev = GO.lead_of(np.array([0.62, 0.55, 0.30, 0.40], dtype=np.float32), in_lib, 1, chars)
    assert ev["s_claim"] == 0.55 and ev["oos"] == ["已", 0.62] and ev["lead"] == pytest.approx(0.07, abs=1e-4)
    ev = GO.lead_of(np.array([0.30, 0.55, 0.30, 0.40], dtype=np.float32), in_lib, 1, chars)   # 被认成的字本来就最像
    assert ev["oos"][0] == "邑" and ev["lead"] == pytest.approx(-0.15, abs=1e-4)
    ev = GO.lead_of(np.array([0.3, 0.5], dtype=np.float32), np.array([True, True]), 1, ["甲", "乙"])
    assert ev["oos"] is None and ev["lead"] is None


def test_config_and_rejects():
    assert GO.OpenSetConfig.from_any(None) is None and GO.OpenSetConfig.from_any(False) is None
    assert GO.OpenSetConfig.from_any(True) == GO.OpenSetConfig(0.03, False)
    c = GO.OpenSetConfig.from_any({"lead": 0.02, "enforce": True})
    assert c.lead == 0.02 and c.enforce
    with pytest.raises(ValueError):
        GO.OpenSetConfig.from_any({"thr": 0.1})
    p = GO.OpenSetProbe.__new__(GO.OpenSetProbe)
    p.cfg = c
    assert p.rejects({"lead": 0.05}) and not p.rejects({"lead": 0.02}) and not p.rejects({"lead": None}) and not p.rejects(None)
    p.cfg = GO.OpenSetConfig(lead=0.02, enforce=False)           # 影子期：再大也不降
    assert not p.rejects({"lead": 0.5})


def test_probe_evidence_with_fake_pack(monkeypatch):
    from types import SimpleNamespace
    from open_guji_cv.steps import glyph_candidate as GC
    chars = ["已", "巴", "邑"]
    mat = np.eye(3, dtype=np.float32)
    cnn = SimpleNamespace(embed=lambda ps: np.stack(ps).astype(np.float32))
    monkeypatch.setattr(GC, "_load", lambda: {"cnn": cnn, "mat": mat, "chars": chars, "index": {c: i for i, c in enumerate(chars)}})
    monkeypatch.setattr(GC, "model_version", lambda: "r5@test")
    m = SimpleNamespace(_ids=["v2:1:1:1:1", "font:x:邑"], _chars=["巴", "邑"])     # 字体域的 邑 不算库里有
    p = GO.OpenSetProbe(m, GO.OpenSetConfig(enforce=True))
    ev = p.evidence("巴", np.array([0.8, 0.5, 0.1]))
    assert ev == {"model": "r5@test", "claim": "巴", "s_claim": 0.5, "oos": ["已", 0.8], "lead": pytest.approx(0.3, abs=1e-4)}
    assert p.rejects(ev)
    assert p.evidence("", np.zeros(3)) is None and p.evidence(None, np.zeros(3)) is None


def test_off_keeps_params_and_product_bytes(monkeypatch):
    d = GlyphMatchParams(db_path="x.db").model_dump()
    assert "open_set" not in d and "open_set_sha" not in d
    assert "variant_graph_fingerprint" not in d
    monkeypatch.setattr(GO, "openset_fingerprint", lambda v: "fp")
    d = GlyphMatchParams(db_path="x.db", open_set={"lead": 0.03}).model_dump()
    assert d["open_set"] == {"lead": 0.03} and d["open_set_sha"] == "fp"
    assert d["variant_graph_fingerprint"]
    r = MatchRec(id="a", slot=0, verdict="same", char="之", cov=0.99, wmax=1.0)
    assert "open_set" not in r.model_dump()
    r = MatchRec(id="a", slot=0, verdict="unsure", cov=0.99, wmax=1.0, guard=GO.OPENSET_GUARD,
                 open_set={"model": "m", "claim": "巴", "s_claim": 0.5, "oos": ["已", 0.6], "lead": 0.1, "demoted": True})
    assert r.model_dump()["open_set"]["demoted"] is True


def test_lead_of_skips_variant_family(monkeypatch):
    chars = ["㫖", "旨", "脂", "甲"]
    in_lib = np.array([True, False, False, True])
    sims = np.array([0.90, 0.97, 0.91, 0.5], dtype=np.float32)
    assert GO.lead_of(sims, in_lib, 0, chars)["oos"][0] == "旨"            # 不跳：旨 领先 0.07
    ev = GO.lead_of(sims, in_lib, 0, chars, skip=[1])
    assert ev["oos"][0] == "脂" and ev["lead"] == pytest.approx(0.01, abs=1e-3) and ev["oos_var"][0] == "旨"
    assert "oos_var" not in GO.lead_of(sims, in_lib, 0, chars, skip=[3])    # 跳过的字库里有：不算
    assert "旨" in GO.variant_set("㫖") and GO.same_variant("㫖", "旨") and GO.same_variant("己", "巳")   # 全唐文 004：不降
    assert not GO.same_variant("凡", "儿") and "儿" not in GO.variant_set("凡")                          # 殿本 01：照降
    assert not GO.same_variant(None, "升")
    assert GO.same_variant("卜", "⺊")           # 全唐文 061／004：库外首位 ⺊ 是卜的部首形，不当反证
    assert GO.same_variant("𢎞", "弘") and GO.same_variant("𤣥", "玄") and GO.same_variant("𤣩", "玉")   # 史記：避讳缺笔形、偏旁形，不当反证（B6）


def test_variant_graph_fingerprint_follows_variants_json(tmp_path, monkeypatch):
    """open_set 开着：variants.json 一变，参数里的 variant_graph_fingerprint 跟着变；关着不进 dump。"""
    import open_guji_cv.variants as V
    monkeypatch.setattr(GO, "openset_fingerprint", lambda v: "fp")
    f = tmp_path / "variants.json"
    monkeypatch.setattr(V, "DEFAULT_VARIANTS_JSON", f)
    f.write_text('{"pairs": []}', encoding="utf-8")
    a = GlyphMatchParams(db_path="x.db", open_set=True).model_dump()["variant_graph_fingerprint"]
    assert a and a == GlyphMatchParams(db_path="x.db", open_set=True).model_dump()["variant_graph_fingerprint"]
    f.write_text('{"pairs": [["㫖", "旨"]]}', encoding="utf-8")
    b = GlyphMatchParams(db_path="x.db", open_set=True).model_dump()["variant_graph_fingerprint"]
    assert b and b != a
    assert "variant_graph_fingerprint" not in GlyphMatchParams(db_path="x.db").model_dump()
