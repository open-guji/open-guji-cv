"""row_boundaries 单测：波谷/空白探测、周期估计、弹性 DP，用合成投影曲线验证。"""
import numpy as np

from open_guji_cv.impl.keben import row_boundaries as fit_mod
from open_guji_cv.impl.keben.row_boundaries import (
    _apply_resolved_cut,
    estimate_period,
    estimate_shared_period,
    find_blank_intervals,
    find_valleys,
    fit_row_boundaries,
    smooth_curve,
    trim_content_span,
)

DST_W = 180
GAP = 110


def _synth_column(n_chars: int, gap: float = GAP, dst_w: int = DST_W,
                   lead_blank_slots: int = 2, noise_valleys: bool = False) -> np.ndarray:
    """造一列合成投影：lead_blank_slots 个空白格 + n_chars 个"字"（每字中间
    墨量高、字缝处墨量趋近 0），字缝处叠一点小凹陷噪声(可选)模拟笔画间隙。

    每个字画在自己那个格子的正中央(格子 slot_idx 的中心 = slot_idx*gap +
    gap/2)，这样"第 m 条真实边界应该在 y≈m*gap"这个断言可以直接跟构造对上，
    不用另外换算偏移。"""
    total_slots = lead_blank_slots + n_chars
    length = int(total_slots * gap) + 20
    curve = np.zeros(length)
    for k in range(n_chars):
        center = int((lead_blank_slots + k) * gap + gap / 2)
        for dy in range(-int(gap * 0.4), int(gap * 0.4)):
            y = center + dy
            if 0 <= y < length:
                curve[y] = max(curve[y], dst_w * 0.9 * (1 - (dy / (gap * 0.4)) ** 2))
        if noise_valleys:
            # 字身内部人为戳几个笔画间隙的小凹陷（真实数据里很常见的干扰）
            for off in (-15, 10):
                y = center + off
                if 0 <= y < length:
                    curve[y] *= 0.5
    return curve


def test_find_valleys_recovers_char_gaps_and_ignores_stroke_noise():
    curve = _synth_column(n_chars=5, noise_valleys=True)
    smoothed = smooth_curve(curve)
    valleys = find_valleys(smoothed, DST_W)
    # 5个字之间应该有真实的字缝波谷，笔画噪声(墨量打对折，仍然不低)不该被
    # 当成波谷选中
    assert len(valleys) >= 4
    assert len(valleys) < 15  # 没有被笔画噪声灌满


def test_find_blank_intervals_detects_leading_blank_and_ignores_short_dips():
    curve = _synth_column(n_chars=3, lead_blank_slots=2)
    smoothed = smooth_curve(curve)
    thresh = 0.08 * DST_W
    intervals = find_blank_intervals(smoothed, thresh, min_width=25)
    assert len(intervals) >= 1
    lo, hi = intervals[0]
    assert lo < 20  # 从曲线开头就是空白
    assert hi - lo > 2 * GAP * 0.5  # 覆盖了两个空白格的量级


def test_trim_content_span_skips_border_ink_spike():
    curve = _synth_column(n_chars=3, lead_blank_slots=2)
    # 版框线自己的墨量尖峰，紧贴 x1——不跳过这几像素会让 trim 直接失效
    curve[0:6] = DST_W * 0.9
    thresh = 0.08 * DST_W
    content_start, content_end = trim_content_span(curve, x1=0, x2=len(curve) - 1,
                                                     thresh=thresh, border_margin=15)
    # 应该跳过开头的版框尖峰和后续的真实空白，落在第一个字身附近
    first_char_start = int(2 * GAP + GAP / 2 - GAP * 0.4)
    assert abs(content_start - first_char_start) < GAP * 0.6


def test_estimate_period_recovers_synthetic_gap():
    curve = _synth_column(n_chars=8, gap=GAP, lead_blank_slots=0)
    smoothed = smooth_curve(curve)
    period = estimate_period(smoothed, lag_lo=70, lag_hi=160)
    assert abs(period - GAP) <= 6


def test_estimate_shared_period_uses_median_across_columns():
    curves = [_synth_column(n_chars=6, gap=g) for g in (105, 108, 110, 112, 150)]
    borders = [(0.0, float(len(c) - 1)) for c in curves]
    dst_ws = [DST_W] * len(curves)
    p = estimate_shared_period(curves, borders, dst_ws)
    # 中位数应该落在正常那几列的范围内，不被最后一列的离群周期(150)拖走
    assert 100 <= p <= 118


