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


def _row_key(x) -> bytes:
    a = np.ascontiguousarray(x)
    return hashlib.sha1(a.dtype.str.encode() + repr(a.shape).encode() + a.tobytes()).digest()


#: 逐行缓存最多留多少行（约 128 维 float32 × 行数；60 万行约 300 MB），超了按最近用到的留
_ROW_KEEP = 600_000


def _rows_paths(d: Path, model_sha: str, batch: int) -> tuple[Path, Path]:
    import torch
    tag = hashlib.sha1(f"{model_sha}|{torch.__version__}|{batch}".encode()).hexdigest()[:16]
    return d / "rows" / f"{tag}.keys.npy", d / "rows" / f"{tag}.emb.npy"


def _embed_full_chunks(net, patches: list, keys: list[bytes], d: Path, model_sha: str, batch: int) -> np.ndarray:
    """前 len(patches) 行（都落在整 `batch` 张的批里）按行取缓存，缺的凑成整 `batch` 张一批现算。

    逐位相同的前提（2026-12-17 实测，torch 2.15 CPU，1／4 线程）：批大小固定时，每行的嵌入只取决于这一行本身，
    与同批其它行是什么、排第几都无关。所以缺的行补别的行凑满 `batch` 张算出来的，与它在整库按 512 张一批现算时逐位相同。
    （批大小不同则不保证：1–8 张一批末位会差 1e-7，所以这里只认整批，尾批由调用方照原样现算。）"""
    import os
    kf, ef = _rows_paths(d, model_sha, batch)
    store: dict[bytes, int] = {}
    K = E = None
    try:
        if kf.is_file() and ef.is_file():
            K = np.load(kf)
            E = np.load(ef)
            if E.ndim != 2 or E.shape[1] != 128 or len(K) != len(E):
                K = E = None
            else:
                store = {bytes(k): i for i, k in enumerate(K)}
    except Exception:  # noqa: BLE001
        K = E = None
        store = {}
    out = np.empty((len(patches), 128), dtype=np.float32)
    miss = []
    for i, k in enumerate(keys):
        j = store.get(k)
        if j is None:
            miss.append(i)
        else:
            out[i] = E[j]
    if miss:
        new_rows = []
        for s0 in range(0, len(miss), batch):
            idx = miss[s0:s0 + batch]
            fill = [patches[i] for i in idx]
            pad = batch - len(fill)
            if pad:                                    # 凑满整批：补的行算了也不用
                fill += [patches[i % len(patches)] for i in range(pad)]
            e = embed(net, fill, batch)[:len(idx)]
            out[idx] = e
            new_rows.append(e)
        try:
            newK = np.array([keys[i] for i in miss], dtype="S20")
            newE = np.concatenate(new_rows).astype(np.float32)
            if K is not None:
                newK = np.concatenate([K, newK])
                newE = np.concatenate([E, newE])
            if len(newK) > _ROW_KEEP:                  # 留本库用到的＋最新的
                used = np.zeros(len(newK), dtype=bool)
                used[[store[k] for k in keys if k in store]] = True
                used[-len(miss):] = True
                keep, others = np.flatnonzero(used), np.flatnonzero(~used)
                room = max(0, _ROW_KEEP - len(keep))
                sel = np.sort(np.concatenate([keep, others[len(others) - room:] if room else others[:0]]))
                newK, newE = newK[sel], newE[sel]
            kf.parent.mkdir(parents=True, exist_ok=True)
            for f, arr in ((ef, newE), (kf, newK)):
                tmp = f.with_suffix(f".{os.getpid()}.tmp")
                with open(tmp, "wb") as fh:
                    np.save(fh, arr)
                os.replace(tmp, f)
        except Exception:  # noqa: BLE001 —— 存不下只是下次再算
            pass
    return out


def embed_lib_cached(net, model_path: str, patches: list, batch: int = 512) -> np.ndarray:
    """整库嵌入，与 `embed(net, patches, batch)` **逐位相同**，能不现算就不现算（冷启动提速）。

    两层缓存，都在 `cache_root()/glyph_embs/`：
    1. **整张表**：「权重、torch 版本、全部归一图的字节与顺序」都相同时直接读上次整库现算的那张表（`<键>.npy`，留最近
       `_LIB_EMB_KEEP` 份）。
    2. **逐行**（2026-12-21）：库一变（新刻例、改判）整表键就变，原先要整库重算（三国志约 25 万张、5 分多钟，WYG 只跑
       一两页的小单大半时间耗在这里）。现在整 `batch` 张的那些批按行取缓存（键是图的字节哈希），只现算新行；
       库尾不满一批的那几行照原样当一批现算（批大小不同末位会差，见 `_embed_full_chunks`）。
    读写失败一律退回现算。"""
    import os
    d = _lib_emb_dir()
    if d is None or not len(patches):
        return embed(net, patches, batch)
    try:
        import torch
        msha = model_sha256(model_path)
        keys = [_row_key(x) for x in patches]
        h = hashlib.sha256()
        h.update(f"v1|{msha}|{torch.__version__}|{len(patches)}|{batch}".encode())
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
    try:
        full = len(patches) - len(patches) % batch
        head = _embed_full_chunks(net, patches[:full], keys[:full], d, msha, batch) if full else np.zeros((0, 128), np.float32)
        tail = embed(net, patches[full:], batch) if full < len(patches) else np.zeros((0, 128), np.float32)
        E = np.concatenate([head, tail]).astype(np.float32)
    except Exception:  # noqa: BLE001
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
    try:  # 探针（perf/lib-emb-sha48，不合 dev）：同 tag 两机逐位比对用；tag 口径同 dev 的 env_tag()
        import torch as _t
        from ..core import perf
        from ..core.engine import code_only_text
        from . import sim_cnn as _sc
        _code = hashlib.sha256(code_only_text(Path(_sc.__file__).read_text(encoding="utf-8")).encode("utf-8")).hexdigest()[:16]
        _txt = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
        _got = {}
        for _l in _txt.splitlines():
            _k, _, _v = _l.partition(":")
            _k = _k.strip()
            if _k in ("vendor_id", "cpu family", "model", "flags", "Features", "CPU implementer", "CPU part") and _k not in _got:
                _got[_k] = " ".join(sorted(_v.split())) if _k in ("flags", "Features") else _v.strip()
        _isa = hashlib.sha1(repr(sorted(_got.items())).encode()).hexdigest()[:12]
        _mn = next((_l.split(":", 1)[1].strip() for _l in _txt.splitlines() if _l.startswith("model name")), "?")
        perf.count("lib_emb.tag:" + hashlib.sha1(f"{_code}|{_t.__version__}|{_isa}".encode()).hexdigest()[:12])
        perf.count("lib_emb.isa:" + _isa)
        perf.count("lib_emb.cpu:" + _mn[:60])
        perf.count("lib_emb.torch:" + _t.__version__)
        perf.count("lib_emb.rows:" + str(len(E)))
        perf.count("lib_emb.sha:" + hashlib.sha1(np.ascontiguousarray(E, dtype=np.float32).tobytes()).hexdigest()[:16])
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
