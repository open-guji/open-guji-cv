"""底包预检：交单前只读地判断「铺底的包相对本单 cv 哪些上游步骤／页已过期」（CV2 2026-12-23，GM2 要）。

背景：`base=main` 只跑 `char_decide` 的单，底包里 column_warp 等上游产物是别的 cv 出的；本单 cv 现算列图
（`column_raw`）时与产物 `warped_size` 对不上，跑到那一页才报 `StaleRenderError`（#31045／#31049／#31150／#31080）。
这里在交单前就把它找出来。

**只读**：不渲染列图、不写产物、不动产线步骤。两层判据：

1. **指纹**：直接用引擎自己的 `Engine.status`（`fp_match`／`stale_reason`），把引擎的产物库指到底包、册配置与参数取
   本机现行（＝本单 cv 会用的）。指纹口径与引擎一致：`code_equiv` 登记、`code_ok`、按页参数全部照引擎走，不另立一套。
2. **尺寸**（`check_size`，缺省开）：指纹相同、尺寸不同的情形（缺省开关、取整、`head_extend`／`bottom_bar_reslope`
   之类改了窗口却没进该页指纹）。用 `column_warp` 自己的窗口计算（`ColumnWarpStep._windows`，不拉直、不去噪）按本单 cv
   现算每列窗口，再用 `ColumnMapper` 算出列图尺寸（同 `warp_column` 的输出尺寸，无需渲染），与底包 `column_windows`
   里记的 `warped_size` 逐列比。需要原图（工作区里 `source pull` 过）；缺原图的页记在 `size_unchecked`。

用法见 `stale_upstream` 的文档与 `scripts/check_base_pack.py`。
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Callable

#: 判尺寸时，边线数值（取整、斜率）与现算只差一两个像素的容差：warped_size 是整数，差 ≥1 px 就会让 `column_warp.render` 拒，
#: 所以不放宽；只在 `size_tol` 里留口子给想放宽的调用方。
SIZE_TOL = 0


def upstream_closure(pipeline, step_id: str) -> list[str]:
    """`step_id` 在管线里的全部上游步（传递闭包，不含自己），按管线拓扑序。"""
    seen: set[str] = set()
    stack = list(pipeline.upstream(step_id))
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(pipeline.upstream(cur))
    return [s for s in pipeline.steps if s in seen]


def slice_steps(pipeline, from_step: str, ups: list[str]) -> list[str]:
    """预检用的管线切片：管线里排在 `from_step` **之前**的全部步（并上它的上游闭包 `ups`，按管线序）；`from_step` 自己和下游排除。

    不能只取上游闭包：出口闸（border_detect_gate 等）的指纹里有它自己的可选上游（page_survey 等，不在 column_warp 的上游闭包里），
    切掉它们闸的指纹口径变了，整册底包全判「上游产物变了」。`from_step` 不在管线里就退回 `ups`。"""
    order = list(pipeline.steps)
    keep = set(ups) | (set(order[:order.index(from_step)]) if from_step in order else set())
    return [s for s in order if s in keep]


def _pack_pages(root: Path, book_id: str, steps: list[str]) -> list[int]:
    """底包里这些步产物有的页（按 manifest 键 `pNNNN`）。"""
    import re
    from .products.store import ProductStore
    st = ProductStore(root)
    pages: set[int] = set()
    for sid in steps:
        for k in st.manifest(book_id, sid)._load():
            m = re.match(r"^p(\d{4})$", k)
            if m:
                pages.add(int(m.group(1)))
    return sorted(pages)


def predicted_sizes(ctx, page: int) -> dict[int, tuple[int, int]]:
    """本单 cv 对第 `page` 页现算的各列列图尺寸 `{列: (宽, 高)}`：窗口走 `column_warp` 自己的计算，尺寸走
    `ColumnMapper`（与 `warp_column` 输出同尺寸），**不拉直、不去噪、不写缓存**。需要原图与底包的 borders 产物。"""
    from .steps._warpmap import ColumnMapper
    from .steps.column_warp import ColumnWarpStep
    step = ColumnWarpStep()
    p = ctx.params_for(step)
    gate = ctx.product("border_detect_gate_manifest", page)
    if getattr(gate, "page_type_policy", None) == "skip":
        return {}      # 同 `ColumnWarpStep.run_page`：闸 1 判这页无正文栏格，产物就是空列表；不跳就把现算的列全当「多出来的」（CV0 01-01，全上古 001 八页误拦）
    _gray, _borders, wins = step._windows(ctx, page)
    out: dict[int, tuple[int, int]] = {}
    for w in wins:
        m = ColumnMapper(int(_gray.shape[1]), w.left, w.right, w.top_y, w.bottom_y, ruled=bool(p.ruled_warp))
        out[int(w.col)] = (int(m.out_w), int(m.out_h))
    return out


def stale_upstream(book_id: str, base_root: str | Path, from_step: str, pages: list[int] | None = None, *,
                   check_size: bool = True, pipeline_id: str | None = None, size_tol: int = SIZE_TOL,
                   code_ok: bool = False, log: Callable[[str], None] | None = None) -> dict:
    """只读：以 `base_root`（底包解开的产物根，含 `<册>/<步>/pNNNN.json`）铺底、从 `from_step` 起跑，
    本机现行 cv／册配置下，哪些**上游**步骤、页已过期。

    参数：
      book_id    册号（工作区里要有该册配置；调用前设好 `GUJI_WORKSPACE`／`-w` 同 cv CLI）。
      base_root  底包产物根（`guji products pack fetch … --to <根>` 的目录）。
      from_step  本单起跑的步（如 `char_decide`）。只看它的上游，不看它自己及下游。
      pages      要查的页；缺省＝底包里上游产物有的全部页。
      check_size 是否做尺寸核（缺省做；要原图，慢一些，每页现算一次窗口）。
      code_ok    同 `Engine.status(code_ok=)`：只因「代码或版本变了」过期、产物记着正式版 cv_version 的页按新鲜算。

    返回 dict：
      ok                True＝没有任何过期、缺失、尺寸不符。
      stale_pages       有任何问题的页（并集，升序）。
      first_stale_step  拓扑序里最早出问题的步（单子要从它起重跑；没有则 None）。
      steps             {步: {"stale": [页], "missing": [页], "failed": [页], "reasons": {原因: 页数}}}（只列有问题的步；
                        过期沿管线向下传，`reasons` 里「上游过期」的页就是被上游拖的）。
      size_mismatch     {页: [{"col": 列, "product": [宽,高], "now": [宽,高]}]}（指纹相同尺寸不同也在这里）。
      size_unchecked    {页: 原因}（缺原图／缺 borders 等，没法核尺寸）。
      checked           {"steps": [...], "pages": n, "size": bool}。
    """
    from .core.book import load_book
    from .core.engine import Engine, FRESH, STALE, MISSING, FAILED, BLOCKED
    from .core.pipeline import default_pipeline_id, load_pipeline
    from .products.cache import ImageCache
    from .products.store import ProductStore

    book = load_book(book_id)
    pl = load_pipeline(pipeline_id or default_pipeline_id(book), book=book)
    from .core.decide_names import canonical_step
    from_step = canonical_step(from_step)
    ups = upstream_closure(pl, from_step)
    quiet = log or (lambda s: None)
    base_root = Path(base_root)
    store = ProductStore(base_root)
    with tempfile.TemporaryDirectory(prefix="base_check_cache_") as tmp:
        cache = ImageCache(Path(tmp))           # 空缓存、用完即删；status 不读缓存，核尺寸也不渲染
        # 管线切到只含上游步：`Engine._enabled`／`status` 会逐步取参数，下游步（char_decide 等）的参数要读语料包等，
        # 与「上游过期没有」无关，不该因它们缺件拦住预检；上游的上游仍全在切片里，过期传播不受影响
        import dataclasses
        # 切片要含「本步之前的全部步」，不能只含上游闭包：出口闸（border_detect_gate 等）的指纹里有它自己的可选上游
        # （page_survey 等，不在 column_warp 的上游闭包里）；切掉它们闸的指纹口径就变了，整册底包全判「上游产物变了」
        # （12-23 汉书 swap20 包，#31349 等 6 张单被误拦）。下游步（from_step 起）仍排除在外。
        eng = Engine(book, dataclasses.replace(pl, steps=slice_steps(pl, from_step, ups)),
                     store=store, cache=cache, log=quiet)
        if pages is None:
            pages = _pack_pages(base_root, book.id, ups) or book.resolve_pages("dev_set")
        pages = sorted(set(pages))
        st = eng.status(pages=pages, steps=ups, code_ok=code_ok)
        steps_out: dict[str, dict] = {}
        bad_pages: set[int] = set()
        first: str | None = None
        order = {s: i for i, s in enumerate(pl.steps)}
        for sid, row in st["steps"].items():
            if sid not in ups and sid not in {(pl.gate_of(u).id if pl.gate_of(u) else None) for u in ups}:
                continue
            per = row.get("pages") or {}
            lists = {k: sorted(pg for pg, r in per.items() if r["status"] == v)
                     for k, v in (("stale", STALE), ("missing", MISSING), ("failed", FAILED), ("blocked", BLOCKED))}
            if not any(lists.values()):
                continue
            steps_out[sid] = {**{k: v for k, v in lists.items() if v}, "reasons": row.get("stale_reasons") or {}}
            for v in lists.values():
                bad_pages.update(v)
            key = order.get(sid, order.get(next((u for u in ups if (pl.gate_of(u) and pl.gate_of(u).id == sid)), ""), 10 ** 6))
            if first is None or key < order.get(first, 10 ** 6):
                first = sid if sid in order else next((u for u in ups if pl.gate_of(u) and pl.gate_of(u).id == sid), sid)
        size_bad: dict[int, list[dict]] = {}
        size_unchecked: dict[int, str] = {}
        if check_size and "column_warp" in ups:
            from .products.kinds.columns import PageWindows  # noqa: F401  (产物读口类型)
            for pg in pages:
                if not store.exists(book.id, "column_warp", f"p{pg:04d}"):
                    continue                      # 没产物：上面已按 missing 报
                try:
                    now = predicted_sizes(eng.ctx, pg)
                except Exception as ex:           # noqa: BLE001  缺原图／缺 borders：核不了，说明白
                    size_unchecked[pg] = f"{type(ex).__name__}: {str(ex)[:100]}"
                    continue
                try:
                    wins = eng.ctx.product("column_windows", pg)
                except Exception as ex:           # noqa: BLE001
                    size_unchecked[pg] = f"读 column_windows 失败 {type(ex).__name__}"
                    continue
                diffs = []
                for rec in wins.columns:
                    want = tuple(int(v) for v in rec.warped_size) if rec.warped_size else None
                    if want is None or getattr(rec, "free_map", None):
                        continue
                    got = now.get(int(rec.col))
                    if got is None:
                        diffs.append({"col": int(rec.col), "product": list(want), "now": None})
                    elif abs(got[0] - want[0]) > size_tol or abs(got[1] - want[1]) > size_tol:
                        diffs.append({"col": int(rec.col), "product": list(want), "now": list(got)})
                extra = sorted(set(now) - {int(r.col) for r in wins.columns})
                diffs += [{"col": c, "product": None, "now": list(now[c])} for c in extra]
                if diffs:
                    size_bad[pg] = diffs
                    bad_pages.add(pg)
            if size_bad and (first is None or order["column_warp"] < order.get(first, 10 ** 6)):
                first = "column_warp"
    return {
        "ok": not bad_pages,
        "stale_pages": sorted(bad_pages),
        "first_stale_step": first,
        "steps": steps_out,
        "size_mismatch": size_bad,
        "size_unchecked": size_unchecked,
        "checked": {"steps": ups, "pages": len(pages), "size": bool(check_size)},
        "from_step": from_step,
        "book": book.id,
    }