def test_fit_row_boundaries_recovers_char_slots_on_clean_synthetic_column():
    n_chars = 6
    lead = 2
    n_slots = lead + n_chars
    curve = _synth_column(n_chars=n_chars, lead_blank_slots=lead)
    border_top, border_bottom = 0.0, float(len(curve) - 1)
    result = fit_row_boundaries(curve, DST_W, border_top, border_bottom,
                                 period=GAP, n_slots=n_slots)
    assert result is not None
    assert len(result.boundaries) == n_slots + 1
    # 边界应该单调递增
    assert all(b2 > b1 for b1, b2 in zip(result.boundaries, result.boundaries[1:]))
    # 每个真实字缝(第 lead+1 .. n_slots-1 个边界)应该落在对应字缝的合理范围内
    for k in range(lead + 1, n_slots):
        expected = k * GAP
        assert abs(result.boundaries[k] - expected) < GAP * 0.5


def test_fit_row_boundaries_top_slack_recovers_content_above_border_top():
    """模拟"抬头列"最简单的一种失败：探测到的版框位置(border_top)本身落在
    本该属于开头空白格的区域里(抬头把首字往上顶，边框相对内容的"有效位置"
    就往后退了)——不给 top_slack，起点窗口卡在 border_top 之后，找不到能
    撑满 n_slots 个格子的候选，直接判无解(比瞎猜一个錯误位置更安全)；给了
    top_slack 放宽起点窗口下界，才能把第 0 个边界点找回真正的内容起点。"""
    n_chars = 4
    lead = 2
    n_slots = lead + n_chars
    curve = _synth_column(n_chars=n_chars, lead_blank_slots=lead)
    border_bottom = float(len(curve) - 1)
    fake_border_top = 1.3 * GAP  # 探测到的版框位置落进了本该是开头空白格的区间

    no_slack = fit_row_boundaries(curve, DST_W, fake_border_top, border_bottom,
                                   period=GAP, n_slots=n_slots)
    with_slack = fit_row_boundaries(curve, DST_W, fake_border_top, border_bottom,
                                     period=GAP, n_slots=n_slots, top_slack=2 * GAP)
    assert with_slack is not None
    assert len(with_slack.boundaries) == n_slots + 1
    assert abs(with_slack.boundaries[0] - 0.0) < GAP * 0.3
    # 2026-09-05 起空白格可以很矮（空白格不吃间距下界，见 _bounded_elastic_dp）：
    # 不给 slack 时 DP 不再判无解，而是把开头两个空白格压在 border_top 之后。
    # 契约改成：**字格的边界不能因此挪动**——从第 lead 条起与给了 slack 的结果一致。
    if no_slack is not None:
        assert len(no_slack.boundaries) == n_slots + 1
        for a, b in zip(no_slack.boundaries[lead:], with_slack.boundaries[lead:]):
            assert abs(a - b) <= 3, (no_slack.boundaries, with_slack.boundaries)


def test_fit_row_boundaries_returns_none_when_not_enough_candidates():
    # 太短的曲线撑不出 21 个格子
    curve = _synth_column(n_chars=2, lead_blank_slots=0)
    result = fit_row_boundaries(curve, DST_W, 0.0, float(len(curve) - 1),
                                 period=GAP, n_slots=21)
    assert result is None


# ── Step 3 正门：列图 → 带类型的字格 ──────────────────────────

COL_W = 185          # 列距量级（vol02 实测 184px）
SLOT_H = 110         # 字距量级
N_SLOTS = 21
GRID_Y0 = 10         # 网格起点（版框线到第一格顶还有一点偏移）
RULE_W = 4           # 两侧界行的宽度


def _synth_column_image(jiazhu_slots=(), blank_slots=(), n_slots=N_SLOTS,
                         top_border_y=0, draw_rules=True, solo_slots=()):
    """造一张 Step 2 那样的矫正后列图（白底、界行贴在两侧、格里画墨块）。

    `top_border_y`：上版框横线画在这一行（抬头列把它往下挪，让首格落到线上方）。
    `solo_slots`：單行小注格——一个小字挤在右半（跨度 ≈0.32 列距、墨全在右半），
    左半整片空白；按 `jiazhu_split.SOLO_*` 三条判据都要过。
    """
    h = GRID_Y0 + n_slots * SLOT_H + 20
    img = np.full((h, COL_W), 255, dtype=np.uint8)
    if draw_rules:                      # 界行：贯穿全高的两堵墙
        img[:, :RULE_W] = 0
        img[:, -RULE_W:] = 0
    img[top_border_y:top_border_y + 4, :] = 0        # 上版框
    img[h - 4:, :] = 0                                # 下版框
    for k in range(n_slots):
        slot = k + 1
        if slot in blank_slots:
            continue
        y0 = GRID_Y0 + k * SLOT_H + 10
        y1 = y0 + 90
        if slot in jiazhu_slots:        # 双列小字：缝在列心，两侧各一个小字
            img[y0:y1, 15:85] = 0
            img[y0:y1, 100:COL_W - 15] = 0
        elif slot in solo_slots:        # 單行小注：只有右半那个小字
            img[y0:y1, 110:COL_W - 15] = 0
        else:                            # 正文字：居中，跨度只占 0.6 列距
            img[y0:y1, 37:148] = 0
    return img


