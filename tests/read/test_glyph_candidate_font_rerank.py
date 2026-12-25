import numpy as np

from open_guji_cv.steps.glyph_candidate import GlyphCandidateParams, overlay_head, rank_cell


def test_overlay_head_取较大分_其余不动():
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    out = overlay_head(s, np.array([0, 1, 2]), np.array([0.2, 0.95, -1.0], np.float32))
    assert list(out) == [np.float32(0.9), np.float32(0.95), np.float32(0.7), np.float32(0.1), np.float32(0.05)]
    assert s[1] == np.float32(0.8)                                  # 不改入参


def test_overlay_后输出次序与分一致():
    chars = list("甲乙丙丁戊")
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    s2 = overlay_head(s, np.array([0, 1, 2]), np.array([0.2, 0.95, 0.5], np.float32))
    cands, _ = rank_cell(s2, chars, {c: i for i, c in enumerate(chars)}, lambda c: [], 5, 0, 0)
    assert [c for c, _ in cands][:3] == ["乙", "甲", "丙"]
    sc = [x for _, x in cands]
    assert sc == sorted(sc, reverse=True)                           # 下游再按分排也不变


def test_缺省不进参数指纹():
    d = GlyphCandidateParams().model_dump()
    assert "font_rerank" not in d and "font_rerank_k" not in d
    d2 = GlyphCandidateParams(font_rerank="max").model_dump()
    assert d2["font_rerank"] == "max" and d2["font_rerank_k"] == 60


def test_keep_top1_原首位不动_其余照重排_分不超过原首位():
    s = np.array([0.9, 0.8, 0.7, 0.1, 0.05], np.float32)
    top = np.array([0, 1, 2])
    m = np.array([0.2, 0.95, 0.93], np.float32)      # 乙、丙 的字体分都高过原首位甲
    free = overlay_head(s, top, m)
    assert int(np.argmax(free)) == 1                  # 不保：乙抢到第 1
    kept = overlay_head(s, top, m, keep_top1=True)
    order = list(np.argsort(-kept))
    assert order[:3] == [0, 1, 2]                     # 保：甲仍第 1，乙丙次序照重排
    assert kept[0] == s[0] and kept[1] < s[0] and kept[2] < kept[1]
    assert list(kept[3:]) == list(s[3:])


def test_keep_top1_只在开着时进指纹():
    assert "font_rerank_keep_top1" not in GlyphCandidateParams(font_rerank="max").model_dump()
    assert "font_rerank_keep_top1" not in GlyphCandidateParams(font_rerank_keep_top1=True).model_dump()
    d = GlyphCandidateParams(font_rerank="max", font_rerank_keep_top1=True).model_dump()
    assert d["font_rerank_keep_top1"] is True


def test_late_step_shares_every_font_rerank_key():
    """3c 按需步（glyph_candidate_late）从 glyph_candidate 取算法键；`font_rerank*` 系列加了新键必须同时进 `_SHARED`，
    否则走按需路的书配了不生效（font_rerank_keep_top1 漏过一次，CV0 12-24 发现）。"""
    from open_guji_cv.steps.glyph_candidate_late import _SHARED
    keys = {k for k in GlyphCandidateParams.model_fields if k.startswith("font_rerank")}
    assert keys and keys <= set(_SHARED), f"glyph_candidate 有而 3c 按需步没取的 font_rerank 键：{sorted(keys - set(_SHARED))}"


def _fake_env(monkeypatch, tmp_path, tag="a"):
    """假的网络／字体／渲染：只验落盘缓存的读写与失效（不依赖真权重与字体）。"""
    import types

    import torch

    import open_guji_cv.clustering.cnn_candidates as CC
    import open_guji_cv.clustering.synth as SY
    import open_guji_cv.steps.glyph_candidate as GC
    monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / "c"))
    monkeypatch.setattr(GC, "_FONT_EMB", {})
    monkeypatch.setattr(GC, "_DISK", {})
    monkeypatch.setattr(CC, "fingerprint", lambda *a, **k: "fp-" + tag)
    calls = []

    def render(ch, fp, size=64, canvas=96):
        calls.append((ch, fp))
        im = np.zeros((size, size), np.uint8)
        im[: (ord(ch) % 7) + 3, : (ord(fp[-1]) % 5) + 3] = 1
        return im

    monkeypatch.setattr(SY, "render_char", render)

    class Net:
        def __call__(self, x):
            e = x.reshape(x.shape[0], -1)[:, :256].float() + torch.arange(256, dtype=torch.float32)
            return e, None, None

    L = {"cnn": types.SimpleNamespace(_net=Net(), _dev="cpu")}
    files = []
    for n in ("f1.ttf", "f2.ttf"):
        f = tmp_path / n
        f.write_bytes(n.encode() * 100)
        files.append(str(f))
    return GC, L, files, calls


def test_字体向量落盘缓存_逐位相同_跨进程命中_换指纹失效(monkeypatch, tmp_path):
    GC, L, files, calls = _fake_env(monkeypatch, tmp_path)
    v1 = GC._char_font_embs(L, "甲", files)
    n1 = len(calls)
    assert n1 == 2
    GC._FONT_EMB.clear(); GC._DISK.clear()                       # 模拟新进程：进程内缓存没了，落盘还在
    v2 = GC._char_font_embs(L, "甲", files)
    assert len(calls) == n1 and v2.dtype == np.float32 and v2.tobytes() == v1.tobytes()   # 命中、逐位相同、不再渲染
    assert (tmp_path / "c" / "font_emb").glob("*.sqlite")
    # 换模型指纹 → 换文件，旧缓存不读
    GC2, L2, files2, calls2 = _fake_env(monkeypatch, tmp_path, tag="b")
    GC2._char_font_embs(L2, "甲", files2)
    assert len(calls2) == 2
    # 字体文件内容变（大小变）也失效
    (tmp_path / "f1.ttf").write_bytes(b"x" * 999)
    GC3, L3, files3, calls3 = _fake_env(monkeypatch, tmp_path, tag="a")
    (tmp_path / "f1.ttf").write_bytes(b"x" * 999)
    GC3._char_font_embs(L3, "甲", files3)
    assert len(calls3) == 2


def test_字体向量落盘缓存_可关闭_且读不了盘不影响结果(monkeypatch, tmp_path):
    GC, L, files, calls = _fake_env(monkeypatch, tmp_path)
    monkeypatch.setenv("GUJI_FONT_EMB_CACHE", "0")
    GC._char_font_embs(L, "乙", files)
    assert not (tmp_path / "c" / "font_emb").exists()
    monkeypatch.delenv("GUJI_FONT_EMB_CACHE")
    GC._FONT_EMB.clear(); GC._DISK.clear()
    monkeypatch.setenv("GUJI_CACHE_DIR", "/proc/forbidden")      # 建不了目录：退回现算，不抛
    v = GC._char_font_embs(L, "丙", files)
    assert v.shape == (2, 256)
