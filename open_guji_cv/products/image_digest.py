"""一页一种缓存图的内容摘要（用途见 core/image_sha.py 模块头；缓存读时核图见 products/cache.py）。"""
from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np


def page_digest(cache, book: str, kind_id: str, page_key: str) -> str | None:
    """这一页这一种图现在缓存里全部文件的摘要（按解码后的像素，PNG 编码器版本不影响）。一张都没有 → None。"""
    d = Path(cache.root) / book / kind_id
    files = sorted(p for p in d.glob(f"{page_key}*.png")) if d.is_dir() else []
    if not files:
        return None
    h = hashlib.sha256()
    for p in files:
        data = p.read_bytes()
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        h.update(p.name.encode())
        h.update(data if img is None else f"{img.shape}{img.dtype}".encode() + img.tobytes())
    return h.hexdigest()[:16]