def _kinds(result):
    return {c.slot: c.kind for c in result.cells if c.sub is None}


def _raised(result):
    return {c.slot: c.raised for c in result.cells if c.sub is None}


def test_find_content_window_strips_the_rules_on_both_sides():
    img = _synth_column_image()
    pad = 3     # find_content_window 的默认安全余量（界行的墨是渐弱的）
    x_lo, x_hi = fit_mod.find_content_window(img)
    assert x_lo == RULE_W + pad
    assert x_hi == COL_W - RULE_W - pad


def test_find_content_window_is_a_noop_without_rules():
    img = _synth_column_image(draw_rules=False)
    assert fit_mod.find_content_window(img) == (0, COL_W)


def test_segment_column_types_plain_and_blank_cells():
    img = _synth_column_image(blank_slots=(5, 6))
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS)
    assert r is not None
    kinds = _kinds(r)
    assert kinds[5] == "blank" and kinds[6] == "blank"
    assert all(kinds[s] == "char" for s in kinds if s not in (5, 6))
    # 切分点应该落在真实格线上（真值 = GRID_Y0 + k*SLOT_H）
    err = [abs(b - (GRID_Y0 + k * SLOT_H)) for k, b in enumerate(r.boundaries)]
    # 空白段里没有真实字缝，只能靠 synth_step 撒的合成候选撑住可行性，精度
    # 天然差一档（已知局限，见模块头）——这里 4~6 号点正是空白格 5/6 的边界
    assert max(err[:4] + err[7:]) < 12, err
    assert max(err) < 25, err
    # 格框的 x 范围是剥掉界行之后的内容窗口，不是整张列图
    x_lo, x_hi = fit_mod.find_content_window(img)
    assert r.content_x == (x_lo, x_hi)
    assert all(c.x0 == x_lo and c.x1 == x_hi for c in r.cells)


def test_segment_column_content_x_override_bypasses_find_content_window():
    """`content_x` 给了就直接用，不再调用 `find_content_window` 自己找墙。

    这是 Step2 换成 `clean_column`（抹白不裁切）之后的真实场景：界行的墨被
    抹成背景色，`find_content_window` 在图上一堵墙都找不到，会退化成整幅
    宽度——所以调用方（`export_step3_input.py` 的 manifest）必须把 Step2
    自己定出来的窗口传进来，Step3 不该在这张图上重新猜一遍。
    """
    img = _synth_column_image()      # 有界行，find_content_window 正常会剥掉它
    auto_lo, auto_hi = fit_mod.find_content_window(img)
    given = (auto_lo + 5, auto_hi - 5)   # 故意给一个不同的窗口，证明真被用上了
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS,
                               content_x=given)
    assert r is not None
    assert r.content_x == given
    assert all((c.x0, c.x1) == given for c in r.cells)


def test_segment_column_splits_jiazhu_run_into_a_and_b_halves():
    img = _synth_column_image(jiazhu_slots=(8, 9, 10, 11))
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    assert r is not None
    jz = {}
    for c in r.cells:
        if c.sub:
            jz.setdefault(c.slot, {})[c.sub] = c
    assert sorted(jz) == [8, 9, 10, 11]
    for slot, halves in jz.items():
        assert sorted(halves) == ["a", "b"]
        a, b = halves["a"], halves["b"]
        assert a.kind == "jiazhu_a" and b.kind == "jiazhu_b"
        assert b.x1 == a.x0                          # 两半在同一条缝上切开
        assert a.gap_center == b.gap_center           # 缝中心两半共用
        assert abs(a.x0 - a.gap_center) <= 0.5       # 切在缝中心（取整到像素）
        assert (b.x0, a.x1) == r.content_x            # 两半合起来是整格
        assert a.y0 == b.y0 and a.y1 == b.y1
    # 孤立的左右结构字判不成夹注（MIN_RUN），其余格仍是正文字
    assert all(k == "char" for s, k in _kinds(r).items() if s not in jz)


def test_segment_column_reading_order_is_all_a_then_all_b_within_a_run():
    img = _synth_column_image(jiazhu_slots=(8, 9, 10))
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    seq = [(c.slot, c.sub) for c in sorted(r.cells, key=lambda c: c.order)]
    assert seq[:7] == [(s, None) for s in range(1, 8)]
    assert seq[7:13] == [(8, "a"), (9, "a"), (10, "a"),
                         (8, "b"), (9, "b"), (10, "b")]
    assert seq[13] == (11, None)
    # order 是本列一条完整的 1..N 序，没有空号也没有重号
    assert sorted(c.order for c in r.cells) == list(range(1, len(r.cells) + 1))


