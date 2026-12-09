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
