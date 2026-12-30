"""表格格内读序和注：认出字以后再定一次（缺省关，不在任何缺省管线里；2026-12-29）。

切字那一步（`table_chars`）只看框的位置定读序。上下两排字数一样、左右又对得齐的格，横着读还是竖着读看不出来。这一步拿识字的结果，
看哪种读法连得成话（`impl/table/read_order`）；注从哪里起也重新认：「集解」「索隱」「師古曰」这类起头以后是注，没有起头字的格
都是正文（切字时照字的大小分，两边小字中间大年数的格常错）。**只记要改的格**，写进 `table_order`；`table_layout`、`char_index` 和字位号都不动，
写书文、取上下文的地方照它重排。

字取收尾的第一候选（`glyph_final`，没有就 `glyph_analyzer`），再没有取 `glyph_match` 的第一候选。`enabled=false`（缺省）→ 产出空表。

写了 `reader`（小字形库）时，每个字再拿原图认一遍，和 `glyph_match` 的候选合分、连前后字一起定（`impl/table/settle`），
读序、分注都用合过的字；结果逐字写进 `table_order.reads`，不改第三、四步的产物，也不判放行。
"""
from __future__ import annotations

from pydantic import BaseModel, model_serializer

from ..core.spec import StepSpec
from ..core.step import RunContext, Step, register_step
from ..core.table_cols import is_table_col, table_col_parts
from ..impl.table import count, read_order, settle
from ..impl.table.cell_layout import Row
from ..products.kinds.table_order import OrderCell, OrderLine, OrderRead, PageTableOrder

PAIRS = "table_read_order_v1"
UNKNOWN = "□"


class TableOrderParams(BaseModel):
    enabled: bool = False
    """缺省关：关着时每页产出空 `PageTableOrder`，且不进参数 dump。"""
    pairs: str = PAIRS
    """连写计数的模型名（`impl/table/read_order`）。步没开时不进参数 dump。"""
    bare_notes: bool = False
    """这一册的注没有「師古曰」一类的起头（漢書 11 冊古今人表）：没有起头字的格照切字时分的，不一律当正文。"""

    reader: str = ""
    """小字形库名（`impl/table/reader`，同 `table_chars.reader`）：写了就每个字再认一遍、和 `glyph_match` 合起来定。空＝不认。空的不进参数 dump。"""

    @model_serializer(mode="wrap")
    def _drop_default(self, handler):
        d = handler(self)
        if isinstance(d, dict) and not self.reader:
            d.pop("reader", None)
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
        id="table_order", title="表格格内读序（认出字以后重定）", version="1.2", unit="page",
        consumes=("char_index", "table_layout", "raw_page"), optional_consumes=("glyph_match", "glyph_analyzer", "glyph_final"),
        produces=("table_order",), params=TableOrderParams,
        code_deps=("open_guji_cv.impl.table.read_order", "open_guji_cv.impl.table.cell_layout", "open_guji_cv.impl.table.settle",
                   "open_guji_cv.impl.table.reader", "open_guji_cv.impl.table.count", "open_guji_cv.impl.free.free_blocks", "open_guji_cv.core.table_cols",
                   "open_guji_cv.impl.table.pinned", "open_guji_cv.feedback.table_pins"),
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
        two = _again(ctx, page, chars, p.reader) if p.reader else {}   # type: ignore[attr-defined]
        said |= {i: settle.form(max(m, key=m.get), a, b) for i, (a, b, m) in two.items() if m}
        seqs: dict[tuple[int, int, int], list[str]] = {}         # 各格字位号，照读序
        pins = _pin_chars(ctx, page, lay)
        pinned: list[OrderRead] = []
        for t in lay.tables:
            for cell in t.cells:
                got = chars.get((t.tab, *cell.at))
                if (t.tab, *cell.at) in pins:                      # 人裁钉住的格：读序、注、字全听钉的，不再重定
                    new, reads1 = _pinned_cell(ctx.book.id, page, t.tab, cell, pins[(t.tab, *cell.at)])
                    out += new
                    pinned += reads1
                    continue
                if got and t.em:
                    new = _cell(t.tab, cell, got, said, t.em, pairs, p.bare_notes)
                    out += new
                    ids = [i for ln in new[0].lines for i in ln.ids] if new else [r.id for ln in cell.lines for r in got.get(ln.line, [])]
                    seqs[(t.tab, *cell.at)] = [i for i in ids if i in two]
        reads = _reads(seqs, two, pairs)
        return {"table_order": PageTableOrder(page=page, cells=out, reads=reads + pinned)}


