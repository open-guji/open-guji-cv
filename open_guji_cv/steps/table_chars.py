"""表格页适配器 Step（缺省关，不在任何缺省管线里）：`table_grid` → 表的行列、单元格、格内短行和空行 `table_layout`、合成列字框 `table_char_index` 与字块 `table_char_patch`。

设计：doc/formats/table_cells.md 第 5、5a 节；算法在 `impl/table/table_chars.py`（只读 border_detect_gate 产物里的
`table_grid`——该开关 `border_detect_gate.table_grid` 开着且页被 `page_kinds.table` 点名才有）。
不写 `char_index`／`char_patch`（那是 cell_shrink 的产物），下游经 `RunContext` 读口合并，见 `core/step.py`。
`enabled=false`（缺省）或本页没有 table_grid → 产出空 `PageChars`（读口忽略空表）和空 `table_layout`，不产字块。
清边：不做（清边误删横画未修好）。
"""
from __future__ import annotations

import dataclasses
import logging

import numpy as np
from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..impl.table.grid import export
from ..impl.table.layout import layout_of
from ..impl.table.page_rows import common_shapes, same_shape, shapes
from ..impl.table.table_chars import table_page_chars
from ..impl.table.table_cut import TableCutParams
from ..products.kinds.chars import PageChars
from ..products.kinds.table_layout import PageTableLayout


_log = logging.getLogger(__name__)
JUDGE = "table_one_char_v2"
READER = "table_reader_v1"


class TableCharsParams(BaseModel):
    enabled: bool = False
    """缺省关：关着时每页产出空 `PageChars`、不写字块，且不进参数 dump。"""
    judge: str = JUDGE
    """切字用的判官模型名（`impl/table/one_char`）；空＝不用判官，先定短行再切字的旧法。步没开时不进参数 dump。"""
    reader: str = READER
    """小字形库名（`impl/table/reader`）：切完认一遍，认不出的换切点再认；空＝不认。只跟着 `judge` 用。步没开时不进参数 dump。"""
    borrow: int = 8
    """整页是表的页，拿前后各这么多页的横线位置来对本页的（`impl/table/page_rows._as_like`）：同一张表各页栏高一样，本页的线印得太淡、漏了的照邻页补。
    0＝不借。邻页还没过 `border_detect_gate` 的当没有；点了 `table_grid_cross_band_pages` 的列式表不要开；邻页不进本页的过期判断（同 `align_ref.anchor_neighbor`）。步没开时不进参数 dump。"""

    pins: bool = True
    """认人裁钉（`feedback/table_pins`）：有钉的格切分和字照钉，没钉的格照算法。关＝全部格照算法（量算法本身的分时用）。钉是裁决内容，不进产物指纹，靠重跑本步生效。缺省开、不进参数 dump。"""

    @model_serializer(mode="wrap")
    def _drop_default(self, handler):
        d = handler(self)
        if isinstance(d, dict) and self.pins:
            d.pop("pins", None)
        if isinstance(d, dict) and not self.enabled:
            d.pop("pins", None)
            d.pop("enabled", None)
            d.pop("judge", None)
            d.pop("reader", None)
            d.pop("borrow", None)
        return d


