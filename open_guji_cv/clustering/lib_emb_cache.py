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


_ENV_TAG: str | None = None


def _cpu_isa() -> str:
    """CPU 指令集指纹：厂商、family、model 号和 flags（不含主频等会变的字）。读不到就是 "?"。"""
    try:
        txt = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
    except OSError:
        import platform
        return f"?{platform.machine()}"
    want = ("vendor_id", "cpu family", "model", "flags", "Features", "CPU implementer", "CPU part")
    got: dict[str, str] = {}
    for line in txt.splitlines():
        k, _, v = line.partition(":")
        k = k.strip()
        if k in want and k not in got:
            got[k] = " ".join(sorted(v.split())) if k in ("flags", "Features") else v.strip()
    return hashlib.sha1(repr(sorted(got.items())).encode()).hexdigest()[:12]


def env_tag() -> str:
    """嵌入结果取决于的环境（2027-01-01，CV3 复核）：`sim_cnn.py` 的只认代码哈希（网络结构、`embed` 改了，权重不变也要换）、
    torch 版本、CPU 指令集。整表键和逐行缓存的 tag 都带它；跨机共用时同一 tag 才可换用。"""
    global _ENV_TAG
    if _ENV_TAG is None:
        import torch

        from ..core.engine import code_only_text
        from . import sim_cnn
        src = code_only_text(Path(sim_cnn.__file__).read_text(encoding="utf-8"))
        code = hashlib.sha256(src.encode("utf-8")).hexdigest()[:16]
        _ENV_TAG = f"{code}|{torch.__version__}|{_cpu_isa()}"
    return _ENV_TAG


#: 跨执行机共用（2027-01-01 方案「整库嵌入缓存跨执行机共用」）：pipeline 自己不联网，由 manager 注册取法与推法
#: （同 `core.derived.FETCHER` 的做法）。`REMOTE_GET(name, dest) -> bool`：把别的机器存的 `<name>`（逐行缓存文件名，
#: tag 已含权重、嵌入代码、torch、CPU 指令集、批大小）取到 `dest`，取不到、核不过返回 False。
#: `REMOTE_PUT(name, path, rows) -> None`：把本机这份推上去。两者都可以不注册（照旧只用本机缓存）；出错一律不挡。
REMOTE_GET = None
REMOTE_PUT = None
#: 本次新算的行占全部行的比例不到这个就不推（免得每单都整份重推）
_PUSH_MIN_NEW = 0.01


def _remote_fetch(rf: Path) -> None:
    """本机没有逐行缓存文件时，试着从别的机器取一份（取回后照本机文件一样核形状，不对就丢掉）。"""
    if REMOTE_GET is None or rf.is_file():
        return
    from ..core import perf
    try:
        rf.parent.mkdir(parents=True, exist_ok=True)
        tmp = rf.with_suffix(".remote.tmp")
        if REMOTE_GET(rf.name, tmp) and tmp.is_file():
            with np.load(tmp, allow_pickle=False) as z:
                K, E = z["keys"], z["emb"]
            if E.ndim == 2 and E.shape[1] == 128 and E.dtype == np.float32 and K.dtype == np.dtype("S20") and len(K) == len(E):
                tmp.replace(rf)
                perf.count("lib_emb.remote_hit")
                perf.count("lib_emb.remote_rows", len(K))
                return
            perf.count("lib_emb.remote_bad")
        else:
            perf.count("lib_emb.remote_miss")
        tmp.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001 —— 取不到就本机现算
        perf.count("lib_emb.remote_error")


def _remote_push(rf: Path, rows: int, new: int) -> None:
    if REMOTE_PUT is None or not rf.is_file() or new < max(1, _PUSH_MIN_NEW * rows):
        return
    from ..core import perf
    try:
        REMOTE_PUT(rf.name, rf, rows)
        perf.count("lib_emb.remote_put")
    except Exception:  # noqa: BLE001
        perf.count("lib_emb.remote_put_error")


