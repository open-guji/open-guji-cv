# -*- coding: utf-8 -*-
"""Step3 的自动配页（`RowSegmentParams.page_map`）：边跑边生成本册的逐列格位表，不再离线补表。

开着（`strict`／`loose`）时 Step3 开跑前（`RowSegmentStep.prepare`）读全册 Step2 的列窗口与原图，
每页量 9×23 格墨量（`utils/page_align.slot_ink`），和 daizhige 全书半叶对齐（`utils/page_align.align`），
得出本册「页 → 半叶」与格位表，叠上人核过的 `layout_overrides.jsonl`，存进 Step3 产物目录
`products/<册>/row_segment/_page_map.json` 复用；各页 `run_page` 读它当 `layout_prior` 的表。

- **复用**：缓存键 ＝ 全册列窗口产物 sha ＋ daizhige 源文件 ＋ 本册钉页 ＋ 算法版本，都没变就不重算。
- **人工兜底**：`corpus/daizhige/page_pins.jsonl` 一行一页 `{"vol", "page", "dzg": "0001-3561h0" 或 null, "why"}`，
  当硬约束；`layout_overrides.jsonl` 照旧改格。
- **配不准**：得分低（`page_align.LOW_SCORE`）或没配上的页不带先验，照无先验切。`strict` 时整册
  配不上（正文页没配准的超过 max(2, `STRICT_MAX_BAD`)，或有字页平均得分低于 `STRICT_MIN_MEAN`）直接报错拦下；`loose` 只记进报告。
  跨度里漏配的有字半叶（缺扫）只记报告、日志提醒，不拦：vol11 真缺扫 12 个半叶，配页本身是对的。
- **指纹**：Step3 参数里只记 `page_map_fingerprint`（daizhige 源文件＋本册钉页、改格＋算法版本），
  不再是整张中心库表的 sha，别的册加表、改格不牵连本册。配页结果是这些输入与列窗口的确定函数；
  列窗口一变，那页本来就过期。

- **`pins` 档**（2026-10-31，史記文淵閣本）：书已有逐页钉位表（`page_map_pins`，中心库 corpus 下，
  一行 `{"book", "page", "head": "0243-0049 243-12b h1"}`），页与半叶确定对应，不做墨量配页、不读列窗口，
  直接按钉位从 daizhige 源记录出本册格位表（半叶列数取 `PINS_NCOL`=8，`zm` 职名列不写），
  与 `scripts/shiji_dzg_layout.py` 离线表逐行相同。指纹 ＝ daizhige 源文件＋本册钉位行＋算法版本。

- **参照类型**（`page_map_ref`，2026-11-06）：上面说的是缺省的「逐列带格位」（`column_slots`，daizhige）。
  「逐列无格位」（`column_text`：`#@ 半叶头`＋一行一列的逐列文本，只知每列字数，如全唐文 Kanripo）配页比各列字数、
  格位用本页图像量，见 `row_segment_coltext.py`；钉位表一行 `{"book", "page", "head"}`（同 align_ref 的 page_pins），
  `pins` 档只按钉位出表，`strict`／`loose` 档本册已钉的页按钉位、其余自动配。指纹另算（`_coltext_fingerprint`）。

- **参校本属性**（册配置 `reference_profile`，B 块 2026-11-08）：声明为 none／text 的页（`skip_pages`）当成钉成
  null 的页——不进配页、不出表行，strict 的正文页计数也不算它们（整段在册首的无参照页不再被当成没配准拦下）。
  没声明的册这些页表为空，指纹、缓存键、配页结果都与原来逐位相同；声明了就把页表并进指纹与缓存键。

设计与评审：Claude Doc「格位表自动生成方案」（2026-10-25，Sheldon 定：不加步骤、放 Step3 产物、
严格程度做书级设置）。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np

#: 改对齐算法或指纹口径时加一：所有开着 page_map 的册 Step3 判过期、配页重算
ALGO_VERSION = 1
CACHE_NAME = "_page_map.json"
PINS_NAME = "page_pins.jsonl"
OVERRIDES_NAME = "layout_overrides.jsonl"
#: strict：正文页（框里有墨格 ≥ TEXT_MIN_CELLS）没配上或不确定的，超过 max(2, 3%) 就拦
STRICT_MAX_BAD = 0.03
#: strict：配到有字半叶的页平均得分低于这个也拦。殿本配对的册 0.97–0.99；vol11 起点配错到
#: 卷四十五时是 0.93（各页都「配得上」，只是全是满页之间的将就）
STRICT_MIN_MEAN = 0.95
TEXT_MIN_CELLS = 10
#: `pins` 档：史記文淵閣本一个半叶 8 列（daizhige `geom.ncol`），`no` 0–7 前半叶、8–15 后半叶
PINS_NCOL = 8

_HALVES: dict[tuple, tuple] = {}


def _dz_dir() -> Path:
    from ..core.workspace import corpus_path
    return Path(corpus_path("daizhige"))


def _file_sig(paths) -> tuple:
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths if p.exists())


def has_source() -> bool:
    from ..utils.daizhige import source_files
    d = _dz_dir()
    return d.is_dir() and bool(source_files(d))


def _halves():
    """全书半叶、占格矩阵、空/牌记标记、daizhige 内容 sha。进程内按文件签名缓存。"""
    from ..utils.daizhige import NCOL, build_halves, column_layout, source_files
    from ..utils.page_align import occupancy
    dz_dir = _dz_dir()
    files = source_files(dz_dir)
    if not files:
        raise FileNotFoundError(
            f"daizhige corpus not found: no [0-9][0-9][0-9][0-9].jsonl files in {dz_dir}"
        )
    key = _file_sig(files)
    if key not in _HALVES:
        hs = build_halves(files)
        if not hs:
            names = ", ".join(f.name for f in files)
            raise ValueError(
                f"daizhige corpus in {dz_dir} produced no half-leaves (files: {names})"
            )
        O = np.stack([occupancy([(c["no"] % NCOL, lay) for c in h.cols
                                 if (lay := column_layout(c))]) for h in hs])
        empty = ~O.reshape(len(hs), -1).any(axis=1)
        cover = np.array([h.cover for h in hs])
        sha = hashlib.sha256()
        for f in files:
            sha.update(f.read_bytes())
        _HALVES.clear()
        _HALVES[key] = (hs, O, empty, cover, sha.hexdigest()[:16])
    return _HALVES[key]


_SRC_SHA: dict[tuple, str] = {}


def book_source_files(book: str, pins_path: str) -> list[Path]:
    """本册钉位（`pins_path` 里 `book` 的行）的 `head`（`0244-0100 …`）点名的 daizhige 源文件，升序。

    2026-11-12（史記 18–20 册要入 0244.jsonl）：`pins` 档的指纹只看本册用到的源文件，往 `corpus/daizhige/` 加
    别的册用的文件（0243→0244）不牵连已有册。本册没有钉位行（或没有点名）时给空表，调用方退回全部源文件。"""
    from ..utils.daizhige import source_files
    try:
        lines = _pin_lines(pins_path, book)
    except (OSError, ValueError):
        return []
    ids = {str(r["head"]).split("-", 1)[0] for r in lines if r.get("head")}
    return [f for f in source_files(_dz_dir()) if f.stem in ids]


def _halves_sha(files=None) -> str:
    """daizhige 源文件内容 sha（`pins` 档用，不建半叶占格矩阵）。`files` 缺省＝全部源文件。"""
    from ..utils.daizhige import source_files
    files = list(files) if files else source_files(_dz_dir())
    key = _file_sig(files)
    if key not in _SRC_SHA:
        sha = hashlib.sha256()
        for f in files:
            sha.update(f.read_bytes())
        _SRC_SHA.clear()
        _SRC_SHA[key] = sha.hexdigest()[:16]
    return _SRC_SHA[key]


def shifted_pin_rows(recs: dict, rid: str, side: int, k: int, book: str, page: int, ncol: int = PINS_NCOL,
                     include_detail: bool = False) -> list[dict]:
    """钉位 `row_offset=k`（2026-12-17，汉书23 p5/p6/p7）≠0 时这一页的格位表行：本页第 j+1 列对
    daizhige 源「半叶头后第 j+k 列」，源记录按文件次序首尾相接（`recs` 是 id→记录、保持文件次序），
    可跨到邻半叶／邻记录；那一位没有列（封面、挪出范围）就不出行。职名列（`zm`）不写，同 `build_from_pins`。
    每行 `dzg` 记这一列**自己**所在的半叶。`include_detail=True` 时改用 `column_layout_detail` 附无损侧别与字数。"""
    ids = list(recs)
    if rid not in ids:
        return []
    width = 2 * ncol
    at = {}
    for i, rr in enumerate(ids):
        cols = recs[rr].get("cols")
        for c in cols if isinstance(cols, list) else []:
            at[i * width + c["no"]] = (rr, c)
    base = ids.index(rid) * width + side * ncol
    rows = []
    for j in range(ncol):
        hit = at.get(base + j + k)
        if hit is None or hit[1].get("zm"):
            continue
        from ..utils.daizhige import column_layout, column_layout_detail
        lay = column_layout_detail(hit[1]) if include_detail else column_layout(hit[1])
        if lay:
            rows.append({"vol": book, "page": page, "col": j + 1,
                         "dzg": f"{hit[0]}h{hit[1]['no'] // ncol}", **lay})
    return rows


_RECS_MEMO: dict[tuple, dict] = {}


def _dz_records() -> dict:
    """daizhige 源的 id→记录（文件次序），按文件名、大小、时间记一份。"""
    from ..utils.daizhige import load_records, source_files
    files = source_files(_dz_dir())
    key = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files)
    if key not in _RECS_MEMO:
        recs = {r["id"]: r for f in files for r in load_records(f)}
        _RECS_MEMO.clear()
        _RECS_MEMO[key] = recs
    return _RECS_MEMO[key]


def page_shifts(book: str, page: int, layout: dict, pins_path: str = "", include_detail: bool = False):
    """这一页现在挪了几列、以及挪 k 列时的格位表行：`(k, 函数 k→{列: 行})`（`seg/col_shift` 看图核用）。

    `pins` 档从钉位取半叶头与 `row_offset`；别的档看表行的 `dzg`。表行被人改过（`page_map_overrides`）、
    出自好几个半叶、或与重新算的不一样的页给 None——不是原样配出来的，不去动它。"""
    from ..utils.daizhige import LAYOUT_FIELDS, NCOL
    ncol = PINS_NCOL if pins_path else NCOL
    cur = {c: r for (pg, c), r in layout.items() if pg == page}
    if not cur or not has_source():
        return None
    if pins_path:
        pin = next((r for r in reversed(_pin_lines(pins_path, book)) if r["page"] == page), None)
        if pin is None or not pin.get("head"):
            return None
        rid, _leaf, side = pin["head"].split()
        side, k0 = int(side[1:]), pin.get("row_offset", 0)
        k0 = k0 if isinstance(k0, int) and not isinstance(k0, bool) else 0
    else:
        heads = {str(r.get("dzg") or "") for r in cur.values()}
        m = re.fullmatch(r"(.+)h(\d+)", next(iter(heads))) if len(heads) == 1 else None
        if m is None:
            return None
        rid, side, k0 = m[1], int(m[2]), 0
    recs = _dz_records()

    def at(k: int) -> dict[int, dict]:
        return {r["col"]: r for r in shifted_pin_rows(recs, rid, side, k, book, page, ncol, include_detail=include_detail)}
    base = at(k0)
    if base.keys() != cur.keys() or any(base[c].get(f) != cur[c].get(f) for c in cur for f in LAYOUT_FIELDS):
        return None
    return k0, at


def build_from_pins(book: str, pins_path: str, include_detail: bool = False) -> list[dict]:
    """`pins` 档：按钉位直接出本册格位表行（格式同 `layout_slots.jsonl`，与 `scripts/shiji_dzg_layout.py` 逐行相同）。
    钉位行可带整数 `row_offset`（缺省 0）：见 `shifted_pin_rows`。`include_detail=True` 时附 `half_a`/`half_b`/`runs_spec`。"""
    from ..utils.daizhige import (
        column_layout,
        column_layout_detail,
        load_records,
        source_files,
    )
    recs = {}
    for f in source_files(_dz_dir()):
        for r in load_records(f):
            recs[r["id"]] = r
    rows = []
    for pin in _pin_lines(pins_path, book):
        rid, _leaf, side = pin["head"].split()
        side = int(side[1:])
        k = pin.get("row_offset", 0)
        if isinstance(k, int) and not isinstance(k, bool) and k:
            rows.extend(shifted_pin_rows(recs, rid, side, k, book, pin["page"], include_detail=include_detail))
            continue
        rec = recs.get(rid)
        if rec is None or not isinstance(rec.get("cols"), list):
            continue
        for c in rec["cols"]:
            if c["no"] // PINS_NCOL != side or c.get("zm"):
                continue
            lay = column_layout_detail(c) if include_detail else column_layout(c)
            if lay:
                rows.append({"vol": book, "page": pin["page"], "col": c["no"] % PINS_NCOL + 1,
                             "dzg": f"{rid}h{side}", **lay})
    return rows


def build_from_pins_detail(book: str, pins_path: str) -> list[dict]:
    """`pins` 档（带无损 `half_a`/`half_b`/`runs_spec` 细节）。"""
    return build_from_pins(book, pins_path, include_detail=True)


def _book_lines(name: str, book: str) -> list[dict]:
    names = {book}      # 表的册名只认本册名（GUJI-789，旧名已在表里改成新名）
    p = _dz_dir() / name
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r.get("vol") in names:
                out.append(r)
    return out


def _pin_lines(pins_path: str, book: str) -> list[dict]:
    """`pins` 档的本册钉位行（`{"book", "page", "head"}`），按文件顺序。"""
    names = {book}      # 表的册名只认本册名（GUJI-789，旧名已在表里改成新名）
    from ..core.workspace import corpus_path
    p = Path(corpus_path(pins_path))
    if not p.exists():
        raise FileNotFoundError(f"page_map: pins 的钉位表不存在：{p}")
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r.get("book") in names:
                out.append(r)
    return out


def skip_pages(book, pages=None) -> list[int]:
    """册配置 `reference_profile` 声明为 none／text（没有逐列参照）的页，升序；没声明的册给空表。"""
    from ..core.ref_profile import ref_none_pages, ref_text_pages
    return sorted({*ref_none_pages(book, pages), *ref_text_pages(book, pages)})


def _with_skip(fp: str, skip) -> str:
    if not skip or not fp:
        return fp
    return hashlib.sha256(f"{fp}|skip:{json.dumps(sorted(skip))}".encode()).hexdigest()[:16]


def fingerprint(book: str, pins_path: str = "", ref: dict | None = None, skip=()) -> str:
    """Step3 参数指纹里代表「格位表」的那一项（见模块头）。`pins_path` 非空 ＝ `pins` 档。
    `ref`（`_ref_of` 给的参照类型）是 `column_text` 时按逐列无格位算。`skip`（`skip_pages`）非空才并进来。"""
    return _with_skip(_fingerprint(book, pins_path, ref), skip)


def _fingerprint(book: str, pins_path: str = "", ref: dict | None = None) -> str:
    if ref and ref.get("kind") == "column_text":
        return _coltext_fingerprint(book, pins_path, ref)
    if not has_source():
        return ""
    if pins_path:
        sha = hashlib.sha256()
        sha.update(f"pins-v{ALGO_VERSION}|{_halves_sha(book_source_files(book, pins_path))}|".encode())
        sha.update(json.dumps(_pin_lines(pins_path, book), ensure_ascii=False, sort_keys=True).encode())
        return sha.hexdigest()[:16]
    sha = hashlib.sha256()
    sha.update(f"v{ALGO_VERSION}|{_halves()[4]}|".encode())
    for name in (PINS_NAME, OVERRIDES_NAME):
        sha.update(json.dumps(_book_lines(name, book), ensure_ascii=False, sort_keys=True).encode())
    return sha.hexdigest()[:16]


def _page_columns(win, width: int) -> list[tuple[float, float, float, float]]:
    """列窗口（规范空间：右上原点，x 向左）→ 图像坐标每列 (x_left, x_right, 版框上, 版框下)，从右到左。"""
    out = []
    for c in sorted(win.columns, key=lambda c: c.col):
        ym = (c.border_top_y + c.border_bottom_y) / 2
        xl = width - c.left_line.to_vline().x_at(ym)
        xr = width - c.right_line.to_vline().x_at(ym)
        out.append((min(xl, xr), max(xl, xr), c.border_top_y, c.border_bottom_y))
    return out


def _cache_path(ctx) -> Path:
    return ctx.store.step_dir(ctx.book.id, "row_segment") / CACHE_NAME


def _inputs(ctx, skip=()) -> tuple[str, list[int], str]:
    """（列窗口产物所在步，本册有列窗口的页，缓存键）。"""
    from ..core.spec import page_key
    sid = ctx.producer("column_windows").spec.id
    keys = ctx.store.keys(ctx.book.id, sid)
    pages = sorted(int(k[1:]) for k in keys)
    sha = hashlib.sha256()
    sha.update(fingerprint(ctx.book.id, skip=skip).encode())
    for p in pages:
        sha.update(f"{p}:{ctx.store.sha(ctx.book.id, sid, page_key(p))}|".encode())
    return sid, pages, sha.hexdigest()[:16]


def ensure(ctx, strategy: str, pins_path: str = "", ref: dict | None = None) -> dict:
    """本册配页结果（缓存里有且输入没变就直接读）。`strict` 时整册配不上抛 ValueError。"""
    skip = skip_pages(ctx.book)
    if ref and ref.get("kind") == "column_text":
        return _ensure_coltext(ctx, strategy, pins_path, ref, skip)
    if strategy == "pins":
        return _ensure_pins(ctx, pins_path, skip)
    sid, pages, key = _inputs(ctx, skip)
    path = _cache_path(ctx)
    d = None
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            d = None
    if d is not None and d.get("key") == key and "summary" in d:
        _check(d["summary"], strategy, ctx.book.id)
        return d
    d = build(ctx, sid, pages, key, skip)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
    s = d["summary"]
    ctx.log(f"配页 {ctx.book.id}：{s['pages']} 页配上 {s['mapped']}，平均得分 {s['mean_score']}，"
            f"不确定 {len(s['unsure_pages'])}，"
            f"卷 {s['rolls'][:1]}…{s['rolls'][-1:]}，漏配有字半叶 {len(s['missing_halves'])}，"
            f"重复扫描 {s['dup_pages']}（{path}）")
    _check(s, strategy, ctx.book.id)
    return d


def _ensure_pins(ctx, pins_path: str, skip=()) -> dict:
    """`pins` 档：缓存键只看指纹（daizhige＋本册钉位），不读列窗口。本册一行钉位都没有就拦下。"""
    key = fingerprint(ctx.book.id, pins_path, skip=skip)
    path = _cache_path(ctx)
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            d = None
        if d is not None and d.get("key") == key and d.get("how") == "pins":
            return d
    layout = build_from_pins(ctx.book.id, pins_path)
    _check_pin_conflict(ctx.book.id, sorted({r["page"] for r in layout}), skip)
    if not layout:
        raise ValueError(f"{ctx.book.id} 在钉位表 {pins_path} 里没有一行（page_map: pins）：先补本册钉位")
    pages = sorted({r["page"] for r in layout})
    d = {"key": key, "version": ALGO_VERSION, "how": "pins",
         "summary": {"pages_with_layout": len(pages), "columns": len(layout)}, "layout": layout}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
    ctx.log(f"格位表 {ctx.book.id}（按钉位）：{len(pages)} 页 {len(layout)} 列（{path}）")
    return d


def _check_pin_conflict(book: str, pinned, skip) -> None:
    """册配置声明没有逐列参照的页，钉位表里却钉了半叶：两处说法相反，报错不猜。"""
    both = sorted(set(pinned) & set(skip))
    if both:
        raise ValueError(f"{book} 第 {both[0]} 页等 {len(both)} 页：reference_profile 写的是没有逐列参照（none／text），"
                         "钉位表里却钉了半叶。两处只留一处")


def _check(summary: dict, strategy: str, book: str) -> None:
    if strategy != "strict":
        return
    bad, n_text = summary["bad_text_pages"], max(1, summary["text_pages"])
    mean = summary.get("mean_score", 1.0)
    if len(bad) > max(2, STRICT_MAX_BAD * n_text) or mean < STRICT_MIN_MEAN:
        raise ValueError(
            f"{book} 自动配页没配上（page_map: strict）：正文页没配准 {len(bad)}/{n_text}（{bad[:20]}），"
            f"有字页平均得分 {mean:.3f}（要 ≥ {STRICT_MIN_MEAN}）。"
            f"看 Step3 产物目录的 {CACHE_NAME}；配错的页在中心库 "
            f"{'page_map_pins 指的钉位表' if summary.get('ref') == 'column_text' else 'corpus/daizhige/' + PINS_NAME} 钉上，"
            "或书 yaml 改 params.row_segment.page_map: loose（配不准的页不带先验照切）")


def build(ctx, sid: str, pages: list[int], key: str, skip=()) -> dict:
    from ..core.spec import page_key
    from ..utils.daizhige import (
        SHORT_CHARS,
        apply_overrides,
        half_kind,
        half_layout_rows,
    )
    from ..utils.page_align import N_EXTRA, align, binarize, slot_ink
    hs, O, empty, cover, _ = _halves()
    by_key = {h.key: h.idx for h in hs}
    pins = {}
    for r in _book_lines(PINS_NAME, ctx.book.id):
        pins[int(r["page"])] = by_key.get(r["dzg"]) if r.get("dzg") else None
    skip = set(skip)
    _check_pin_conflict(ctx.book.id, [p for p, h in pins.items() if h is not None], skip)
    for p in skip:                       # 没有逐列参照的页：当钉成 null，不配
        if p in set(pages):
            pins[p] = None
    raws, grids, inks = [], [], []
    for p in pages:
        win = ctx.store.read(ctx.book.id, sid, page_key(p), "column_windows")
        gray = ctx.raw_page(p)
        inks.append(float((gray < 128).mean()))
        if win is None or len(win.columns) != O.shape[1]:
            raws.append(None)
            grids.append(None)
            continue
        g = slot_ink(gray, _page_columns(win, gray.shape[1]))
        raws.append(g)
        grids.append(binarize(g))
    res = align(pages, grids, inks, O, empty, cover, pins=pins, raw=raws)
    rows, layout = [], []
    for p in pages:
        mt = res.matches[p]
        row = {"vol": ctx.book.id, "page": p, "half": mt.half, "how": mt.how,
               "score": round(mt.score, 3), "confident": mt.confident}
        if mt.half is not None:
            h = hs[mt.half]
            row.update(dzg=h.key, dzg_page=h.page, roll=h.roll, dzg_kind=half_kind(h), dzg_chars=h.nchars)
            if mt.confident and not h.cover:
                layout.extend(half_layout_rows(h, ctx.book.id, p))
        rows.append(row)
    layout = apply_overrides(layout, _dz_dir() / OVERRIDES_NAME, {ctx.book.id}, as_vol=ctx.book.id)
    used = sorted(mt.half for mt in res.matches.values() if mt.half is not None)
    text = [p for p, g in zip(pages, grids) if g is not None and int(g[:, N_EXTRA:].sum()) >= TEXT_MIN_CELLS
            and p not in skip]
    bad = [p for p in text if res.matches[p].half is None or not res.matches[p].confident]
    missing, rolls = [], []
    if used:
        u = set(used)
        missing = [hs[i].key for i in range(used[0], used[-1] + 1)
                   if i not in u and not hs[i].cover and hs[i].nchars > SHORT_CHARS]
        for i in range(used[0], used[-1] + 1):
            if hs[i].roll and hs[i].roll not in rolls:
                rolls.append(hs[i].roll)
    sc = [mt.score for mt in res.matches.values() if mt.half is not None and not empty[mt.half]]
    summary = {"pages": len(pages), "mapped": len(used), "text_pages": len(text),
               "mean_score": round(float(np.mean(sc)), 4) if sc else 0.0,
               "bad_text_pages": bad, "unsure_pages": [r["page"] for r in rows if r["half"] is not None
                                                       and not r["confident"]],
               "unmapped_pages": [r["page"] for r in rows if r["half"] is None],
               "missing_halves": missing, "dup_pages": res.dups, "rolls": rolls,
               "half_span": [hs[used[0]].key, hs[used[-1]].key] if used else []}
    if skip:
        summary["ref_skip_pages"] = sorted(p for p in skip if p in set(pages))
    return {"key": key, "version": ALGO_VERSION, "summary": summary, "rows": rows, "layout": layout}


_LAYOUT_MEMO: dict[tuple, dict] = {}
_LAYOUT_DETAIL_MEMO: dict[tuple, dict] = {}
_DETAIL_FIELDS = ("half_a", "half_b", "n_char", "n_a", "n_b", "runs_spec")


def layout_for(ctx, strategy: str, pins_path: str = "", ref: dict | None = None,
               include_detail: bool = False) -> dict[tuple[int, int], dict]:
    """本册格位表 {(页, 列): 行}，同 `row_segment.load_layout`。逐页调用：缓存文件在就直接读
    （输入新不新由 `prepare` 起跑前查过一次），不在才现算。`include_detail=True` 时另附无损
    `half_a`/`half_b`/`n_char`/`n_a`/`n_b`/`runs_spec`（独立缓存，不改 `_page_map.json` 与默认返回）。"""
    path = _cache_path(ctx)
    if not path.exists():
        ensure(ctx, strategy, pins_path, ref)
    st = path.stat()
    if not include_detail:
        mk = (str(path), st.st_mtime_ns, st.st_size)
        if mk not in _LAYOUT_MEMO:
            d = json.loads(path.read_text(encoding="utf-8"))
            _LAYOUT_MEMO.clear()
            _LAYOUT_MEMO[mk] = {(int(r["page"]), int(r["col"])): r for r in d["layout"]}
        return _LAYOUT_MEMO[mk]
    if ref and ref.get("kind") == "column_text":
        return layout_for(ctx, strategy, pins_path, ref)
    dmk = (str(path), st.st_mtime_ns, st.st_size, ctx.book.id, strategy, pins_path)
    if dmk not in _LAYOUT_DETAIL_MEMO:
        from ..utils.daizhige import LAYOUT_FIELDS, NCOL, column_layout_detail
        d = json.loads(path.read_text(encoding="utf-8"))
        base = {(int(r["page"]), int(r["col"])): dict(r) for r in d["layout"]}
        if d.get("how") == "pins" and pins_path:
            for dr in build_from_pins(ctx.book.id, pins_path, include_detail=True):
                k = (int(dr["page"]), int(dr["col"]))
                cur = base.get(k)
                if cur is not None and cur.get("dzg") == dr.get("dzg") and all(
                        cur.get(f) == dr.get(f) for f in LAYOUT_FIELDS):
                    cur.update({f: dr[f] for f in _DETAIL_FIELDS if f in dr})
        elif d.get("rows"):
            hs = _halves()[0]
            by_key = {h.key: h for h in hs}
            for k, cur in base.items():
                dzg = cur.get("dzg")
                if not dzg or dzg == "override":
                    continue
                h = by_key.get(dzg)
                if h is None:
                    continue
                col_rec = next((c for c in h.cols if c["no"] % NCOL + 1 == k[1]), None)
                if col_rec is None:
                    continue
                dr = column_layout_detail(col_rec)
                if dr is not None and all(cur.get(f) == dr.get(f) for f in LAYOUT_FIELDS):
                    cur.update({f: dr[f] for f in _DETAIL_FIELDS if f in dr})
        _LAYOUT_DETAIL_MEMO.clear()
        _LAYOUT_DETAIL_MEMO[dmk] = base
    return _LAYOUT_DETAIL_MEMO[dmk]


# ---- 逐列无格位（column_text） ------------------------------------------------------------------

def _ref_path(ref: dict) -> Path:
    from ..utils.ref_script import reference_path
    p = Path(reference_path(ref))
    if not p.exists():
        raise FileNotFoundError(f"page_map_ref_file 指的逐列文本不存在：{p}")
    return p


def _corpus_lines(rel: str, key: str, book: str) -> list[dict]:
    """corpus 下一份 jsonl 里本册的行（`key` 是册号字段名）。`rel` 空或文件不在给空表。"""
    names = {book}      # 表的册名只认本册名（GUJI-789，旧名已在表里改成新名）
    if not rel:
        return []
    from ..core.workspace import corpus_path
    p = Path(corpus_path(rel))
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r.get(key) in names:
                out.append(r)
    return out


def _seal_boxes(ctx, page: int) -> list[tuple[float, float, float, float]]:
    """本页印章定位的印框（规范空间）；没有印章产物给空表。"""
    from ..core.spec import page_key
    try:
        sid = ctx.producer("seals").spec.id
    except Exception:
        return []
    ps = ctx.store.read(ctx.book.id, sid, page_key(page), "seals")
    return [tuple(float(v) for v in s.bbox) for s in ps.seals] if ps is not None else []


def _coltext_fingerprint(book: str, pins_path: str, ref: dict) -> str:
    """逐列文本内容＋本册钉位行＋本册改格行＋本模块与 `row_segment_coltext` 的算法版本与代码。"""
    from ..core.engine import code_hash_of_module
    from . import row_segment_coltext as CT
    sha = hashlib.sha256()
    sha.update(f"coltext-v{ALGO_VERSION}.{CT.ALGO_VERSION}|{code_hash_of_module(CT.__name__)}|"
               f"{CT.file_sha(_ref_path(ref))}|".encode())
    sha.update(json.dumps(_corpus_lines(pins_path, "book", book), ensure_ascii=False, sort_keys=True).encode())
    sha.update(json.dumps(_corpus_lines(ref.get("overrides", ""), "vol", book), ensure_ascii=False,
                          sort_keys=True).encode())
    if ref.get("expect"):                  # 关着不进指纹：没开的册逐位不变
        sha.update(b"|expect")
    return sha.hexdigest()[:16]


def _ensure_coltext(ctx, strategy: str, pins_path: str, ref: dict, skip=()) -> dict:
    """逐列无格位：缓存键 ＝ 指纹＋全册列窗口 sha＋格数列数；不在或过期就量全册格墨、配页、出表。"""
    from ..core.spec import page_key
    from . import row_segment_coltext as CT
    n_slots, ncol = int(ctx.book.chars_per_line), int(ctx.book.expected_cols or 0)
    sid = ctx.producer("column_windows").spec.id
    pages = sorted(int(k[1:]) for k in ctx.store.keys(ctx.book.id, sid))
    sha = hashlib.sha256()
    sha.update(f"{_with_skip(_coltext_fingerprint(ctx.book.id, pins_path, ref), skip)}|{strategy}|{n_slots}|{ncol}|".encode())
    for p in pages:
        sha.update(f"{p}:{ctx.store.sha(ctx.book.id, sid, page_key(p))}|".encode())
    key = sha.hexdigest()[:16]
    path = _cache_path(ctx)
    if path.exists():
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            d = None
        if d is not None and d.get("key") == key and d.get("how") == "column_text":
            _check(d["summary"], strategy, ctx.book.id)
            return d
    grids = []
    sealed_masks = []
    for p in pages:
        win = ctx.store.read(ctx.book.id, sid, page_key(p), "column_windows")
        if win is None or (ncol and len(win.columns) != ncol):
            grids.append(None)
            sealed_masks.append(None)
            continue
        gray = ctx.raw_page(p)
        cols = _page_columns(win, gray.shape[1])
        g = CT.ink_grid(gray, cols, n_slots)
        sm = None
        if ref.get("expect"):
            boxes = _seal_boxes(ctx, p)
            if boxes:
                sm = CT.seal_mask(g.shape, cols, boxes, gray.shape[1])
                g = g.copy()
                g[sm] = 0.0
        grids.append(g)
        sealed_masks.append(sm)
    pin_rows = _corpus_lines(pins_path, "book", ctx.book.id)
    pins = {int(r["page"]): r.get("head") for r in pin_rows}
    offsets = {int(r["page"]): int(r["row_offset"]) for r in pin_rows       # 钉位 row_offset（可选整数，缺省 0）
               if isinstance(r.get("row_offset"), int) and not isinstance(r.get("row_offset"), bool) and r["row_offset"]}
    _check_pin_conflict(ctx.book.id, [p for p, h in pins.items() if h], skip)
    if strategy == "pins" and not pins:
        raise ValueError(f"{ctx.book.id} 在钉位表 {pins_path} 里没有一行（page_map: pins）：先补本册钉位")
    d = CT.build(ctx.book.id, pages, grids, _ref_path(ref), pins, strategy, n_slots, ncol, skip=skip,
                 expect=bool(ref.get("expect")), offsets=offsets,
                 masked_grids=sealed_masks if any(m is not None for m in sealed_masks) else None)
    d["layout"] = CT.apply_overrides(d["layout"], _corpus_lines(ref.get("overrides", ""), "vol", ctx.book.id), as_vol=ctx.book.id)
    d.update(key=key, version=ALGO_VERSION, how="column_text")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
    s = d["summary"]
    ctx.log(f"配页 {ctx.book.id}（逐列无格位 {ref['file']}，{strategy}）：{s['pages']} 页配上 {s['mapped']}，"
            f"平均得分 {s['mean_score']}，不确定 {len(s['unsure_pages'])}，没配准的有字页 {len(s['bad_text_pages'])}，"
            f"参照里没有的有字页 {len(s['no_ref_pages'])}，格位表 {s['pages_with_layout']} 页 {s['columns']} 列（{path}）")
    _check(s, strategy, ctx.book.id)
    return d
