"""group_disc 借库档（`borrow: true`，缺省关；CV0／CV4 2026-12-01 定）：本书一形不到 4 例的对，整对借别的书刻例训的分类器只出证据。

约定（doc/参考/跨板块接口.md）：结果只在 `evidence.borrowed`（`tier: "borrowed"`），不进 `sims`、不出 p；sim 模型对不上不借。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

from open_guji_cv.groups import near_methods as NM
from open_guji_cv.groups import near_registry, pair_clf
import open_guji_cv.steps  # noqa: F401

torch = pytest.importorskip("torch")
cv2 = pytest.importorskip("cv2")

GUAN = sorted(near_registry.load().get("guan").chars)
RR = sorted(near_registry.load().get("rr").chars)


def _script():
    spec = importlib.util.spec_from_file_location("build_pair_clf", Path(__file__).resolve().parents[1] / "scripts" / "build_pair_clf.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pair(a, b, rng, tier=2):
    return pair_clf.pair_key(a, b), {"a": a, "b": b, "tier": tier, "w": rng.normal(0, 3, 128).round(4).tolist() if tier else [], "bias": 0.1}


def _bpair(a, b, rng, tier="borrowed"):
    return pair_clf.pair_key(a, b), {"a": a, "b": b, "n": [9, 9], "tier": tier, "w": rng.normal(0, 3, 128).round(4).tolist(), "bias": -0.2}


@pytest.fixture
def files(tmp_path):
    """本书：官宫 有分类器（档 2）、官宮 档 0、宫宮 没这一对。borrowed 段：三对都有（官宫 那对不该被用）。"""
    from open_guji_cv.clustering.sim_cnn import SimNet, model_sha256
    torch.manual_seed(0)
    sim = tmp_path / "sim.pt"
    torch.save(SimNet().state_dict(), sim)
    sha = model_sha256(str(sim))[:12]
    rng = np.random.default_rng(1)
    pairs = dict([_pair(GUAN[0], GUAN[1], rng), _pair(GUAN[0], GUAN[2], rng, tier=0)])
    bp = dict([_bpair(GUAN[0], GUAN[1], rng), _bpair(GUAN[0], GUAN[2], rng), _bpair(GUAN[1], GUAN[2], rng)])
    d = {"version": 3, "sim_model": sha, "pairs": pairs, "context": [],
         "borrowed": {"from": "988g3f0wsu", "lib": "g24", "sim_model": sha, "set_sha": "0123456789abcdef", "pairs": bp}}
    f = tmp_path / "pair_clf.json"
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return f, sim, d


def _img(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    g = np.full((70, 60), 255, np.uint8)
    for _ in range(5):
        x0, y0, x1, y1 = (int(v) for v in rng.integers(5, 55, 4))
        cv2.line(g, (x0, y0), (x1, y1), 0, 4)
    return g


def _spec(files, **kw):
    f, sim, _ = files
    return {"path": str(f), "group": "guan", "sim": str(sim), **kw}


def _score(spec, n=4):
    imgs = [_img(s) for s in range(n)]
    return NM.load_method("group_disc", spec).score(imgs, "b", cells=[{} for _ in imgs])


def test_off_by_default_ignores_borrowed_section(files):
    """没写 borrow（或写 false）：文件里有 borrowed 段也不读，证据、指纹与没有这个键时相同。"""
    off, off2 = _score(_spec(files)), _score(_spec(files, borrow=False))
    assert off == off2 and all("borrowed" not in o["evidence"] and "borrow_skip" not in o["evidence"] for o in off)
    assert NM.method_fingerprint("group_disc", _spec(files)) == NM.method_fingerprint("group_disc", _spec(files, borrow=False))
    assert NM.parse_spec(_spec(files, borrow=False))[1] == NM.parse_spec(_spec(files))[1]


def test_on_adds_side_evidence_and_keeps_sims(files):
    f, sim, d = files
    off, on = _score(_spec(files)), _score(_spec(files, borrow=True))
    m = NM.load_method("group_disc", _spec(files, borrow=True))
    assert len(m.ia) == 1 and len(m.b_ia) == 2          # 本书的官宫照旧用本书的；借的是 官宮、宫宮 两对
    for a, b in zip(off, on):
        assert a["sims"] == b["sims"]                    # 借来的不进 sims → 收尾拿不到它校准，不出 p
        assert set(b["sims"]) == {GUAN[0], GUAN[1]} and m.calibrate(b["sims"]) is None
        bev = b["evidence"]["borrowed"]
        assert bev["tier"] == "borrowed" and bev["n_pairs"] == 2
        assert bev["from"] == {"book": "988g3f0wsu", "lib": "g24", "sim_model": d["sim_model"], "set_sha": "0123456789abcdef"}
        assert set(bev["sims"]) == set(GUAN) and bev["top"] in GUAN and 0 <= bev["margin"] <= 1
        assert {k: v for k, v in b["evidence"].items() if k != "borrowed"} == a["evidence"]


def test_group_with_no_own_pair_gets_only_borrowed_evidence(files):
    f, sim, d = files
    d["pairs"] = {}
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    (o,) = _score(_spec(files, borrow=True), n=1)
    assert o["sims"] == {} and o["evidence"]["n_pairs"] == 0 and o["evidence"]["borrowed"]["n_pairs"] == 3


def test_sim_mismatch_skips_without_error(files):
    f, sim, d = files
    d["borrowed"]["sim_model"] = "0" * 12
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    for o in _score(_spec(files, borrow=True)):
        assert o["evidence"]["borrow_skip"] == "sim_mismatch" and "borrowed" not in o["evidence"]
        assert set(o["sims"]) == {GUAN[0], GUAN[1]}


def test_unknown_tier_in_borrowed_section_is_not_used(files):
    f, sim, d = files
    for p in d["borrowed"]["pairs"].values():
        p["tier"] = "borrowed2"
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert all("borrowed" not in o["evidence"] for o in _score(_spec(files, borrow=True)))


def test_fingerprint_changes_only_when_on(files):
    f, sim, d = files
    off = NM.method_fingerprint("group_disc", _spec(files))
    on = NM.method_fingerprint("group_disc", _spec(files, borrow=True))
    assert on != off and on == "group_disc=" + NM.load_method("group_disc", _spec(files, borrow=True)).fingerprint()
    assert off == "group_disc=" + NM.load_method("group_disc", _spec(files)).fingerprint()
    with pytest.raises(ValueError, match="borrow"):
        NM.parse_spec({"path": str(f), "borrow": True})


def test_borrow_key_enters_glyph_near_params_dump_only_when_on(files):
    """书配置里写了 borrow: true 才进 glyph_near 的参数指纹；不写、写 false 的 methods_sha 相同。"""
    from open_guji_cv.steps.glyph_near import GlyphNearParams

    def sha(spec):
        return GlyphNearParams(groups={"guan": {"trigger": "cands", "methods": {"group_disc": spec}}}).methods_sha
    assert sha(_spec(files)) == sha(_spec(files, borrow=False)) != sha(_spec(files, borrow=True))


def test_build_borrowed_only_for_pairs_without_own_classifier():
    B = _script()
    rng = np.random.default_rng(0)
    a, b, c = GUAN
    own = {"sim_model": "abcdef012345", "context": [], "pairs": {
        pair_clf.pair_key(a, b): {"a": a, "b": b, "tier": 2, "w": [0.0] * 4, "bias": 0.0},
        pair_clf.pair_key(a, c): {"a": a, "b": c, "tier": 1, "w": [0.0] * 4, "bias": 0.0}}}
    labels, emb = {}, {}
    for x, y in ((a, b), (a, c), (b, c)):
        cells = {}
        for ch, mu in ((x, 1.0), (y, -1.0)):
            for k in range(6 if (x, y) != (b, c) else 3):          # 宫宮 别书也只有 3 例：不借
                i = f"01:{x}{y}{ch}{k}"
                cells[i] = ch
                v = rng.normal(mu, 0.3, 8)
                emb[i] = (v / np.linalg.norm(v)).astype(np.float32)
        labels[x + y] = cells
    sec = B.build_borrowed(own, labels, emb, book="988g3f0wsu", lib="g24", sim_model="abcdef012345ffff")["borrowed"]
    assert list(sec["pairs"]) == [pair_clf.pair_key(a, c)]          # 官宫 本书有（档 2）不借；宫宮 别书不够不借
    p = sec["pairs"][pair_clf.pair_key(a, c)]
    assert p["tier"] == "borrowed" and p["n"] == [6, 6] and len(p["w"]) == 8
    assert sec["from"] == "988g3f0wsu" and sec["lib"] == "g24" and sec["sim_model"] == "abcdef012345" and len(sec["set_sha"]) == 16
    again = B.build_borrowed(own, labels, emb, book="988g3f0wsu", lib="g24", sim_model="abcdef012345")["borrowed"]
    assert again["set_sha"] == sec["set_sha"]
    emb[next(iter(labels[a + c]))] = np.ones(8, np.float32) / np.sqrt(8)
    assert B.build_borrowed(own, labels, emb, book="x", lib="g24", sim_model="abcdef012345")["borrowed"]["set_sha"] != sec["set_sha"]
    assert B.build_borrowed(own, labels, emb, book="x", lib="g24", sim_model="999999999999") == {"borrow_skip": "sim_mismatch"}


def test_build_time_skip_is_reported_at_load(files):
    """建文件时就没借成（文件只有 borrow_skip、没有 borrowed 段）：开了 borrow 的方法照记原因，不报错。"""
    f, sim, d = files
    d.pop("borrowed")
    d["borrow_skip"] = "sim_mismatch"
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert all(o["evidence"]["borrow_skip"] == "sim_mismatch" and "borrowed" not in o["evidence"] for o in _score(_spec(files, borrow=True)))
    assert all("borrow_skip" not in o["evidence"] for o in _score(_spec(files)))


def _data_root(root, defaults: str = "", vols: dict | None = None):
    """造一个最小的书数据目录根：config/book_defaults.yaml（书层）＋ books/<册>.yaml（册层，值是追加的 yaml 文本）。"""
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "books").mkdir(exist_ok=True)
    (root / "config" / "book_defaults.yaml").write_text(defaults or "{}\n", encoding="utf-8")
    for v, extra in (vols or {"1": ""}).items():
        (root / "books" / f"{v}.yaml").write_text(f"id: '{v}'\ntitle: t\nraw_dir: raw\n{extra}", encoding="utf-8")
    return root


def test_cli_checks_donor_book_config_not_a_typed_sha(tmp_path, monkeypatch):
    """两书现役 sim 模型以书配置为准：来源书书配置的模型与本书不同 → 文件只记 borrow_skip；相同才建 borrowed 段。
    别书嵌入就算数值上能用（这里两次用的是同一份嵌入），书配置对不上也不借。"""
    from open_guji_cv.clustering.sim_cnn import SimNet, model_sha256
    B = _script()
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "gdh"))
    a, b, c = GUAN
    sims = {}
    for k, name in enumerate(("mine", "theirs")):
        torch.manual_seed(k)
        sims[name] = tmp_path / f"{name}.pt"
        torch.save(SimNet().state_dict(), sims[name])
    rng = np.random.default_rng(0)
    ids, vecs, own_lab, bor_lab = [], [], {a + b: {}}, {a + c: {}}
    for lab, (x, y), vol in ((own_lab, (a, b), "01"), (bor_lab, (a, c), "09")):
        for ch, mu in ((x, 1.0), (y, -1.0)):
            for k in range(6):
                i = f"{vol}:{x}{y}{ch}{k}"
                lab[x + y][i] = ch
                v = rng.normal(mu, 0.3, 128)
                ids.append(i)
                vecs.append((v / np.linalg.norm(v)).astype(np.float32))
    (tmp_path / "own.json").write_text(json.dumps(own_lab, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "bor.json").write_text(json.dumps(bor_lab, ensure_ascii=False), encoding="utf-8")
    np.savez(tmp_path / "emb.npz", ids=np.array(ids), E=np.stack(vecs))

    def run(donor_model, out):
        root = _data_root(tmp_path / f"root-{out}", f"params:\n  glyph_match:\n    sim_model: {{path: {donor_model}, fuse: mean}}\n")
        assert B.main(["--labels", str(tmp_path / "own.json"), "--emb", str(tmp_path / "emb.npz"), "--out", str(tmp_path / f"{out}.json"),
                       "--sim-model", model_sha256(str(sims["mine"]))[:12], "--borrow-labels", str(tmp_path / "bor.json"),
                       "--borrow-emb", str(tmp_path / "emb.npz"), "--borrow-from", "donor", "--borrow-lib", "g7",
                       "--borrow-config", str(root)]) == 0
        return json.loads((tmp_path / f"{out}.json").read_text(encoding="utf-8"))

    bad = run(sims["theirs"], "bad")
    assert bad.get("borrow_skip") == "sim_mismatch" and "borrowed" not in bad
    good = run(sims["mine"], "good")
    assert "borrow_skip" not in good and list(good["borrowed"]["pairs"]) == [pair_clf.pair_key(a, c)]
    assert good["borrowed"]["lib"] == "g7" and good["borrowed"]["sim_model"] == model_sha256(str(sims["mine"]))[:12]
    assert B.donor_sim_sha(str(tmp_path / "root-bad")) == model_sha256(str(sims["theirs"]))
    assert B.donor_sim_sha(str(_data_root(tmp_path / "none"))) == ""          # 来源书没配 sim 模型：当对不上
    assert B.donor_sim_sha(str(tmp_path / "没有这个目录")) == ""


def test_donor_sim_resolved_by_pipeline_layers(tmp_path, monkeypatch):
    """来源书的 sim 模型走管线同一份参数合成（组层／书层／册层），不自己读 yaml（CV0 2026-12-01）：
    只写在组层（文渊阁本 wenyuange 组的史記、汉书）要认出；册层盖过组层；各册不是同一个模型 → 当对不上；
    钉了组、本机没有组配置副本 → 报错，不当成没配。"""
    from open_guji_cv.clustering.sim_cnn import SimNet, model_sha256
    from open_guji_cv.core.book_config import BookConfigError
    B = _script()
    sims = {}
    for k, name in enumerate(("wyg", "other")):
        torch.manual_seed(3 + k)
        sims[name] = tmp_path / f"{name}.pt"
        torch.save(SimNet().state_dict(), sims[name])
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "gdh"))
    root = _data_root(tmp_path / "gdh" / "main" / "donor", "groups: {config: grp@2}\nparams:\n  glyph_match: {knn_k: 15}\n",
                      {"1": "", "2": ""})
    with pytest.raises(BookConfigError):
        B.donor_sim_sha(str(root))
    g = tmp_path / "gdh" / "main" / ".borrowed" / "group-grp" / "config" / "group"
    g.mkdir(parents=True)
    (g / "v2.yaml").write_text(f"meta: {{note: t}}\nparams:\n  glyph_match:\n    sim_model: {{path: {sims['wyg']}, fuse: mean}}\n",
                               encoding="utf-8")
    assert B.donor_sim_sha(str(root)) == model_sha256(str(sims["wyg"]))            # 只写在组层：认出
    over = f"params:\n  glyph_match:\n    sim_model: {{path: {sims['other']}, fuse: mean}}\n"
    (root / "books" / "2.yaml").write_text(f"id: '2'\ntitle: t\nraw_dir: raw\n{over}", encoding="utf-8")
    assert B.donor_sim_sha(str(root)) == ""                                         # 两册模型不同：当对不上
    (root / "books" / "1.yaml").write_text(f"id: '1'\ntitle: t\nraw_dir: raw\n{over}", encoding="utf-8")
    assert B.donor_sim_sha(str(root)) == model_sha256(str(sims["other"]))          # 册层盖过组层