def _rows_path(d: Path, model_sha: str, batch: int) -> Path:
    """逐行缓存：一个 `.npz`（keys S20＋emb float32），键和向量在同一个文件里，原子替换，不会配错对。"""
    tag = hashlib.sha1(f"v2|{model_sha}|{env_tag()}|{batch}".encode()).hexdigest()[:16]
    return d / "rows" / f"{tag}.npz"


#: 整批现算分给几个进程（2027-01-01，提速）：执行机每单新容器、逐行缓存全空，整库约 7 万张单线程现算 400–640 秒，
#: 其余核空等。每批仍是同一串 `batch` 张、同样 1 线程算（子进程 fork 自主进程，线程数、权重、torch 全同），
#: 每行嵌入只取决于它所在那一批（见下），所以结果与串行逐位相同。`GUJI_LIB_EMB_PROCS` 指定进程数（1＝照旧串行）。
_FORK_JOB: tuple | None = None


def _emb_procs(n_groups: int) -> int:
    import os
    if n_groups < 2 or not hasattr(os, "fork"):
        return 1
    import torch
    if torch.get_num_threads() != 1:       # 主进程开着多线程：fork 后 OpenMP 线程池可能卡死，也不缺核，照旧串行
        return 1
    v = os.environ.get("GUJI_LIB_EMB_PROCS")
    if v is not None:
        try:
            return max(1, min(int(v), n_groups))
        except ValueError:
            return 1
    try:
        n = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        n = os.cpu_count() or 1
    return max(1, min(n, 4, n_groups))


def _emb_one(k: int) -> np.ndarray:
    net, patches, fills, batch = _FORK_JOB
    return embed(net, [patches[i] for i in fills[k]], batch)


def _embed_groups(net, patches: list, fills: list[list[int]], batch: int) -> list[np.ndarray]:
    """按 ``fills``（每批的行号表）逐批 `embed`，返回每批的结果；批多、能 fork 时分给几个子进程并行，结果与串行逐位相同。"""
    global _FORK_JOB
    procs = _emb_procs(len(fills))
    if procs > 1:
        import multiprocessing as mp
        from ..core import perf
        _FORK_JOB = (net, patches, fills, batch)
        # 限时：串行约 6 ms／行，给到串行用时的 3 倍；fork 时别的线程正拿着锁之类卡住了就放弃、照旧串行现算
        limit = 60 + 0.02 * batch * len(fills)
        try:
            with mp.get_context("fork").Pool(procs) as pool:
                res = pool.map_async(_emb_one, range(len(fills)), chunksize=1).get(timeout=limit)
            perf.count("lib_emb.procs", procs)
            return res
        except Exception:  # noqa: BLE001 —— 并行不成（含超时）就串行现算
            perf.count("lib_emb.procs_error")
        finally:
            _FORK_JOB = None
    return [embed(net, [patches[i] for i in f], batch) for f in fills]