@register_step
class TableCharsStep(Step):
    spec = StepSpec(
        id="table_chars", title="表格页字框适配（合成列）", version="1.9", unit="page",
        consumes=("raw_page", "border_detect_gate_manifest"), produces=("table_char_index", "table_layout", "table_char_patch"),
        params=TableCharsParams,
        code_deps=("open_guji_cv.impl.table.table_chars", "open_guji_cv.impl.table.table_cut",
                   "open_guji_cv.impl.table.grid", "open_guji_cv.impl.table.page_rows",
                   "open_guji_cv.impl.table.layout", "open_guji_cv.impl.table.lanes", "open_guji_cv.impl.seg_block",
                   "open_guji_cv.impl.table.cell_layout", "open_guji_cv.impl.table.one_char",
                   "open_guji_cv.impl.table.reader", "open_guji_cv.impl.table.count", "open_guji_cv.impl.table.read_order",
                   "open_guji_cv.impl.free.free_blocks", "open_guji_cv.impl.table.pinned", "open_guji_cv.feedback.table_pins",
                   "open_guji_cv.clustering.ids", "open_guji_cv.core.table_cols"),
    )

    def _grid(self, ctx: RunContext, page: int) -> dict | None:
        if not ctx.params_for(self).enabled:   # type: ignore[attr-defined]
            return None
        m = ctx.product("border_detect_gate_manifest", page)
        grid = getattr(m, "table_grid", None)
        whole = grid and m.page_type == "table"            # 半文半表页的线不借
        return (self._borrowed(ctx, page, grid) if whole else None) or grid

    def _borrowed(self, ctx: RunContext, page: int, grid: dict) -> dict | None:
        """邻页共有的样子和本页的不一样，照它重定一遍本页的线；不用借、借不到都是 None。"""
        r = ctx.params_for(self).borrow   # type: ignore[attr-defined]
        if not r:
            return None
        near = []
        for q in (*range(max(1, page - r), page), *range(page + 1, page + r + 1)):
            try:
                near.append(shapes(getattr(ctx.product("border_detect_gate_manifest", q), "table_grid", None)))
            except FileNotFoundError:
                continue
        like = common_shapes(near)
        own = shapes(grid)
        tabs = {s.get("tab") for s in grid["strips"] if s["kind"] == "table"}
        if not like or own and len(own) == len(tabs) and all(any(same_shape(a, b) for b in like) for a in own):
            return None
        got = export(_gray(ctx.raw_page(page)), declared=True, like=like)
        return None if got.get("error") else got

    def _cut(self, ctx: RunContext) -> TableCutParams:
        p = ctx.params_for(self)
        return TableCutParams(judge=p.judge, reader=p.reader if p.judge else "")   # type: ignore[attr-defined]

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        grid = self._grid(ctx, page)
        res = None if not grid else table_page_chars(ctx.book.id, page, _gray(ctx.raw_page(page)), grid, self._cut(ctx), pins=self._pins(ctx, page))
        if res is None:
            return {"table_char_index": PageChars(page=page, columns=[]), "table_layout": PageTableLayout(page=page)}
        pc, patches, cut = res
        for u in cut.unbound:
            _log.warning("table_chars p%d：表格钉没绑上现格（%s，格 %s，事件 %s），这格照算法结果、旧钉不采信", page, u["why"], u["at"], u["event"])
        pc = pc.model_copy(update={"table_src": self._src(ctx, page)})
        for key, img in patches.items():
            ctx.cache.put(ctx.book.id, "table_char_patch", key, img)
        return {"table_char_index": pc,
                "table_layout": PageTableLayout(page=page, image_size=grid.get("image_size"), tables=layout_of(grid, cut), unbound_pins=cut.unbound)}

    def _pins(self, ctx: RunContext, page: int) -> dict:
        """本页人裁钉住的格；`pins` 关了就是空。"""
        if not ctx.params_for(self).pins:   # type: ignore[attr-defined]
            return {}
        from ..feedback.table_pins import load_pins
        return load_pins(ctx.book.id, page)

    def _src(self, ctx: RunContext, page: int) -> dict:
        """重画所需的三样：原图文件 sha256、代码指纹与版本、参数（步参数＋切格参数）。"""
        import hashlib
        from ..core.engine import code_hash
        try:
            sha = hashlib.sha256(ctx.book.raw_path(page).read_bytes()).hexdigest()
        except OSError:
            sha = None
        return {"img_sha256": sha, "code": code_hash(self, ctx.book), "version": self.spec.version,
                "params": {"step": ctx.params_for(self).model_dump(mode="json"),
                           "cut": dataclasses.asdict(self._cut(ctx))}}

    def render(self, ctx: RunContext, kind_id: str, key: str) -> np.ndarray:
        """缓存丢了就整页重算，取这个键的字块。"""
        from ..core.spec import parse_key
        page = parse_key(key)[0]
        grid = self._grid(ctx, page)
        res = None if not grid else table_page_chars(ctx.book.id, page, _gray(ctx.raw_page(page)), grid, self._cut(ctx), pins=self._pins(ctx, page))
        if res is None or key not in res[1]:
            raise FileNotFoundError(f"表格字块现算不出: {key}")
        return res[1][key]


def _gray(a: np.ndarray) -> np.ndarray:
    return a if a.ndim == 2 else a.mean(axis=2).astype(np.uint8)
