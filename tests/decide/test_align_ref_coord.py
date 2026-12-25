# -*- coding: utf-8 -*-
"""Step5-d 按坐标对位（`align: coord`，overview#195）。

用户 09-28：vol03 p3 一方大印章压住半页，认字全烂、整页锚不上。四庫整理本逐行＝刻本一列，
格数对得上就按位置配字。这里钉住：列内几何配位（含印章切出来的假格）、夹注 a/b、
几何对不上/有歧义就退回、与现役对位打架整列退回、端到端 `align_ref` 产物不动现役 `chars`。
"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, make_ctx, write_product
from open_guji_cv.products.kinds.cells import CellRec, ColumnCells, PageCells
from open_guji_cv.products.kinds.recog import AlignRec, ColumnMatch, MatchRec, PageMatch
from open_guji_cv.steps import align_ref_coord as C
from open_guji_cv.steps.align_ref import AlignRefParams, AlignRefStep, _coord_conflict

BOOK, PAGE = "tbook", 1


# ── 行表解析 ────────────────────────────────────────────────────────────
def test_parse_lines_splits_note_into_a_b_rows():
    """`讀易私言一卷<兩江總督採進本>`：夹注 7 字 → 右行 4（兩江總督）、左行 3（採進本）。"""
    (ln,) = C.parse_lines("讀易私言一卷<兩江總督採進本>")
    assert "".join(u.a for u in ln.units if u.kind == "c") == "讀易私言一卷"
    notes = [(u.a, u.b) for u in ln.units if u.kind == "n"]
    assert notes == [("兩", "採"), ("江", "進"), ("總", "本"), ("督", "")]
    assert ln.n == 10


def test_parse_lines_drops_punct_and_blank_lines_and_counts_han_offsets():
    lines = C.parse_lines("甲乙，丙\n\n丁戊。\n")
    assert [ln.text for ln in lines] == ["甲乙丙", "丁戊"]
    assert [ln.han_start for ln in lines] == [0, 3]


def test_parse_lines_note_across_lines():
    """夹注跨列：`<` 在上一行开、`>` 在下一行关，两行各自切 a/b。"""
    a, b = C.parse_lines("正文<甲乙丙\n丁戊>尾")
    assert [(u.a, u.b) for u in a.units if u.kind == "n"] == [("甲", "丙"), ("乙", "")]
    assert [(u.a, u.b) for u in b.units if u.kind == "n"] == [("丁", "戊")]
    assert b.units[-1] == C.Unit("c", "尾")


# ── 列内配位 ────────────────────────────────────────────────────────────
def _cu(slot, g, ch="", kind="c"):
    if kind == "c":
        return C.CellUnit("c", slot, g, {"": f"id{slot}"}, {"": ch})
    return C.CellUnit("n", slot, g, {"a": f"id{slot}a", "b": f"id{slot}b"},
                      {"a": ch[:1], "b": ch[1:2]})


def test_exact_column_maps_by_position_without_recognition():
    """格数＝字数、几何逐格递增：认字全错也按位置配上（不依赖图像认字）。"""
    (ln,) = C.parse_lines("元許衡撰")
    units = [_cu(s, s + 2.0, "某") for s in range(1, 5)]   # 行首缩进 2 格
    r = C.coord_column(units, ln)
    assert r.ok and [t[3] for t in r.recs] == list("元許衡撰")


def test_seal_noise_cells_outside_text_get_blank():
    """p3 列5 型：行首两格是印章切出来的假格（整理本空格位），字身只认对两三个。"""
    (ln,) = C.parse_lines("元許衡撰衡字")
    units = [_cu(1, 1.0, "海"), _cu(2, 2.0, "中")]
    units += [_cu(3 + i, 3.0 + i, ch) for i, ch in enumerate("元詩衡撰衡某")]
    units += [_cu(9, 9.1, "籠"), _cu(10, 10.0, "事")]
    r = C.coord_column(units, ln)
    assert r.ok
    got = {t[0]: t[3] for t in r.recs}
    assert got["id1"] == got["id2"] == got["id9"] == got["id10"] == ""
    assert "".join(got[f"id{s}"] for s in range(3, 9)) == "元許衡撰衡字"


def test_jiazhu_rows_map_a_and_b():
    (ln,) = C.parse_lines("讀易<兩江總督採進本>")
    units = [_cu(1, 1.0, "讀"), _cu(2, 2.0, "易")]
    units += [_cu(3 + i, 3.0 + i, "", kind="n") for i in range(4)]
    r = C.coord_column(units, ln)
    assert r.ok
    got = {t[0]: t[3] for t in r.recs}
    assert [got[f"id{s}a"] for s in range(3, 7)] == list("兩江總督")
    assert [got[f"id{s}b"] for s in range(3, 7)] == ["採", "進", "本", ""]


def test_grid_note_blank_keeps_slot():
    """逐列本小注里的全角空格占一个字位：两条小注并成一段（「無卷數」＋「江西廵撫採進本」），
    右行第 4 位空、「江西」在第 5、6 位（殿本 vol87 p61 c7，A22 11-05）。"""
    (ln,) = C.parse_lines("#@ x\n楊端潔集<無卷數\u3000江西|廵撫採進本>")
    notes = [(u.a, u.b) for u in ln.units if u.kind == "n"]
    assert notes == [("無", "廵"), ("卷", "撫"), ("數", "採"), ("", "進"), ("江", "本"), ("西", "")]
    assert ln.text == "楊端潔集無卷數江西廵撫採進本"
    # 光盤版（沒有 #@）照舊：小注裡的空白不算字位
    (old,) = C.parse_lines("楊端潔集<無卷數\u3000江西|廵撫採進本>")
    assert [(u.a, u.b) for u in old.units if u.kind == "n"][3] == ("江", "進")


def test_fallback_when_extra_cell_falls_inside_text_span():
    """多出来的格落在文字范围里（切多了一格）——不是假格，是格数对不上，退回。"""
    (ln,) = C.parse_lines("元許衡撰")
    units = [_cu(1, 1.0), _cu(2, 1.5), _cu(3, 2.0), _cu(4, 3.0), _cu(5, 4.0)]
    assert not C.coord_column(units, ln).ok


def test_fallback_when_fewer_cells_or_kind_mismatch():
    (ln,) = C.parse_lines("元許衡撰")
    assert not C.coord_column([_cu(s, float(s)) for s in range(1, 4)], ln).ok
    (ln2,) = C.parse_lines("元許<衡撰>")
    assert not C.coord_column([_cu(s, float(s)) for s in range(1, 4)], ln2).ok


def test_ambiguous_placements_fall_back():
    """两个假格一前一后、载体一个字都不吻合：两种配法几何上都成立，分不出 → 退回。"""
    (ln,) = C.parse_lines("元許衡")
    units = [_cu(1, 1.0, "某"), _cu(2, 2.0, "某"), _cu(3, 3.0, "某"), _cu(4, 4.0, "某")]
    r = C.coord_column(units, ln)
    assert not r.ok and "歧义" in r.note


def test_conflict_with_legacy_equal_rejects_column():
    """vol03 全册 83 格不一致全是「光盘版分行错一位」：现役 `equal` 位说的字不同就整列退回。"""
    legacy = {"x1": AlignRec(id="x1", col=1, slot=1, align_char="元", align_op="equal")}
    assert _coord_conflict([("x1", 1, None, "王", 1.0)], legacy, {})
    replace = {"x1": AlignRec(id="x1", col=1, slot=1, align_char="元", align_op="replace")}
    assert not _coord_conflict([("x1", 1, None, "王", 1.0)], replace, {})
    assert _coord_conflict([("x2", 2, None, "", 2.0)], {}, {"x2": "據"})


def test_title_trust_overrides_strong_conflict_but_not_blank_with_glyph():
    """`coord_title_trust`：题列（整串合题式、格数＝字数）强冲突也不退回；「空格位上库认出了字」照旧退回。"""
    legacy = {"x2": AlignRec(id="x2", col=1, slot=2, align_char="書", align_op="equal", ref_run=9)}
    recs = [("x1", 1, None, "欽", 1.0), ("x2", 2, None, "定", 2.0)]
    assert _coord_conflict(recs, legacy, {}, title=True)                  # 强冲突：照旧退回
    assert _coord_conflict(recs, legacy, {}, title=True, trust=True) == ""
    assert _coord_conflict([("x3", 3, None, "", 3.0)], {}, {"x3": "據"}, title=True, trust=True)
    assert "coord_title_trust" not in AlignRefParams().model_dump()
    assert AlignRefParams(coord_title_trust=True).model_dump()["coord_title_trust"] is True


def test_title_column_ignores_isolated_weak_conflicts():
    """vol27 p1 列 1（A31 10-28）：卷首题列坐标字整串对，现役在印章乱码里零星对上「庫」却落在「四」格。
    题列不会分行错位：孤立弱冲突（单字匹配）不退回；强冲突（长 equal 段）照旧退回。"""
    title = "欽定四庫全書總目卷五十三"
    recs = [(f"x{k}", k, None, ch, float(k)) for k, ch in enumerate(title, start=1)]
    legacy = {"x3": AlignRec(id="x3", col=1, slot=3, align_char="庫", align_op="equal", ref_run=1),
              "x7": AlignRec(id="x7", col=1, slot=7, align_char="總", align_op="equal", ref_run=1)}
    assert _coord_conflict(recs, legacy, {})                  # 普通列：邻格错位特征，退回
    assert not _coord_conflict(recs, legacy, {}, title=True)
    strong = {"x3": AlignRec(id="x3", col=1, slot=3, align_char="庫", align_op="equal", ref_run=6)}
    assert _coord_conflict(recs, strong, {}, title=True)


# ── 端到端：align_ref 产物 ───────────────────────────────────────────────
def _uniq_lines(n: int, width: int = 19) -> list[str]:
    base = 0x4E00
    return ["".join(chr(base + i * width + k) for k in range(width)) for i in range(n)]


def _setup(tmp_path, monkeypatch, *, seal_col_carrier_wrong: bool = True, drop=None, wrong=None):
    lines = _uniq_lines(40)
    corpus = tmp_path / "ref.txt"
    corpus.write_text("\n".join(lines), encoding="utf-8")
    ctx = make_ctx(tmp_path, make_book(BOOK), monkeypatch=monkeypatch)
    page_lines = lines[20:23]
    cols_m, cols_c = [], []
    for ci, text in enumerate(page_lines, start=1):
        mrecs, crecs = [], []
        slots = list(range(1, 20))
        if ci == 1:
            slots = list(range(1, 22))      # 前两格印章假格：slot 1、2 空，字从 slot 3 起
        for i, slot in enumerate(slots):
            if drop == (ci, slot):
                continue                                    # 漏切一格（几何配不上，走 coord_dp）
            if ci == 1 and slot <= 2:
                ch = "㐀"                                   # 假格上认出来的噪声
            else:
                k = slot - 3 if ci == 1 else slot - 1
                ch = text[k]
                if ci == 1 and seal_col_carrier_wrong and k % 3:
                    ch = "㐁"                               # 印章压着，三个里认错两个
            if wrong == (ci, slot):
                ch = "㐂"                                   # 字形库系统误读：载体字≠整理本字，候选里也没有
            mrecs.append(MatchRec(id=f"{BOOK}:{PAGE}:{ci}:{slot}", slot=slot, verdict="unsure",
                                  cov=0.9, candidates=[(ch, 0.9)]))
            g = float(slot) if ci == 1 else float(slot) + 2   # 列2、3 也缩进 2 格
            crecs.append(CellRec(slot=slot, pos=slot, y0=(g - 1) * 100, y1=g * 100, x0=0, x1=100,
                                 kind="char", order=i))
        cols_m.append(ColumnMatch(col=ci, ok=True, chars=mrecs))
        cols_c.append(ColumnCells(col=ci, ok=True, n_body_slots=21, period=100.0,
                                  border_top=0.0, cells=crecs))
    write_product(ctx, "glyph_match", PAGE, glyph_match=PageMatch(page=PAGE, columns=cols_m))
    write_product(ctx, "row_segment", PAGE,
                  cells=PageCells(page=PAGE, period=100.0, ref_w=100.0, columns=cols_c))
    return ctx, str(corpus), page_lines


def _with_params(ctx, corpus, coord):
    from open_guji_cv.core.step import RunContext
    return RunContext(ctx.book, ctx.store, ctx.cache,
                      params={"align_ref": AlignRefParams(corpus=corpus, coord=coord)},
                      log=lambda s: None)


def test_end_to_end_coord_fills_seal_column_and_keeps_legacy_chars(tmp_path, monkeypatch):
    ctx, corpus, page_lines = _setup(tmp_path, monkeypatch)
    on = AlignRefStep().run_page(_with_params(ctx, corpus, "on"), PAGE)["align_ref"]
    off = AlignRefStep().run_page(_with_params(ctx, corpus, "off"), PAGE)["align_ref"]
    assert off.coord == [] and off.coord_cols == []
    assert [c.model_dump() for c in on.chars] == [c.model_dump() for c in off.chars], \
        "坐标对位不许改现役 chars"
    assert on.coord_cols == [1, 2, 3], on.coord_fallback
    got = {c.id: c.ref_char for c in on.coord}
    assert got[f"{BOOK}:{PAGE}:1:1"] == got[f"{BOOK}:{PAGE}:1:2"] == ""
    assert "".join(got[f"{BOOK}:{PAGE}:1:{s}"] for s in range(3, 22)) == page_lines[0]
    assert "".join(got[f"{BOOK}:{PAGE}:3:{s}"] for s in range(1, 20)) == page_lines[2]


def test_auto_mode_needs_line_per_column_corpus(tmp_path, monkeypatch):
    """`auto`：整段录入的整理本（行远长于每列格数）不做坐标对位。"""
    ctx, corpus, _ = _setup(tmp_path, monkeypatch)
    long = tmp_path / "long.txt"
    long.write_text("\n".join("".join(_uniq_lines(40))[i:i + 200] for i in range(0, 760, 200)),
                    encoding="utf-8")
    r = AlignRefStep().run_page(_with_params(ctx, str(long), "auto"), PAGE)["align_ref"]
    assert r.coord == []


def test_column_shifted_by_one_is_rejected():
    """vol01 p102 列6（职名页，页锚不上）：几何配上了，但认出来的字整列在下一格——错位，退回。"""
    (ln,) = C.parse_lines("天文算法纂修官")
    carriers = "一天文算法纂修"        # 格数、几何都对得上，认出来的字却整列在下一格
    units = [_cu(s, float(s), ch) for s, ch in enumerate(carriers, start=1)]
    r = C.coord_column(units, ln)
    assert not r.ok and "错位" in r.note


def test_grid_corpus_uses_start_and_pipe_notes():
    """P 道逐列本：`#@` 半叶头、全角空格＝格位、`<右|左>`、空列留行。"""
    raw = "#@ 0001 1-1a h0\n欽定\n\n　　元許<兩江|採進本>\n"
    lines = C.parse_lines(raw)
    assert [ln.leaf_start for ln in lines] == [True, False, False]
    assert lines[1].n == 0
    tu = lines[2].text_units()
    assert [p for p, _u in tu] == [2, 3, 4, 5, 6]
    assert [(u.a, u.b) for _p, u in tu if u.kind == "n"] == [("兩", "採"), ("江", "進"), ("", "本")]


# ── 少一格（并格）共识救援（2026-09-30，L1 道 overview#318）──────────────────
_P3_COL1_G = [1.02, 2.0, 3.07, 4.25, 5.4, 6.61, 7.74, 8.74, 9.87, 10.97, 11.95, 13.0, 14.06]
_P3_COL1_CARRIER = "輾定撫雙書總報卷閱蘇攀琴準"


def _p3_col1(carrier=_P3_COL1_CARRIER):
    (ln,) = C.parse_lines("欽定四庫全書總目巻")
    return [_cu(i + 1, g, carrier[i]) for i, g in enumerate(_P3_COL1_G)], ln


def test_merge_rescue_p3_title_column_gives_only_consensus_cells():
    """vol02 p3 列1 实数：9 字标题被切成 8 格（+5 印章假格）。并格位置分不出（四庫/庫全/全書
    并列），所以只给共识格——1、2、6、7、8 格出字，3/4/5 格不出记录；印章格记空格位。"""
    units, ln = _p3_col1()
    r = C.coord_column(units, ln)
    assert r.ok and r.merged and not r.unique
    got = {t[0]: t[3] for t in r.recs}
    assert [got.get(f"id{s}") for s in range(1, 9)] == ["欽", "定", None, None, None, "總", "目", "巻"]
    assert all(got[f"id{s}"] == "" for s in range(9, 14))


def test_merge_rescue_refuses_without_carrier_evidence():
    """载体一个字都不吻合：并格救援不认（宁可空着也不错配），整列仍退回。"""
    units, ln = _p3_col1("某" * 13)
    r = C.coord_column(units, ln)
    assert not r.ok and not r.merged


def test_merge_rescue_never_touches_columns_that_match_one_to_one():
    """格数对得上的列走原路，`merged` 恒为 False、记录与救援无关。"""
    (ln,) = C.parse_lines("元許衡撰")
    r = C.coord_column([_cu(s, s + 2.0, "某") for s in range(1, 5)], ln)
    assert r.ok and not r.merged


# ── 印章页借邻页定位（coord_neighbor，2026-10-26 A32）─────────────────
def test_neighbor_map_takes_previous_leaf_head_of_next_page(tmp_path, monkeypatch):
    """本页载体全是乱码、定不了位置：后一页锚上第 3 个半叶，本页就是第 2 个半叶，第 c 列对第 c 行。"""
    from open_guji_cv.steps import align_ref as A
    body = _uniq_lines(27)
    raw = "".join(f"#@ 000{k} h\n" + "\n".join(body[k * 9:(k + 1) * 9]) + "\n" for k in range(3))
    corpus = tmp_path / "grid.txt"
    corpus.write_text(raw, encoding="utf-8")
    lines, starts = C.ref_lines(str(corpus))
    text = A._corpus_text(str(corpus))
    garbage = [(c, "龘龘龘龘") for c in range(1, 10)]
    assert A._locate(garbage, lines, starts, text, str(corpus), grid=True)[0] is None
    nb_carriers = [(c, body[18 + c - 1]) for c in range(1, 10)]
    monkeypatch.setattr(A, "_page_carriers", lambda m, o, r: (None, [], m))
    pm = A._neighbor_map(garbage, lines, starts, text, str(corpus), lambda: iter([(1, nb_carriers, None)]))
    assert pm is not None and pm.base == 9 and pm.col_line == {c: 8 + c for c in range(1, 10)}
    assert "后一页" in pm.note
    pm = A._neighbor_map(garbage, lines, starts, text, str(corpus),
                         lambda: iter([(-1, [(c, body[c - 1]) for c in range(1, 10)], None)]))
    assert pm is not None and pm.base == 9
    # 邻页也锚不上 → None，照旧报定不了位置
    assert A._neighbor_map(garbage, lines, starts, text, str(corpus), lambda: iter([(1, garbage, None)])) is None




# ── coord_relaxed（2026-10-31，史記文淵閣本）────────────────────────────────
def _sym(slot, g):
    return C.CellUnit("c", slot, g, {"": f"id{slot}"}, {"": "○"}, sym=True)


def test_relaxed_circle_cell_takes_a_slot_but_no_ref_char():
    """考證「簡公○事在」：刻本圈号占一格、整理本不录，其后字位顺移一格；不开就退回。"""
    (ln,) = C.parse_lines("簡公事在")
    units = [_cu(1, 1.0, "簡"), _cu(2, 2.0, "公"), _sym(3, 3.0), _cu(4, 4.0, "事"), _cu(5, 5.0, "在")]
    assert not C.coord_column(units, ln).ok
    r = C.coord_column(units, ln, relaxed=True)
    assert r.ok
    got = {t[0]: t[3] for t in r.recs}
    assert [got[f"id{s}"] for s in range(1, 6)] == ["簡", "公", "", "事", "在"]


def test_relaxed_maps_by_slot_when_geometry_is_uneven():
    """目录页「范睢 … 蔡澤」：格号正好等于整理本格位，字距不匀几何拟不上 → 按格号配。"""
    (ln,) = C.parse_lines("#@ h\n　　范睢　　　　　　　　蔡澤")
    units = [_cu(3, 2.4, "范"), _cu(4, 3.1, "雅"), _cu(13, 11.2, "察"), _cu(14, 12.6, "澤")]
    assert not C.coord_column(units, ln).ok
    r = C.coord_column(units, ln, relaxed=True)
    assert r.ok and [t[3] for t in r.recs] == list("范睢蔡澤")


def test_relaxed_order_fit_only_for_roster_columns():
    """职名列「翰　　林　　院…讀[臣|]周玉章」：格数等于字数才按次序配，且只限职名分支切的列。"""
    (ln,) = C.parse_lines("#@ h\n　　翰　　林　　院　　侍　　讀<臣|>周玉章")
    units = [_cu(i + 1, 1.0 + i * 0.6, ch) for i, ch in enumerate("翰林士侍讀臣周肇章")]
    assert not C.coord_column(units, ln, relaxed=True).ok
    r = C.coord_column(units, ln, relaxed=True, order_ok=True)
    assert r.ok and [t[3] for t in r.recs] == list("翰林院侍讀臣周玉章")
    assert not C.coord_column(units[:-1], ln, relaxed=True, order_ok=True).ok


def test_coord_relaxed_off_not_in_params_dump():
    assert "coord_relaxed" not in AlignRefParams(corpus="x").model_dump()
    assert AlignRefParams(corpus="x", coord_relaxed=True).model_dump()["coord_relaxed"] is True


def test_shift_needs_pair_lets_one_sided_neighbor_match_pass():
    """`coord_shift_needs_pair`（全唐文 r10 册 006 p81 列 3）：现役把格 6「紛」单字对成邻格的坐标字「綸」，
    邻格 7 却没有现役 equal——不是整列错一位，只是形近字孤立认错。开关关：照旧退回；开：按孤立弱冲突放行。
    邻格自己的现役 equal 也错开（真错一位）时，开了照样退回。"""
    text = "理沿革二塗紛綸相半朕商搉羣"
    recs = [(f"x{k}", k, None, ch, float(k)) for k, ch in enumerate(text, start=1)]
    legacy = {f"x{k}": AlignRec(id=f"x{k}", col=3, slot=k, align_char=ch, align_op="equal", ref_run=3)
              for k, ch in enumerate(text, start=1) if k not in (6, 7, 8, 9)}
    legacy["x6"] = AlignRec(id="x6", col=3, slot=6, align_char="綸", align_op="equal", ref_run=1)
    assert _coord_conflict(recs, legacy, {})                                   # 关：邻格错位特征，退回
    assert _coord_conflict(recs, legacy, {}, shift_needs_pair=True) == ""      # 开：单边对上，放行
    shifted = dict(legacy, x7=AlignRec(id="x7", col=3, slot=7, align_char="相", align_op="equal", ref_run=1))
    assert _coord_conflict(recs, shifted, {}, shift_needs_pair=True)            # 邻格也错开：真错一位，退回
    assert "coord_shift_needs_pair" not in AlignRefParams().model_dump()
    assert AlignRefParams(coord_shift_needs_pair=True).model_dump()["coord_shift_needs_pair"] is True


def test_pair_no_sub_keeps_neighbor_shift_on_jiazhu_half_cells():
    """`coord_pair_no_sub`（全唐文 r11 册 007 p47 列 3「其闕／六」）：冲突格或邻格是夹注半格时不走两格互证，照原判退回。"""
    recs = [("x12", 12, None, "寶", 12.0), ("x13a", 13, "a", "其", 13.0), ("x13b", 13, "b", "闕", 13.5),
            ("x14a", 14, "a", "六", 14.0)] + [(f"y{k}", k, None, ch, float(k)) for k, ch in enumerate("楹靜愈鳴葭締游", start=15)]
    legacy = {r[0]: AlignRec(id=r[0], col=3, slot=r[1], align_char=r[3], align_op="equal", ref_run=3)
              for r in recs if r[0] not in ("x13b", "x14a")}
    legacy["x14a"] = AlignRec(id="x14a", col=3, slot=14, align_char="闕", align_op="equal", ref_run=1)
    assert _coord_conflict(recs, legacy, {}, shift_needs_pair=True) == ""                     # 两格互证：放过
    assert _coord_conflict(recs, legacy, {}, shift_needs_pair=True, pair_no_sub=True)          # 半格照原判：退回
    assert "coord_pair_no_sub" not in AlignRefParams().model_dump()
    assert AlignRefParams(coord_pair_no_sub=True).model_dump()["coord_pair_no_sub"] is True


def test_pair_only_drops_only_conflicting_cell():
    """`coord_conflict_pair_only`（A32 D02：vol01 p1 列 9 一格坐标二／现役一，整列退回 6 格没有整理本字）：
    单个孤立冲突、同列有足够全同格、没有整列错位迹象 → 只去冲突格；多格冲突／相邻冲突／邻格错位 → 照旧整列退回。"""
    from open_guji_cv.steps.align_ref import _pair_only_recs
    chars = "校勘記發明可爲正書"
    recs = [(f"x{k}", k, None, ch, float(k)) for k, ch in enumerate(chars, start=1)]

    def leg(over):
        d = {}
        for r in recs:
            ch = over.get(r[0], r[3])
            d[r[0]] = AlignRec(id=r[0], col=3, slot=r[1], align_char=ch, align_op="equal", ref_run=1)
        return d

    kept = _pair_only_recs(recs, leg({"x5": "一"}))
    assert kept is not None and [r[0] for r in kept] == [r[0] for r in recs if r[0] != "x5"]
    assert _pair_only_recs(recs, leg({"x4": "一", "x5": "二"})) is None            # 相邻冲突
    assert _pair_only_recs(recs, leg({"x2": "一", "x4": "二", "x6": "三"})) is None  # 超过 2 格
    assert _pair_only_recs(recs, leg({"x5": recs[5][3]})) is None                  # 现役字是邻格坐标字：整列错位迹象
    assert _pair_only_recs(recs[:3], leg({"x3": "一"})) is None                    # 全同格不足 3
    assert _pair_only_recs(recs, leg({})) is None                                  # 没有冲突
    assert "coord_conflict_pair_only" not in AlignRefParams().model_dump()
    assert AlignRefParams(coord_conflict_pair_only=True).model_dump()["coord_conflict_pair_only"] is True


def test_drop_bad_keeps_column_when_many_agree():
    """`coord_conflict_drop_bad`（ZM 殿本 vol05：p1 列 4 首格、p177 列 9 连续 8 格冲突，整列坐标字被退回）。"""
    from open_guji_cv.steps.align_ref import _drop_bad_recs
    chars = "校勘記發明可爲正書所以見於他本"
    recs = [(f"x{k}", k, None, ch, float(k)) for k, ch in enumerate(chars, start=1)]

    def leg(over):
        return {r[0]: AlignRec(id=r[0], col=3, slot=r[1], align_char=over.get(r[0], r[3]), align_op="equal", ref_run=1)
                for r in recs}

    kept = _drop_bad_recs(recs, leg({"x1": "撰"}))                                  # 首格孤立冲突
    assert [r[0] for r in kept] == [r[0] for r in recs if r[0] != "x1"]
    over = {f"x{k}": "撰" for k in range(2, 6)}                                      # 连续 4 格冲突，其余 10 格全同
    assert len(_drop_bad_recs(recs, leg(over))) == len(recs) - 4
    assert _drop_bad_recs(recs, leg({f"x{k}": "撰" for k in range(1, 12)})) is None   # 全同格少于冲突格
    shifted = {f"x{k}": recs[k][3] for k in range(1, 4)}                              # 现役字都是邻格坐标字：整列错位
    assert _drop_bad_recs(recs, leg(shifted)) is None
    assert _drop_bad_recs(recs, leg({})) is None
    # 稀疏列：现役 equal 只有冲突这一格（vol05 p1 列 4，字形库重学后首选 簋→撰）
    sparse = {r[0]: AlignRec(id=r[0], col=3, slot=r[1], align_char="X", align_op="replace", ref_run=1) for r in recs}
    sparse["x1"] = AlignRec(id="x1", col=3, slot=1, align_char="撰", align_op="equal", ref_run=1)
    assert [r[0] for r in _drop_bad_recs(recs, sparse)] == [r[0] for r in recs[1:]]
    sparse["x1"] = AlignRec(id="x1", col=3, slot=1, align_char=recs[1][3], align_op="equal", ref_run=1)  # 现役字是邻格坐标字
    assert _drop_bad_recs(recs, sparse) is None
    sparse["x1"] = AlignRec(id="x1", col=3, slot=1, align_char="撰", align_op="equal", ref_run=1)
    sparse["x2"] = AlignRec(id="x2", col=3, slot=2, align_char="周", align_op="equal", ref_run=1)       # 两格冲突、零全同
    assert _drop_bad_recs(recs, sparse) is None
    assert "coord_conflict_drop_bad" not in AlignRefParams().model_dump()
    assert AlignRefParams(coord_conflict_drop_bad=True).model_dump()["coord_conflict_drop_bad"] is True


def test_use_coord_char_rewrites_legacy_conflict_cell():
    """drop_bad 丢掉的冲突格，现役记录改成坐标字＋replace（vol05 1:4:1 周／撰）。"""
    from types import SimpleNamespace
    from open_guji_cv.steps.align_ref import _use_coord_char
    recs = [("x1", 1, None, "周", 1.0), ("x2", 2, None, "甲", 2.0)]
    res = SimpleNamespace(chars=[AlignRec(id="x1", col=3, slot=1, align_char="撰", align_op="equal", ref_run=3),
                                 AlignRec(id="x2", col=3, slot=2, align_char="甲", align_op="equal", ref_run=3)])
    _use_coord_char(res, recs, recs[1:])
    assert (res.chars[0].align_char, res.chars[0].align_op, res.chars[0].ref_run) == ("周", "replace", 1)
    assert (res.chars[1].align_char, res.chars[1].align_op) == ("甲", "equal")


def test_legacy_line_guard_flags_chars_borrowed_from_other_lines():
    """`coord_legacy_line_guard`（史記 37:2）：参校本第 6 列缺「正義」，现役把第 7 列末格配成下一列夹注里的「平」。
    现役 equal 字不在本列整理本行里 → 跨行借字；在行里的、replace 的、列没定行的都不算。"""
    from types import SimpleNamespace
    from open_guji_cv.steps.align_ref import _borrowed_legacy, _fix_borrowed
    lines = C.parse_lines("唐諸王侍讀率府長史張守節\n匈奴列傳第五十\n<正義此卷|或有本次平津侯後>\n")
    leg = {
        "6:16": AlignRec(id="6:16", col=6, slot=16, align_char="正", align_op="equal", ref_run=2),
        "6:15": AlignRec(id="6:15", col=6, slot=15, align_char="節", align_op="equal", ref_run=5),
        "7:8": AlignRec(id="7:8", col=7, slot=8, align_char="平", align_op="equal", ref_run=1),
        "7:7": AlignRec(id="7:7", col=7, slot=7, align_char="X", align_op="replace", ref_run=1),
        "8:4a": AlignRec(id="8:4a", col=8, slot=4, sub="a", align_char="或", align_op="equal", ref_run=3),
        "9:1": AlignRec(id="9:1", col=9, slot=1, align_char="甲", align_op="equal", ref_run=3),
    }
    assert sorted(_borrowed_legacy(leg, {6: 0, 7: 1, 8: 2}, lines)) == ["6:16", "7:8"]
    res = SimpleNamespace(chars=list(leg.values()), coord_note="dp 配列 6",
                          coord=[SimpleNamespace(id="7:8", ref_char="十"), SimpleNamespace(id="6:16", ref_char="")])
    _fix_borrowed(res, ["6:16", "7:8"])
    assert (leg["7:8"].align_char, leg["7:8"].align_op, leg["7:8"].ref_run) == ("十", "replace", 1)
    assert (leg["6:16"].align_char, leg["6:16"].align_op) == ("正", "equal")      # 坐标没给字：不动
    assert res.coord_note.endswith("现役跨行借字 2 格（改坐标字 1）")
    assert "coord_legacy_line_guard" not in AlignRefParams().model_dump()
    assert AlignRefParams(coord_legacy_line_guard=True).model_dump()["coord_legacy_line_guard"] is True


# ── coord_circle_ext（2026-11-12，GUJI-767：史記 ○ 对位补强）──────────────────
class _R:
    def __init__(self, cands, slot=1, sub=None, id_="x"):
        self.candidates, self.slot, self.sub, self.id = cands, slot, sub, id_


def test_is_circle_ext_accepts_circle_in_top3_close_to_first():
    near = _R([("口", 0.95), ("○", 0.94), ("日", 0.90)])
    far = _R([("口", 0.99), ("○", 0.92)])
    assert not C._is_circle(near) and C._is_circle(near, True)
    assert not C._is_circle(far, True)                       # 与首位差 > 0.03 不认
    assert not C._is_circle(_R([("口", 0.95), ("日", 0.94), ("目", 0.93), ("○", 0.94)]), True)   # 第 4 名不认
    assert C._is_circle(_R([("○", 0.95)])) and not C._is_circle(_R([]), True)


def test_relaxed_slot_fit_skips_circle_only_with_ext():
    """有圈号而字距不匀、几何拟不上：旧法放弃，`ext` 按格号配（格号差计入前面的圈号格）。"""
    (ln,) = C.parse_lines("#@ h\n　　范睢　　　　　　　　蔡澤")
    units = [_cu(3, 2.4, "范"), _cu(4, 3.1, "雅"), _sym(5, 4.0), _cu(14, 11.2, "察"), _cu(15, 12.6, "澤")]
    assert not C.coord_column(units, ln, relaxed=True).ok
    r = C.coord_column(units, ln, relaxed=True, circle_ext=True)
    assert r.ok
    got = {t[0]: t[3] for t in r.recs}
    assert got["id5"] == "" and [got[f"id{s}"] for s in (3, 4, 14, 15)] == list("范睢蔡澤")


def test_column_units_marks_note_cell_with_two_circles():
    ccol = type("CC", (), {"period": 10.0, "border_top": 0.0,
                           "cells": [type("C", (), {"slot": s, "sub": sb, "y0": s * 10.0 - 10, "y1": s * 10.0})()
                                     for s, sb in ((1, "a"), (1, "b"), (2, "a"), (2, "b"))]})()
    match = type("M", (), {"chars": [_R([("○", .95)], 1, "a", "i1a"), _R([("○", .95)], 1, "b", "i1b"),
                                      _R([("○", .95)], 2, "a", "i2a"), _R([("字", .95)], 2, "b", "i2b")]})()
    us = C.column_units("b", 1, 1, match, ccol, lambda i: "", symbols=True, circle_ext=True)
    assert [u.sym for u in us] == [True, False]
    assert not any(u.sym for u in C.column_units("b", 1, 1, match, ccol, lambda i: "", symbols=True))


def test_circle_ext_off_not_in_params_dump():
    assert "coord_circle_ext" not in AlignRefParams(corpus="x").model_dump()
    assert AlignRefParams(corpus="x", coord_circle_ext=True).model_dump()["coord_circle_ext"] is True


def test_ref_hint_records_dp_cells_without_glyph_evidence_and_changes_nothing_else(tmp_path, monkeypatch):
    """`dp 配上但无字形证据的整理本字只记 ref_hint，不进 coord（GUJI-767）。"""
    from open_guji_cv.core.step import RunContext
    ctx, corpus, page_lines = _setup(tmp_path, monkeypatch, drop=(3, 3), wrong=(3, 10))

    def run(**kw):
        c = RunContext(ctx.book, ctx.store, ctx.cache,
                       params={"align_ref": AlignRefParams(corpus=corpus, coord="on", coord_dp=True, **kw)},
                       log=lambda s: None)
        return AlignRefStep().run_page(c, PAGE)["align_ref"]
    on = run()
    assert 3 in on.coord_cols and "dp" in on.coord_note, on.coord_fallback
    tid = f"{BOOK}:{PAGE}:3:10"
    assert tid not in {c.id for c in on.coord}
    assert on.ref_hint == {tid: page_lines[2][9]}




def test_parse_lines_left_only_note_has_empty_a():
    """`<|左行…>`（guji-markdown 左行单行小注，2026-12-22）：每个单元 a 空、b 是字，读序仍是左行从上到下。"""
    (ln,) = C.parse_lines("甲乙<|左行一二>丙")
    assert [(u.kind, u.a, u.b) for u in ln.units] == [
        ("c", "甲", ""), ("c", "乙", ""), ("n", "", "左"), ("n", "", "行"), ("n", "", "一"), ("n", "", "二"), ("c", "丙", "")]
    assert ln.text == "甲乙左行一二丙"


def test_agree_does_not_count_empty_a_against_empty_carrier():
    """整理本 a 空（左行单行小注）时，没有 a 的格单元不因「空＝空」白得一分；b 对上才记 1，a 非空照旧。"""
    u_left = C.CellUnit("n", 3, 3.0, {"b": "x:1:1:3b"}, {"b": "行"})
    assert C._agree(u_left, C.Unit("n", "", "行")) == 1
    assert C._agree(u_left, C.Unit("n", "", "字")) == 0          # 以前 a 空＝空会得 1
    u_ab = C.CellUnit("n", 3, 3.0, {"a": "x:1:1:3a", "b": "x:1:1:3b"}, {"a": "右", "b": "左"})
    assert C._agree(u_ab, C.Unit("n", "右", "左")) == 2 and C._agree(u_ab, C.Unit("n", "右", "")) == 1
    assert C._dp_score(u_left, C.Unit("n", "", "字"), None) == 0.0
    assert C._dp_score(u_left, C.Unit("n", "", "行"), None) == 1.0


def _cb(slot, g, ch=""):
    """只有左行 b 的夹注单元（左行单行小注，不发假 a 格）。"""
    return C.CellUnit("n", slot, g, {"b": f"id{slot}b"}, {"b": ch})


def test_left_solo_spans_parse():
    assert C.left_solo_spans(["jiazhu_left_solo:9-18", "jiazhu_uneven:3-4", "roster", "jiazhu_left_solo:22-23"]) == [(9, 18), (22, 23)]
    assert C.left_solo_spans(None) == [] and C.left_solo_spans(["jiazhu_left_solo:x-y"]) == []


def test_left_solo_flatten_lets_b_only_cells_match_half_split_ref():
    """光盘版 `<字…>` 没有 | 被劈成前半右行、后半左行；左行单行小注只有 b 格，压平后逐字配上。"""
    (ln,) = C.parse_lines("讀易<兩江總督採進>")
    units = [_cu(1, 1.0, "讀"), _cu(2, 2.0, "易")] + [_cb(3 + i, 3.0 + i, "某") for i in range(6)]
    bad = C.coord_column(units, ln)                               # 不压平：6 个 b 格对 3 个 (a,b) 单元，多出的格被当假格、前 3 格拿到左半的字
    assert not bad.ok or {t[0]: t[3] for t in bad.recs}.get("id3b") != "兩"
    flat = C.left_solo_line(ln, C.left_solo_lens(units, [(3, 8)]))
    r = C.coord_column(units, flat)
    assert r.ok
    got = {t[0]: t[3] for t in r.recs}
    assert [got[f"id{s}b"] for s in range(3, 9)] == list("兩江總督採進")
    assert not any(t[2] == "a" for t in r.recs)


def test_left_solo_line_untouched_without_flag_or_when_lengths_differ():
    (ln,) = C.parse_lines("讀易<兩江總督採進>")
    assert C.left_solo_line(ln, []) is ln                          # 没有旗：同一对象
    assert C.left_solo_line(ln, [20]) is ln                        # 旗段长度对不上这一段整理本夹注：不动
    (ln2,) = C.parse_lines("讀易<|兩江總督採進>")                   # 逐列本新写法本来就是 a 空：压平后逐位相同
    assert [(u.kind, u.a, u.b) for u in C.left_solo_line(ln2, [6]).units] == [(u.kind, u.a, u.b) for u in ln2.units]


# ── col_ref_len：整理本每列字数（2026-12-22，GM2 换包拦截）────────────────
def test_ref_line_len_counts_body_notes_and_placeholders_not_blanks():
    """逐列本：正文＋夹注 a＋夹注 b 都算字，缺字占位算字，空格位不算；a/b 照整理本原样。"""
    raw = "#@ 0001 1-1a h0\n　　元許〓<兩江|採進本>\n"
    (ln,) = [x for x in C.parse_lines(raw) if x.units]
    assert C.ref_line_len(ln, grid=True) == {"n": 8, "n_c": 3, "n_a": 2, "n_b": 3}


def test_ref_line_len_disc_edition_note_halves_are_guessed_so_a_b_none():
    """光盘版小注没有 `|`，右行／左行是按一半猜的：总数 n 照给，n_a、n_b 写 None。"""
    (ln,) = C.parse_lines("讀易私言一卷<兩江總督採進本>")
    r = C.ref_line_len(ln, grid=False)
    assert r["n"] == 6 + 7 and r["n_c"] == 6 and r["n_a"] is None and r["n_b"] is None
    (plain,) = C.parse_lines("元許衡撰")
    assert C.ref_line_len(plain, grid=False) == {"n": 4, "n_c": 4, "n_a": 0, "n_b": 0}


def test_col_ref_len_end_to_end_only_coord_cols_get_integer_n(tmp_path, monkeypatch):
    ctx, corpus, page_lines = _setup(tmp_path, monkeypatch)
    on = AlignRefStep().run_page(_with_params(ctx, corpus, "on"), PAGE)["align_ref"]
    off = AlignRefStep().run_page(_with_params(ctx, corpus, "off"), PAGE)["align_ref"]
    assert off.col_ref_len == {} and "col_ref_len" not in off.model_dump()
    assert on.coord_cols == [1, 2, 3]
    assert {k: v.n for k, v in on.col_ref_len.items()} == {"1": 19, "2": 19, "3": 19}
    assert all(v.src == "coord" and v.n_c == 19 and v.n_a == 0 for v in on.col_ref_len.values())
    lines = [v.line for _k, v in sorted(on.col_ref_len.items())]
    assert lines == [lines[0], lines[0] + 1, lines[0] + 2]
    assert [v.skip_before for _k, v in sorted(on.col_ref_len.items())] == [None, 0, 0]
    # 旧键逐字节不变：只多一个 col_ref_len
    a, b = on.model_dump(), off.model_dump()
    a.pop("col_ref_len")
    for k in ("coord", "coord_cols", "coord_fallback", "coord_note"):
        a.pop(k), b.pop(k)
    for k in ("ref_hint", "cell_ref_kind"):        # 12-24 起 gap_hint 页首尾也给提示：只走文本对位的 off 一侧有，坐标对位一侧（有 coord）跳过
        a.pop(k, None), b.pop(k, None)
    assert a == b


def test_col_ref_len_fallback_column_is_null_with_reason(tmp_path, monkeypatch):
    """走不了坐标对位的列：n 是 None（不是 0），src 写退回原因（只有「格数少于整理本字数」例外，见下一条）。"""
    ctx, corpus, _ = _setup(tmp_path, monkeypatch, wrong=(2, 5), drop=(3, 7))
    on = AlignRefStep().run_page(_with_params(ctx, corpus, "on"), PAGE)["align_ref"]
    for k, v in on.col_ref_len.items():
        if int(k) in on.coord_cols:
            assert isinstance(v.n, int) and v.n > 0
        elif v.src != "col_short":
            assert v.n is None and v.n_c is None and v.src == on.coord_fallback[k]


def test_col_ref_len_short_column_keeps_n_with_col_short_src(tmp_path, monkeypatch):
    """列尾被削（格数少于整理本字数）：坐标对位退回，但整理本行由页级定，n 照写、src=col_short，让下游看出该列少了字。"""
    ctx, corpus, _ = _setup(tmp_path, monkeypatch, drop=(3, 19))
    on = AlignRefStep().run_page(_with_params(ctx, corpus, "on"), PAGE)["align_ref"]
    short = [k for k, v in on.col_ref_len.items() if v.src == "col_short"]
    assert short == ["3"], (on.coord_fallback, on.col_ref_len)
    assert on.col_ref_len["3"].n == 19 and on.col_ref_len["3"].n_c == 19
    assert "3" in on.coord_fallback and on.coord_fallback["3"].startswith(C.COORD_COL_SHORT)


def test_col_ref_len_skip_before_counts_ref_chars_between_present_columns(tmp_path, monkeypatch):
    """第 2 列整列漏切：第 1、3 列对上整理本第 20、22 行，之间跳过第 21 行（19 字）→ 第 3 列 skip_before=19；紧挨的列是 0。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.recog import PageAlignRef
    from open_guji_cv.steps import align_ref as A
    ctx, corpus, _ = _setup(tmp_path, monkeypatch)
    lines, _starts = C.ref_lines(corpus)
    res = PageAlignRef(page=PAGE, coord_cols=[1, 3, 4])
    cols = [NS(col=c, chars=[]) for c in (1, 3, 4)]
    pm = NS(col_line={1: 20, 3: 22, 4: 23})
    cell = NS(slot=1, sub=None, y0=0, y1=100, kind="char")
    cells = NS(column=lambda c: NS(period=100.0, border_top=0.0, cells=[cell], flags=[]))
    monkeypatch.setattr(C, "column_units", lambda *a, **k: [object()])
    A._fill_col_ref_len(res, cols, pm, lines, False, cells, BOOK, PAGE, lambda i: "", {}, False, False)
    got = {k: (v.line, v.skip_before) for k, v in res.col_ref_len.items()}
    assert got == {"1": (20, None), "3": (22, lines[21].n), "4": (23, 0)}
    assert lines[21].n == 19


def test_col_ref_len_empty_column_gets_ref_n_from_leaf_mapping(tmp_path):
    """整列没切出格（glyph_match 里 chars 为空）：逐列本半叶里第 c 列对第 off+c−1 行，页级各列都满足同一个 off 才认，
    写 src=col_empty 的整数 n；整理本空列 n=0 写 None；不出本半叶的列不写；映射不一致整页不写。"""
    from types import SimpleNamespace as NS
    from open_guji_cv.products.kinds.recog import PageAlignRef
    from open_guji_cv.steps import align_ref as A
    raw = ("#@ 0001 1-1a h0\n" + "甲乙丙丁\n" + "戊己庚\n" + "辛壬\n" + "癸\n" + "\n" + "子丑寅卯辰\n"
           + "#@ 0002 1-1b h0\n" + "卯卯卯\n")
    f = tmp_path / "g.txt"
    f.write_text(raw, encoding="utf-8")
    lines, _ = C.ref_lines(str(f))
    assert lines[0].leaf_start and lines[5].n == 5
    cols = [NS(col=1, chars=[1]), NS(col=2, chars=[1])]
    all_cols = [NS(col=1, chars=[1]), NS(col=2, chars=[1]), NS(col=3, chars=[]), NS(col=4, chars=[]),
                NS(col=5, chars=[]), NS(col=6, chars=[]), NS(col=7, chars=[])]
    pm = NS(base=0, col_line={1: 0, 2: 1}, col_shift=0)
    res = PageAlignRef(page=1)
    A._fill_empty_cols(res, cols, pm, lines, True, all_cols)
    got = {k: (v.n, v.line, v.src[:7]) for k, v in res.col_ref_len.items()}
    assert got["3"] == (2, 2, "col_emp") and got["4"] == (1, 3, "col_emp")
    assert got["5"][0] is None and got["5"][1] == 4 and "空列" in res.col_ref_len["5"].src
    assert got["6"] == (5, 5, "col_emp")
    assert "7" not in got            # 第 7 列已经出了本半叶（半叶头在行 7）
    res2 = PageAlignRef(page=1)
    A._fill_empty_cols(res2, cols, NS(base=0, col_line={1: 0, 2: 2}, col_shift=0), lines, True, all_cols)
    assert res2.col_ref_len == {}    # 页级各列映射不一致：不认


# ── 嵌套小注两字母子列（`18aa`，2026-12-22）────────────────────────────────

def test_cell_slot_sub_reads_nested_note_ids():
    from open_guji_cv.steps import align_ref as AR, align_ref_fill as AF
    for iid, want in (("5:56:3:18", (18, "")), ("5:56:3:-1", (-1, "")), ("5:56:3:7a", (7, "a")),
                      ("5:56:3:7b", (7, "b")), ("5:56:3:18aa", (18, "aa")), ("5:56:3:19ab", (19, "ab")),
                      ("5:56:3:7ba", (7, "ba")), ("5:56:3:7bb", (7, "bb"))):
        assert C.cell_slot_sub(iid) == want
        assert (AR._slot_of(iid), AR._sub_of(iid) or "") == want
        assert (AF._slot(iid), AF._sub(iid) or "") == want
    assert AR._sub_of("5:56:3:18") is None and AF._sub("5:56:3:18") is None


def test_cell_slot_sub_rejects_garbage_like_before():
    import pytest
    for bad in ("5:56:3:7abc", "5:56:3:x", "5:56:3:"):
        with pytest.raises(ValueError):
            C.cell_slot_sub(bad)


def test_cell_slot_sub_agrees_with_cellkey_split_slot():
    from open_guji_cv.utils.cellkey import split_slot
    for tail in ("1", "-1", "12a", "12b", "12aa", "12ab", "12ba", "12bb"):
        assert C.cell_slot_sub(f"1:2:3:{tail}") == split_slot(tail)


def test_column_units_gives_up_on_nested_note_column():
    """嵌套小注的列坐标对位只认 a/b 两行：整列放弃（返回空）、走文字对位，不拿一半的格去配。"""
    cells = [(1, ""), (2, "a"), (2, "b"), (3, "aa"), (3, "ab"), (3, "b")]
    ccol = type("CC", (), {"period": 10.0, "border_top": 0.0,
                           "cells": [type("C", (), {"slot": s, "sub": sb, "y0": s * 10.0 - 10, "y1": s * 10.0})()
                                     for s, sb in cells]})()
    match = type("M", (), {"chars": [_R([("字", .95)], s, sb, f"i{s}{sb}") for s, sb in cells]})()
    assert C.column_units("b", 1, 1, match, ccol, lambda i: "") == []
    flat = [c for c in cells if c[0] < 3]
    ccol.cells = [type("C", (), {"slot": s, "sub": sb, "y0": s * 10.0 - 10, "y1": s * 10.0})() for s, sb in flat]
    match.chars = [_R([("字", .95)], s, sb, f"i{s}{sb}") for s, sb in flat]
    assert len(C.column_units("b", 1, 1, match, ccol, lambda i: "")) == 2     # 单字母行为不变：正文格＋一个夹注单元


# ── 夹注一行圈号一行字（汉书 41:10:6，CV4 2026-12-24）────────────────────────────
def _nu(slot, g, a, b, circ=()):
    return C.CellUnit("n", slot, g, {"a": f"id{slot}a", "b": f"id{slot}b"}, {"a": a, "b": b}, circ=frozenset(circ))


def _coord_map(units, ln):
    r = C.coord_column(units, ln, relaxed=True)
    assert r.ok, r.note
    return {t[0]: t[3] for t in r.recs}


def test_circle_in_one_jiazhu_line_takes_no_ref_char_after_fix():
    """整理本「及<楊|伯時>」，刻本夹注右行 a：○、楊；左行 b：伯、時。不补空位时坐标把楊给了圈、后一格记空。"""
    (ln,) = C.parse_lines("及<楊|伯時>")
    units = [_cu(1, 1.0, "及"), _nu(2, 2.0, "○", "伯", {"a"}), _nu(3, 3.0, "楊", "時")]
    bad = _coord_map(units, ln)
    assert (bad["id2a"], bad["id3a"]) == ("楊", "")                      # 旧：差一格
    good = _coord_map(units, C.circle_sub_line(ln, units))
    assert [good[k] for k in ("id1", "id2a", "id2b", "id3a", "id3b")] == ["及", "", "伯", "楊", "時"]


def test_circle_sub_line_handles_b_line_and_two_circles():
    (ln,) = C.parse_lines("<甲乙|丙>")
    units = [_nu(1, 1.0, "甲", "○", {"b"}), _nu(2, 2.0, "乙", "丙"), _nu(3, 3.0, "?", "丁")]
    # 圈号在 b 行：b 行 3 个格 − 1 个圈 = 2，整理本 b 只有 1 字 → 字数对不上，不动
    assert C.circle_sub_line(ln, units) is ln
    (ln2,) = C.parse_lines("<甲乙丙|丁戊>")
    units2 = [_nu(1, 1.0, "甲", "○", {"b"}), _nu(2, 2.0, "乙", "丁"), _nu(3, 3.0, "丙", "戊")]
    got = _coord_map(units2, C.circle_sub_line(ln2, units2))
    assert [got[k] for k in ("id1a", "id1b", "id2a", "id2b", "id3a", "id3b")] == ["甲", "", "乙", "丁", "丙", "戊"]


def test_circle_sub_line_noop_without_circ_or_segment_mismatch():
    (ln,) = C.parse_lines("及<楊|伯時>")
    plain = [_cu(1, 1.0, "及"), _nu(2, 2.0, "楊", "伯"), _nu(3, 3.0, "?", "時")]
    assert C.circle_sub_line(ln, plain) is ln                            # 没有圈号格：同一对象
    two_runs = [_nu(1, 1.0, "○", "伯", {"a"}), _cu(2, 2.0, "及"), _nu(3, 3.0, "楊", "時")]
    assert C.circle_sub_line(ln, two_runs) is ln                         # 格 2 段、整理本 1 段：不动


def test_column_units_marks_circle_in_one_jiazhu_line_only():
    from types import SimpleNamespace as NS
    def _m(slot, sub, cands):
        return NS(id=f"{BOOK}:{PAGE}:1:{slot}{sub}", slot=slot, sub=sub, candidates=cands)
    match_col = NS(chars=[_m(1, "a", [("○", 0.98)]), _m(1, "b", [("伯", 0.99)]),
                          _m(2, "a", [("○", 0.98)]), _m(2, "b", [("○", 0.98)])])
    cells_col = NS(period=1.0, border_top=0.0, cells=[NS(slot=s, sub=sub, y0=s - 1.0, y1=float(s)) for s in (1, 2) for sub in ("a", "b")])
    units = C.column_units(BOOK, PAGE, 1, match_col, cells_col, lambda i: "", symbols=True, circle_ext=True)
    assert units[0].circ == frozenset({"a"}) and not units[0].sym
    assert units[1].sym and not units[1].circ                            # 两行都是圈：照旧 sym


def test_circle_sub_line_keeps_gap_in_middle_of_other_row():
    """CV0 12-24：圈号在 a 行时，b 行整理本字位中间的空位不能被压掉（原来按「非空字」重排，b 行后面的字往前挪一格、a/b 错开）。
    解析器不会产出这种整理本行，直接造单元；整理本 a 行「甲丙」、b 行「乙 空 戊」，格 a 行第 1 格是圈。"""
    u = C._unit
    ln = C.RefLine(idx=0, units=[u("n", "甲", "乙"), u("n", "丙", ""), u("n", "", "戊")], han_start=0, text="甲丙乙戊")
    units = [_nu(1, 1.0, "○", "?", {"a"}), _nu(2, 2.0, "?", "?"), _nu(3, 3.0, "?", "?")]
    got = _coord_map(units, C.circle_sub_line(ln, units))
    assert [got[k] for k in ("id1a", "id2a", "id3a")] == ["", "甲", "丙"]
    assert [got[k] for k in ("id1b", "id2b", "id3b")] == ["乙", "", "戊"]             # b 行空位保持在第 2 格


def test_circle_sub_line_gap_counts_as_cell_in_circle_row():
    """圈号行自己中间有空位：空位对应一个空格，字位数要连空位一起算；对不上仍不动。"""
    u = C._unit
    ln = C.RefLine(idx=0, units=[u("n", "甲", "x"), u("n", "", "y"), u("n", "乙", "z")], han_start=0, text="甲乙xyz")
    ok = [_nu(1, 1.0, "○", "?", {"a"}), _nu(2, 2.0, "?", "?"), _nu(3, 3.0, "?", "?"), _nu(4, 4.0, "?", "?")]   # a：4 格 − 1 圈 = 3 位（甲 空 乙）
    got = _coord_map(ok, C.circle_sub_line(ln, ok))
    assert [got[f"id{i}a"] for i in (1, 2, 3, 4)] == ["", "甲", "", "乙"]
    bad = [_nu(1, 1.0, "○", "?", {"a"}), _nu(2, 2.0, "?", "?"), _nu(3, 3.0, "?", "?")]                        # a：3 格 − 1 圈 = 2 ≠ 3 位
    assert C.circle_sub_line(ln, bad) is ln


def test_col_ref_len_tolerates_cell_without_candidates(monkeypatch):
    """列里有一格认字没给任何候选（carrier → None，殿本 28:18:7:22）：不许让整页 4a 报 TypeError。"""
    from types import SimpleNamespace as NS

    from open_guji_cv.steps.align_ref import _fill_col_ref_len
    (ln,) = C.parse_lines("元許衡撰")
    monkeypatch.setattr(C, "column_units", lambda *a, **k: [object()])
    res = NS(coord_cols=[1], coord_fallback={}, col_ref_len={})
    cc = NS(col=1, chars=[NS(id="x", candidates=[])])
    _fill_col_ref_len(res, [cc], NS(col_line={1: 0}), [ln], False, NS(column=lambda c: NS(flags=[])), BOOK, PAGE,
                      lambda rid: None, {1: "coord_dp"}, False, False)
    assert res.col_ref_len["1"].n == 4