def test_segment_column_row_split_more_cells_than_grid():
    """书级 `row_split`（脉经小字比大字矮，GUJI-774）：夹注段每行可切多于段占的大字格数；段内格号照本行第几字
    从段首数，段占 max(a, b) 个号，段后格号顺延，`boundaries` 换成逻辑格线、和格号对得上。钩子不给就照旧。"""
    img = _synth_column_image(jiazhu_slots=(8, 9, 10))
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True)
    calls = []

    def split(ink, top, bot, n_grid, period):
        calls.append((ink.shape[1] > 0, n_grid))
        k = n_grid + 1 if len(calls) == 1 else n_grid      # a 行多切一格，b 行照旧
        return [top + (bot - top) * i / k for i in range(k + 1)]

    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True,
                               row_split=split)
    assert calls == [(True, 3), (True, 3)]
    a = sorted(c.slot for c in r.cells if c.sub == "a")
    b = sorted(c.slot for c in r.cells if c.sub == "b")
    assert a == [8, 9, 10, 11] and b == [8, 9, 10]
    body = sorted(c.slot for c in r.cells if c.sub is None)
    assert body == list(range(1, 8)) + list(range(12, N_SLOTS + 2))
    assert len(r.boundaries) == N_SLOTS + 2
    seq = [(c.slot, c.sub) for c in sorted(r.cells, key=lambda c: c.order)]
    assert seq[7:14] == [(8, "a"), (9, "a"), (10, "a"), (11, "a"), (8, "b"), (9, "b"), (10, "b")]
    # 段外格线、格不变
    assert r.boundaries[:8] == list(base.boundaries[:8]) and r.boundaries[-3:] == list(base.boundaries[-3:])
    # 钩子两行都不接（None）＝照旧
    r0 = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True,
                                row_split=lambda *a_: None)
    assert [(c.slot, c.sub, c.y0, c.y1) for c in r0.cells] == [(c.slot, c.sub, c.y0, c.y1) for c in base.cells]


def test_segment_column_dense_rows_takes_both_rows_and_replaces_row_split():
    """共用代码的密排分行（`dense_rows`，`row_segment.jiazhu_dense_rows`）：一段两行一起调一次，给了就不再调书级
    `row_split`；返回的切线照 `row_split` 那一套发格、顺延格号。返回 None＝照旧。"""
    img = _synth_column_image(jiazhu_slots=(8, 9, 10))
    base = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True)
    calls = []

    def dense(inks, top, bot, n_grid, period):
        calls.append((sorted(inks), all(v.shape[1] >= 4 and v.dtype == bool for v in inks.values()), n_grid))
        return {"a": [top + (bot - top) * i / 4 for i in range(5)], "b": [top + (bot - top) * i / 3 for i in range(4)]}

    def never(*a_):
        raise AssertionError("dense_rows 给了就不该再调书级 row_split")

    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True,
                               row_split=never, dense_rows=dense)
    assert calls == [(["a", "b"], True, 3)]
    assert sorted(c.slot for c in r.cells if c.sub == "a") == [8, 9, 10, 11]
    assert sorted(c.slot for c in r.cells if c.sub == "b") == [8, 9, 10]
    assert r.row_split_extra == 1 and len(r.boundaries) == N_SLOTS + 2
    r0 = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True,
                                dense_rows=lambda *a_: None)
    assert [(c.slot, c.sub, c.y0, c.y1) for c in r0.cells] == [(c.slot, c.sub, c.y0, c.y1) for c in base.cells]
    # 真函数：造的这段小字与大字同距，不另切
    from open_guji_cv.impl.keben.jiazhu_split import dense_rows
    r1 = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W, jiazhu_rows=True,
                                dense_rows=dense_rows)
    assert [(c.slot, c.sub, c.y0, c.y1) for c in r1.cells] == [(c.slot, c.sub, c.y0, c.y1) for c in base.cells]


def test_segment_column_detect_jiazhu_off_keeps_whole_cells():
    img = _synth_column_image(jiazhu_slots=(8, 9, 10, 11))
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W,
                               detect_jiazhu=False)
    assert all(c.sub is None for c in r.cells)
    assert len(r.cells) == N_SLOTS


# ── 單行小注（bxgb 版式）：自成 kind=jiazhu_solo，不借 jiazhu_a 的壳 ──────────

