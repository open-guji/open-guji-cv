"""图像类产物的内容摘要（2026-12-23，CV0；CV2 报、全上古文 008 p25／p159 实遇）。

步骤指纹只含上游**数值**产物的 sha。只改图、数值不变的改动（如 `column_band.side_cut_keep_blobs`）因此传不到读图的下游：
`column_bands` 逐字节同 → `column_end`／`row_segment` 判「新鲜，跳过」，沿用旧列图切出来的结果。

做法：产图的步跑完一页，把这一页每种图的内容摘要记进 manifest（`ManifestEntry.images`）；读图的步记下跑时对着的那份
（`ManifestEntry.upstream_images`）。上游记着、下游记的不同或没记 → 判过期（下游没记＝它是上游重写图之前的结果）；
上游没记（本改动之前的旧条目、没在本机产过图）按「未知」处理，不判过期。摘要**不进指纹**，现有产物一页都不会因为这个改动过期。
"""
from __future__ import annotations

from ..products.image_digest import page_digest  # noqa: F401 —— 摘要算法在 products 层，缓存读时核图也用它

#: 声明里没写、实际读图的步（改 `consumes` 会动指纹，记在这里）
EXTRA_IMAGE_READS: dict[str, tuple[str, ...]] = {"cut_gate": ("char_patch",)}
#: 读 `char_patch` 的步，表格格的图实际来自 `table_char_patch`（`RunContext.materialize` 转发）
ALSO_READS: dict[str, str] = {"char_patch": "table_char_patch"}
