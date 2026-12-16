"""verify_pair_elastic 单测：软覆盖 + 分块弹性对齐的判据契约。

判据的两条设计主张各有一条测试钉住：
1. **局部位移由分块弹性吸收**——同字的逐部件刻痕位移仍判 same；
2. **距离容忍是软的**——多/少一笔的残差不再被硬膨胀抹平，形近护栏拦得住。
另加校准契约：分数读在 coverage 的刻度上（单调、[0,1]、满分 1.0）。
"""

import random

import numpy as np

from open_guji_cv.clustering.synth import degrade, synthetic_glyph
from open_guji_cv.clustering.verify import (ELASTIC_COV_HIGH, ELASTIC_LOCAL,
                                            _calibrate, _CAL_COV, _CAL_RAW,
                                            verify_pair_elastic)


def _pad(g, size=64):
    out = np.zeros((size, size), dtype=np.uint8)
    h, w = g.shape
    y, x = (size - h) // 2, (size - w) // 2
    out[y:y + h, x:x + w] = g
    return out


def _glyph(seed=1):
    return _pad(synthetic_glyph(random.Random(seed)))


def test_identical_is_same():
    a = _glyph()
    v = verify_pair_elastic(a, a)
    assert v.verdict == "same" and v.f1 == 1.0


def test_local_carving_jitter_is_same():
    """同字位移：下半整体挪 2px。全局刚性对齐吃不下，分块弹性必须吃下。"""
    a = _glyph()
    b = a.copy()
    b[33:, :] = 0
    b[35:, 2:] = a[33:-2, :-2]
    assert verify_pair_elastic(a, b).verdict == "same", verify_pair_elastic(a, b)


def test_wear_degradation_is_not_diff():
    a = _glyph()
    b = degrade(a, random.Random(2), wear=0.25)
    assert verify_pair_elastic(a, b).verdict in ("same", "unsure")


def test_extra_stroke_is_blocked():
    """多一笔（太/大 式）：软覆盖不给它满分，窗口残差也拦得住 → 不得 same。"""
    a = _glyph()
    b = a.copy()
    b[8:12, 20:44] = 1
    v = verify_pair_elastic(a, b)
    assert v.verdict != "same"


def test_unrelated_shapes_are_diff():
    a = _glyph(1)
    b = np.zeros_like(a)
    b[10:54, 30:34] = 1
    assert verify_pair_elastic(a, b).verdict == "diff"


def test_empty_patch_is_diff():
    a = _glyph()
    assert verify_pair_elastic(a, np.zeros_like(a)).verdict == "diff"


def test_shift_field_matches_coverage_convention():
    """shift 与 coverage 同约定（把 b 摆回 a 上，符号不能反）。

    报告出来的是**全局刚性那一份**：块内还能再走 ±ELASTIC_LOCAL，所以
    真实位移 = shift ± local，这里按这个契约留容差。
    """
    a = _glyph(3)
    b = np.zeros_like(a)
    b[2:, 2:] = a[:-2, :-2]                   # b = a 右下平移 2px
    v = verify_pair_elastic(a, b)
    assert abs(v.shift[0] - 2) <= ELASTIC_LOCAL, v.shift
    assert abs(v.shift[1] - 2) <= ELASTIC_LOCAL, v.shift
    assert v.verdict == "same"


def test_calibration_is_monotone_and_bounded():
    """校准表必须严格单调、把 [0,1] 映到 [0,1]——排序不能被压平。"""
    assert list(_CAL_RAW) == sorted(set(_CAL_RAW))
    assert list(_CAL_COV) == sorted(set(_CAL_COV))
    assert _calibrate(0.0, _CAL_RAW, _CAL_COV) == 0.0
    assert _calibrate(1.0, _CAL_RAW, _CAL_COV) == 1.0
    xs = np.linspace(0.0, 1.0, 101)
    ys = [_calibrate(float(x), _CAL_RAW, _CAL_COV) for x in xs]
    assert all(y2 > y1 for y1, y2 in zip(ys, ys[1:]))


