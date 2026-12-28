"""`font_rerank` 逐字体 CNN 嵌入盘缓存（3c 冷启动提速，位级一致）。

为什么单独成模块：
- `open_guji_cv/steps/glyph_candidate.py` 原来只用进程内 dict `_FONT_EMB`，
  全唐文 `read-3c-cands`（1,838 格、33,523 个去重字 × 8 套字体 = ~268k 次 CPU 前向）
  每次新进程都要重算 ~1,097 s（>600 s 超时）。
- 参照 `lib_emb_cache.py` 的做法，这里提供进程内 L1 + 盘上 L2（`cache_root()/font_rerank_embs/`）
  两层 float32 缓存；键由 `(r5 权重指纹, 字体文件集合内容指纹, torch 版本)` 决定，
  `GUJI_FONT_EMB_CACHE=0` 可关闭盘缓存。
- 批量预热 `warm_font_embs` 固定以 `batch_size=8` 切块送入 CPU CNN——实测（torch 2.9 CPU）
  `t1 bs=8` 与 `t4 bs=8` 均与单字调用 **0.0 位级相同**，且不改全局 `torch.set_num_threads`。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np

_BATCH_SIZE = 8
_MAX_CHARS = 120_000
_EMB_DIM = 256


def cache_dir() -> Path | None:
    """`cache_root()/font_rerank_embs/`；`GUJI_FONT_EMB_CACHE=0` 返回 None。"""
    if os.environ.get("GUJI_FONT_EMB_CACHE") == "0":
        return None
    try:
        from ..core.workspace import cache_root
        return cache_root() / "font_rerank_embs"
    except Exception:  # noqa: BLE001 —— 缓存只管提速，定位失败就退回纯内存
        return None


def _font_files_fp(files: list[str]) -> str:
    from .font_candidates import _font_file_fingerprint
    parts = [f"{Path(f).name}:{_font_file_fingerprint(Path(f))}" for f in files]
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def cache_tag(files: list[str]) -> str | None:
    """当前 r5 权重 + 指定字体文件集合 + torch 版本的盘缓存标签。"""
    try:
        import torch
        from .cnn_candidates import fingerprint
        ckpt_fp = fingerprint()[:12]
        ffp = _font_files_fp(files)
        return hashlib.sha1(f"v1|{ckpt_fp}|{ffp}|{torch.__version__}".encode("utf-8")).hexdigest()[:16]
    except Exception:  # noqa: BLE001
        return None


class FontEmbStore:
    """单一 `(ckpt_fp, files, torch_ver)` 的 L1/L2 嵌入存储。

    盘格式：
    - `<tag>.chars.json`: `list[str]`（字顺序）
    - `<tag>.offs.npy`: `int32 (n_chars + 1,)`（每个字在 `embs` 中的起止行号）
    - `<tag>.embs.npy`: `float32 (total_rows, 256)`（单位化字体向量，只含渲染成功的档）
    """

    def __init__(self, tag: str | None, directory: Path | None = None):
        self.tag = tag
        self.directory = directory
        self.loaded = False
        self.dirty = False
        self.mem: dict[str, np.ndarray] = {}

    def _paths(self) -> tuple[Path, Path, Path] | None:
        if not self.tag or self.directory is None:
            return None
        return (
            self.directory / f"{self.tag}.chars.json",
            self.directory / f"{self.tag}.offs.npy",
            self.directory / f"{self.tag}.embs.npy",
        )

    def ensure_loaded(self) -> None:
        if self.loaded:
            return
        self.loaded = True
        paths = self._paths()
        if paths is None:
            return
        cf, of, ef = paths
        if not (cf.is_file() and of.is_file() and ef.is_file()):
            return
        try:
            chars = json.loads(cf.read_text(encoding="utf-8"))
            offs = np.load(of)
            embs = np.load(ef)
            if (
                isinstance(chars, list)
                and offs.ndim == 1
                and len(offs) == len(chars) + 1
                and embs.ndim == 2
                and embs.shape[1] == _EMB_DIM
                and embs.dtype == np.float32
                and int(offs[-1]) == len(embs)
            ):
                for i, ch in enumerate(chars):
                    if ch not in self.mem:
                        a, b = int(offs[i]), int(offs[i + 1])
                        self.mem[ch] = np.array(embs[a:b], dtype=np.float32, copy=True)
        except Exception:  # noqa: BLE001 —— 缓存损坏忽略，按冷启动现算
            return

    def get(self, ch: str) -> np.ndarray | None:
        self.ensure_loaded()
        return self.mem.get(ch)

    def put(self, ch: str, vec: np.ndarray) -> None:
        self.ensure_loaded()
        arr = np.asarray(vec, dtype=np.float32)
        if arr.ndim != 2 or arr.shape[1] != _EMB_DIM:
            return
        self.mem[ch] = arr
        self.dirty = True

    def save(self) -> bool:
        """若本轮有新增条目，原子写盘。返回是否实际落盘。"""
        if not self.dirty:
            return False
        paths = self._paths()
        if paths is None:
            return False
        cf, of, ef = paths
        try:
            items = list(self.mem.items())
            if len(items) > _MAX_CHARS:
                items = items[-_MAX_CHARS:]
            chars = [ch for ch, _ in items]
            offs = np.zeros(len(items) + 1, dtype=np.int32)
            chunks: list[np.ndarray] = []
            pos = 0
            for i, (_, v) in enumerate(items):
                arr = np.asarray(v, dtype=np.float32)
                if len(arr):
                    chunks.append(arr)
                    pos += len(arr)
                offs[i + 1] = pos
            embs = np.concatenate(chunks, axis=0) if chunks else np.zeros((0, _EMB_DIM), dtype=np.float32)
            cf.parent.mkdir(parents=True, exist_ok=True)
            pid = os.getpid()
            for f, payload in ((of, offs), (ef, embs)):
                tmp = f.with_suffix(f".{pid}.tmp")
                with open(tmp, "wb") as fh:
                    np.save(fh, payload)
                os.replace(tmp, f)
            tmp_c = cf.with_suffix(f".{pid}.tmp")
            tmp_c.write_text(json.dumps(chars, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_c, cf)
            self.dirty = False
            return True
        except Exception:  # noqa: BLE001 —— 写失败只影响下次冷启动速度，不阻断主流程
            return False


_STORES: dict[tuple[str, ...], FontEmbStore] = {}


def get_store(files: list[str], *, use_disk: bool = True) -> FontEmbStore:
    key = tuple(files)
    st = _STORES.get(key)
    if st is None:
        d = cache_dir() if use_disk else None
        tag = cache_tag(files) if d is not None else None
        st = FontEmbStore(tag=tag, directory=d)
        _STORES[key] = st
    return st


def flush_store(files: list[str] | None = None) -> int:
    """将脏缓存原子落盘，返回写入的 store 数。"""
    targets = [_STORES[tuple(files)]] if files is not None and tuple(files) in _STORES else list(_STORES.values())
    return sum(1 for st in targets if st.save())


def _render_char_imgs(ch: str, files: list[str]) -> list[np.ndarray]:
    from .synth import render_char
    ims: list[np.ndarray] = []
    for fp in files:
        try:
            im = render_char(ch, fp, size=64)
        except Exception:  # noqa: BLE001 —— 该字体缺此字：跳过
            continue
        if im is not None and im.any():
            ims.append(im.astype(np.uint8))
    return ims


def _embed_fixed_batch(net, dev, ims: list[np.ndarray], batch_size: int = _BATCH_SIZE) -> np.ndarray:
    """以固定批大小 `batch_size` 推理（末尾不足整批时补零行并截回），保证与单批大小位级一致。"""
    import torch
    if not ims:
        return np.zeros((0, _EMB_DIM), dtype=np.float32)
    arr = np.stack(ims)[:, None].astype(np.float32)
    n = len(arr)
    chunks: list[np.ndarray] = []
    with torch.no_grad():
        for s0 in range(0, n, batch_size):
            part = arr[s0:s0 + batch_size]
            if len(part) < batch_size:
                pad = np.zeros((batch_size - len(part), *part.shape[1:]), dtype=np.float32)
                x = torch.from_numpy(np.concatenate([part, pad], axis=0)).to(dev)
                e, _, _ = net(x)
                e = e[:len(part)]
            else:
                x = torch.from_numpy(part).to(dev)
                e, _, _ = net(x)
            v = (e / (e.norm(dim=1, keepdim=True) + 1e-9)).cpu().numpy().astype(np.float32, copy=False)
            chunks.append(v)
    return np.concatenate(chunks, axis=0)


def warm_font_embs(L: dict, chars: list[str], files: list[str], *,
                   store: FontEmbStore | None = None,
                   flush: bool = True,
                   progress=None,
                   progress_every: int = 2000) -> int:
    """批量预热 `chars` 在 `files` 下的字体向量（先查 L1/L2，仅渲染+推理缺失字）。返回新算的字数。"""
    st = store or get_store(files)
    st.ensure_loaded()
    uniq_miss: list[str] = []
    seen: set[str] = set()
    for ch in chars:
        if ch in seen or st.get(ch) is not None:
            continue
        seen.add(ch)
        uniq_miss.append(ch)
    if not uniq_miss:
        return 0
    net, dev = L["cnn"]._net, L["cnn"]._dev
    pending_imgs: list[np.ndarray] = []
    pending_spans: list[tuple[str, int, int]] = []
    done = 0

    def _drain() -> None:
        if pending_imgs:
            vecs = _embed_fixed_batch(net, dev, pending_imgs, _BATCH_SIZE)
            for ch, a, b in pending_spans:
                st.put(ch, vecs[a:b] if b > a else np.zeros((0, _EMB_DIM), dtype=np.float32))
            pending_imgs.clear()
        else:
            for ch, _a, _b in pending_spans:
                st.put(ch, np.zeros((0, _EMB_DIM), dtype=np.float32))
        pending_spans.clear()

    for ch in uniq_miss:
        ims = _render_char_imgs(ch, files)
        a = len(pending_imgs)
        pending_imgs.extend(ims)
        pending_spans.append((ch, a, len(pending_imgs)))
        done += 1
        if len(pending_imgs) >= _BATCH_SIZE * 8:
            _drain()
            if progress and (done % progress_every < 16 or done == len(uniq_miss)):
                progress(done, len(uniq_miss))
    if pending_spans:
        _drain()
        if progress:
            progress(done, len(uniq_miss))
    if flush:
        st.save()
    return len(uniq_miss)
