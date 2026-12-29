"""表格格内读序和注：认出字以后再定一次（缺省关，不在任何缺省管线里；2026-12-29）。

切字那一步（`table_chars`）只看框的位置定读序。上下两排字数一样、左右又对得齐的格，横着读还是竖着读看不出来。这一步拿识字的结果，
看哪种读法连得成话（`impl/table/read_order`）；注从哪里起也重新认：「集解」「索隱」「師古曰」这类起头以后是注，没有起头字的格
都是正文（切字时照字的大小分，两边小字中间大年数的格常错）。**只记要改的格**，写进 `table_order`；`table_layout`、`char_index` 和字位号都不动，
写书文、取上下文的地方照它重排。

字取收尾的第一候选（`glyph_final`，没有就 `glyph_analyzer`），再没有取 `glyph_match` 的第一候选。`enabled=false`（缺省）→ 产出空表。
"""
from __future__ import annotations

from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..core.table_cols import is_table_col, table_col_parts
from ..impl.table import read_order
from ..impl.table.cell_layout import Row
from ..products.kinds.table_order import OrderCell, OrderLine, PageTableOrder

PAIRS = "table_read_order_v1"
UNKNOWN = "□"


class TableOrderParams(BaseModel):
    enabled: bool = False
    """缺省关：关着时每页产出空 `PageTableOrder`，且不进参数 dump。"""
    pairs: str = PAIRS
    """连写计数的模型名（`impl/table/read_order`）。步没开时不进参数 dump。"""
    bare_notes: bool = False
    """这一册的注没有「師古曰」一类的起头（漢書 11 冊古今人表）：没有起头字的格照切字时分的，不一律当正文。"""

    @model_serializer(mode="wrap")
    def _drop_default(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not self.enabled:
            d.pop("enabled", None)
            d.pop("pairs", None)
        if isinstance(d, dict) and not self.bare_notes:
            d.pop("bare_notes", None)
        return d


def _opt(ctx: RunContext, kind: str, page: int):
    try:
        return ctx.product(kind, page)
    except Exception:  # noqa: BLE001 —— 可选上游没跑就当没有
        return None


def _said(ctx: RunContext, page: int) -> dict[str, str]:
    """字位号 → 认出来的字。"""
    out: dict[str, str] = {}
    m = _opt(ctx, "glyph_match", page)
    for c in m.columns if m else []:
        for r in c.chars:
            if r.char or r.candidates:
                out[r.id] = r.char or r.candidates[0][0]
    f = _opt(ctx, "glyph_final", page) or _opt(ctx, "glyph_analyzer", page)
    for c in f.columns if f else []:
        for r in c.chars:
            if r.cands:
                out[r.id] = r.cands[0].char
    return out


@register_step
class TableOrderStep(Step):
    spec = StepSpec(
        id="table_order", title="表格格内读序（认出字以后重定）", version="1.0", unit="page",
        consumes=("char_index", "table_layout"), optional_consumes=("glyph_match", "glyph_analyzer", "glyph_final"),
        produces=("table_order",), params=TableOrderParams,
        code_deps=("open_guji_cv.impl.table.read_order", "open_guji_cv.impl.table.cell_layout", "open_guji_cv.core.table_cols"),
    )

    def run_page(self, ctx: RunContext, page: int) -> dict[str, BaseModel]:
        p = ctx.params_for(self)
        lay = ctx.product("table_layout", page) if p.enabled else None   # type: ignore[attr-defined]
        if lay is None or not lay.tables:
            return {"table_order": PageTableOrder(page=page)}
        said = _said(ctx, page)
        if not said:
            raise ValueError(f"table_order p{page}：没有识字产物（glyph_match／glyph_analyzer／glyph_final），先跑第三步")
        chars: dict[tuple[int, int, int], dict[int, list]] = {}
        for col in ctx.product("char_index", page).columns:
            if is_table_col(col.col):
                tab, row, tier, line = table_col_parts(col.col)
                chars.setdefault((tab, row, tier), {})[line] = col.chars
        pairs, out = read_order.load(p.pairs), []   # type: ignore[attr-defined]
        for t in lay.tables:
            for cell in t.cells:
                got = chars.get((t.tab, *cell.at))
                if got and t.em:
                    out += _cell(t.tab, cell, got, said, t.em, pairs, p.bare_notes)
        return {"table_order": PageTableOrder(page=page, cells=out)}


def _cell(tab: int, cell, got: dict[int, list], said: dict[str, str], em: float, pairs, bare: bool = False) -> list[OrderCell]:
    xs = [q[0] for q in cell.quad]
    left = (xs[1] + xs[2]) / 2                       # 左边线（右上原点，x 往左增）；换成从左线量起、x 往右增
    width = left - (xs[0] + xs[3]) / 2
    rid, rows, small = {}, [], {}                      # small：切字时当成注的字
    for ln in cell.lines:
        if not ln.n:
            continue
        boxes = []
        first = {"note": 0, "mixed": (ln.note_from or 1) - 1}.get(ln.kind, ln.n)
        for k, r in enumerate(got.get(ln.line, [])):
            x0, y0, x1, y1 = r.bbox_page
            b = (int(round(left - x1)), int(round(y0)), int(round(left - x0)), int(round(y1)))
            rid[b] = r.id
            small[b] = k >= first
            boxes.append(b)
        if boxes:
            rows.append(Row(boxes, ln.dir or "v", ln.seg == 2))
    words = {b: said.get(i, UNKNOWN) for b, i in rid.items()}
    new, gain = read_order.reorder(rows, words, width, em, pairs)
    new = read_order.labels_first(read_order.names_first(new, words), words)
    note = read_order.notes(new, words)
    if note is None:
        note = small if bare else dict.fromkeys(small, False)
    if new is rows and note == small:
        return []
    return [OrderCell(tab=tab, at=list(cell.at), gain=round(gain, 2), lines=[
        OrderLine(ids=[rid[b] for b in r.boxes], dir="h" if r.dir == "h" else None, seg=2 if r.big else None,
                  note=next((k for k, b in enumerate(r.boxes, 1) if note[b]), None)) for r in new])]
