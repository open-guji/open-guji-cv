"""字形库自检的注入集与检测算法（clustering/lib_selfcheck.py）：自造向量，不读真库。"""
import numpy as np

from open_guji_cv.clustering import lib_selfcheck as L


def _lib(n_chars=30, per=8, seed=0):
    rng = np.random.default_rng(seed)
    C = rng.normal(size=(n_chars, 32))
    ids, labs, Z = [], [], []
    for c in range(n_chars):
        for r in range(per):
            ids.append(f"v2:1:{c}:1:{r}")
            labs.append(chr(0x4E00 + c))
            Z.append(C[c] + 0.05 * rng.normal(size=32))
    # 一列里上下邻格是不同的字：再排一列
    for r in range(n_chars):
        ids.append(f"v2:1:99:2:{r}")
        labs.append(chr(0x4E00 + r))
        Z.append(C[r] + 0.05 * rng.normal(size=32))
    return L.Lib(ids, labs, L._unit(np.array(Z)))


def test_inject_deterministic_and_disjoint():
    lib = _lib()
    part = {"near": {chr(0x4E00): {chr(0x4E01)}, chr(0x4E01): {chr(0x4E00)}}, "variant": {chr(0x4E02): {chr(0x4E03)}}}
    a = L.inject(lib, 3, 0.05, part)
    b = L.inject(lib, 3, 0.05, part)
    assert a.items == b.items and a.lib.labs == b.lib.labs
    assert lib.labs != a.lib.labs and lib.labs.count(chr(0x4E00)) == 9          # 原库不动
    types = {v["type"] for v in a.items.values()}
    assert {"swap", "near", "variant"} <= types and "half" not in types          # 没给字图，half 跳过
    for i, v in a.items.items():
        assert a.lib.labs[i] == v["new"] != v["true"] == lib.labs[i]
    assert L.inject(lib, 4, 0.05, part).items != a.items


def test_detectors_find_injected_and_fold_excluded():
    lib = _lib()
    inj = L.inject(lib, 0, 0.05, {"near": {}, "variant": {}})
    ft = L.features(inj.lib)
    assert set(L.available(ft)) == {"loo", "vote", "combo"}
    for name in ("loo", "vote", "combo"):
        r = L.score_injection(inj, L.DETECTORS[name][0](ft))
        assert r["recall"] >= 0.9, (name, r)
        assert r["by_type"]["swap"]["n"] == r["n"]
    i = sorted(inj.items)[0]
    assert ft.suggest[i] == inj.items[i]["true"]
    # 日曰互像不算：两字向量相同，差值分不该把它们排到前面
    z = L._unit(np.random.default_rng(1).normal(size=(1, 8)))
    ry = L.Lib([f"a:{k}" for k in range(6)], list("日日日曰曰曰"), np.repeat(z, 6, axis=0))
    assert (L.features(ry).ob == -9).all()


def test_features_font_and_refs():
    lib = _lib(n_chars=6, per=1)
    M = np.array([lib.Z[i] for i in range(6)])
    idx = {chr(0x4E00 + c): c for c in range(6)}
    labs = list(lib.labs)
    labs[0] = chr(0x4E05)                      # 第 0 例其实是 4E00 的图
    bad = L.Lib(lib.ids, labs, lib.Z)
    ft = L.features(bad, (M, idx), [lib])
    assert "font" in L.available(ft)
    assert int(np.argmax(L.det_font(ft))) == 0
    assert ft.xs is not None and int(np.argmax(L.det_combo(ft))) == 0
    # 同组字的字体模板差：第 1 例标成 4E02、图是 4E01 的；两字同组才有分
    labs2 = list(lib.labs)
    labs2[1] = chr(0x4E02)
    part = {"near": {chr(0x4E02): {chr(0x4E01)}}, "variant": {}}
    f2 = L.features(L.Lib(lib.ids, labs2, lib.Z), (M, idx), partner=part)
    assert f2.f_part[1] > 0.5 and (np.delete(f2.f_part, 1) <= 0).all() and "pair" in L.available(f2)


def test_bench_registered():
    from open_guji_cv.eval import bench as B
    from open_guji_cv.eval import benches  # noqa: F401
    s = {x.id: x for x in B.all_specs()}["lib-selfcheck"]
    assert s.nogold and s.primary == "recall" and "glyph_lib" in s.needs
