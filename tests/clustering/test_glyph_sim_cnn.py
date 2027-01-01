"""5a 精验改用 CNN 相似度的开关（`glyph_match.sim_model`，`clustering.sim_cnn`）。

不开时参数 dump 与改前相同（不让各书产物过期）；开了以后匹配器的逐对分数换成嵌入余弦、
指纹带权重与代码哈希。权重用随机初始化的小网络现造，不依赖 R2 上的真模型。"""

from __future__ import annotations

import numpy as np
import pytest

from open_guji_cv.clustering.match import GlyphMatcher
from open_guji_cv.steps.glyph_match import GlyphMatchParams, _with_sim_model


def _glyph(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    a = np.zeros((64, 64), dtype=np.uint8)
    for _ in range(6):
        x0, y0 = rng.integers(8, 48, 2)
        if rng.random() < 0.5:
            a[y0:y0 + 3, x0:x0 + int(rng.integers(8, 16))] = 1
        else:
            a[y0:y0 + int(rng.integers(8, 16)), x0:x0 + 3] = 1
    return a


def test_off_dump_unchanged(tmp_path):
    """2026-12-02 起缺省开（见 test_glyph_match_sim_default_1202）；显式关（false）的指纹 dump 与改缺省前的缺省逐位相同。"""
    p = GlyphMatchParams(db_path=str(tmp_path / "none.db"), db_fingerprint="x", sim_model=False)
    d = p.model_dump(mode="json", context={"hash": True})
    assert "sim_model" not in d and "sim_model_sha" not in d
    assert not p.sim_model and p.sim_model_sha == ""


@pytest.fixture
def weights(tmp_path):
    torch = pytest.importorskip("torch")
    from open_guji_cv.clustering.sim_cnn import SimNet
    torch.manual_seed(0)
    net = SimNet(n_cls=5)            # 带训练用的类中心 W，加载时要丢掉
    f = tmp_path / "sim.pt"
    torch.save(net.state_dict(), f)
    return f


def test_params_fingerprint_when_on(tmp_path, weights):
    p = GlyphMatchParams(db_path=str(tmp_path / "none.db"), db_fingerprint="x",
                         sim_model={"path": str(weights), "same": 0.9})
    d = p.model_dump()
    assert d["sim_model"]["path"] == str(weights)
    sha, code = d["sim_model_sha"].split(":")
    assert len(sha) == 64 and len(code) == 16


def test_matcher_uses_cnn_scores(weights):
    from open_guji_cv.clustering.sim_cnn import CnnVerifier
    m = GlyphMatcher(k=5)
    for i, ch in enumerate("甲乙丙丁戊"):
        m.add(f"v2:001:1:{i + 1}:1", ch, _glyph(i))
    g = _with_sim_model(m, {"path": str(weights), "same": 0.9999995, "low": -1.0})
    assert g is not m and isinstance(g._verify, CnnVerifier)
    assert not isinstance(m._verify, CnnVerifier)          # 缓存里那份不动
    assert _with_sim_model(m, {"path": str(weights), "same": 0.9999995, "low": -1.0}) is g   # 整库嵌入只算一次

    # 随机初始化的网络嵌入挤在一起（别的字也到 0.99999），same 门槛只能放到「同一张图」才过
    q = _glyph(2).copy()                                    # 和库里 丙 一模一样（不同对象）
    r = g.match(q)
    assert r.verdict == "same" and r.char == "丙"
    assert r.cov == pytest.approx(1.0, abs=1e-5)
    # 分数就是嵌入余弦
    v = g._verify
    s = v.score(q, m._patches[0])
    from open_guji_cv.clustering.sim_cnn import embed
    e = embed(v.net, [q, m._patches[0]])
    assert s == pytest.approx(float(e[0] @ e[1]), abs=1e-5)


def test_config_parsing():
    from open_guji_cv.clustering.sim_cnn import SimModelConfig
    assert SimModelConfig.from_any(None) is None
    assert SimModelConfig.from_any("models/x.pt") == SimModelConfig("models/x.pt")
    c = SimModelConfig.from_any({"path": "a.pt", "same": 0.8, "low": 0.4})
    assert (c.same, c.low) == (0.8, 0.4)
    with pytest.raises(ValueError):
        SimModelConfig.from_any({"same": 0.8})


def test_calib_maps_scores_and_fingerprint(tmp_path, weights):
    """权重旁有 calib.json：分数按节点分段线性映射到 cov 尺度，same／low 缺省 0.996／0.85，表进指纹。"""
    import json
    from open_guji_cv.clustering.sim_cnn import CnnVerifier, SimModelConfig, embed, sim_fingerprint
    fp0 = sim_fingerprint(str(weights))
    (weights.parent / "calib.json").write_text(json.dumps({"knots": [[-1, 0], [0.5, 0.9], [1, 1]]}), encoding="utf-8")
    fp1 = sim_fingerprint(str(weights))
    assert fp1.startswith(fp0 + ":") and len(fp1.split(":")) == 3
    a, b = _glyph(0), _glyph(1)
    v = CnnVerifier(SimModelConfig(str(weights)), [b])
    assert (v.same, v.low) == (0.996, 0.85)
    e = embed(v.net, [a, b])
    raw = float(e[0] @ e[1])
    assert v.score(a, b) == pytest.approx(float(np.interp(raw, [-1, 0.5, 1], [0, 0.9, 1])), abs=1e-5)
    (weights.parent / "calib.json").write_text(json.dumps({"knots": [[0, 1], [1, 0.5]]}), encoding="utf-8")
    with pytest.raises(ValueError):
        CnnVerifier(SimModelConfig(str(weights)), [b])


def test_no_calib_defaults(weights):
    from open_guji_cv.clustering.sim_cnn import CnnVerifier, SimModelConfig
    v = CnnVerifier(SimModelConfig(str(weights)), [_glyph(1)])
    assert v.calib is None and (v.same, v.low) == (0.90, 0.50)
    v = CnnVerifier(SimModelConfig(str(weights), same=0.7, low=0.3), [_glyph(1)])
    assert (v.same, v.low) == (0.7, 0.3)


def test_fuse_mean_averages_with_cov(tmp_path, weights):
    """fuse: mean：逐对分＝（校准后 CNN 分＋覆盖分）/2；没校准表拒绝。"""
    import json
    from open_guji_cv.clustering.sim_cnn import CnnVerifier, SimModelConfig
    from open_guji_cv.clustering.verify import verify_pair_elastic
    a, b = _glyph(0), _glyph(1)
    with pytest.raises(ValueError):
        CnnVerifier(SimModelConfig(str(weights), fuse="mean"), [b])
    (weights.parent / "calib.json").write_text(json.dumps({"knots": [[-1, 0], [1, 1]]}), encoding="utf-8")
    v = CnnVerifier(SimModelConfig.from_any({"path": str(weights), "fuse": "mean"}), [b])
    r = v(a, b, cov_high=0.996, miss_wmax=12.0, wmax_floor=0.5)
    cov = verify_pair_elastic(a, b, cov_high=0.996, miss_wmax=12.0).f1
    assert r.f1 == pytest.approx((v.score(a, b) + cov) / 2, abs=1e-6)
    s = v(a, a.copy(), cov_high=0.996, miss_wmax=12.0)
    assert s.f1 == pytest.approx(1.0, abs=1e-5) and s.verdict == "same"
    with pytest.raises(ValueError):
        SimModelConfig.from_any({"path": "x.pt", "fuse": "max"})


def test_lib_embedding_disk_cache_bitwise(weights, tmp_path, monkeypatch):
    """整库嵌入盘缓存（冷启动提速）：第二次读盘，结果与现算逐位相同；库变了键就变；`GUJI_LIB_EMB_CACHE=0` 关。"""
    from open_guji_cv.clustering import lib_emb_cache as S
    from open_guji_cv.clustering import sim_cnn as SC
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("GUJI_LIB_EMB_CACHE", raising=False)
    path = str(weights)
    net = SC.load_net(path)
    lib = [_glyph(i) for i in range(40)]
    fresh = SC.embed(net, lib)
    a = S.embed_lib_cached(net, path, lib)
    d = tmp_path / "cache" / "glyph_embs"
    assert len(list(d.glob("*.npy"))) == 1 and np.array_equal(a, fresh)
    monkeypatch.setattr(S, "embed", lambda *a_, **k: (_ for _ in ()).throw(AssertionError("命中时不该再嵌入")))
    assert np.array_equal(S.embed_lib_cached(net, path, lib), fresh)      # 命中：不调 embed
    monkeypatch.undo()
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    S.embed_lib_cached(net, path, lib + [_glyph(99)])                      # 库长了一条：新键
    assert len(list(d.glob("*.npy"))) == 2
    monkeypatch.setenv("GUJI_LIB_EMB_CACHE", "0")
    assert np.array_equal(S.embed_lib_cached(net, path, lib), fresh) and len(list(d.glob("*.npy"))) == 2


def test_lib_embedding_row_cache_bitwise(weights, tmp_path, monkeypatch):
    """逐行缓存（2026-12-21）：库变了（加行、删行、换序、尾批不满）时只现算新行，结果与整库现算逐位相同。"""
    from open_guji_cv.clustering import lib_emb_cache as S
    from open_guji_cv.clustering import sim_cnn as SC
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("GUJI_LIB_EMB_CACHE", raising=False)
    path = str(weights)
    net = SC.load_net(path)
    B = 16                                           # 小批大小，让测试里也有多个整批与尾批
    pool = [_glyph(i) for i in range(120)]
    calls = []
    real = S.embed

    def counting(n, ps, batch=512):
        calls.append(len(ps))
        return real(n, ps, batch)
    monkeypatch.setattr(S, "embed", counting)
    libs = [pool[:50], pool[:70], pool[5:70] + pool[:5], pool[:64], pool[10:100], pool[:3], pool[:48]]
    for lib in libs:
        calls.clear()
        got = S.embed_lib_cached(net, path, lib, batch=B)
        assert got.dtype == np.float32 and np.array_equal(got, real(net, lib, B)), len(lib)
        assert all(c == B for c in calls[:-1] or [B])    # 现算的整批都凑满 B 张
    calls.clear()
    S.embed_lib_cached(net, path, pool[1:65], batch=B)    # 整表键没见过，但 64 行都在逐行缓存里：不现算
    assert calls == []


def test_lib_embedding_row_cache_keys_ending_in_zero(weights, tmp_path, monkeypatch):
    """逐行缓存的键是 20 字节 sha1，存成 numpy S20；读回时不能按 `bytes(K[i])` 取（会去掉末尾的 0 字节，
    约 1/256 的行永远对不上、每次重算）。这里把所有键都造成以 0 结尾，换序后应全部命中、不再现算。"""
    import hashlib

    from open_guji_cv.clustering import lib_emb_cache as S
    from open_guji_cv.clustering import sim_cnn as SC
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("GUJI_LIB_EMB_CACHE", raising=False)
    monkeypatch.setattr(S, "_row_key", lambda x: hashlib.sha1(np.ascontiguousarray(x).tobytes()).digest()[:18] + b"\0\0")
    path = str(weights)
    net = SC.load_net(path)
    B = 16
    pool = [_glyph(i) for i in range(32)]
    real = S.embed
    S.embed_lib_cached(net, path, pool, batch=B)
    calls = []
    monkeypatch.setattr(S, "embed", lambda n, ps, batch=512: calls.append(len(ps)) or real(n, ps, batch))
    got = S.embed_lib_cached(net, path, pool[16:] + pool[:16], batch=B)    # 整表键变了，逐行应全中
    assert calls == [] and np.array_equal(got, real(net, pool[16:] + pool[:16], B))


def test_lib_embedding_parallel_batches_bitwise(weights, tmp_path, monkeypatch):
    """整批现算分给多个子进程（2027-01-01）：与串行逐位相同；主进程多线程时不 fork、照旧串行。"""
    import torch

    from open_guji_cv.clustering import lib_emb_cache as S
    from open_guji_cv.clustering import sim_cnn as SC
    monkeypatch.delenv("GUJI_LIB_EMB_CACHE", raising=False)
    net = SC.load_net(str(weights))
    B = 16
    lib = [_glyph(i) for i in range(B * 5 + 3)]
    want = SC.embed(net, lib, B)
    old = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        for procs in ("1", "3"):
            monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / f"c{procs}"))
            monkeypatch.setenv("GUJI_LIB_EMB_PROCS", procs)
            assert S._emb_procs(5) == int(procs)
            got = S.embed_lib_cached(net, str(weights), lib, batch=B)
            assert got.dtype == np.float32 and np.array_equal(got.view(np.uint32), want.view(np.uint32)), procs
        torch.set_num_threads(2)
        assert S._emb_procs(5) == 1
    finally:
        torch.set_num_threads(old)