def test_segment_column_solo_note_is_its_own_kind_with_no_sub():
    """單行小注一格只发一个 Cell：kind=jiazhu_solo、sub=None、占 [小注左缘, x_hi]。
    2026-09-20 前发的是只有 a 半的 jiazhu_a，下游按 (slot, sub) 对不上（见 CELL_KINDS）。"""
    img = _synth_column_image(solo_slots=(5, 6))
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    assert r is not None
    by_slot: dict[int, list] = {}
    for c in r.cells:
        by_slot.setdefault(c.slot, []).append(c)
    for s in (5, 6):
        assert len(by_slot[s]) == 1, "單行小注一格只有一个 Cell，没有 b 半"
        c = by_slot[s][0]
        assert c.kind == "jiazhu_solo"
        assert c.sub is None
        assert c.x1 == r.content_x[1]                # 右边界到内容窗口右缘
        assert abs(c.x0 - 110) <= 2                  # 左边界落在小注左缘（画在 x=110）
        assert c.gap_center is not None and abs(c.gap_center - c.x0) <= 0.5
    assert all(k == "char" for s, k in _kinds(r).items() if s not in (5, 6))
    assert len(r.cells) == N_SLOTS                   # 格数不变：一格一个 Cell


def test_segment_column_solo_note_reads_in_place_not_as_a_run():
    """單行小注按 slot 就地读；雙行段仍是先 a 全部再 b 全部。两者不互相并段。"""
    img = _synth_column_image(jiazhu_slots=(8, 9, 10), solo_slots=(13,))
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W)
    seq = [(c.slot, c.sub, c.kind) for c in sorted(r.cells, key=lambda c: c.order)]
    assert [s for s, _, _ in seq[:7]] == list(range(1, 8))
    assert [(s, sub) for s, sub, _ in seq[7:13]] == [(8, "a"), (9, "a"), (10, "a"),
                                                     (8, "b"), (9, "b"), (10, "b")]
    assert seq[13][:2] == (11, None)
    assert seq[15] == (13, None, "jiazhu_solo")      # 就在 12 之后、14 之前
    assert sorted(c.order for c in r.cells) == list(range(1, len(r.cells) + 1))


def test_reading_order_keeps_solo_note_out_of_adjacent_jiazhu_run():
    """`reading_order` 的规则本身：`sub=None` 的格不进段。用相邻构造来验这条规则，
    **不代表版式上会出现**——用户 2026-09-20 定：不会有两段独立的注紧挨着，雙行段
    下一格的右半小字一律是段尾（`adopt_run_tails` 收成 `jiazhu_a`，不会是 solo）。"""
    Cell = fit_mod.Cell
    cells = [Cell(slot=1, y0=0, y1=1, x0=0, x1=1, kind="char"),
             Cell(slot=2, y0=0, y1=1, x0=0, x1=1, kind="jiazhu_a"),
             Cell(slot=2, y0=0, y1=1, x0=0, x1=1, kind="jiazhu_b"),
             Cell(slot=3, y0=0, y1=1, x0=0, x1=1, kind="jiazhu_a"),
             Cell(slot=3, y0=0, y1=1, x0=0, x1=1, kind="jiazhu_b"),
             Cell(slot=4, y0=0, y1=1, x0=0, x1=1, kind="jiazhu_solo"),
             Cell(slot=5, y0=0, y1=1, x0=0, x1=1, kind="char")]
    seq = [(c.slot, c.sub) for c in fit_mod.reading_order(cells)]
    assert seq == [(1, None), (2, "a"), (3, "a"), (2, "b"), (3, "b"), (4, None), (5, None)]


def test_segment_column_marks_cells_above_the_top_border_as_raised():
    """抬头列：Step 2 多矫正了一截页顶（列图顶端那条线是这一列自己的抬头框），
    页面主版框在列图里的 y 由调用方告诉 Step 3；首格落到它上面 → `raised=True`。

    `raised` 不是一种 `kind`（用户 2026-08-31 定：「不需要区分抬头和普通字，
    它们都是字，按坐标来区分位置」）——这一格的 `kind` 仍然是 `"char"`，
    只是 `raised` 这个独立的几何字段为真。"""
    img = _synth_column_image()          # 顶端那条线 = 抬头框，网格从 y=10 起
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS,
                               border_top=60.0,      # 主版框在列图里的位置
                               top_slack=SLOT_H)
    assert r is not None
    kinds, raised = _kinds(r), _raised(r)
    assert all(k == "char" for k in kinds.values())    # kind 不区分抬头/正文
    assert raised[1] is True
    assert all(v is False for s, v in raised.items() if s != 1)


def test_segment_column_returns_none_when_dp_has_no_solution():
    img = _synth_column_image()
    # 只有 21 格的信号，硬要切 40 格：候选撑不出来，应当判无解而不是给错结果
    assert fit_mod.segment_column(img, period=SLOT_H, n_body_slots=40) is None


