"""每列正中还有一条细界行的书（康熙字典殿本，2026-12-07）：网格模式选版框对按半列距数支持（`half_rules`）。

候选池照抄 KX 03 p65 实测：版心外缘粗条 24（不是细线）、真版框 152／1676、列距约 190，
正中线（242、432…）比列界线探到的多。不开时选成 (24, 1583)——把版心字条当成一列、
真末列丢掉、整页错半列；开了选回 (152, 1676)。
"""
from open_guji_cv.seg.grid import grid_thresholds, select_frame_pair
from open_guji_cv.seg.lines import LineMatch

# (位置, 半高宽, 分, 投影)
P65 = [(24, 48, 69.9, 3353), (152, 3, 421.7, 1265), (242, 3, 233.2, 700), (336, 3, 273.0, 819),
       (432, 3, 274.9, 825), (529, 2, 361.6, 723), (626, 3, 297.2, 892), (719, 2, 317.9, 636),
       (818, 2, 335.3, 671), (1005, 5, 142.8, 714), (1104, 3, 313.4, 940), (1201, 3, 209.4, 628),
       (1395, 3, 156.2, 469), (1583, 2, 245.9, 492), (1676, 4, 484.5, 1938), (1954, 3, 931.4, 2794)]


def _pool():
    return [LineMatch(position=float(x), slope=0.0, score=s, width=float(w), proj=float(p))
            for x, w, s, p in P65]


def _kw():
    th = grid_thresholds(192, None)
    return {k: th[k] for k in ("slot_tol", "min_score", "max_width", "pitch_tol_frac")}


def test_without_half_rules_picks_half_column_shifted_pair():
    a, b = select_frame_pair(_pool(), 9, 192, **_kw())
    assert (a.position, b.position) == (24.0, 1583.0)


def test_half_rules_picks_true_frame():
    a, b = select_frame_pair(_pool(), 9, 192, half_rules=True, **_kw())
    assert (a.position, b.position) == (152.0, 1676.0)


def test_half_rules_ends_must_be_thin():
    """粗条（版心外缘）开了 half_rules 不当版框端；只剩它能配对时选不出来。"""
    pool = [m for m in _pool() if m.position in (24.0, 1583.0)]
    assert select_frame_pair(pool, 9, 192, **_kw()) is not None
    assert select_frame_pair(pool, 9, 192, half_rules=True, **_kw()) is None
