# -*- coding: utf-8 -*-
"""`label_page` 对 replace 段的采信闸。

闸的用意：replace 段的标签只靠位置站着，位置不可信就会漏进错标
（历史实例：卷→曰、己→已）。所以要求段长 ≤3 且左右被 equal 夹住。

2026-09-06 把「两侧都 ≥2」放宽成「一侧 ≥2、另一侧 ≥1」——原规则丢掉了
「连续单字 replace 被 1 字 equal 隔开、而整段外面锚得很牢」这一整类真实模式。
"""
from __future__ import annotations

from open_guji_cv.clustering.align_label import build_ngram_index, label_page


def _slots(text: str) -> list[tuple[int, int, str]]:
    """一列到底的字位表，(col, slot, char)。"""
    return [(1, i + 1, ch) for i, ch in enumerate(text)]


def _labeled(hyp: str, corpus: str) -> dict[int, tuple[str, str]]:
    """→ {slot: (整理本字, 转写字)}；只含通过采信闸的位。"""
    got, ok = label_page("1", _slots(hyp), "t", corpus, build_ngram_index(corpus))
    assert ok, "这些用例都该锚得上"
    return {int(x.instance_id.split(":")[3]): (x.char, x.hyp) for x in got}


# 尾部那段长 equal 是为了让 8-gram 锚定站得住（GRAM=8）
TAIL = "今詳考之實不盡然如乾彖引周氏說大象引宋衷說"


def test_single_equal_between_two_replaces_is_kept():
    """目→曰 | 口 | 誤→訣：中间只隔 1 个 equal，但后面锚得很牢，该收。

    实例 vol02:32:7:6。放宽前紧邻的 equal 只有「口」一字，整条被丢。
    """
    hyp = "便講習故目口誤" + TAIL
    ref = "便講習故曰口訣" + TAIL
    got = _labeled(hyp, ref)
    assert got.get(7) == ("訣", "誤"), f"誤→訣 该被收下，实得 {got.get(7)}"
    assert got.get(5) == ("曰", "目"), f"目→曰 该被收下，实得 {got.get(5)}"


def test_person_name_pattern_is_kept():
    """觀→覲 | 伏 | 雙→曼 | 容孔 | 頴→穎：人名「伏曼容」，实例 vol02:31:1:7。"""
    hyp = "佚其觀伏雙容孔頴" + TAIL
    ref = "佚其覲伏曼容孔穎" + TAIL
    got = _labeled(hyp, ref)
    assert got.get(5) == ("曼", "雙"), f"雙→曼 该被收下，实得 {got.get(5)}"


def test_replace_with_no_equal_on_one_side_is_dropped():
    """一侧完全没有 equal（段贴着页首）→ 位置不可信，仍然丢。"""
    hyp = "甲乙" + TAIL
    ref = "丙丁" + TAIL
    got = _labeled(hyp, ref)
    assert 1 not in got and 2 not in got, f"贴着页首的 replace 不该收，实得 {got}"


def test_long_replace_run_is_dropped():
    """段长 >3 → 丢（这条没动）。"""
    hyp = "一二甲乙丙丁戊三四" + TAIL
    ref = "一二庚辛壬癸己三四" + TAIL
    got = _labeled(hyp, ref)
    for slot in (3, 4, 5, 6, 7):
        assert slot not in got, f"5 字的 replace 段不该收，slot {slot} 却进来了"