def _pin_chars(ctx: RunContext, page: int, lay) -> dict[tuple[int, int, int], object]:
    """本页表格里被钉住的格（`table_layout` 里带 `pin`）→ 钉。事件号对不上的（钉改了、本步还没重跑切字）不算。"""
    want = {(t.tab, *c.at): c.pin for t in lay.tables for c in t.cells if getattr(c, "pin", None)}
    if not want:
        return {}
    from ..feedback.table_pins import load_pins
    got = load_pins(ctx.book.id, page)
    hit = {}
    for key, ev in want.items():
        p = got.get(key)
        if p and p.event == ev:
            hit[key] = p
    if len(hit) < len(want):
        raise ValueError(f"table_order p{page}：{len(want) - len(hit)} 格的钉与切字时不是同一条，先重跑 table_chars")
    return hit


def _pinned_cell(book: str, page: int, tab: int, cell, pin) -> tuple[list[OrderCell], list[OrderRead]]:
    """钉住的格：读序就是钉里字的次序，字就是钉里的字（gap 记 9、两路一致）。"""
    from ..core.table_cols import table_col_id
    lines, reads = [], []
    for i, ln in enumerate(pin.lines, 1):
        got = ln.get("chars") or []
        if not got:
            continue
        ids = [f"{book}:{page}:{table_col_id(tab, *cell.at, i)}:{k}" for k in range(1, len(got) + 1)]
        kind = ln.get("kind")
        note = 1 if kind == "note" else next((k for k, c in enumerate(got, 1) if len(c) > 2 and c[2] == "note"), None)
        lines.append(OrderLine(ids=ids, dir="h" if ln.get("dir") == "h" else None, note=note))
        reads += [OrderRead(id=j, char=c[0], gap=9.0, same=True, pin=True) for j, c in zip(ids, got, strict=True)]
    return [OrderCell(tab=tab, at=list(cell.at), gain=0.0, lines=lines)], reads


Two = dict[str, tuple[list, list, dict[str, float]]]        # 字位号 → 3a 的候选、小字形库的候选、合分


def _again(ctx: RunContext, page: int, chars: dict, name: str) -> Two:
    """本页表格每个字拿原图再认一遍，和 3a 的候选合分。"""
    from ..impl.free.free_blocks import ink_mask
    from ..impl.table import reader
    recs = [r for lines in chars.values() for rs in lines.values() for r in rs]
    gray = ctx.raw_page(page)
    ink = ink_mask(gray if gray.ndim == 2 else gray.mean(axis=2).astype("uint8")) > 0
    W = ink.shape[1]
    boxes = [(max(0, int(W - r.bbox_page[2])), max(0, int(r.bbox_page[1])), int(W - r.bbox_page[0]), int(r.bbox_page[3])) for r in recs]
    m = _opt(ctx, "glyph_match", page)
    first = {r.id: [(c, float(s)) for c, s in r.candidates] for c in (m.columns if m else []) for r in c.chars}
    out: Two = {}
    for r, b in zip(recs, reader.read(name, [(ink, b) for b in boxes], raw=True), strict=True):
        a = first.get(r.id, [])
        out[r.id] = a, b, settle.merge(a, b) if a or b else {}
    return out


def _say(cs: list[str], v: tuple[int, bool] | None) -> None:
    if v:
        w = count.spell(*v)
        cs[:len(w)] = w


def _reads(seqs: dict[tuple[int, int, int], list[str]], two: Two, pairs) -> list[OrderRead]:
    """各格的字照读序连起来定；打头的年数、月数再照左右邻格数一遍（`count`）。"""
    marks = {at: [settle.firm(two[i][2], settle.agreed(*two[i][:2])) for i in ids] for at, ids in seqs.items()}
    first = {at: settle.settle(m, pairs) for at, m in marks.items()}
    raw = {at: list(cs) for at, cs in first.items()}
    for at, cs in first.items():
        _say(cs, count.spoken([two[i][2] for i in seqs[at]], cs))                    # 念不通的数（「三一二月」），先换成念得通的
    said = {at: count.parse(cs) for at, cs in first.items()}
    out = []
    for (at, ids), want in zip(seqs.items(), count.expect(list(seqs), [s and s[:2] for s in said.values()]), strict=True):
        cs = first[at]
        if cs != raw[at]:
            _say(cs := list(raw[at]), count.spoken([two[i][2] for i in ids], raw[at], want))
        elif want and (said[at] or (0, 0))[:2] != want[0]:
            for w in want:                                                          # 邻格说的数，挑换得成的
                new = settle.settle(count.nudge(marks[at], w), pairs)
                if (got := count.parse(new)) and got[:2] == w:
                    cs = new
                    break
        for i, c in zip(ids, cs, strict=True):
            a, b, m = two[i]
            if not c:
                continue
            rest = [s for k, s in m.items() if k != c]
            out.append(OrderRead(id=i, char=settle.form(c, a, b), gap=round(m[c] - max(rest), 3) if rest else 9.0,
                                 same=settle.agreed(a, b) == c))
    return out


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
