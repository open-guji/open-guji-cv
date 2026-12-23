# -*- coding: utf-8 -*-
"""全字表字形向量包（hanzi 库 B2）：版本只认同规格、按字表逐位复现、以字找字取行。不装 torch 也跑。"""
from __future__ import annotations

import hashlib
import io
import json

import numpy as np
import pytest

from open_guji_cv.clustering import emb_pack as E

SPEC = {"ckpt": "glyph_cnn_r5", "ckpt_fp": "aaaaaaaaaaaa", "font_fp": "bbbbbbbbbbbb",
        "code_fp": "cccccccccccc", "extra": []}


def _npy(a) -> bytes:
    buf = io.BytesIO()
    np.save(buf, a, allow_pickle=False)
    return buf.getvalue()


def _publish(tmp_path, spec=SPEC, chars="一丁七", failed="丂", dim=4, precisions=E.PRECISIONS):
    """造一版包：三种精度的分片（每种分两片）放进假 blob 缓存，清单写进假 emb 目录。"""
    rng = np.random.default_rng(0)
    mat = rng.standard_normal((len(chars), dim)).astype(np.float32)
    files = {}
    for prec in precisions:
        arrays = E.encode(mat, prec)
        for k, sl in enumerate((slice(0, 2), slice(2, None))):          # 分两片，载入时按名拼回
            files[f"{prec}/vectors-{k:02d}.npy"] = _npy(arrays["vectors"][sl])
        if "scale" in arrays:
            files[f"{prec}/scale.npy"] = _npy(arrays["scale"])
    files.update({"chars.txt": "".join(c + "\n" for c in chars).encode(),
                  "failed.txt": "".join(c + "\n" for c in failed).encode()})
    blobs = tmp_path / "blobs"
    meta = {}
    for name, data in files.items():
        sha = hashlib.sha256(data).hexdigest()
        p = blobs / sha[:2] / f"{sha}.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        meta[name] = {"sha256": sha, "bytes": len(data)}
    m = {"version": E.version_of(spec), **spec, "dim": dim, "precisions": list(precisions), "files": meta}
    emb_dir = tmp_path / "emb"
    emb_dir.mkdir(exist_ok=True)
    (emb_dir / f"{m['version']}.json").write_text(json.dumps(m), encoding="utf-8")
    return m, mat, blobs, emb_dir


def test_version_changes_with_any_spec_field():
    v = E.version_of(SPEC)
    assert v.startswith("emb-")
    for k in ("ckpt_fp", "font_fp", "code_fp"):
        assert E.version_of({**SPEC, k: "000000000000"}) != v          # 重新训练、换字体、改渲染代码都换版本
    assert E.version_of({**SPEC, "extra": ["kangxi:x"]}) != v
    assert E.version_of({**SPEC, "ckpt": "改名不算"}) == v                # 目录名不进版本，按内容认


def test_find_only_returns_same_spec(tmp_path):
    m, _, _, emb_dir = _publish(tmp_path)
    assert E.find(SPEC, emb_dir)["version"] == m["version"]
    assert E.find({**SPEC, "ckpt_fp": "retrained000"}, emb_dir) is None    # 新模型没出包 → 不拿旧向量冒充
    m2, *_ = _publish(tmp_path, spec={**SPEC, "ckpt_fp": "retrained000"})
    assert E.find({**SPEC, "ckpt_fp": "retrained000"}, emb_dir)["version"] == m2["version"]
    assert E.find(SPEC, emb_dir)["version"] == m["version"]                  # 旧版照留


def test_encode_decode_precisions():
    rng = np.random.default_rng(3)
    mat = rng.standard_normal((5, 16)).astype(np.float32)
    assert np.array_equal(E.roundtrip(mat, "fp32"), mat)
    assert np.abs(E.roundtrip(mat, "fp16") - mat).max() < 1e-2
    enc = E.encode(mat, "int8")
    assert enc["vectors"].dtype == np.int8 and enc["scale"].shape == (5,)
    assert np.abs(E.decode(enc) - mat).max() <= enc["scale"].max() / 2 + 1e-7    # 误差不超过半个刻度
    assert E.DEFAULT_PRECISION == "int8"                                     # 用户 10-20 定缺省 8 位