def test_cov_high_gate_is_the_elastic_one():
    """默认闸走 elastic 自己的标定值，不借 coverage 的 0.992。"""
    a = _glyph(4)
    b = degrade(a, random.Random(5), wear=0.05)
    v = verify_pair_elastic(a, b, cov_high=ELASTIC_COV_HIGH)
    assert (v.f1 >= ELASTIC_COV_HIGH) == (v.verdict == "same"
                                          or v.diff_blob_ratio > 12)


def test_prep_cache_is_transparent():
    """图块预处理缓存必须是纯提速：命中与否结果逐位相同。

    缓存按**内容**索引（不是 id()——数组回收后 id 会复用），所以同内容的
    另一个数组对象也该命中，且结果不变。
    """
    from open_guji_cv.clustering import verify as V
    a, b = _glyph(6), _glyph(7)
    V._PREP_CACHE.clear()
    cold = verify_pair_elastic(a, b)                     # 全冷
    warm = verify_pair_elastic(a, b)                     # 全热
    copy = verify_pair_elastic(a.copy(), b.copy())       # 同内容、不同对象
    for other in (warm, copy):
        assert other.f1 == cold.f1
        assert other.diff_blob_ratio == cold.diff_blob_ratio
        assert other.shift == cold.shift and other.scale == cold.scale
        assert other.verdict == cold.verdict
    assert len(V._PREP_CACHE) > 0


def test_prep_cache_is_bounded():
    """缓存有上限，跑长了不能把内存吃光。"""
    from open_guji_cv.clustering import verify as V
    V._PREP_CACHE.clear()
    cap, V.ELASTIC_PREP_CACHE = V.ELASTIC_PREP_CACHE, 8
    try:
        for seed in range(12):
            verify_pair_elastic(_glyph(seed), _glyph(seed + 100))
        assert len(V._PREP_CACHE) <= 8
    finally:
        V.ELASTIC_PREP_CACHE = cap
        V._PREP_CACHE.clear()