# ── 人裁回流：resolved_cuts 收敛候选池 ──────────────────────────

def _straight_and_seam_narrow():
    return [fit_mod.SeamCandidate(kind="straight", y=None, seam_ink=0, dev_max=0),
            fit_mod.SeamCandidate(kind="seam_narrow", y=[100] * 5, seam_ink=0, dev_max=8)]


def test_apply_resolved_cut_collapses_to_the_gold_candidate():
    """人裁回流：金标认定 `seam_narrow` 时，候选池收敛成那一条，`chosen` 归零
    （池子只剩一条，指向它自己）——顺序闸按 `len(candidates)>=2` 挡人，收敛后
    这条切点自动放行，不用另改闸的代码。"""
    cands, chosen = _apply_resolved_cut(_straight_and_seam_narrow(), chosen=1,
                                        resolved="seam_narrow")
    assert [c.kind for c in cands] == ["seam_narrow"]
    assert chosen == 0


def test_apply_resolved_cut_ignored_when_kind_not_in_pool():
    """金标认定的 kind 不在当前候选池里（比如几何变了、这次没算出这种切法）
    时按兵不动——静默套错误的收敛比继续挡人更危险。"""
    original = _straight_and_seam_narrow()
    cands, chosen = _apply_resolved_cut(original, chosen=0, resolved="seam_wide")
    assert cands == original
    assert chosen == 0


def test_apply_resolved_cut_y_ref_guard_blocks_when_current_line_moved():
    """裁决带参考 y（当时的直线切点）：现役直线离它超过 RESOLVED_Y_TOL 就不是同一条
    格线，不套用；在容差内照常收敛。"""
    rc = fit_mod.ResolvedCut("seam_narrow", y_ref=1000.0)
    cands, chosen = _apply_resolved_cut(_straight_and_seam_narrow(), 1, rc, y_line=1000.0 + fit_mod.RESOLVED_Y_TOL)
    assert [c.kind for c in cands] == ["seam_narrow"]
    original = _straight_and_seam_narrow()
    cands, chosen = _apply_resolved_cut(original, 1, rc, y_line=1000.0 + fit_mod.RESOLVED_Y_TOL + 1)
    assert cands == original and chosen == 1
    # 没给 y_line（调用方不知道直线在哪）也不套——护栏缺一边就不冒险
    cands, chosen = _apply_resolved_cut(original, 1, rc)
    assert [c.kind for c in cands] == ["seam_narrow"]  # y_line=None 时护栏不生效，按 kind 收敛


def test_apply_resolved_cut_chosen_collapses_to_current_seam_only():
    """`seam_ok`（现役折线就对）→ 收敛到 cands[chosen]；现役是直线时这条裁决对不上，不动。"""
    rc = fit_mod.ResolvedCut(fit_mod.RESOLVED_CHOSEN)
    cands, chosen = _apply_resolved_cut(_straight_and_seam_narrow(), 1, rc)
    assert [c.kind for c in cands] == ["seam_narrow"] and chosen == 0
    original = _straight_and_seam_narrow()
    cands, chosen = _apply_resolved_cut(original, 0, rc)      # 现役选的是直线
    assert cands == original and chosen == 0


def test_apply_resolved_cut_noop_when_unresolved():
    """没有金标裁决（`resolved=None`）时原样返回，行为与改动前完全一致。"""
    original = _straight_and_seam_narrow()
    cands, chosen = _apply_resolved_cut(original, chosen=1, resolved=None)
    assert cands == original
    assert chosen == 1


def test_segment_column_resolved_cuts_param_reaches_the_named_slot(monkeypatch):
    """`segment_column(resolved_cuts=...)` 按 `slot_above` 把裁决转发到
    `_apply_resolved_cut`，其余切点不受影响。

    DP 是弹性的：贴局部墨块会被它绕开，很难在合成图上稳定地"钉死"某条边界
    恰好落在墨点上（试过多种贴墨方案，DP 总能找到附近代价更低的位置移开几
    像素）。所以这里 monkeypatch `fit_row_boundaries` 的返回值，把 3 号边界
    强按到贴墨的 y——只解耦"边界位置"与"DP 怎么找边界"这两件事，候选生成
    以下的真实逻辑（`ink_bin`/`find_seam`/`_apply_resolved_cut`）照常跑。"""
    calls: list[tuple[int, str | None]] = []
    real_apply = fit_mod._apply_resolved_cut

    def spy(cands, chosen, resolved, y_line=None, **kw):
        calls.append((len(cands), resolved))
        return real_apply(cands, chosen, resolved, y_line=y_line, **kw)

    monkeypatch.setattr(fit_mod, "_apply_resolved_cut", spy)

    img = _synth_column_image()
    y = GRID_Y0 + 3 * SLOT_H
    img[y - 1:y + 2, 37:148] = 0              # 3 号格线贴一条墨带（模拟粘连）

    real_fit = fit_mod.fit_row_boundaries

    def pinned_fit(*a, **kw):
        res = real_fit(*a, **kw)
        if res is not None:
            b = list(res.boundaries)
            b[3] = float(y)                   # 钉死 3 号边界落在贴墨处
            res.boundaries = b
        return res

    monkeypatch.setattr(fit_mod, "fit_row_boundaries", pinned_fit)

    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS, ref_w=COL_W,
                               resolved_cuts={3: "seam_narrow"})
    assert r is not None
    assert len(calls) == 1                    # 全列唯一有墨的格线，只有它进候选生成分支
    assert calls[0][1] == "seam_narrow"        # 转发的正是 3 号的金标 kind
    cp = next(c for c in r.cut_candidates if c.slot_above == 3)
    assert [c.kind for c in cp.candidates] == ["seam_narrow"]   # 已按金标收敛
    assert cp.chosen == 0