def test_load_picks_precision(tmp_path):
    m, mat, blobs, _ = _publish(tmp_path, precisions=("fp32", "int8"))
    i8 = E.EmbPack.load(m, blob_dir=blobs)                                    # 缺省 int8
    assert i8.precision == "int8" and np.array_equal(i8.mat, E.roundtrip(mat, "int8"))
    assert E.EmbPack.load(m, blob_dir=blobs, precision="fp16") is None         # 没发布这个精度
    got, _ = i8.materialize("一万", lambda cs: (np.ones((len(cs), 4), np.float32), list(cs)))
    assert np.array_equal(got[1], E.roundtrip(np.ones((1, 4), np.float32), "int8")[0])   # 现算的行也同精度


def test_load_and_materialize_reproduces_build_order(tmp_path):
    m, mat, blobs, _ = _publish(tmp_path)
    pk = E.EmbPack.load(m, blob_dir=blobs, precision="fp32",
                        fetch=lambda url: pytest.fail("本机有缓存不该下载"))
    assert pk.chars == list("一丁七") and pk.failed == {"丂"} and np.array_equal(pk.mat, mat)
    calls = []

    def compute(cs):
        calls.append(cs)
        return np.ones((len(cs), 4), np.float32), list(cs)

    got, names = pk.materialize("七丂万一", compute)                     # 丂 渲染失败，产线也跳过
    assert names == ["七", "万", "一"] and calls == [("万",)]
    assert np.array_equal(got[0], mat[2]) and np.array_equal(got[2], mat[0]) and got.dtype == np.float32
    with pytest.raises(KeyError):
        pk.materialize("万")                                                # 包外的字又不给现算 → 不出缺行的索引


def test_load_checks_sha_and_download_flag(tmp_path):
    m, _, blobs, _ = _publish(tmp_path)
    assert E.EmbPack.load(m, blob_dir=tmp_path / "empty", download=False) is None
    with pytest.raises(ValueError, match="sha256"):
        E.EmbPack.load(m, blob_dir=tmp_path / "empty", fetch=lambda url: b"tampered")
    assert E.EmbPack.load(m, blob_dir=blobs, download=False).precision == "int8"




def test_explain_mismatch_names_missing_font_and_other_diffs(tmp_path, monkeypatch):
    """SGW 12-23：本机缺康熙体时报错只说 font_fp 不同；现在要点名缺哪个字体、怎么补。"""
    from open_guji_cv.clustering import font_candidates as FC
    (tmp_path / "emb-x.json").write_text(json.dumps({"version": "emb-x", **SPEC}), encoding="utf-8")
    cur = dict(SPEC, font_fp="dddddddddddd", ckpt_fp="eeeeeeeeeeee")
    monkeypatch.setattr(FC, "_font_files", lambda base: [f"{base}/{n}" for n in E.EXPECTED_FONT_FILES if "KhangXi" not in n])
    msg = E.explain_mismatch(cur, emb_dir=tmp_path)
    assert "font_fp" in msg and "ckpt_fp" in msg and "TypeLand-KhangXiDict.otf" in msg
    assert "fonts/kangxi" in msg and "guji model fetch" in msg
    monkeypatch.setattr(FC, "_font_files", lambda base: [f"{base}/{n}" for n in E.EXPECTED_FONT_FILES])
    assert "内容不同" in E.explain_mismatch(dict(SPEC, font_fp="dddddddddddd"), emb_dir=tmp_path)
    assert "不同项：无" in E.explain_mismatch(dict(SPEC), emb_dir=tmp_path)
    assert "没有任何已发布" in E.explain_mismatch(dict(SPEC), emb_dir=tmp_path / "none")
