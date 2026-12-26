# -*- coding: utf-8 -*-
"""懒渲染列图时上游产物已变、本步没重跑：不能写出「新图盖旧戳」（2026-12-25，CV2；纳兰词 172:6 脏列图）。

事故：只重跑了 border_detect（产物目录里 borders 是新的），column_warp／band／end 的产物与 manifest 还是上一代。
之后缓存里缺图（清缓存、换缓存目录、被 prune）时 `materialize` → `render` 读的是**现在**的 borders 现算列窗，
再生的列图与旧产物的窗口略有不同；页戳取的是产出步自己的产物 sha（没变）→ 新图盖着旧戳、`get` 照认。
`column_warp.render` 只验尺寸（再生尺寸与 `warped_size` 同就放行，同宽的列恰好通过），册配置只验 `book_deps`。
本机复现：纳兰词 01，g4cuts8 包 + 只换 border_detect/p0172（v0.12.36 重跑的），空缓存从 row_segment 起 --force，
172 页第 6 列三张列图与 Qing 的脏缓存原件逐字节相同、页戳与干净缓存相同。

要的行为（修法由 CV0 定，下面两种都算对）：产出步这一页 manifest 记的上游 sha 与现在的上游产物 sha 对不上时，
`materialize` 拒绝现算（`StaleRenderError`）；或者不写缓存。绝不能出现「像素与产出时不同、戳却是产出时的」。
"""

from __future__ import annotations

import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册产物种类
from helpers import make_book, make_borders, make_ctx, make_gate1, synth_page
from open_guji_cv.core.spec import column_key
from open_guji_cv.core.step import STEPS, StaleRenderError
from open_guji_cv.products.manifest import ManifestEntry

PAGE = 1
NCOLS = 9
KEY = f"p{PAGE:04d}"


def _setup(tmp_path):
    """按版框 A 跑 column_warp／band／end，manifest 记上游 sha（引擎落盘时就记这个），返回 (ctx, 列键, 产出时的列图字节, 版框 B)。"""
    img, borders_a = synth_page(n_cols=NCOLS)
    ctx = make_ctx(tmp_path, make_book(expected_cols=NCOLS), raw={PAGE: img})
    _, sha_borders = ctx.store.write(ctx.book.id, "border_detect", KEY, {"borders": borders_a})
    ctx.store.write(ctx.book.id, "border_detect_gate", KEY,
                    {"border_detect_gate_manifest": make_gate1(PAGE, n_cols=NCOLS, expected_cols=NCOLS)})
    ups = {"column_warp": {"borders": sha_borders}}
    for sid in ("column_warp", "column_band", "column_end"):
        out = STEPS[sid].run_page(ctx, PAGE)
        _, sha = ctx.store.write(ctx.book.id, sid, KEY, out)
        ctx.store.manifest(ctx.book.id, sid).put(ManifestEntry(
            key=KEY, fingerprint="x", sha256=sha, status="ok", upstream=ups.get(sid, {})))
        for k in STEPS[sid].spec.produces:
            from open_guji_cv.core.step import kind_of
            if kind_of(k).storage == "image_cache":
                ctx.cache.set_page_stamp(ctx.book.id, k, KEY, sha)
    key = column_key(PAGE, 3)
    before = ctx.cache.path(ctx.book.id, "column_raw", key).read_bytes()
    # 版框 B：界行整体右移 3 px（列宽不变、尺寸检查测不出，内容却不同）
    xs_b = [float(x) + 3 for x in __import__("helpers").column_xs(900, NCOLS, 60)]
    return ctx, key, before, make_borders(xs=xs_b)


def test_control_same_borders_rerender_identical(tmp_path):
    """对照：版框没变，丢掉缓存再生，逐字节同产出时的图（懒渲染确定）。"""
    ctx, key, before, _ = _setup(tmp_path)
    ctx.cache.invalidate(ctx.book.id, "column_raw")
    ctx.image("column_raw", key)
    assert ctx.cache.path(ctx.book.id, "column_raw", key).read_bytes() == before


@pytest.mark.xfail(strict=True, reason="漏洞未修：懒渲染读现在的 borders，戳只认产出步自己的产物 sha（见模块头，CV0 牵头方案）")
def test_render_after_only_border_detect_rerun_must_not_leave_new_image_under_old_stamp(tmp_path):
    ctx, key, before, borders_b = _setup(tmp_path)
    ctx.store.write(ctx.book.id, "border_detect", KEY, {"borders": borders_b})      # 只重跑了 border_detect
    ctx.cache.invalidate(ctx.book.id, "column_raw")                                  # 缓存里缺图，懒渲染补
    try:
        ctx.image("column_raw", key)
    except StaleRenderError:
        return                                                                       # 拒绝现算：对
    p = ctx.cache.path(ctx.book.id, "column_raw", key)
    if p.exists():
        # 写了就必须与产出时的像素一样，否则戳（仍是产出步旧 sha）会让它被当成新鲜的
        assert p.read_bytes() == before