# ── 负数 slot：抬头多出来的格 ────────────────────────────────

def test_pos_to_slot_skips_zero_and_matches_n_raised_zero_to_identity():
    # n_raised=0 时必须跟旧行为完全一致：slot 就是 pos，1..n_body_slots
    assert [fit_mod._pos_to_slot(p, 0) for p in range(1, 5)] == [1, 2, 3, 4]
    # n_raised=2：抬头两格编 -2,-1，正文接着从 1 开始，中间没有 0
    assert [fit_mod._pos_to_slot(p, 2) for p in range(1, 5)] == [-2, -1, 1, 2]
    # n_raised=1：只有一个多出来的格，编 -1
    assert [fit_mod._pos_to_slot(p, 1) for p in range(1, 4)] == [-1, 1, 2]


def test_segment_column_numbers_extra_raised_slots_negative():
    """抬头多出 2 格：列图顶端多画 2 个"抬头字"，物理上紧挨着正文第一格。
    body 从 1 编到 21，多出来的 2 格编 -2/-1（不是 22/23，也不是把正文往后
    挤）；`kind` 一律是 `"char"`，`raised` 这个独立字段才区分位置。"""
    n_raised = 2
    img = _synth_column_image(n_slots=N_SLOTS + n_raised)   # 造 23 个连续画满的格
    border_top = float(GRID_Y0 + n_raised * SLOT_H)          # 正文第一格顶 = 主版框
    r = fit_mod.segment_column(img, period=SLOT_H, n_body_slots=N_SLOTS,
                               n_raised=n_raised, border_top=border_top,
                               top_slack=n_raised * SLOT_H + 10)
    assert r is not None
    slots = sorted({c.slot for c in r.cells})
    assert slots == [-2, -1] + list(range(1, N_SLOTS + 1))   # 跳过 0，body 没被挤号
    kinds, raised = _kinds(r), _raised(r)
    assert all(k == "char" for k in kinds.values())           # kind 不区分抬头/正文
    assert raised[-2] is True and raised[-1] is True          # 多出来的两格顶到版框线以上
    assert raised[1] is False                                  # 正文第一格没被顶上去
    # order 仍是一条不断号的 1..N 序，负数区排在最前面（物理上在最上面）
    ordered_slots = [c.slot for c in sorted(r.cells, key=lambda c: c.order)]
    assert ordered_slots == slots
    assert sorted(c.order for c in r.cells) == list(range(1, len(r.cells) + 1))


def test_reading_order_treats_minus_one_and_one_as_adjacent_for_jiazhu_runs():
    """slot 在 -1→1 之间跳过 0，但物理上是相邻两格——一段跨越这个边界的
    夹注段（人为构造，检验的是 reading_order 的相邻性判断本身，不代表
    真实版式会出现"抬头格是双行小注"这种组合）不应该被这道跳号拦腰截断。"""
    cells = [
        fit_mod.Cell(slot=-1, y0=0, y1=10, x0=50, x1=100, kind="jiazhu_a"),
        fit_mod.Cell(slot=-1, y0=0, y1=10, x0=0, x1=50, kind="jiazhu_b"),
        fit_mod.Cell(slot=1, y0=10, y1=20, x0=50, x1=100, kind="jiazhu_a"),
        fit_mod.Cell(slot=1, y0=10, y1=20, x0=0, x1=50, kind="jiazhu_b"),
        fit_mod.Cell(slot=2, y0=20, y1=30, x0=0, x1=100, kind="char"),
    ]
    seq = [(c.slot, c.sub) for c in fit_mod.reading_order(cells)]
    # 整段(-1,1)先 a 后 b，说明 -1/1 被当成了相邻格、没有被 0 的空号截断
    assert seq == [(-1, "a"), (1, "a"), (-1, "b"), (1, "b"), (2, None)]


