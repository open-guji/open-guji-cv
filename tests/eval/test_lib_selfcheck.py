"""字形库自检的注入集与检测算法（clustering/lib_selfcheck.py）：自造向量，不读真库。"""
import json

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


def test_score_adjudicated():
    lib = _lib(n_chars=6, per=3)
    shas = {iid: f"s{i}" for i, iid in enumerate(lib.ids)}
    rng = np.random.default_rng(0)
    score = rng.random(len(lib))
    score[2] = 9.0                                       # 第 2 例排第一
    cur = lib.labs[2]
    rows = [{"sha": "s2", "cur": cur, "verdict": "relabel", "to": "x"},      # 找到、标签没变：算
            {"sha": "s5", "cur": "错", "verdict": "relabel", "to": "x"},      # 找到、标签已不是原标：已修
            {"sha": "nope", "cur": cur, "verdict": "evict", "to": ""}]        # 库里没这张图：已撤
    r = L.score_adjudicated(lib, shas, score, rows)
    assert (r["found"], r["fixed"], r["gone"]) == (1, 1, 1) and r["recall@5"] == 1.0
    assert r["by_verdict"] == {"relabel": {"n": 1, "recall@20": 1.0}}


def test_flag_rows():
    lib = _lib(n_chars=6, per=3)
    labs = list(lib.labs)
    labs[0] = chr(0x4E05)                                # 第 0 例其实是别的字的图
    bad = L.Lib(lib.ids, labs, lib.Z)
    ft = L.features(bad)
    rows = L.flag_rows(bad, ft, L.det_loo(ft), 100)
    assert rows[0]["instance_id"] == lib.ids[0] and rows[0]["suggest"] == lib.labs[0] and rows[0]["rank"] == 1
    assert len(L.flag_rows(bad, ft, L.det_loo(ft), 500)) == len(bad) // 2


def test_simp_only_and_flag_columns(monkeypatch):
    assert L.simp_only("隐") and L.simp_only("后") and not L.simp_only("隱") and not L.simp_only("人") and not L.simp_only("")
    assert L.simp_flag("吕", {"吕": 25, "呂": 30}) is False and L.simp_flag("吕", {"吕": 3, "呂": 30}) is True   # 两形都常见不标
    lib = _lib(n_chars=6, per=3)
    labs = list(lib.labs)
    labs[0] = chr(0x4E05)
    bad = L.Lib(lib.ids, labs, lib.Z)
    ft = L.features(bad)
    top = L.flag_rows(bad, ft, L.det_loo(ft), 100)[0]
    assert top["suggest"] == lib.labs[0] and top["suggest_simp"] == ""
    monkeypatch.setattr(L, "simp_flag", lambda c, cnt: c == lib.labs[0])           # 建议字是简体独有字：不当默认建议，另列
    top = L.flag_rows(bad, ft, L.det_loo(ft), 100)[0]
    assert top["suggest"] == "" and top["suggest_simp"] == lib.labs[0] and top["relation"] == "" and top["label_simp"] == 0


def test_trad_forms():
    assert L.trad_forms("隐", {"隐": 24, "隱": 3, "穩": 9, "人": 40}) == ["隱"]          # 只列库里实际有的繁体
    assert L.trad_forms("干", {"干": 61, "幹": 5, "乾": 9, "榦": 2, "人": 1}) == ["乾", "幹", "榦"]   # 一简对多繁：按例数
    assert L.trad_forms("隐", {"隐": 24}) == [] and L.trad_forms("人", {"人": 5}) == []


