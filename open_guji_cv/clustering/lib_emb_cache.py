"""整库嵌入盘缓存（3a 冷启动提速）。

**为什么单独成模块**：`clustering/sim_cnn.py` 的只认代码哈希进 `sim_fingerprint`（`glyph_match.sim_model_sha`，不走 code_deps，
不走 code_equiv 换算），改它会让所有开 sim_model 的书的 3a 整书判过期。本模块不在任何 Step 的 code_deps、也不进 sim_fingerprint，
缓存逻辑放这里，`glyph_match._with_sim_model` 只加一行 `install(...)` 挂到验证器实例上（glyph_match 模块的改动走 code_equiv 登记）。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from .sim_cnn import embed, model_sha256

_LIB_EMB_KEEP = 4


def _lib_emb_dir() -> Path | None:
    """`cache_root()/glyph_embs/`；`GUJI_LIB_EMB_CACHE=0` 关。"""
    import os
    if os.environ.get("GUJI_LIB_EMB_CACHE") == "0":
        return None
    try:
        from ..core.workspace import cache_root
        return cache_root() / "glyph_embs"
    except Exception:  # noqa: BLE001 —— 缓存只管提速，定不了位置就现算
        return None


def embed_lib_cached(net, model_path: str, patches: list, batch: int = 512) -> np.ndarray:
    """整库嵌入，同一库同一权重第二次起直接读盘（冷启动提速；与 `embed(net, patches)` **逐位相同**）。

    为什么整张表认、不按行认：同一张图在不同批大小下嵌入末位会差 1e-7（实测 7 张一批 vs 512 张一批），
    按行拼接就不再逐位等于现算；整张表只在「权重、torch 版本、全部归一图的字节与顺序」都相同时命中，
    命中的就是上次整库现算的那张表。库一变（新刻例、改判）键就变，现算一遍。键是各图字节的哈希，不依赖库指纹。
    存 `<键>.npy`，原子替换；只留最近 `_LIB_EMB_KEEP` 份；读写失败一律退回现算。"""
    import os
    d = _lib_emb_dir()
    if d is None or not len(patches):
        return embed(net, patches, batch)
    try:
        import torch
        h = hashlib.sha256()
        h.update(f"v1|{model_sha256(model_path)}|{torch.__version__}|{len(patches)}|{batch}".encode())
        for x in patches:
            a = np.ascontiguousarray(x)
            h.update(a.dtype.str.encode()); h.update(repr(a.shape).encode()); h.update(hashlib.sha1(a.tobytes()).digest())
        f = d / f"{h.hexdigest()[:32]}.npy"
        if f.is_file():
            E = np.load(f)
            if E.shape == (len(patches), 128) and E.dtype == np.float32:
                os.utime(f)
                return E
    except Exception:  # noqa: BLE001
        return embed(net, patches, batch)
    E = embed(net, patches, batch)
    try:
        d.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(f".{os.getpid()}.tmp")
        with open(tmp, "wb") as fh:
            np.save(fh, E)
        os.replace(tmp, f)
        old = sorted(d.glob("*.npy"), key=lambda q: q.stat().st_mtime, reverse=True)[_LIB_EMB_KEEP:]
        for q in old:
            q.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass
    return E



def install(verifier, model_path: str) -> None:
    """把验证器实例的 `_lib`（整库嵌入，首次用到时算）换成走盘缓存的版本；其余逻辑与 `CnnVerifier._lib` 相同。"""
    def _lib() -> np.ndarray:
        if verifier._E is None or len(verifier._row) != len(verifier._patches):
            verifier._E = embed_lib_cached(verifier.net, model_path, verifier._patches)
            verifier._row = {id(x): j for j, x in enumerate(verifier._patches)}
        return verifier._E
    verifier._lib = _lib
