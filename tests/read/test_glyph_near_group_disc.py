"""3b `glyph_near` 的 group_disc 方法（通用组内分类器：书级 pair_clf 文件里组内两两的对各判一次、按成员平均，Q4，2026-12-01）。

相似度网络随机初始化现造，分类器文件现写，登记表用仓里的（组 guan＝官宫宮、rr＝人入八），不依赖 R2。
"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import numpy as np
import pytest

from open_guji_cv.groups import near_methods as NM
from open_guji_cv.groups import near_registry, pair_clf
import open_guji_cv.steps  # noqa: F401  —— 注册 glyph_match（方法按它的参数取 norm_stroke／sim_model）

torch = pytest.importorskip("torch")
cv2 = pytest.importorskip("cv2")

RR = sorted(near_registry.load().get("rr").chars)
GUAN = sorted(near_registry.load().get("guan").chars)


def _pair(a, b, rng, tier=2):
    return pair_clf.pair_key(a, b), {"a": a, "b": b, "tier": tier, "w": rng.normal(0, 3, 128).round(4).tolist() if tier else [], "bias": 0.1}


@pytest.fixture
def files(tmp_path):
    from open_guji_cv.clustering.sim_cnn import SimNet, model_sha256
    torch.manual_seed(0)
    sim = tmp_path / "sim.pt"
    torch.save(SimNet().state_dict(), sim)
    rng = np.random.default_rng(1)
    pairs = dict([_pair(RR[0], RR[1], rng), _pair(RR[0], RR[2], rng, tier=3), _pair(RR[1], RR[2], rng),
                  _pair(GUAN[0], GUAN[1], rng), _pair(GUAN[0], GUAN[2], rng, tier=0)])
    f = tmp_path / "pair_clf.json"
    f.write_text(json.dumps({"version": 3, "sim_model": model_sha256(str(sim))[:12], "pairs": pairs, "context": []}, ensure_ascii=False), encoding="utf-8")
    return f, sim


def _img(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    g = np.full((70, 60), 255, np.uint8)
    for _ in range(5):
        x0, y0, x1, y1 = (int(v) for v in rng.integers(5, 55, 4))
        cv2.line(g, (x0, y0), (x1, y1), 0, 4)
    return g


def _spec(files, group="rr"):
    f, sim = files
    return {"path": str(f), "group": group, "sim": str(sim)}


def test_spec_and_errors(files):
    f, sim = files
    m = NM.load_method("group_disc", _spec(files))
    assert m.patch == "char_patch" and m.chars == RR and len(m.ia) == 3 and m.tier_min == 2 and not m.missing
    with pytest.raises(ValueError, match="要写"):
        NM.load_method("group_disc", str(f))
    with pytest.raises(ValueError, match="登记表里没有组"):
        NM.load_method("group_disc", _spec(files, "没有这个组"))
    with pytest.raises(ValueError, match="sim"):
        NM.parse_spec({"path": str(f), "sim": str(sim)})
    assert "group_disc" in near_registry.handling_of("rr")["methods"]
    assert near_registry.handling_of("jys")["methods"] == []


def test_mean_of_pairwise_probs(files):
    from open_guji_cv.clustering.normalize import normalize_patch
    from open_guji_cv.clustering.sim_cnn import embed, load_net
    f, sim = files
    imgs = [_img(s) for s in range(6)]
    model = pair_clf.load(f)
    ctx = NS(params_for=lambda step: NS(sim_model={"path": str(sim)}, norm_stroke=3), book=NS(norm_stroke=None))
    m = NM.load_method("group_disc", _spec(files))
    outs = NM.score(m, imgs, "b", ctx=ctx, cells=[{} for _ in imgs])
    E = embed(load_net(str(sim)), [normalize_patch(g, stroke_width=3, isotropic=False) for g in imgs])
    for o, e in zip(outs, E):
        want = {c: [] for c in RR}
        for i, a in enumerate(RR):
            for b in RR[i + 1:]:
                pr = model["pairs"][pair_clf.pair_key(a, b)]
                pb = 1 / (1 + np.exp(-(float(pr["w"] @ e) + pr["bias"])))
                want[pr["b"]].append(pb)
                want[pr["a"]].append(1 - pb)
        assert o["sims"] == pytest.approx({c: np.mean(v) for c, v in want.items()}, abs=2e-4)
        assert sum(o["sims"].values()) == pytest.approx(1.5, abs=1e-3)
        ev = o["evidence"]
        assert ev["method"] == "group_disc" and ev["group"] == "rr" and ev["n_pairs"] == 3 and ev["tier_min"] == 2
        assert ev["top"] == max(o["sims"], key=lambda c: (o["sims"][c], -ord(c))) or o["sims"][ev["top"]] == max(o["sims"].values())
        assert set(ev["vs"]) == set(RR) - {ev["top"]} and "char" not in ev
        assert m.calibrate(o["sims"]) is None


def test_two_member_equals_pair_clf_and_missing(files):
    f, sim = files
    g = NM.load_method("group_disc", _spec(files, "guan"))
    assert g.missing == [GUAN[2]] and len(g.ia) == 1
    p = NM.load_method("pair_clf", {"path": str(f), "pair": [GUAN[0], GUAN[1]], "sim": str(sim)})
    imgs = [_img(s) for s in range(4)]
    for a, b in zip(g.score(imgs, "b", cells=[{} for _ in imgs]), p.score(imgs, "b", cells=[{} for _ in imgs])):
        assert a["sims"] == pytest.approx(b["sims"], abs=1e-4) and a["evidence"]["missing"] == [GUAN[2]]


def test_tier1_pairs_are_not_used(files):
    """有一形不到 4 例的对（档 1，类心搭的）不参与：那个成员记进 missing。"""
    f, sim = files
    d = json.loads(f.read_text(encoding="utf-8"))
    d["pairs"][pair_clf.pair_key(RR[0], RR[2])]["tier"] = 1
    d["pairs"][pair_clf.pair_key(RR[1], RR[2])]["tier"] = 1
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    m = NM.load_method("group_disc", _spec(files))
    assert len(m.ia) == 1 and m.missing == [RR[2]]
    (o,) = m.score([_img(0)], "b", cells=[{}])
    assert set(o["sims"]) == {RR[0], RR[1]} and o["evidence"]["missing"] == [RR[2]]


def test_no_usable_pair_gives_no_sims(files):
    (o,) = NM.load_method("group_disc", _spec(files, "wu")).score([_img(0)], "b", cells=[{}])
    assert o["sims"] == {} and o["evidence"]["n_pairs"] == 0


def test_fingerprint(files):
    f, sim = files
    fp = NM.method_fingerprint("group_disc", _spec(files))
    assert fp != NM.method_fingerprint("group_disc", _spec(files, "guan"))
    assert fp == "group_disc=" + NM.load_method("group_disc", _spec(files)).fingerprint()
    assert NM.load_method("group_disc", _spec(files)).model_sha == pair_clf.fingerprint(f)
