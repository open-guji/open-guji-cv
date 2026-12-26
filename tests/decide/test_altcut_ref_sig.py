"""`_ref_sig_dist` 与 `_model_col_wins` 的 `PageAlignRef.col_ref_len` 结构签名平局裁决测试。"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from open_guji_cv.products.kinds.recog import AdmitRec, AlignRec, ColRefLen, ColumnAdmit, PageAdmit, PageAlignRef
from open_guji_cv.steps.seed_admit_altcut import _TRUSTED_REF_LEN_SRCS, _model_col_wins, _ref_sig_dist


def _cell(col: int, slot: int, sub: str | None = None, *, excluded: bool = False) -> AdmitRec:
    sid = f"b:1:{col}:{slot}{sub or ''}"
    ev = {"excluded": "human:bad"} if excluded else {}
    return AdmitRec(id=sid, slot=slot, sub=sub, admit=True, char="甲", evidence=ev)


def _adm(col: int, chars: list) -> PageAdmit:
    return PageAdmit(page=1, columns=[ColumnAdmit(col=col, chars=chars)])


def _adm_ns(col: int, chars: list):
    """支持带 `kind` 字段的轻量替身（`AdmitRec` 本身不存 `kind`）。"""
    return NS(columns=[NS(col=col, chars=chars)], column=lambda c: NS(col=col, chars=chars) if c == col else None)


def _eq(col: int, n: int) -> list[AlignRec]:
    return [AlignRec(id=f"b:1:{col}:{i + 1}", col=col, slot=i + 1, align_char="甲", align_op="equal") for i in range(n)]


def _ref(col: int, n_eq: int, crl: ColRefLen | None = None, *, coord_note: str = "") -> PageAlignRef:
    return PageAlignRef(
        page=1,
        chars=_eq(col, n_eq),
        coord_note=coord_note,
        col_ref_len={str(col): crl} if crl is not None else {},
    )


def _cols_of(col: int, n_c: int, n_a: int = 0, n_b: int = 0, *, n_ex: int = 0) -> list[AdmitRec]:
    chars = [_cell(col, i + 1) for i in range(n_c)]
    for i in range(n_a):
        chars.append(_cell(col, n_c + i + 1, "a"))
    for i in range(n_b):
        chars.append(_cell(col, n_c + i + 1, "b"))
    for i in range(n_ex):
        chars.append(_cell(col, n_c + max(n_a, n_b) + i + 1, excluded=True))
    return chars


# ── ① ea 主判据不被结构签名推翻 ───────────────────────────────────────────────────────────────
def test_ea_stays_primary_over_ref_sig():
    col = 3
    crl = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=10, src="coord")
    main = _adm(col, _cols_of(col, 5))   # 签名完全吻合 (0,0,0)
    alt = _adm(col, _cols_of(col, 4))    # 少 1 字 (1,1,0)，但命中更多
    assert _ref_sig_dist(main, col, _ref(col, 2, crl)) == (0, 0, 0)
    assert _ref_sig_dist(alt, col, _ref(col, 3, crl)) == (1, 1, 0)
    assert _model_col_wins(main, alt, col, _ref(col, 2, crl), _ref(col, 3, crl)) is True

    # 反向：alt 签名吻合但 ea < em，仍不换
    main2 = _adm(col, _cols_of(col, 4))
    alt2 = _adm(col, _cols_of(col, 5))
    assert _model_col_wins(main2, alt2, col, _ref(col, 3, crl), _ref(col, 2, crl)) is False


def test_eq_share_guard_still_applies():
    col = 3
    crl = ColRefLen(n=6, n_c=6, n_a=0, n_b=0, line=10, src="coord")
    main = _adm(col, _cols_of(col, 5))
    alt = _adm(col, _cols_of(col, 6))
    # ea = 1 < 6 / 3 = 2，即使签名完全吻合也不换
    assert _model_col_wins(main, alt, col, _ref(col, 1, crl), _ref(col, 1, crl)) is False


# ── ② ea 平局：按总字数 n 裁决（优先于 e - n） ────────────────────────────────────────────────
def test_tied_ea_broken_by_total_n_before_e_minus_n():
    col = 4
    crl = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src="coord")
    main = _adm(col, _cols_of(col, 4))   # 漏切 1 字：旧规则 e-n=-1 反而胜过 alt 的 e-n=-2
    alt = _adm(col, _cols_of(col, 5))    # 总字数吻合
    ref_main = _ref(col, 3, crl)
    ref_alt = _ref(col, 3, crl)
    assert _ref_sig_dist(main, col, ref_main, ref_alt) == (1, 1, 0)
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) == (0, 0, 0)
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is True

    # 对调：main 吻合、alt 多切或少切，保持 main
    assert _model_col_wins(alt, main, col, ref_main, ref_alt) is False


# ── ③ ea 与总字数 n 都平局（cancel_hidden）：按 (n_c, n_a, n_b) 裁决 ──────────────────────────
def test_tied_ea_and_total_n_broken_by_struct_counts():
    col = 5
    crl = ColRefLen(n=6, n_c=4, n_a=1, n_b=1, line=20, src="coord_dp")
    # main 正文少 1、夹注 a 多 1（总数仍是 6，cancel_hidden）
    main = _adm(col, _cols_of(col, 3, n_a=2, n_b=1))
    alt = _adm(col, _cols_of(col, 4, n_a=1, n_b=1))
    ref_main = _ref(col, 4, crl)
    ref_alt = _ref(col, 4, crl)
    assert _ref_sig_dist(main, col, ref_main, ref_alt) == (0, 2, 1)
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) == (0, 0, 0)
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is True
    assert _model_col_wins(alt, main, col, ref_main, ref_alt) is False


# ── ④ ea、n、n_c 都平局：按 a/b 归边裁决 ──────────────────────────────────────────────────────
def test_tied_ea_n_nc_broken_by_ab_side_swap():
    col = 6
    crl = ColRefLen(n=6, n_c=2, n_a=2, n_b=2, line=30, src="coord_pair")
    main = _adm(col, _cols_of(col, 2, n_a=3, n_b=1))   # a/b 归边错 1
    alt = _adm(col, _cols_of(col, 2, n_a=2, n_b=2))    # a/b 完全吻合
    ref_main = _ref(col, 4, crl)
    ref_alt = _ref(col, 4, crl)
    assert _ref_sig_dist(main, col, ref_main, ref_alt) == (0, 2, 2)
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) == (0, 0, 0)
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is True
    assert _model_col_wins(alt, main, col, ref_main, ref_alt) is False


# ── ⑤ 光盘版参照（n_a=None, n_b=None）优雅退化 ────────────────────────────────────────────────
def test_cdrom_ref_degrades_gracefully():
    col = 7
    crl = ColRefLen(n=6, n_c=2, n_a=None, n_b=None, line=40, src="coord")
    main = _adm(col, _cols_of(col, 2, n_a=3, n_b=1))
    alt = _adm(col, _cols_of(col, 2, n_a=2, n_b=2))
    ref_main = _ref(col, 4, crl)
    ref_alt = _ref(col, 4, crl)
    # 两侧都退化为 (0, 0, 0)，不凭不可信的 a/b 切分强换
    assert _ref_sig_dist(main, col, ref_main, ref_alt) == (0, 0, 0)
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) == (0, 0, 0)
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is False

    # 但 n_c 仍参与比较
    wrong_nc = _adm(col, _cols_of(col, 3, n_a=2, n_b=1))
    assert _ref_sig_dist(wrong_nc, col, ref_main, ref_alt) == (0, 1, 0)
    assert _model_col_wins(wrong_nc, alt, col, ref_main, ref_alt) is True


# ── ⑥ 排除格、blank 与 jiazhu_solo 计数口径 ──────────────────────────────────────────────────
def test_cell_counting_excludes_and_kinds():
    col = 8
    crl = ColRefLen(n=4, n_c=1, n_a=2, n_b=1, line=5, src="col_short")
    chars = [
        NS(id="b:1:8:1", sub=None, kind="char", evidence={}),
        NS(id="b:1:8:2", sub=None, kind="blank", evidence={}),
        NS(id="b:1:8:3", sub=None, kind="jiazhu_solo", evidence={}),
        NS(id="b:1:8:4a", sub="a", kind="jiazhu_a", evidence={}),
        NS(id="b:1:8:4b", sub="b", kind="jiazhu_b", evidence={}),
        NS(id="b:1:8:5", sub=None, kind="char", evidence={"excluded": "human:noise"}),
    ]
    assert _ref_sig_dist(_adm_ns(col, chars), col, _ref(col, 2, crl)) == (0, 0, 0)

    # 标准 AdmitRec 也正确跳过 excluded
    adm = _adm(col, _cols_of(col, 1, n_a=2, n_b=1, n_ex=2))
    assert _ref_sig_dist(adm, col, _ref(col, 2, crl)) == (0, 0, 0)


# ── ⑦ 所有不可信／漂移情形一律返回 None 并退回旧行为 ─────────────────────────────────────────
@pytest.mark.parametrize(
    "ref_main,ref_alt",
    [
        # 缺 col_ref_len
        (_ref(4, 3, None), _ref(4, 3, None)),
        # src 不在可信集合
        (_ref(4, 3, ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src="退回：冲突")), _ref(4, 3, None)),
        # n is None
        (_ref(4, 3, ColRefLen(n=None, line=12, src="coord")), _ref(4, 3, None)),
        # coord_note 含「行偏移」
        (_ref(4, 3, ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src="coord"), coord_note="本页疑似行偏移"), _ref(4, 3, None)),
        # ref_alt 的可信 col_ref_len 与 ref_main 行号不一致
        (
            _ref(4, 3, ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src="coord")),
            _ref(4, 3, ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=13, src="coord_dp")),
        ),
    ],
)
def test_untrusted_or_drifted_falls_back_to_legacy(ref_main, ref_alt):
    col = 4
    # main 少 1 字（旧规则 e-n=-1 > alt 的 e-n=-2 → False）；新规则若误用会把 alt 判赢（True）
    main = _adm(col, _cols_of(col, 4))
    alt = _adm(col, _cols_of(col, 5))
    assert _ref_sig_dist(main, col, ref_main, ref_alt) is None
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) is None
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is False


def test_trusted_src_whitelist_exact():
    assert _TRUSTED_REF_LEN_SRCS == frozenset({"coord", "coord_dp", "coord_pair", "col_short", "col_empty"})
    col = 4
    for src in _TRUSTED_REF_LEN_SRCS:
        crl = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src=src)
        assert _ref_sig_dist(_adm(col, _cols_of(col, 5)), col, _ref(col, 3, crl)) == (0, 0, 0)
    # ref_alt 同 line 或 src 不可信或 line=None，不触发漂移拦截
    crl_m = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src="coord")
    assert _ref_sig_dist(_adm(col, _cols_of(col, 5)), col, _ref(col, 3, crl_m), _ref(col, 3, crl_m)) == (0, 0, 0)
    crl_alt_untrusted = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=99, src="fallback")
    assert _ref_sig_dist(_adm(col, _cols_of(col, 5)), col, _ref(col, 3, crl_m), _ref(col, 3, crl_alt_untrusted)) == (0, 0, 0)
    crl_alt_no_line = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=None, src="coord")
    assert _ref_sig_dist(_adm(col, _cols_of(col, 5)), col, _ref(col, 3, crl_m), _ref(col, 3, crl_alt_no_line)) == (0, 0, 0)


def test_sig_tie_falls_back_to_e_minus_n():
    col = 4
    crl = ColRefLen(n=5, n_c=5, n_a=0, n_b=0, line=12, src="coord")
    # 两侧结构距离都是 (1, 1, 0)：main 多 1（n=6, e-n=-3），alt 少 1（n=4, e-n=-1）→ 按旧规则 alt 赢
    main = _adm(col, _cols_of(col, 6))
    alt = _adm(col, _cols_of(col, 4))
    ref_main = _ref(col, 3, crl)
    ref_alt = _ref(col, 3, crl)
    assert _ref_sig_dist(main, col, ref_main, ref_alt) == (1, 1, 0)
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) == (1, 1, 0)
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is True


# ── ⑧ 真包 side_flip 回归：满格备选（42）胜过错侧缺字主切（41）；roster 退化不误换 ──────────────
def test_full_sig_l1_rescues_side_flip_alt():
    """复现后汉书 05:224:7 / 06:72:5 / 三国志 08:84:5 / 15:86:5 等 7/7 真实 R2 列：
    参校本少 1 字（n20/21=41），主切错侧少 1 字（n21/20=41，d_tot=0, L1=2），
    备选全切对（n21/21=42，d_tot=1, L1=1）。完整签名下 L1 优先，应救回备选。"""
    col = 5
    crl = ColRefLen(n=41, n_c=0, n_a=20, n_b=21, line=10, src="coord")
    main = _adm(col, _cols_of(col, 0, n_a=21, n_b=20))
    alt = _adm(col, _cols_of(col, 0, n_a=21, n_b=21))
    ref_main = _ref(col, 35, crl)
    ref_alt = _ref(col, 35, crl)
    assert _ref_sig_dist(main, col, ref_main, ref_alt) == (0, 2, 2)
    assert _ref_sig_dist(alt, col, ref_main, ref_alt) == (1, 1, 1)
    assert _model_col_wins(main, alt, col, ref_main, ref_alt) is True

    # 反例：光盘版缺 n_a/n_b 时仍以 d_tot 为先，不凭不完整签名盲换
    crl_partial = ColRefLen(n=41, n_c=0, n_a=None, n_b=None, line=10, src="coord")
    assert _model_col_wins(main, alt, col, _ref(col, 35, crl_partial), _ref(col, 35, crl_partial)) is False


def test_full_sig_l1_guards_roster_overcut():
    """复现后汉书 10:3:6 / 10:33:8 / 21:58:8：备选多切时 L1 更差或 L1 平局但 d_tot 更差，均不换。"""
    # 10:3:6: ref (0,9,11), main (0,11,9) L1=4 d_tot=0, alt (3,11,9) L1=7 d_tot=3
    r1 = _ref(6, 15, ColRefLen(n=20, n_c=0, n_a=9, n_b=11, line=1, src="coord"))
    assert _model_col_wins(_adm(6, _cols_of(6, 0, 11, 9)), _adm(6, _cols_of(6, 3, 11, 9)), 6, r1, r1) is False
    # 10:33:8: ref (0,8,9), main (0,9,8) L1=2 d_tot=0, alt (0,10,9) L1=2 d_tot=3
    r2 = _ref(8, 12, ColRefLen(n=17, n_c=0, n_a=8, n_b=9, line=1, src="coord"))
    assert _model_col_wins(_adm(8, _cols_of(8, 0, 9, 8)), _adm(8, _cols_of(8, 0, 10, 9)), 8, r2, r2) is False
    # 21:58:8: ref (9,12,11), main (9,12,11) L1=0 d_tot=0, alt (10,12,11) L1=1 d_tot=1
    r3 = _ref(8, 25, ColRefLen(n=32, n_c=9, n_a=12, n_b=11, line=1, src="coord"))
    assert _model_col_wins(_adm(8, _cols_of(8, 9, 12, 11)), _adm(8, _cols_of(8, 10, 12, 11)), 8, r3, r3) is False

