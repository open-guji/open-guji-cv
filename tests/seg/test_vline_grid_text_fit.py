"""网格模式 `text_fit_open_runs`（书级 `grid_text_fit`，全上古文 001 p110）：没界行可验的页，
插值线（版框两端硬等分）偏了半格，按文字投影谷把开口段拉回字列间隙。"""
import numpy as np

from open_guji_cv.seg.grid import text_fit_open_runs
from open_guji_cv.seg.lines import LineMatch

H, W = 400, 1900
PITCH = 130.0
GAP0 = 100.0          # 第一条真界线（字列间隙中心）
N = 13


def _text_mask():
    m = np.zeros((H, W))
    for k in range(N - 1):
        c = GAP0 + (k + 0.5) * PITCH            # 字列中心
        m[40:H - 40:6, int(c - 35):int(c + 35)] = 1.0
    return m


def _line(x, score=0.0, width=0.0):
    return LineMatch(position=float(x), slope=0.0, score=score, width=width, proj=0.0)


def test_open_run_snaps_into_gutters():
    off = 35.0
    lines = [_line(GAP0 + k * PITCH + off) for k in range(N)]
    out, filled = text_fit_open_runs(_text_mask(), lines, [True] * N, slot_tol=20,
                                     min_score=20, max_width=12)
    err = [abs(ln.position - (GAP0 + k * PITCH)) for k, ln in enumerate(out)]
    assert max(err[1:-1]) < 25          # 间隙半宽 30、窗半宽 8，落在间隙内都算
    assert all(filled)


def test_already_in_gutters_is_unchanged():
    lines = [_line(GAP0 + k * PITCH) for k in range(N)]
    out, _ = text_fit_open_runs(_text_mask(), lines, [True] * N, slot_tol=20,
                                min_score=20, max_width=12)
    assert out == lines


def test_verified_thin_lines_are_never_moved():
    lines = [_line(GAP0 + k * PITCH + 45) for k in range(N)]
    thin = _line(GAP0 + 6 * PITCH, score=300.0, width=4.0)
    lines[6] = thin
    filled = [True] * N
    filled[6] = False
    out, _ = text_fit_open_runs(_text_mask(), lines, filled, slot_tol=20, min_score=20, max_width=12)
    assert out[6] is thin


# ── estimate_col_pitch（书级 grid_pitch_auto）─────────────────────────────────

def _periodic_mask(pitch, w=3000, h=400):
    m = np.zeros((h, w))
    x = 150.0
    while x + pitch < w - 100:
        m[40:h - 40:6, int(x + 0.3 * pitch):int(x + 0.65 * pitch)] = 1.0
        x += pitch
    return m


def test_estimate_col_pitch_recovers_true_pitch_from_wrong_prior():
    from open_guji_cv.seg.grid import estimate_col_pitch
    for true, prior in ((210.0, 236.0), (260.0, 236.0), (236.0, 236.0)):
        got = estimate_col_pitch(_periodic_mask(true), prior)
        assert abs(got - true) < 0.02 * true


def test_estimate_col_pitch_falls_back_to_prior_when_no_periodicity():
    from open_guji_cv.seg.grid import estimate_col_pitch
    assert estimate_col_pitch(np.zeros((400, 3000)), 236.0) == 236.0
    rng = np.random.default_rng(0)
    noise = (rng.random((400, 3000)) < 0.02).astype(float)
    assert estimate_col_pitch(noise, 236.0) == 236.0


def _ruled_mask(rules, h=1200, w=1900):
    m = np.zeros((h, w))
    for x in rules:
        m[40:h - 40, int(x) - 1:int(x) + 2] = 1.0       # 细而连续的印线
    return m


def test_wide_rule_walk_finds_rules_off_the_lattice():
    """001 p45：版框对两端等分出的槽与真印线逐槽错开（累计 >槽容差），窄搜全验不上；
    `wide_tol_frac>0` 从已验线按局部列距往开口段逐槽走，找到强印线（分数够、不挤）。"""
    from open_guji_cv.seg.grid import verify_slots
    rules = [100, 350, 600, 850, 1100, 1350, 1600, 1850]        # 真列距 250
    m = _ruled_mask(rules)
    left, right = _line(100, 300.0, 4.0), _line(1850, 300.0, 4.0)
    # 右边三条已验（槽位等分在 100..1850 之间会与真线错开：这里直接给 right 侧邻线）
    # 构造：版框对取 (100, 1850+130)，等分列距 ≈ 283，槽 k 离真线逐槽累计偏
    fake_right = _line(1850 + 130, 300.0, 4.0)
    narrow = verify_slots(m, left, fake_right, 8, None, slot_tol=20, min_score=20, max_width=12)
    assert sum(ln is None for ln in narrow) >= 3                 # 窄搜验不全
    wide = verify_slots(m, left, fake_right, 8, None, slot_tol=20, min_score=20, max_width=12,
                        wide_tol_frac=0.2)
    got = sorted(round(ln.position) for ln in wide if ln is not None)
    assert sum(ln is None for ln in wide) < sum(ln is None for ln in narrow)
    assert all(min(abs(g - r) for r in rules) <= 3 for g in got[1:-1])    # 补上的都落在真印线上


def test_wide_rule_walk_off_by_default():
    from open_guji_cv.seg.grid import verify_slots
    m = _ruled_mask([100, 350, 600, 850])
    out = verify_slots(m, _line(100, 300.0, 4.0), _line(980, 300.0, 4.0), 4, None,
                       slot_tol=20, min_score=20, max_width=12)
    assert out[1] is None and out[2] is None      # 缺省不补验，逐位同旧