def test_lib_embedding_cache_keyed_by_code_and_cpu(weights, tmp_path, monkeypatch):
    """缓存键带嵌入代码哈希、torch 版本、CPU 指令集（2027-01-01，CV3 复核）：任一变了，整表和逐行缓存都不命中；
    逐行缓存是单个 .npz（键与向量同一个文件）。"""
    from open_guji_cv.clustering import lib_emb_cache as S
    from open_guji_cv.clustering import sim_cnn as SC
    monkeypatch.setenv("GUJI_LIB_EMB_PROCS", "1")          # 现算留在本进程，才数得到 embed 调用
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("GUJI_LIB_EMB_CACHE", raising=False)
    path = str(weights)
    net = SC.load_net(path)
    B = 16
    lib = [_glyph(i) for i in range(B * 2)]
    S.embed_lib_cached(net, path, lib, batch=B)
    rows = tmp_path / "cache" / "glyph_embs" / "rows"
    assert [q.suffix for q in rows.iterdir()] == [".npz"]
    assert "|" in S.env_tag() and S._cpu_isa() != ""
    real = S.embed
    calls = []
    monkeypatch.setattr(S, "embed", lambda n, ps, batch=512: calls.append(len(ps)) or real(n, ps, batch))
    S.embed_lib_cached(net, path, lib, batch=B)
    assert calls == []                                   # 同环境：命中
    monkeypatch.setattr(S, "_ENV_TAG", "other-code|x|y")   # 换了嵌入代码（或 torch／CPU）
    got = S.embed_lib_cached(net, path, lib, batch=B)
    assert calls and np.array_equal(got, real(net, lib, B))
    assert len(list(rows.glob("*.npz"))) == 2


