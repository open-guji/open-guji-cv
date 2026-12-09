# -*- coding: utf-8 -*-
"""第三步 `glyph_vis` 离线 ask 给 manager 用的取图口（2026-12-09，拆分收尾第四批）。

manager 的看图待判队列（`guji_manager.feedback.vis_queue`）要按 Step 当时取字块的同一口径重取这一格的图，才能核
`img_sha`（字块变了就不出题）。这口径在 `GlyphVisStep._patch`（私有），这里给一个公开入口，manager 不再碰 Step 私有名；
Step 改取图口径时只改它那一处，两边不会各算各的。

不在任何 Step 的 `code_deps` 里（`ops/`），改它不让产物过期。
"""
from __future__ import annotations


def patch_for_ask(ctx, page: int, col: int, rec, char_rec, kind: str, raw):
    """这一格送 `glyph_vis` 的字块图（灰度 ndarray）；读不到返回 None。

    `kind`：`char_patch`（同 3b／第四步的键）或 `raw`（原图灰度裁块，`raw` 是整页原图）。
    `rec` 是 `glyph_vis` 产物里这格的 VisRec，`char_rec` 是 `char_index` 里同 id 的字框记录。"""
    from ..steps.glyph_vis import GlyphVisStep
    return GlyphVisStep._patch(ctx, page, col, rec, char_rec, kind, raw)[0]
