"""图像类产物的内容摘要（2026-12-23，CV0；CV2 报、全上古文 008 p25／p159 实遇）。

步骤指纹只含上游**数值**产物的 sha。只改图、数值不变的改动（如 `column_band.side_cut_keep_blobs`）因此传不到读图的下游：
`column_bands` 逐字节同 → `column_end`／`row_segment` 判「新鲜，跳过」，沿用旧列图切出来的结果。

做法：产图的步跑完一页，把这一页每种图的内容摘要记进 manifest（`ManifestEntry.images`）；读图的步记下跑时对着的那份
（`ManifestEntry.upstream_images`）。上游记着、下游记的不同或没记 → 判过期（下游没记＝它是上游重写图之前的结果）；
上游没记（本改动之前的旧条目、没在本机产过图）按「未知」处理，不判过期。摘要**不进指纹**，现有产物一页都不会因为这个改动过期。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np

#: 声明里没写、实际读图的步（改 `consumes` 会动指纹，记在这里）
EXTRA_IMAGE_READS: dict[str, tuple[str, ...]] = {"cut_gate": ("char_patch",)}
#: 读 `char_patch` 的步，表格格的图实际来自 `table_char_patch`（`RunContext.materialize` 转发）
ALSO_READS: dict[str, str] = {"char_patch": "table_char_patch"}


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