def _embed_full_chunks(net, patches: list, keys: list[bytes], d: Path, model_sha: str, batch: int) -> np.ndarray:
    """前 len(patches) 行（都落在整 `batch` 张的批里）按行取缓存，缺的凑成整 `batch` 张一批现算。

    逐位相同的前提（2026-12-17 实测，torch 2.15 CPU，1／4 线程）：批大小固定时，每行的嵌入只取决于这一行本身，
    与同批其它行是什么、排第几都无关。所以缺的行补别的行凑满 `batch` 张算出来的，与它在整库按 512 张一批现算时逐位相同。
    （批大小不同则不保证：1–8 张一批末位会差 1e-7，所以这里只认整批，尾批由调用方照原样现算。）"""
    import os
    rf = _rows_path(d, model_sha, batch)
    _remote_fetch(rf)
    store: dict[bytes, int] = {}
    K = E = None
    try:
        if rf.is_file():
            with np.load(rf, allow_pickle=False) as z:
                K, E = z["keys"], z["emb"]
            if E.ndim != 2 or E.shape[1] != 128 or E.dtype != np.float32 or len(K) != len(E) or K.dtype != np.dtype("S20"):
                K = E = None
            else:
                # 按定宽 20 字节取键：`bytes(K[i])` 会去掉末尾的 0 字节（numpy S 型），sha1 末位是 0 的行（约 1/256）永远对不上、每次重算
                raw, w = K.tobytes(), K.dtype.itemsize
                store = {raw[i * w:(i + 1) * w]: i for i in range(len(K))}
    except Exception:  # noqa: BLE001
        K = E = None
        store = {}
    from ..core import perf
    out = np.empty((len(patches), 128), dtype=np.float32)
    miss = []
    for i, k in enumerate(keys):
        j = store.get(k)
        if j is None:
            miss.append(i)
        else:
            out[i] = E[j]
    perf.count("lib_emb.rows_hit", len(keys) - len(miss))
    perf.count("lib_emb.rows_miss", len(miss))
    if miss:
        groups = []
        for s0 in range(0, len(miss), batch):
            idx = miss[s0:s0 + batch]
            fill = list(idx)
            pad = batch - len(fill)
            if pad:                                    # 凑满整批：补的行算了也不用
                fill += [i % len(patches) for i in range(pad)]
            groups.append((idx, fill))
        new_rows = [e[:len(idx)] for (idx, _), e in zip(groups, _embed_groups(net, patches, [g[1] for g in groups], batch))]
        for (idx, _), e in zip(groups, new_rows):
            out[idx] = e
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
            rf.parent.mkdir(parents=True, exist_ok=True)
            tmp = rf.with_suffix(f".{os.getpid()}.tmp")
            with open(tmp, "wb") as fh:
                np.savez(fh, keys=newK, emb=newE)
            os.replace(tmp, rf)
            _remote_push(rf, len(newK), len(miss))
            for q in rf.parent.glob("*.npy"):          # 旧版两文件格式（keys.npy／emb.npy，tag 不带代码与 CPU）不再读
                q.unlink(missing_ok=True)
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

    from ..core import perf
    d = _lib_emb_dir()
    if d is None or not len(patches):
        perf.count("lib_emb.no_cache_dir" if d is None else "lib_emb.empty")
        return embed(net, patches, batch)
    try:
        msha = model_sha256(model_path)
        keys = [_row_key(x) for x in patches]
        h = hashlib.sha256()
        h.update(f"v2|{msha}|{env_tag()}|{len(patches)}|{batch}".encode())
        for x in patches:
            a = np.ascontiguousarray(x)
            h.update(a.dtype.str.encode()); h.update(repr(a.shape).encode()); h.update(hashlib.sha1(a.tobytes()).digest())
        f = d / f"{h.hexdigest()[:32]}.npy"
        if f.is_file():
            E = np.load(f)
            if E.shape == (len(patches), 128) and E.dtype == np.float32:
                os.utime(f)
                perf.count("lib_emb.table_hit")
                return E
    except Exception:  # noqa: BLE001
        perf.count("lib_emb.key_error")
        return embed(net, patches, batch)
    perf.count("lib_emb.table_miss")
    perf.count("lib_emb.lib_rows", len(patches))
    with perf.span("lib_emb.compute"):     # 整表没命中时的现算／逐行取（耗时进 perf_step.spans，查小单冷算用）
        try:
            full = len(patches) - len(patches) % batch
            head = _embed_full_chunks(net, patches[:full], keys[:full], d, msha, batch) if full else np.zeros((0, 128), np.float32)
            tail = embed(net, patches[full:], batch) if full < len(patches) else np.zeros((0, 128), np.float32)
            E = np.concatenate([head, tail]).astype(np.float32)
        except Exception:  # noqa: BLE001
            perf.count("lib_emb.rows_error")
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
        perf.count("lib_emb.save_error")
    return E



def install(verifier, model_path: str) -> None:
    """把验证器实例的 `_lib`（整库嵌入，首次用到时算）换成走盘缓存的版本；其余逻辑与 `CnnVerifier._lib` 相同。"""
    def _lib() -> np.ndarray:
        if verifier._E is None or len(verifier._row) != len(verifier._patches):
            verifier._E = embed_lib_cached(verifier.net, model_path, verifier._patches)
            verifier._row = {id(x): j for j, x in enumerate(verifier._patches)}
        return verifier._E
    verifier._lib = _lib