def test_align_ops_enumerates_ungated_and_len_gate_matches_label_page():
    """`align_ops` 拆出来之后（2026-09-22，给 T7 评测用）：它枚举**全部**等长 replace 位，
    `replace_len_gate` 逐段判过不过，两者拼起来必须与 `label_page` 收的完全一样。
    长段（4 字）在 `align_ops` 里看得见、在 `label_page` 里看不见。"""
    from open_guji_cv.clustering.align_label import align_ops, flank_runs, replace_len_gate
    hyp = "便講習故甲乙丙丁一口誤" + TAIL      # 前段 4 字等长 replace + 后段 1 字 replace
    ref = "便講習故曰口訣今一口訣" + TAIL
    idx = build_ngram_index(ref)
    norm, window, ops = align_ops(_slots(hyp), ref, idx)
    rep = [(n, op) for n, op in enumerate(ops) if op[0] == "replace" and op[2] - op[1] == op[4] - op[3]]
    assert any(op[2] - op[1] >= 4 for _, op in rep), "4 字长段该被枚举出来"
    ungated = {norm[op[1] + k][1] for _, op in rep for k in range(op[2] - op[1])}
    gated = {norm[op[1] + k][1] for n, op in rep if replace_len_gate(ops, n) for k in range(op[2] - op[1])}
    labeled = {s for s, (g, h) in _labeled(hyp, ref).items() if g != h}
    assert gated == labeled
    assert ungated > gated                      # 长段只在 ungated 里
    for n, op in rep:
        p, q = flank_runs(ops, n)
        assert p >= 0 and q >= 0


# ── 页边 replace 放宽（`align_ref.replace_edge_relax`，2026-12-04）──────────────


def _labeled_edge(hyp: str, corpus: str, mode: str) -> dict[int, tuple[str, str]]:
    got, ok = label_page("1", _slots(hyp), "t", corpus, build_ngram_index(corpus), edge_relax=mode)
    assert ok
    return {int(x.instance_id.split(":")[3]): (x.char, x.hyp) for x in got}


def test_edge_relax_page_end_takes_first_corpus_char():
    """页末最后一格认错、窗口多留了页外的字：语料侧段比载体侧长，等长闸永不采信。
    放宽后取语料段开头那一字（贴着左侧 equal 的那一字）。全唐文 039:107:9:22 鿄→梁 即此型。"""
    hyp = TAIL + "甲"
    ref = TAIL + "梁" + "其後所見多不同" * 3
    n = len(TAIL) + 1
    assert n not in _labeled_edge(hyp, ref, ""), "缺省关：行为不变"
    assert _labeled_edge(hyp, ref, "end").get(n) == ("梁", "甲")


def test_edge_relax_page_start_only_in_both_mode():
    """页首：锚点取簇内最小偏移，窗口往前多留了页外的字。`end` 不管页首，`both` 取语料段末尾那一字。"""
    pre = "前頁之文"
    hyp = "甲" + TAIL
    ref = pre + "梁" + TAIL + "其後所見多不同"
    from open_guji_cv.clustering.align_label import align_ops
    _, _, ops = align_ops(_slots(hyp), ref, build_ngram_index(ref), offset=0)
    assert ops[0][0] == "replace" and ops[0][4] - ops[0][3] > ops[0][2] - ops[0][1]
    got_end, _ = label_page("1", _slots(hyp), "t", ref, build_ngram_index(ref), offset=0, edge_relax="end")
    got_both, _ = label_page("1", _slots(hyp), "t", ref, build_ngram_index(ref), offset=0, edge_relax="both")
    assert not any(x.instance_id.endswith(":1:1") for x in got_end)
    assert [(x.char, x.hyp) for x in got_both if x.instance_id.endswith(":1:1")] == [("梁", "甲")]


def test_edge_relax_needs_two_equal_and_short_run():
    """贴边 equal 只有 1 字、或载体段 >3 字：照旧不采信。"""
    from open_guji_cv.clustering.align_label import edge_replace_ok
    ops = [("equal", 0, 20, 0, 20), ("replace", 20, 21, 20, 30), ("equal", 21, 22, 30, 31), ("replace", 22, 23, 31, 40)]
    assert not edge_replace_ok(ops, 3, 3, "end"), "左侧 equal 只有 1 字"
    ops = [("equal", 0, 20, 0, 20), ("replace", 20, 24, 20, 40)]
    assert not edge_replace_ok(ops, 1, 3, "end"), "载体段 4 字超长"
    assert edge_replace_ok(ops, 1, 4, "end")
    ops = [("replace", 0, 1, 0, 3)]
    assert not edge_replace_ok(ops, 0, 3, "both"), "整页一段、两侧都没 equal 不放"
    ops = [("equal", 0, 20, 0, 20), ("replace", 20, 22, 20, 21)]
    assert not edge_replace_ok(ops, 1, 3, "end"), "语料侧比载体短：对不上号"
