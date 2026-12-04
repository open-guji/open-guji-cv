"""外部单字 OCR「Unicode 出字」模型（fang718 `pp-ocrv6-hanzi-unicode-ocr`，2026-12-04 接入，CV3）。

模型：PaddleOCR PP-OCRv6 medium 在字体图上微调，CTC 头 101,997 类（空白＋Unicode 17 全部表意字），ONNX。
输入一张单字图，出每个字在 40 个时间步上的概率；这里取每个字在各步的最大概率当它的分，留前 `topk` 个。
文件在 `models/glyph_ocr_unicode_v1/`（`model.onnx.part*` 分片、`metadata.json`，来源与许可见该目录 README）。

全唐文实测（ai-team domain/CV/CV3/部首第一层拆分-2026-11-30/README.md 第二十一、二十二节）：留出册 32,339 格原样跑首位按码位 95.5%、
库外字 95.4%、前 5 99.4%；并进 3c 候选（`fuse`）char-candidates 首位 72.9→78.4、前 10 94.1→96.6。

本模块只放纯函数与模型加载；步骤见 `steps/glyph_ocr.py`（3f），3c 的融合开关见 `steps/glyph_candidate.py` 的 `ocr_fuse`。
`onnxruntime` 懒导入（extra `onnx`），没装时 `load()` 报错，缺省关的书不受影响。
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np

MODEL_DIR = "models/glyph_ocr_unicode_v1"
_CACHE: dict = {}


def model_dir() -> Path:
    from ..cv_root import cv_root
    return cv_root() / MODEL_DIR


def _parts(d: Path) -> list[Path]:
    """模型按 36 MB 切成 `model.onnx.part000`、`part001`…存（R2 经 Worker 单个文件 72 MB 已被拒，2026-12-04）。"""
    return sorted(d.glob("model.onnx.part*"))


def model_version() -> str:
    """模型版本串 `uni-ocr@<拼回的 model.onnx sha256 前 12 位>`；分片不在给 `uni-ocr@missing`。"""
    ps = _parts(model_dir())
    if not ps:
        return "uni-ocr@missing"
    key = tuple((str(f), f.stat().st_size, f.stat().st_mtime_ns) for f in ps)
    if _CACHE.get("ver_key") != key:
        h = hashlib.sha256()
        for f in ps:
            with open(f, "rb") as fh:
                for b in iter(lambda: fh.read(1 << 20), b""):
                    h.update(b)
        _CACHE.update(ver_key=key, ver=f"uni-ocr@{h.hexdigest()[:12]}")
    return _CACHE["ver"]


def joined_path() -> Path:
    """分片拼回的整模型，放 `models/.cache/glyph_ocr_unicode_v1.onnx`（不在模型目录里，不进模型表）；没有或大小不对就现拼。"""
    d = model_dir()
    ps = _parts(d)
    if not ps:
        raise FileNotFoundError(f"缺 {d}/model.onnx.part*（guji model fetch）")
    out = d.parent / ".cache" / f"{d.name}.onnx"
    out.parent.mkdir(parents=True, exist_ok=True)
    size = sum(f.stat().st_size for f in ps)
    if not out.is_file() or out.stat().st_size != size:
        tmp = out.with_suffix(".tmp")
        with open(tmp, "wb") as w:
            for f in ps:
                w.write(f.read_bytes())
        tmp.replace(out)
    return out


def load(threads: int = 4):
    """进程级缓存：(onnx 会话, 输入名, 字表 ndarray, (C, H, W))。"""
    if "sess" not in _CACHE:
        import onnxruntime as ort
        d = model_dir()
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.intra_op_num_threads = threads
        sess = ort.InferenceSession(str(joined_path()), so, providers=["CPUExecutionProvider"])
        _CACHE.update(sess=sess, inp=sess.get_inputs()[0].name, vocab=np.array(meta["vocab"]),
                      shape=tuple(meta["image_shape"]))
    return _CACHE["sess"], _CACHE["inp"], _CACHE["vocab"], _CACHE["shape"]


def prep(gray: np.ndarray, shape: tuple[int, int, int]) -> np.ndarray:
    """单字灰度图 → 模型输入 (C, H, W)。边框中位数暗于 127 先反相（白字黑底也认）；
    等比缩到高 H、左对齐、右侧补 0；RGB 当 BGR 读、缩放到 [-1, 1]（同模型卡的预处理）。"""
    from PIL import Image
    C, H, W = shape
    g = np.asarray(gray)
    if g.ndim == 3:
        g = g.mean(axis=2).astype(np.uint8)
    if g.dtype != np.uint8:
        g = (np.clip(g, 0, 1) * 255).astype(np.uint8) if g.max() <= 1 else g.astype(np.uint8)
    border = np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]])
    if np.median(border) < 127:
        g = 255 - g
    h, w = g.shape
    iw = max(1, min(math.ceil(H * w / max(h, 1)), W))
    im = Image.fromarray(g).convert("RGB").resize((iw, H), Image.BILINEAR)
    p = np.asarray(im).astype(np.float32)[:, :, ::-1].transpose(2, 0, 1) / 127.5 - 1
    out = np.zeros((C, H, W), np.float32)
    out[:, :, :iw] = p
    return out


def topk_of(probs: np.ndarray, vocab: np.ndarray, k: int) -> list[list]:
    """一格的 (T, 类数) 概率 → [[字, 分]…]：分＝这个字在各时间步的最大概率，按分降序取前 k。"""
    nb = probs[:, 1:].max(axis=0)
    k = min(k, len(nb))
    top = np.argpartition(-nb, k - 1)[:k]
    top = top[np.argsort(-nb[top], kind="stable")]
    return [[str(vocab[j + 1]), round(float(nb[j]), 4)] for j in top]


def recognize(images: list, k: int = 50, batch: int = 32) -> list[list[list]]:
    """一批单字灰度图 → 每张前 k 个 [[字, 分]…]。"""
    sess, inp, vocab, shape = load()
    out: list[list[list]] = []
    for i in range(0, len(images), batch):
        x = np.stack([prep(g, shape) for g in images[i:i + batch]])
        for p in sess.run(None, {inp: x})[0]:
            out.append(topk_of(p, vocab, k))
    return out


def fuse(cands: list[list], ocr: list[list], sims, index: dict, lam: float, ocr_k: int = 20,
         topk: int = 50, floor: float = 1e-6) -> list[list]:
    """3c 候选并进 OCR 候选后重排（纯函数，测试直接调）。

    `cands`：3c 原候选 [[字, 余弦]…]；`ocr`：OCR 前若干 [[字, 分]…]；`sims`：这格对全字表的 r5 余弦（`index` 字→行号），
    OCR 补进来的字用它查真余弦（字表里没有的字不补）。排序分＝余弦＋lam·ln(OCR 分)；不在 OCR 前 `ocr_k` 里的字
    OCR 分取前 `ocr_k` 里最低分的一半。返回的仍是 [[字, 余弦]…]（分的含义不变，只改次序、补字），最多 `topk` 个。"""
    if lam <= 0 or not ocr:
        return cands
    head = ocr[:ocr_k]
    us = {str(c): float(s) for c, s in head}
    miss = max(min(us.values()) * 0.5, floor)
    cos = {str(c): float(s) for c, s in cands}
    for c in us:
        if c not in cos:
            j = index.get(c)
            if j is not None:
                cos[c] = round(float(sims[j]), 4)
    first = {c: i for i, c in enumerate(cos)}
    score = {c: cos[c] + lam * math.log(max(us.get(c, miss), floor)) for c in cos}
    order = sorted(cos, key=lambda c: (-score[c], first[c]))[:topk]
    return [[c, cos[c]] for c in order]