def test_gather_and_window_max_match_fancy_indexing():
    """2026-11-05 提速：`_query_tables` 的取数与 `_window_max` 必须与原先的花式取数
    `wa[base_b + offsets]`、`wb[base_a - offsets]`、`t[pick].max(axis=1)` 逐元素相同
    （后面的 reduceat／sum 吃同一个数组，产物才逐字节不变）。多套 (block, local, max_shift)。"""
    from open_guji_cv.clustering import verify as V
    for size, block, local, max_shift in ((64, 16, 1, 3), (64, 8, 2, 2), (48, 16, 1, 1)):
        a, b = _glyph(11), _glyph(12)
        if a.shape[0] != size:
            import cv2
            a = (cv2.resize(a, (size, size), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8)
            b = (cv2.resize(b, (size, size), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8)
        offsets, pick, _r, span, stride, n_side = V._grids(size, block, local, max_shift)
        _, _, wa, base_a, sa = V._prepare(a, 1.0, V.ELASTIC_TAU, block, span, stride, n_side)
        for scale in (0.95, 1.0, 1.05):
            _, nb, wb, base_b, sb = V._prepare(b, scale, V.ELASTIC_TAU, block, span, stride, n_side)
            W, idx_a = V._query_tables(a, wa, base_a, offsets, V.ELASTIC_TAU, block, span, stride)
            g_b = np.take(W, base_b, axis=1)
            g_a = np.take(wb, idx_a)
            assert np.array_equal(g_b, wa[base_b[None, :] + offsets[:, None]])
            assert np.array_equal(g_a, wb[base_a[None, :] - offsets[:, None]])
            for g, s in ((g_b, sb), (g_a, sa)):
                t = np.add.reduceat(g, s, axis=1)
                new = V._window_max(t, span, local)
                old = t[pick].max(axis=1)
                assert new.flags.c_contiguous and new.shape == old.shape
                assert np.array_equal(new, old)
                assert np.array_equal(new.sum(axis=1), old.sum(axis=1))


def _ref_elastic_miss(a, b_aligned, tau, block, local):
    """2026-12-15 提速前的 `_elastic_miss` 原文（逐位移各取一次、逐行 bincount），作等价参照。"""
    from open_guji_cv.clustering import verify as V
    size = a.shape[0]
    n_side = (size + block - 1) // block
    out = []
    for src, dst in ((a, b_aligned), (b_aligned, a)):
        miss = np.zeros((size, size), dtype=np.float32)
        ys, xs = np.nonzero(src)
        if len(ys) == 0:
            out.append(miss)
            continue
        stride = size + 2 * local
        wd = V._weight_field(dst, tau, local).reshape(stride, stride)
        cand = np.stack([wd[ys + local + ly, xs + local + lx]
                         for ly in range(-local, local + 1)
                         for lx in range(-local, local + 1)])
        gid = (ys // block) * n_side + (xs // block)
        sums = np.stack([np.bincount(gid, weights=c, minlength=n_side * n_side) for c in cand])
        best_local = sums.argmax(axis=0)[gid]
        miss[ys, xs] = 1.0 - cand[best_local, np.arange(len(ys))]
        out.append(miss)
    return out[0], out[1]


def test_transposed_gather_and_vector_miss_bitwise_equal():
    """2026-12-15 提速：W 转置存后取数＋沿 axis=0 求块和、`_elastic_miss` 一次取数一次 bincount，
    都必须与原写法逐位相同（产物不变、登记 code_equiv 的前提）。多套参数、含退化图与连打同一 query。"""
    import cv2
    from open_guji_cv.clustering import verify as V
    rng = np.random.default_rng(7)
    for size, block, local, max_shift in ((64, 16, 1, 3), (64, 8, 2, 2), (48, 16, 1, 1)):
        offsets, pick, _r, span, stride, n_side = V._grids(size, block, local, max_shift)
        for seed in range(6):
            a, b = _glyph(30 + seed), degrade(_glyph(30 + seed), random.Random(seed))
            if seed % 3 == 2:
                b = _glyph(90 + seed)
            if a.shape[0] != size:
                a = (cv2.resize(a, (size, size), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8)
                b = (cv2.resize(b, (size, size), interpolation=cv2.INTER_NEAREST) > 0).astype(np.uint8)
            _, _, wa, base_a, sa = V._prepare(a, 1.0, V.ELASTIC_TAU, block, span, stride, n_side)
            WT, idx_a = V._query_tables_t(a, wa, base_a, offsets, V.ELASTIC_TAU, block, span, stride)
            for scale in (0.95, 1.0, 1.05):
                _, nb, wb, base_b, sb = V._prepare(b, scale, V.ELASTIC_TAU, block, span, stride, n_side)
                if nb == 0:
                    continue
                old = np.add.reduceat(wa[base_b[None, :] + offsets[:, None]], sb, axis=1)
                new = V._block_sums_t(np.take(WT, base_b, axis=0), sb)
                assert new.flags.c_contiguous and np.array_equal(new, old)
                assert np.array_equal(V._window_max(new, span, local).sum(axis=1),
                                      V._window_max(old, span, local).sum(axis=1))
            for _ in range(3):        # 同一 query 连打：查询侧缓存命中也要逐位相同
                bb = np.roll(b, int(rng.integers(-2, 3)), axis=int(rng.integers(0, 2)))
                for got, want in zip(V._elastic_miss(a, bb, V.ELASTIC_TAU, block, local),
                                     _ref_elastic_miss(a, bb, V.ELASTIC_TAU, block, local)):
                    assert got.dtype == want.dtype and np.array_equal(got, want)
