"""笔画归属 v4-tight（路线 B-v4 + 路线 A 页级跨列内框带共识）与 `scripts/read_alt_cells.py lost` 端到端单测。

覆盖：
- 顶/底单横被收框截断召回（`bar`）；
- 点横（`亠`：连体与断开的点+横）被截断召回（`dot_bar`）；
- `x_overlap < 0.70` 旁列杂墨拦截；
- 页级 `page_frame_bands`（≥3 列跨列共识）拦截单/双边框线，且单列/双列孤横不误当版框；
- `pre_strip_img`（2c 抹框前 `column_banded` 回看）救回被误剥顶横，同时被 `frame_bands` 拦截真版框；
- `read_alt_cells.py lost` 端到端产出 `alt_cuts` 扩框备选行（含 `--base` 合并及与 `row_segment` 通道对接校验）。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

from open_guji_cv.seg import stroke_owner as SO

ROOT = Path(__file__).resolve().parents[2]
P = 100.0
BAR = 8


def _script():
    spec = importlib.util.spec_from_file_location("read_alt_cells", ROOT / "scripts" / "read_alt_cells.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _bar(ink: np.ndarray, y: int, x0: int = 12, x1: int = 88, h: int = BAR) -> None:
    ink[y:y + h, x0:x1] = True


def _block(ink: np.ndarray, y0: int, y1: int, x0: int = 20, x1: int = 80) -> None:
    ink[y0:y1, x0:x1] = True


def _dot(ink: np.ndarray, y0: int, y1: int, x0: int = 44, x1: int = 56) -> None:
    ink[y0:y1, x0:x1] = True


def _runs(on: np.ndarray) -> list[tuple[int, int]]:
    d = np.diff(np.concatenate([[0], on.astype(int), [0]]))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def _read(glyphs: list[np.ndarray]) -> list[tuple[str, float]]:
    """假认字：按纵向行段类型辨识一/二/三/日/百/旦/六（点+横+块）/言（连体亠+块）。"""
    out = []
    for g in glyphs:
        segs = _runs(g.any(axis=1))
        tokens = []
        for a, b in segs:
            sub = g[a:b]
            h = b - a
            xs = np.flatnonzero(sub.any(axis=0))
            w = int(xs[-1] - xs[0] + 1) if len(xs) else 0
            if h <= BAR and w >= 35:
                tokens.append("-")
            elif h <= 18 and w <= 22:
                tokens.append(".")
            elif h <= 28 and w >= 50 and sub[:8].sum() < 0.4 * sub[-8:].sum():
                tokens.append("L")   # 连体 亠（上窄点、下宽横）
            else:
                tokens.append("#")
        sig = "".join(tokens)
        out.append({
            "-": ("一", 0.9),
            "--": ("二", 0.9),
            "---": ("三", 0.9),
            "#": ("八", 0.25),
            "-#": ("百", 0.9),
            "#-": ("旦", 0.9),
            ".-#": ("六", 0.95),
            "L#": ("言", 0.95),
        }.get(sig, ("?", 0.02)))
    return out


def test_lost_top_and_bottom_bar_recall():
    """顶横（二→三）与底横（八→旦）被收框截断时均可召回，并标记 shape=bar、source=column_image。"""
    ink = np.zeros((320, 100), bool)
    # 第 0 格：三，收框只框到下两横
    _bar(ink, 20), _bar(ink, 45), _bar(ink, 70)
    # 第 1 格：旦，收框只框到上面的日，底横被截断
    _block(ink, 170, 225)
    _bar(ink, 240)
    boxes = [(12, 45, 88, 78), (20, 170, 80, 225)]

    got = SO.lost_strokes(ink, boxes, P, _read, (0, 100))
    got_by_cell = {d["cell"]: d for d in got}
    assert set(got_by_cell) == {0, 1}
    assert got_by_cell[0]["old"][0] == "二" and got_by_cell[0]["new"][0] == "三"
    assert got_by_cell[0]["shape"] == "bar" and got_by_cell[0]["source"] == "column_image"
    assert got_by_cell[1]["old"][0] == "八" and got_by_cell[1]["new"][0] == "旦"
    assert got_by_cell[1]["shape"] == "bar" and got_by_cell[1]["gain"] > SO.LOST_GAIN


def test_lost_dot_bar_detached_and_connected_recall():
    """点横（亠）截断召回：同时覆盖「断开孤立点＋横」与「连体亠」两种形态，且 allow_dot_bar=False 时不合成点横。"""
    # 1) 断开点+横（六）
    ink = np.zeros((220, 100), bool)
    _dot(ink, 16, 26)      # 孤立点
    _bar(ink, 34)          # 横（与点间隔 8px <= 0.20 * P）
    _block(ink, 62, 130)   # 字身「八」
    boxes = [(20, 62, 80, 130)]

    got = SO.lost_strokes(ink, boxes, P, _read, (0, 100))
    assert len(got) == 1
    assert got[0]["shape"] == "dot_bar"
    assert got[0]["new"][0] == "六"
    assert got[0]["box"][1] == 16 and got[0]["box"][3] == 42

    # 关闭 allow_dot_bar：只剩纯横（.-# 变成 -#），不应返回 dot_bar
    got_bar_only = SO.lost_strokes(ink, boxes, P, _read, (0, 100), allow_dot_bar=False)
    assert all(d["shape"] == "bar" for d in got_bar_only)

    # 2) 连体 亠（言）
    ink2 = np.zeros((220, 100), bool)
    _dot(ink2, 16, 36)     # 竖点连着横
    _bar(ink2, 34)
    _block(ink2, 62, 130)
    got2 = SO.lost_strokes(ink2, boxes, P, _read, (0, 100))
    assert len(got2) == 1 and got2[0]["shape"] == "dot_bar" and got2[0]["new"][0] == "言"
    assert SO.lost_strokes(ink2, boxes, P, _read, (0, 100), allow_dot_bar=False) == []


def test_x_overlap_rejects_side_scrap_and_keeps_aligned_bar():
    """横向重叠 < 0.70 的旁列残墨被拦截；对齐良好的真顶横正常召回。"""
    ink = np.zeros((220, 120), bool)
    _block(ink, 70, 130, x0=55, x1=105)   # 字身在 [55, 105)，宽 50
    # 旁列残墨横在 [15, 70)，宽 55，与字身重叠 15/50 = 0.30 < 0.70
    _bar(ink, 45, x0=15, x1=70)
    boxes = [(55, 70, 105, 130)]

    assert SO.x_overlap_ratio(15, 70, 55, 105) < 0.70
    assert SO.lost_strokes(ink, boxes, P, _read, (0, 120)) == []

    # 换成放宽阈值时确实能命中（反向证明正是 min_x_overlap=0.70 拦住的）
    assert len(SO.lost_strokes(ink, boxes, P, _read, (0, 120), min_x_overlap=0.20)) == 1


def test_page_frame_bands_consensus_blocks_double_frame_and_spares_single_col_bar():
    """页级共识（≥3 列）准确圈出双边框带拦截误拼；单列或双列孤立真顶横不形成共识，绝不误当版框。"""
    H, W = 400, 100
    # 5 列均有顶双边框（y=4..9 与 y=22..27）及底单边框（y=386..392）
    cols_double = []
    for shift in (0, 1, -1, 2, 0):
        im = np.full((H, W), 255, np.uint8)
        im[4 + shift:10 + shift, 4:96] = 0
        im[22 + shift:28 + shift, 6:94] = 0
        im[386 + shift:392 + shift, 4:96] = 0
        # 每列不同位置有字，但并非全宽横条
        im[90:150, 30:70] = 0
        cols_double.append(im)

    bands = SO.page_frame_bands(cols_double, period=P)
    assert len(bands) == 2
    # 顶双框带从 0 覆盖到内线之后（>= 28），底框带覆盖 386..400
    assert bands[0][0] == 0.0 and bands[0][1] >= 28.0
    assert bands[1][0] <= 385.0 and bands[1][1] == float(H)

    # 少于 3 列不形成共识
    assert SO.page_frame_bands(cols_double[:2], period=P) == []

    # 单列（乃至 2/5 列）孤立真顶横在 y=20..28：不足跨列共识，不进入 frame_bands
    cols_single = [np.full((H, W), 255, np.uint8) for _ in range(5)]
    for im in cols_single:
        im[60:120, 25:75] = 0
    cols_single[0][20:28, 12:88] = 0   # 仅第 0 列有真顶横
    cols_single[1][21:29, 12:88] = 0   # 第 1 列也有（2/5 < 3，仍不形成共识）
    assert SO.page_frame_bands(cols_single, period=P) == []

    # 用共识 frame_bands 拦截双边框内线（不让内线拼进首格），同时不传 frame_bands 时会误拼
    test_ink = np.zeros((H, W), bool)
    _bar(test_ink, 22, x0=10, x1=90)     # 双边框内线残段（两端略断不贯穿，仅靠单列形状挡不住）
    _block(test_ink, 45, 105)            # 首格字身
    boxes = [(20, 45, 80, 105)]
    assert len(SO.lost_strokes(test_ink, boxes, P, _read, (0, W))) == 1
    assert SO.lost_strokes(test_ink, boxes, P, _read, (0, W), frame_bands=bands) == []


def test_pre_strip_img_recovers_overstripped_top_bar_but_respects_frame_bands():
    """2c 抹框前图（pre_strip_img）回看：救回被 2c 误剥且不在版框带内的顶横；真版框带内仍被拦截；不重复报已有横。"""
    H, W = 300, 100
    # 2c 抹框前（column_banded）：含真版框外线 y=4..9 + 首字「三」的顶横 y=28..36 + 下两横
    pre_ink = np.zeros((H, W), bool)
    _bar(pre_ink, 4, x0=10, x1=90, h=5)   # 真版框线（在页级共识带 [0, 14] 内）
    _bar(pre_ink, 28)                     # 真顶横（不在版框带内，被 2c 误剥）
    _bar(pre_ink, 54)
    _bar(pre_ink, 80)

    # 2c 抹框后（column_image）：版框线和顶横都被抹白，只剩下面两横
    post_ink = np.zeros((H, W), bool)
    _bar(post_ink, 54)
    _bar(post_ink, 80)
    boxes = [(12, 54, 88, 88)]
    frame_bands = [(0.0, 14.0)]

    # 不看 pre_strip_img：什么都看不到
    assert SO.lost_strokes(post_ink, boxes, P, _read, (0, W), frame_bands=frame_bands) == []

    # 传入 pre_strip_img：救回 y=28..36 的真顶横（source="pre_strip"），且真版框 y=4..9 被 frame_bands 拦截
    got = SO.lost_strokes(
        post_ink, boxes, P, _read, (0, W),
        frame_bands=frame_bands, pre_strip_img=pre_ink,
    )
    assert len(got) == 1
    assert got[0]["source"] == "pre_strip"
    assert got[0]["shape"] == "bar"
    assert got[0]["old"][0] == "二" and got[0]["new"][0] == "三"
    assert got[0]["box"][1] == 28

    # 若该横本来就在 post_ink 里未被抹白，传入相同 pre_strip_img 不会重复报两条
    got_dup = SO.lost_strokes(
        pre_ink, boxes, P, _read, (0, W),
        frame_bands=frame_bands, pre_strip_img=pre_ink,
    )
    assert len(got_dup) == 1 and got_dup[0]["source"] == "column_image"


def test_read_alt_cells_lost_end_to_end(tmp_path, monkeypatch):
    """端到端校验 `read_alt_cells.py lost`：页级 frame_bands + pre_strip_img + alt_cuts JSONL 产出与 --base 合并。"""
    from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
    from open_guji_cv.steps.row_segment import _alt_same_ink_cells, _apply_manual_cells

    m = _script()
    H, W = 320, 100

    # 构造 4 列同页：
    # - 全部 4 列在 column_banded 上都有 y=2..8 的页级真顶版框线；
    # - 第 1 列：首格「三」顶横 y=22..30 在 column_image 中存在但被 2e 收框裁掉；
    # - 第 2 列：首格「八」上方有双边框内线（不在本列外，但在 4 列共识外不额外误报），无丢横；
    # - 第 3 列：首格「三」顶横 y=22..30 在 column_banded 中存在但被 2c 误剥；
    # - 第 4 列：正常干净列。
    col_imgs: dict[int, np.ndarray] = {}
    banded_imgs: dict[int, np.ndarray] = {}
    for c in (1, 2, 3, 4):
        b_ink = np.zeros((H, W), bool)
        _bar(b_ink, 2, x0=5, x1=95, h=6)    # 跨列共识顶版框线
        c_ink = np.zeros((H, W), bool)
        if c == 1:
            for im in (b_ink, c_ink):
                _bar(im, 22), _bar(im, 48), _bar(im, 74)
                _block(im, 140, 200)
        elif c == 3:
            _bar(b_ink, 22), _bar(b_ink, 48), _bar(b_ink, 74)
            _bar(c_ink, 48), _bar(c_ink, 74)  # 顶横被 2c 误剥
            _block(b_ink, 140, 200), _block(c_ink, 140, 200)
        else:
            for im in (b_ink, c_ink):
                _bar(im, 48), _bar(im, 74)
                _block(im, 140, 200)
        col_imgs[c] = np.where(c_ink, 0, 255).astype(np.uint8)
        banded_imgs[c] = np.where(b_ink, 0, 255).astype(np.uint8)

    def mk_col_cells(c: int) -> ColumnCells:
        cells = [
            CellRec(slot=1, pos=1, x0=0.0, x1=float(W), y0=15.0, y1=110.0, kind="char", order=0),
            CellRec(slot=2, pos=2, x0=0.0, x1=float(W), y0=110.0, y1=220.0, kind="char", order=1),
        ]
        return ColumnCells(
            col=c, ok=True, n_body_slots=2, period=P, content_x=(0.0, float(W)),
            border_bottom=310.0, cells=cells,
        )

    def mk_char_col(c: int):
        # 首格紧框只框到 [48, 82)（丢失了 y=22..30 顶横）
        return NS(col=c, ok=True, chars=[
            NS(slot=1, sub=None, cell_type="char", bbox_col=(12.0, 48.0, 88.0, 82.0)),
            NS(slot=2, sub=None, cell_type="char", bbox_col=(20.0, 140.0, 80.0, 200.0)),
        ])

    pc = PageCells(page=7, period=P, ref_w=float(W), columns=[mk_col_cells(c) for c in (1, 2, 3, 4)])
    ci = NS(page=7, columns=[mk_char_col(c) for c in (1, 2, 3, 4)])

    # 构造带 p00007.json 的假 store
    book_id = "02"
    cs_dir = tmp_path / book_id / "cell_shrink"
    cs_dir.mkdir(parents=True)
    (cs_dir / "p00007.json").write_text("{}", encoding="utf-8")

    class FakeCtx:
        book = NS(id=book_id)
        store = NS(root=tmp_path)
        cache = NS(get=lambda *a, **kw: None)

        def has_product(self, kind: str, page: int) -> bool:
            return kind == "column_bands" and page == 7

        def product(self, kind: str, page: int):
            assert page == 7
            return pc if kind == "cells" else ci

        def image(self, kind: str, key: str):
            col = int(key.split("c")[1])
            return col_imgs[col] if kind == "column_image" else banded_imgs[col]

    monkeypatch.setattr(m, "_ctx", lambda book: FakeCtx())
    monkeypatch.setattr(m, "reader", lambda: (_read, None))

    # 已有 --base 表：第 1 列已有 lines 行（来自 gen），第 9 列有别页行应原样保留
    base_path = tmp_path / "base.jsonl"
    base_rows = [
        {"vol": book_id, "page": 7, "col": 1, "col_h": H, "lines_h": H, "src": m.SRC,
         "lines": [{"slot": 1, "sub": None, "y": 105.0, "was": 110.0}]},
        {"vol": book_id, "page": 8, "col": 2, "col_h": H, "src": m.SRC, "lines": []},
    ]
    base_path.write_text("".join(json.dumps(r) + "\n" for r in base_rows), encoding="utf-8")

    out_path = tmp_path / "alt_lost.jsonl"
    m.cmd_lost(NS(book=book_id, pages="", out=str(out_path), base=str(base_path), no_pre_strip=False))

    written = [json.loads(ln) for ln in out_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    by_pc = {(r["page"], r["col"]): r for r in written}
    # 第 2、4 列干净无输出；第 8 页基线行原样保留；第 1 列并入已有行；第 3 列由 pre_strip 救回新增行
    assert set(by_pc) == {(7, 1), (7, 3), (8, 2)}

    # 第 1 列：保留了原有 lines，同时补进了 cells 和 lost
    r1 = by_pc[(7, 1)]
    assert r1["lines"][0]["y"] == 105.0
    assert r1["lost"][0]["source"] == "column_image" and r1["lost"][0]["new"] == "三"
    c1_slot1 = next(c for c in r1["cells"] if c["slot"] == 1)
    assert c1_slot1["y0"] <= 22.0 and c1_slot1["y1"] >= 82.0

    # 第 3 列：由 pre_strip_img 救回，真版框 y=2..8 被页级共识拦截，只报 y=22..30
    r3 = by_pc[(7, 3)]
    assert r3["src"] == m.SRC_LOST
    assert len(r3["lost"]) == 1 and r3["lost"][0]["source"] == "pre_strip"
    assert r3["lost"][0]["box"][1] == 22

    # 直接验证输出 cells 行可被 row_segment 现有 _apply_manual_cells 消费且不被 _alt_same_ink_cells 过滤
    gate = NS(period=P, ref_w=float(W), columns=[
        NS(col=1, content_x=(0.0, float(W)), border_top=0.0, border_bottom=310.0),
    ])
    wins = NS(page_size=(W, H), column=lambda c: None)
    main_col1 = pc.columns[0]
    applied = _apply_manual_cells(
        PageCells(page=7, period=P, ref_w=float(W), columns=[main_col1]),
        {1: r1["cells"]}, gate, wins,
    ).columns[0]
    assert not _alt_same_ink_cells(main_col1.cells, applied.cells)
    assert applied.cells[0].y0 <= 22.0 and applied.cells[0].y1 >= 82.0