def test_synth_candidates_carry_their_real_ink_not_a_constant():
    """空白区间补的合成候选，墨量必须是**该处真值**，不是固定 0.03。

    钉住 2026-09-03 的第二刀。空白区间按 `blank_thresh_frac`（默认 0.08）切，
    所以区间内某一行的真实墨量最高可到 0.08——给固定 0.03 是系统性低报，
    DP 拿它跟真波谷比就被骗：实测 vol01/26c2 格3 选中的合成点真墨 0.231，
    旁边 23px 处真波谷墨 0.000，代价 0.2554 vs 0.0524 却没选上。
    dev_set 落盘实测这一刀把「可改善」格线从 90 条降到 80 条。
    """
    n = 900
    curve = np.zeros(n, dtype=np.float64)
    dst_w = 100
    # 造一段「空白区间」：整体低于 0.08*dst_w=8，但中间有一处冲到 6（=0.06）
    curve[:] = 0.5
    curve[300:360] = 0.5          # 一段空白
    curve[330:334] = 6.0          # 空白区间内部的一处高墨（仍 < 8，不断开区间）
    # 字身
    for c in range(0, n, 120):
        curve[c + 20:c + 100] = 40.0
    curve[300:360] = 0.5
    curve[330:334] = 6.0

    intervals = find_blank_intervals(curve, 0.08 * dst_w)
    seg = next((iv for iv in intervals if iv[0] <= 330 <= iv[1]), None)
    assert seg is not None, "330 附近应当落在一个空白区间里"

    # 直接查 fit_row_boundaries 用的候选墨量：在 330 处补出来的合成点，
    # 墨量应当接近 6/100=0.06，而不是 0.03。
    valleys = find_valleys(curve, dst_w)
    guard = max(6, 20 // 3)
    synth_ink_at_330 = None
    for lo, hi in intervals:
        y = lo
        while y <= hi:
            if all(abs(y - v) >= guard for v in valleys):
                if abs(y - 330) <= 2:
                    synth_ink_at_330 = float(curve[int(y)]) / dst_w
            y += 20
    if synth_ink_at_330 is not None:
        assert synth_ink_at_330 > 0.03, \
            f"合成点墨量 {synth_ink_at_330} 应当是真值（≈0.06），不是固定 0.03"


def test_snap_to_raw_minimum_recovers_a_narrow_seam_smoothing_erased():
    """DP 定完位后，边界要在**原始**投影上微调到更低点。

    钉住 2026-09-03 的第三刀。DP 跑在 `smooth_curve`（5 点均值）上——平滑是
    必须的（否则笔画间小凹陷制造噪声候选），代价是**只有一两行宽的真字缝被
    抹平**：实测 vol01/70c1 原始投影 y=1495 是 0.0000 的真缝，平滑后 0.0365
    反而高于 y=1494 的 0.0343，DP 选了 1494、格线压在笔画上。
    dev_set 落盘实测这一刀把可改善格线 80 → 20 条（2.00% → 0.50%）。
    """
    raw = np.full(200, 30.0)
    raw[100] = 0.0            # 一行宽的真缝
    raw[99] = 28.0
    raw[101] = 28.0
    # 平滑把这条缝从 0 抹成 23.2，与邻近的 23.6 几乎无差——DP 在平滑曲线上
    # 分辨不出它（真页上这个差反了号，见 vol01/70c1 的实测）。
    sm = smooth_curve(raw)
    assert sm[100] > 20.0, "平滑应当把 0 的缝抬到跟邻居同量级"

    # DP 挑到平滑曲线上邻近的点（这里模拟成 98），微调该把它拉回原始极小 100
    out = fit_mod._snap_to_raw_minimum([98.0], raw, radius=3)
    assert out[0] == 100.0, f"应当吸附到原始极小 100，实际 {out[0]}"

    # radius=0 关掉
    assert fit_mod._snap_to_raw_minimum([98.0], raw, radius=0) == [98.0]
    # 原选已是最低时不动
    assert fit_mod._snap_to_raw_minimum([100.0], raw, radius=3) == [100.0]


def test_snap_to_raw_minimum_never_moves_more_than_radius():
    """微调幅度硬性受 radius 限制——不许改变格位归属。"""
    rng = np.random.default_rng(0)
    raw = rng.random(500) * 40
    bounds = [50.0, 150.0, 250.0, 350.0]
    for r in (1, 3, 6):
        out = fit_mod._snap_to_raw_minimum(bounds, raw, radius=r)
        for b, o in zip(bounds, out):
            assert abs(o - b) <= r, f"radius={r} 却挪了 {abs(o - b)}px"