def test_skip_decided(tmp_path):
    lib = _lib(n_chars=6, per=3)
    labs = list(lib.labs)
    labs[0] = chr(0x4E05)
    bad = L.Lib(lib.ids, labs, lib.Z)
    ft = L.features(bad)
    db = tmp_path / "glyph.db"
    d = tmp_path / "glyph_selfcheck"
    d.mkdir()
    recs = [{"instance_id": "988g3f0wsu|" + lib.ids[0], "v": "ok"},                  # 带书前缀的事件号、没问题
            {"instance_id": lib.ids[1], "v": "near_form", "char_self": lib.labs[1]},  # 标签没变
            {"instance_id": lib.ids[2], "v": "ok", "char_self": "別"},                # 标签后来变了：重新标出
            {"instance_id": lib.ids[3], "v": "ok"}, {"instance_id": lib.ids[3], "v": "relabel"}]   # 后到覆盖
    (d / "decisions.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")
    m = L.settled_mask(bad, L.read_decided(db))
    assert [i for i in range(4) if m[i]] == [0, 1] and not m[4:].any()
    base = L.flag_rows(bad, ft, L.det_loo(ft), 500)
    rows = L.flag_rows(bad, ft, L.det_loo(ft), 500, skip=m)
    assert lib.ids[0] not in {r["instance_id"] for r in rows} and len(rows) == len(base)       # 名额顺延
    assert L.read_decided(tmp_path / "none" / "glyph.db") == {}


def test_sanity_refuses_degenerate():
    import pytest
    lib = _lib(n_chars=30, per=8)
    ft = L.features(lib)
    ok = L.sanity(lib, ft, L.det_loo(ft))
    assert ok["labels"] == 30 and ok["z_nan"] == 0
    zero = L.Lib(lib.ids, lib.labs, np.zeros_like(lib.Z))                 # 向量没嵌出来
    with pytest.raises(ValueError, match="向量没嵌好"):
        L.sanity(zero, L.features(zero), L.det_loo(L.features(zero)))
    same = L.Lib(lib.ids, ["丁"] * len(lib), lib.Z)                       # 标签全一样
    fs = L.features(same)
    with pytest.raises(ValueError, match="只有一种标签"):
        L.sanity(same, fs, L.det_loo(fs))


def test_load_lib_refuses_empty_embeddings(tmp_path):
    """CNN 权重没取到时 embed 静默返回 0 行：load_lib 必须报错，不写缓存，不让特征退化成缺省值。"""
    import sqlite3

    import cv2
    import pytest
    db = tmp_path / "glyph.db"
    c = sqlite3.connect(db)
    c.executescript("create table instances(instance_id text, label text, patch_png blob);"
                    "create table exemplars(instance_id text, glyph_id text);"
                    "create table glyphs(glyph_id text, edition_tag text);"
                    "create table admissions(instance_id text, provenance text);")
    png = cv2.imencode(".png", np.full((20, 20), 255, np.uint8))[1].tobytes()
    for i in range(3):
        c.execute("insert into instances values (?,?,?)", (f"v2:1:{i}:1:1", "一", png))
        c.execute("insert into exemplars values (?,?)", (f"v2:1:{i}:1:1", "g"))
    c.execute("insert into glyphs values ('g','殿本')")
    c.commit()
    cache = tmp_path / "emb"
    with pytest.raises(L.EmbedUnavailable, match="嵌出 0 行"):
        L.load_lib(db, lambda b: np.zeros((0, 256), np.float32), cache)
    assert not list(cache.glob("*.npz")) if cache.exists() else True
    ok = L.load_lib(db, lambda b: np.ones((len(b), 4), np.float32), cache)
    assert len(ok) == 3 and ok.Z.shape == (3, 4) and len(list(cache.glob("*.npz"))) == 1
    db2 = tmp_path / "empty.db"
    c2 = sqlite3.connect(db2)
    c2.executescript("create table instances(instance_id text, label text, patch_png blob);"
                     "create table exemplars(instance_id text, glyph_id text);"
                     "create table glyphs(glyph_id text, edition_tag text);"
                     "create table admissions(instance_id text, provenance text);")
    with pytest.raises(L.EmbedUnavailable, match="没有可用刻例"):
        L.load_lib(db2, lambda b: np.ones((len(b), 4), np.float32))


def test_relation_and_tier():
    assert L.relation("日", "曰") == "fold" and L.relation("晩", "晚") == "variant"
    assert L.relation("邑", "晋") == "other" and L.relation("邑", "") == ""
    lib = _lib(n_chars=6, per=3)
    labs = list(lib.labs)
    labs[0] = chr(0x4E05)
    bad = L.Lib(lib.ids, labs, lib.Z)
    ft = L.features(bad)
    top = L.flag_rows(bad, ft, L.det_loo(ft), 100)[0]
    assert top["tier"] == "A" and top["votes"] >= 2 and top["relation"] in ("other", "near", "variant")
