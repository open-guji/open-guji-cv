"""3a 近邻一致度（steps.glyph_agree）：证据口径、升档条件、关着时参数与产物不变。自造数据，不要权重。"""
from types import SimpleNamespace

import numpy as np
import pytest

from open_guji_cv.products.kinds.recog import MatchRec
from open_guji_cv.steps import glyph_agree as GA
from open_guji_cv.steps.glyph_rules import RULES, Rule, StepState, decide


class _Verifier:
    """精验器替身：嵌入就是归一图本身（2 维向量），逐对分＝余弦，覆盖分固定 0.9。"""

    def __init__(self, patches):
        self.net, self.cfg = object(), SimpleNamespace(fuse="mean", path="x.pt")
        self._patches = patches
        self._row = {id(x): j for j, x in enumerate(patches)}

    def _lib(self):
        return np.stack(self._patches)

    def score(self, a, b):
        return float(a @ b)

    def __call__(self, a, b, **kw):
        return SimpleNamespace(f1=(self.score(a, b) + 0.9) / 2)


def _unit(deg):
    r = np.deg2rad(deg)
    return np.array([np.cos(r), np.sin(r)])


@pytest.fixture
def probe(monkeypatch):
    from open_guji_cv.clustering import sim_cnn
    monkeypatch.setattr(sim_cnn, "embed", lambda net, ps, batch=512: np.stack(ps))
    monkeypatch.setattr(sim_cnn, "model_sha256", lambda p: "ab" * 32)
    monkeypatch.setattr(GA, "group_chars", lambda: frozenset("官宫"))
    # 甲 3 例挨着 0°，乙 2 例在 30° 附近，字体域一例正在 0°（不许算进近邻），官 1 例在 90°
    chars = ["甲", "甲", "甲", "乙", "乙", "甲", "官"]
    ids = ["v2:1:1:1:1", "v2:1:1:1:2", "v2:1:1:1:3", "v2:1:1:2:1", "v2:1:1:2:2", "font:x:甲", "v2:1:1:3:1"]
    patches = [_unit(d) for d in (1, 2, 3, 30, 32, 0, 90)]
    m = SimpleNamespace(_ids=ids, _chars=chars, _patches=patches, _verify=_Verifier(patches),
                        _same_cell_rows=lambda cid: {0} if cid == "self" else set())
    return GA.AgreeProbe(m, GA.AgreeConfig(k=3)), m


def _res(cands, guard=None, verdict="unsure"):
    return SimpleNamespace(verdict=verdict, char=None, matched_id=None, cov=cands[0][1], wmax=3.0, candidates=cands,
                           guard=guard, near_shape=None, same_hits=())


def test_evidence_counts_knn_without_font_and_self(probe):
    p, m = probe
    q = _unit(0)
    p.begin()
    for j in (0, 3):                                  # 精验碰了甲、乙各一例
        m._verify(q, m._patches[j])
    ev = p.evidence(_res([("甲", 0.99), ("乙", 0.9)]), q, None)
    assert ev["k"] == 3 and ev["model"] == "abababababab"
    a = ev["cands"]["甲"]
    assert (a["a"], a["n"]) == (1.0, 3) and a["nn"] == pytest.approx(float(_unit(1) @ q), abs=1e-4)
    assert a["cnn"] == pytest.approx(float(_unit(1) @ q), abs=1e-4) and a["cov"] == pytest.approx(0.9, abs=1e-4)
    assert ev["cands"]["乙"]["a"] == 0.0 and ev["cands"]["乙"]["n"] == 2
    # 摘掉本格自己那一行：甲剩 2 例，前 3 近邻是 甲甲乙，一致度按 min(k, n)=2 算仍是 1
    p.begin()
    ev = p.evidence(_res([("甲", 0.99)]), q, "self")
    assert ev["cands"]["甲"] == {"a": 1.0, "nn": pytest.approx(float(_unit(2) @ q), abs=1e-4), "n": 2}


def test_promote_conditions(probe):
    p, m = probe
    q = _unit(0)

    def run(cands, guard=None):
        p.begin()
        r = _res(cands, guard)
        st = StepState(params=SimpleNamespace(consensus_min_confirmed=0, consensus_cov=1, consensus_margin=1,
                                              consensus_family_guard=None),
                       agree=p, agree_ev=p.evidence(r, q, None))
        return decide(r, st)

    d = run([("甲", 0.985), ("乙", 0.9)])
    assert (d.verdict, d.char, d.via) == ("same", "甲", "agree:1.00")
    assert run([("甲", 0.975), ("乙", 0.9)]).verdict == "unsure"            # 分不够
    assert run([("甲", 0.985), ("乙", 0.97)]).verdict == "unsure"           # 领先不够
    assert run([("甲", 0.985), ("乙", 0.9)], guard="never_match").verdict == "unsure"   # 护栏挡
    assert run([("乙", 0.985), ("甲", 0.9)]).verdict == "unsure"            # 近邻不是它
    q = _unit(90)
    assert run([("官", 0.99)]).verdict == "unsure"                          # 形近字组成员不升


def test_off_by_default_keeps_params_and_products():
    d = MatchRec(id="b:1:1:1", slot=1, verdict="unsure").model_dump()
    assert "agree" not in d
    assert MatchRec(id="b:1:1:1", slot=1, verdict="unsure", agree={"k": 10}).model_dump()["agree"] == {"k": 10}
    assert GA.agree_fingerprint(None) == "" and GA.AgreeConfig.from_any(False) is None
    with pytest.raises(ValueError):
        GA.AgreeConfig.from_any({"nope": 1})
    r = next(r for r in RULES if r.id is Rule.AGREE)
    assert r.order == max(x.order for x in RULES) and r.params == ("agree",)
