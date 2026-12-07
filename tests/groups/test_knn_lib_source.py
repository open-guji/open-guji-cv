"""书级刻例库按册留出与来源记录（research/char_groups/lib_source.py 与两个建库脚本；CV0 2026-12-01 立项）。数据手造。"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

RC = Path(__file__).resolve().parents[2] / "research" / "char_groups"


@pytest.fixture
def rc(monkeypatch):
    """按路径加载 `research/char_groups/` 下的脚本（被测的就是这些研究脚本本身）。

    脚本彼此 `import lib_source`、模块头还往 sys.path 塞路径；这里先占好 `sys.modules["lib_source"]`，
    sys.path 与 sys.modules 的改动都经 monkeypatch 在用例结束时还原，不留模块级副作用。"""
    monkeypatch.syspath_prepend(str(RC))

    def load(name):
        if name != "lib_source" and "lib_source" not in sys.modules:
            load("lib_source")
        spec = importlib.util.spec_from_file_location(name, RC / f"{name}.py")
        m = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, m)
        spec.loader.exec_module(m)
        return m
    return load

TS = """version: 2
books:
  bk:
    test:
      - {"vol": "04", "why": "整册"}
      - {"vol": "3", "pages": [98], "why": "按页"}
    dev: []
"""


@pytest.fixture
def ts(tmp_path):
    p = tmp_path / "testset.yaml"
    p.write_text(TS, encoding="utf-8")
    return p


def test_is_test_whole_vol_pages_and_numeric_vol(ts, rc):
    LS = rc("lib_source")
    t = LS.load_testset(ts)
    assert LS.is_test(t, "bk", "vol04") and LS.is_test(t, "bk", "4", 7) and LS.is_test(t, "bk", "004")
    assert LS.is_test(t, "bk", "03", 98) and not LS.is_test(t, "bk", "03", 97) and not LS.is_test(t, "bk", "03")
    assert not LS.is_test(t, "bk", "05") and not LS.is_test(t, "other", "04")
    assert LS.keep_mask(["vol04:1:1:1", "03:98:2:2", "03:99:2:2", "5:1:1:1"], t, "bk") == [False, False, True, True]
    assert LS.keep_mask(["vol04:1:1:1"], None, None) == [True]
    assert t["_file"]["version"] == 2 and len(t["_file"]["sha256"]) == 64


def _near_feats(tmp_path):
    """两个字、三册（02、04、06）各 8 格刻例＋几格待审，特征两团。"""
    rng = np.random.default_rng(0)
    F, M = [], []
    for v in ("02", "04", "06"):
        for ch, mu in (("甲", 1.0), ("乙", -1.0)):
            for k in range(8):
                F.append(rng.normal(mu, 0.2, 900))
                M.append({"id": f"{v}:{k + 1}:1:{ch}", "vol": v, "char": ch, "kind": "b", "ref": None})
        F.append(rng.normal(1.0, 0.2, 900))
        M.append({"id": f"{v}:9:1:q", "vol": v, "char": "甲", "kind": "q", "ref": "乙"})
    f = tmp_path / "feats.npz"
    np.savez_compressed(f, f=np.array(F, np.float16), meta=np.array(json.dumps(M, ensure_ascii=False)),
                        collect=np.array(json.dumps({"exclude_channels": ["human", "near_knn"], "human": True})))
    return f


def test_near_knn_train_drops_test_vols_and_records_source(tmp_path, ts, monkeypatch, rc):
    from open_guji_cv.groups import near_knn
    T = rc("near_knn_train")
    feats = _near_feats(tmp_path)

    def run(out, *extra):
        monkeypatch.setattr(sys, "argv", ["near_knn_train.py", "train", str(feats), str(tmp_path / out), "--min-n", "2", *extra])
        T.main()
        near_knn.load.cache_clear()
        return json.loads((tmp_path / out).read_text(encoding="utf-8"))

    full = run("full.json")
    assert len(full["labels"]) == 48 and full["source"]["vols"] == {"02": 16, "04": 16, "06": 16}
    assert full["source"]["excluded"]["test"] == [] and full["source"]["excluded"]["n_dropped"] == 0
    held = run("held.json", "--testset", str(ts), "--book", "bk")
    src = held["source"]
    assert len(held["labels"]) == 32 == len(src["ids"]) and src["vols"] == {"02": 16, "06": 16}
    assert not any(i.startswith("04:") for i in src["ids"])
    assert src["excluded"]["n_dropped"] == 16 and src["excluded"]["human"] is True and src["excluded"]["book"] == "bk"
    assert src["excluded"]["testset"]["version"] == 2 and src["schema"] == "knn-lib-source/1"
    m = near_knn.load(str(tmp_path / "held.json"))                 # 多了 source 段，现役读口照读
    assert m["bank"].shape == (32, min(T.PCA_K, 32)) or m["bank"].shape[0] == 32
    with pytest.raises(SystemExit):
        run("bad.json", "--testset", str(ts))


def test_book_knn_train_drops_test_and_human(tmp_path, ts, monkeypatch, rc):
    import cv2
    from open_guji_cv.groups import book_knn
    from open_guji_cv.groups.registry import FLOW_GROUPS
    T = rc("book_knn_train")
    a, b = sorted(FLOW_GROUPS["men"].members)[:2]
    rng = np.random.default_rng(1)
    pat = tmp_path / "patches"
    pat.mkdir()
    cells = []
    for v in ("02", "04", "06", "08"):
        for ch in (a, b):
            for k in range(6):
                cid = f"{v}:{k + 1}:1:{1 if ch == a else 2}"
                g = np.full((70, 60), 255, np.uint8)
                for _ in range(4):
                    x0, y0, x1, y1 = (int(t) for t in rng.integers(5, 55, 4))
                    cv2.line(g, (x0, y0), (x1, y1), 0, 4 if ch == a else 2)
                cv2.imwrite(str(pat / (cid.replace(":", "_") + ".png")), g)
                cells.append({"id": cid, "vol": v, "admit": True, "char": ch, "ref": ch,
                              "channel": "human" if (v == "06" and k == 0) else "match_ref"})
    (tmp_path / "cells.json").write_text(json.dumps(cells, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "men.json"
    monkeypatch.setattr(sys, "argv", ["book_knn_train.py", "men", str(tmp_path / "cells.json"), str(pat), str(out),
                                      "--testset", str(ts), "--book", "bk", "--exclude-human", "--min-n", "2"])
    T.main()
    d = json.loads(out.read_text(encoding="utf-8"))
    src = d["source"]
    assert src["vols"] == {"02": 12, "06": 10, "08": 12} and len(src["ids"]) == len(d["labels"]) == 34
    assert src["excluded"]["n_dropped"] == 12 and src["excluded"]["human"] is True
    book_knn.load.cache_clear()
    assert book_knn.load(str(out))["bank"].shape[0] == 34
