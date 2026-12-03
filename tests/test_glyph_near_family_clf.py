"""3b `glyph_near` 的 family_clf 方法（QTW 寇／𡨥／冠 字族 K 类＋「他」类分类器，CV3 2026-12-03）。

相似度网络随机初始化现造，模型文件现写，不依赖 R2。核：softmax 手算一致、sims 不含「他」、give／char 规则、嵌入模型对不上拒跑、指纹。
"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import numpy as np
import pytest

from open_guji_cv.groups import near_methods as NM
import open_guji_cv.steps  # noqa: F401

torch = pytest.importorskip("torch")
cv2 = pytest.importorskip("cv2")


@pytest.fixture
def files(tmp_path):
    from open_guji_cv.clustering.sim_cnn import SimNet, model_sha256
    torch.manual_seed(0)
    sim = tmp_path / "sim.pt"
    torch.save(SimNet().state_dict(), sim)
    rng = np.random.default_rng(1)
    d = {"schema": "shape_family/1", "family": "寇𡨥冠", "classes": ["冠", "寇", "𡨥", "他"], "sim_model": model_sha256(str(sim))[:12],
         "p_min": 0.5, "merge": {"宼": "𡨥"}, "w": rng.normal(0, 2, (4, 128)).round(4).tolist(), "b": [0.1, -0.2, 0.3, 0.0]}
    f = tmp_path / "kou_family_model.json"
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return f, sim


def _img(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    g = np.full((70, 60), 255, np.uint8)
    for _ in range(5):
        x0, y0, x1, y1 = (int(v) for v in rng.integers(5, 55, 4))
        cv2.line(g, (x0, y0), (x1, y1), 0, 4)
    return g


def _spec(files, **kw):
    f, sim = files
    return {"path": str(f), "group": "kgc", "sim": str(sim), **kw}


def test_scores_match_hand_softmax(files):
    from open_guji_cv.clustering.normalize import normalize_patch
    from open_guji_cv.clustering.sim_cnn import embed, load_net
    f, sim = files
    model = json.loads(f.read_text(encoding="utf-8"))
    imgs = [_img(s) for s in range(6)]
    m = NM.load_method("family_clf", _spec(files))
    assert m.patch == "char_patch"
    outs = NM.score(m, imgs, "b", cells=[{} for _ in imgs])
    E = embed(load_net(str(sim)), [normalize_patch(g) for g in imgs])
    for o, e in zip(outs, E):
        z = np.asarray(model["w"], np.float32) @ e + np.asarray(model["b"], np.float32)
        p = np.exp(z - z.max()); p /= p.sum()
        assert set(o["sims"]) == {"冠", "寇", "𡨥"}                       # 不含「他」
        assert o["sims"]["寇"] == pytest.approx(float(p[1]), abs=1e-3)
        ev = o["evidence"]
        k = int(p.argmax())
        assert ev["method"] == "family_clf" and ev["cls"] == model["classes"][k] and ev["p"] == pytest.approx(float(p[k]), abs=1e-3)
        assert ev["p_other"] == pytest.approx(float(p[3]), abs=1e-3)
        assert ev["give"] == bool(p[k] >= 0.5)
        assert ("char" in ev) == (ev["give"] and ev["cls"] != "他")
        assert m.calibrate(o["sims"]) is None


def test_errors(files, tmp_path):
    from open_guji_cv.clustering.sim_cnn import SimNet
    f, sim = files
    with pytest.raises(ValueError, match="要写"):
        NM.load_method("family_clf", {"path": str(f), "group": "kgc"})
    other = tmp_path / "o.pt"
    torch.manual_seed(5)
    torch.save(SimNet().state_dict(), other)
    with pytest.raises(ValueError, match="对不上"):
        NM.load_method("family_clf", {"path": str(f), "group": "kgc", "sim": str(other)})
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"schema": "x"}), encoding="utf-8")
    with pytest.raises(ValueError, match="shape_family/1"):
        NM.load_method("family_clf", {"path": str(bad), "group": "kgc", "sim": str(sim)})
    m = NM.load_method("family_clf", _spec(files))
    ctx = NS(params_for=lambda step: NS(sim_model={"path": str(other)}, norm_stroke=None), book=NS(norm_stroke=None))
    with pytest.raises(ValueError, match="不是同一个模型"):
        m.score([_img(0)], "b", ctx=ctx, cells=[{}])
    assert m.score([], "b") == []


def test_fingerprint(files):
    f, sim = files
    fp = NM.method_fingerprint("family_clf", _spec(files))
    assert fp == "family_clf=" + NM.load_method("family_clf", _spec(files)).fingerprint()
    assert fp != NM.method_fingerprint("family_clf", {**_spec(files), "group": "other"})
    d = json.loads(f.read_text(encoding="utf-8")); d["b"][0] += 1
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert fp != NM.method_fingerprint("family_clf", _spec(files))
    assert len(NM.load_method("family_clf", _spec(files)).model_sha) == 16