def test_lib_embedding_remote_share_hooks(weights, tmp_path, monkeypatch):
    """跨机共用的取法／推法（manager 注册）：A 机算完推上去，B 机（空缓存）取回后不再现算、逐位相同；
    取回的文件坏了就丢掉照常现算；新行太少不推。"""
    import shutil

    from open_guji_cv.clustering import lib_emb_cache as S
    from open_guji_cv.clustering import sim_cnn as SC
    monkeypatch.setenv("GUJI_LIB_EMB_PROCS", "1")
    monkeypatch.delenv("GUJI_LIB_EMB_CACHE", raising=False)
    path = str(weights)
    net = SC.load_net(path)
    B = 16
    lib = [_glyph(i) for i in range(B * 3)]
    remote = tmp_path / "remote"
    remote.mkdir()
    puts = []

    def put(name, p, rows):
        puts.append((name, rows))
        shutil.copyfile(p, remote / name)

    def get(name, dest):
        src = remote / name
        if not src.is_file():
            return False
        shutil.copyfile(src, dest)
        return True
    monkeypatch.setattr(S, "REMOTE_GET", get)
    monkeypatch.setattr(S, "REMOTE_PUT", put)
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "a"))
    want = S.embed_lib_cached(net, path, lib, batch=B)
    assert len(puts) == 1 and puts[0][1] == B * 3
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "b"))           # 另一台：空缓存
    real = S.embed
    calls = []
    monkeypatch.setattr(S, "embed", lambda n, ps, batch=512: calls.append(len(ps)) or real(n, ps, batch))
    got = S.embed_lib_cached(net, path, lib, batch=B)
    assert calls == [] and np.array_equal(got.view(np.uint32), want.view(np.uint32)) and len(puts) == 1
    (remote / puts[0][0]).write_bytes(b"broken")                        # 坏文件：丢掉、照常现算
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "c"))
    got = S.embed_lib_cached(net, path, lib, batch=B)
    assert calls and np.array_equal(got, want)
