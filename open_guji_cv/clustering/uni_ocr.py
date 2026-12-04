"""Unicode 单字 OCR（fang718 `pp-ocrv6-hanzi-unicode-ocr`）当 3c 候选来源（2026-12-04，CV3）。

PP-OCRv6 medium 微调、CTC、10.2 万类覆盖 Unicode 17 全部表意字，ONNX 约 141MB（Apache-2.0 的 PaddleOCR 转换，
发布方没有给模型自己的许可，见模型目录 `THIRD_PARTY_NOTICES.md`）。**不用训练**：字块图进去，每个类别取各时刻最大概率
（CTC 输出对单字图基本只有一个峰），按概率降序取前 k。

全唐文留出册 32,339 格原样跑：首位按码位 95.5%（库外 95.4%）、前 5 99.4%；错的多半是读成扩展区形近罕用字
（𡨥→宼、主→龶 …）——所以**限本书字表**：只在 `charset`（整理本出现过的字，`font_candidates.book_charset`）里取。
数字与取舍见 `doc/3-识字/OCR候选.md`。

只给 `glyph_candidate`（3c）用，缺省关；输入是第二步归一化后的 64×64 二值字块（1＝墨），内部转成白底黑字再喂模型，
和测试时（全唐文 qtw.npz 的 `255-img`）口径一致。
"""
from __future__ import annotations

import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..cv_root import cv_root

MODEL_REL = "models/ocr_unicode_fang718_v1"
"""模型目录（`model.onnx`＋`metadata.json`＋`THIRD_PARTY_NOTICES.md`），按 `config/model-registry.json` 从 R2 取回。"""


def model_dir() -> Path:
    return cv_root() / MODEL_REL


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    d = model_dir()
    return (d / "model.onnx").is_file() and (d / "metadata.json").is_file()


@lru_cache(maxsize=4)
def _sha(path: str, mtime_ns: int, size: int) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def fingerprint() -> str:
    """模型内容指纹（sha256 前 12 位，按内容不按 mtime；同 `cnn_candidates.fingerprint`）。缺文件 `noocr`。"""
    p = model_dir() / "model.onnx"
    if not p.is_file():
        return "noocr"
    st = p.stat()
    return _sha(str(p), st.st_mtime_ns, st.st_size)[:12]


def charset_digest(charset) -> str:
    """字表的内容摘要（8 位），进参数指纹：整理本字表变了（补了字）候选就会变，产物该过期。"""
    return hashlib.sha256("".join(sorted(charset)).encode("utf-8")).hexdigest()[:8]


class UniOcr:
    """ONNX 会话＋类表。进程内一份（`shared()`）。"""

    def __init__(self, threads: int = 4):
        import onnxruntime as ort
        d = model_dir()
        meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
        self.vocab: list[str] = meta["vocab"]               # vocab[0] 是 CTC 空白
        self.channels, self.height, self.width = meta["image_shape"]
        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(str(d / "model.onnx"), so, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        self._mask: dict[str, np.ndarray] = {}

    # ── 预处理（PaddleOCR RecResizeImg：BGR、按高 48 等比缩、右侧补零）─────────────────────
    def prep(self, patch: np.ndarray) -> np.ndarray:
        """归一化字块（H×W，**1＝墨**，或 0/255 的 uint8、255＝墨）→ (3,48,320) float32。"""
        from PIL import Image
        a = np.asarray(patch)
        ink = (a > 0).astype(np.uint8)                       # 64×64 {0,1}／{0,255} 一律当「有墨」
        im = Image.fromarray(255 - ink * 255).convert("RGB")   # 白底黑字
        iw = min(math.ceil(self.height * im.width / im.height), self.width)
        bgr = np.ascontiguousarray(np.asarray(im)[:, :, ::-1])
        p = np.asarray(Image.fromarray(bgr).resize((iw, self.height), Image.BILINEAR)).astype(np.float32)
        p = p.transpose(2, 0, 1) / 127.5 - 1
        c = np.zeros((self.channels, self.height, self.width), np.float32)
        c[:, :, :iw] = p
        return c

    # ── 字表掩码 ─────────────────────────────────────────────────────────────────────
    def mask_for(self, charset) -> np.ndarray:
        """类表上的布尔掩码（长度＝len(vocab)，下标 0 恒 False）：类字或其兼容字折叠后在 `charset` 里。"""
        key = charset_digest(charset)
        m = self._mask.get(key)
        if m is None:
            from ..utils.cjk_compat import fold_compat
            cs = set(charset)
            m = np.zeros(len(self.vocab), bool)
            for i in range(1, len(self.vocab)):
                c = self.vocab[i]
                if c in cs or fold_compat(c) in cs:
                    m[i] = True
            self._mask[key] = m
        return m

    # ── 推理 ────────────────────────────────────────────────────────────────────────
    def topk(self, patches: list[np.ndarray], k: int = 10, charset=None, batch: int = 32
             ) -> list[list[list]]:
        """每个字块：[[字, 概率], …]，按概率降序，最多 k 个。`charset` 给了就只在字表里取（字表里没有的类不进）。
        概率是各类在所有时刻的最大值（模型输出已是 softmax）。"""
        return self.topk_multi(patches, k, {"": charset})[""]

    def topk_multi(self, patches: list[np.ndarray], k: int, charsets: dict, batch: int = 32
                   ) -> dict[str, list[list[list]]]:
        """一次推理、多种字表口径（评测用）：`charsets` 是 名字→字表（None＝整字表），返回 名字→同 `topk` 的结果。"""
        masks = {n: (self.mask_for(c) if c is not None else None) for n, c in charsets.items()}
        out: dict[str, list] = {n: [] for n in charsets}
        for i in range(0, len(patches), batch):
            pr = self.sess.run(None, {self.inp: np.stack([self.prep(x) for x in patches[i:i + batch]])})[0]
            for p in pr:
                nb0 = p[:, 1:].max(0)
                for n, mask in masks.items():
                    nb = nb0 if mask is None else np.where(mask[1:], nb0, -1.0)
                    kk = min(k, len(nb))
                    tp = np.argpartition(-nb, kk - 1)[:kk]
                    tp = tp[np.argsort(-nb[tp])]
                    out[n].append([[self.vocab[t + 1], round(float(nb[t]), 4)] for t in tp if nb[t] >= 0])
        return out


_SHARED: dict = {}


def shared() -> UniOcr:
    if "m" not in _SHARED:
        if not available():
            raise RuntimeError("Unicode OCR 模型或 onnxruntime 不可用（guji model fetch；pip install onnxruntime）")
        _SHARED["m"] = UniOcr()
    return _SHARED["m"]


def model_version() -> str:
    return f"unicode-ocr-fang718@{fingerprint()[:8]}"
