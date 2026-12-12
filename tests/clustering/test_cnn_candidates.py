r"""CNN 候选源 + RRF 融合 + 「一」兜底规则的回归。

数字来源（2026-09-05，unseen 1,327 条，异体算对）：HOG 75.5/94.7，CNN 72.4/97.6，
**RRF 86.7/98.3**（top1/top10）。rare-char 21 条 CNN 单独 top-10 100%。

2026-09-20：`test_cnn_rare_char_top10` 已删。它量的是 rare-char 集上的 top-10
召回，要仓外的 `../open-guji-dataset/rare-char/items.jsonl` ＋ **本地跑批才有的
字块缓存**，云端两样都没有。同一个量由评测负责，而且比它完整（分层报）：

    python scripts/eval_rare_char.py --k 10

顺带删掉了 `tests/rare_char_set.py`——那个辅助模块唯一的职责就是把冻结集里
失效的绝对路径（`D:\workspace\...\char_patch\*.png`）按 patch_key 重新对上
当下的缓存根，是这套依赖的产物，没有消费者之后不该留着。
"""

from __future__ import annotations

import importlib.util
import numpy as np
import pytest

from open_guji_cv.clustering.candidates import BAR_ASPECT, _bar_rule
from open_guji_cv.clustering.cnn_candidates import CnnCandidates, rrf

# 守卫要跟 `CnnCandidates.available` 同一条件——**光看 checkpoint 在不在不够**。
# torch 是可选依赖（没装时 available=False、topk 返回空，调用方退回 HOG，这是
# 设计的静默降级，见 test_cnn_unavailable_is_silent）。只守 ckpt 的话，venv 里
# 没 torch 时这些用例照跑不误，拿到的全是空列表：`len([]) <= 3`、两个空列表相等
# 之类的弱断言会**假通过**，只有 `0 < len(out)`、`hit/n >= 0.85` 这种才红——
# 同一批用例一半绿一半红，病因还看不出来。所以没 torch 一律跳过；有 torch 而缺 checkpoint（R2 钉死件）
# 则失败、不跳过（2026-12-07，conftest 头的口径）。
_HAS_TORCH = importlib.util.find_spec("torch") is not None


def needs_cnn(f):
    """要真 CNN 前向：torch 是可选件，没装就跳过；checkpoint 是 R2 按 sha 钉死的 models/glyph_cnn_r5
    （needs_r2，conftest 开跑前取回），取不到时跳过（GUJI_TEST_STRICT_ENV=1 则失败）。"""
    f = pytest.mark.needs_r2(f)
    return pytest.mark.skipif(not _HAS_TORCH, reason="没装 torch")(f)


# ── RRF ──────────────────────────────────────────────────────────
def test_rrf_prefers_agreement():
    """两源都排前面的字，应该压过只在一源排第一的字。"""
    out = rrf(["甲", "乙", "丙"], ["乙", "丁", "甲"], k=3)
    assert out[0] in ("甲", "乙")            # 两源都靠前
    assert "丁" in out or "丙" in out


def test_rrf_single_source_passthrough():
    assert rrf(["甲", "乙", "丙"], k=2) == ["甲", "乙"]


def test_rrf_ignores_scores_only_ranks():
    """RRF 只看名次——同名次同贡献，与分数无关（各源量纲不同）。"""
    a = rrf(["甲", "乙"], ["乙", "甲"], k=2)
    assert set(a) == {"甲", "乙"}


# ── 「一」兜底 ─────────────────────────────────────────────────────
def _bar(w: int = 100, h: int = 16) -> np.ndarray:
    img = np.full((h + 10, w + 10), 255, np.uint8)
    img[5:5 + h, 5:5 + w] = 0
    return img


def test_bar_rule_fills_empty_output_for_horizontal_bar():
    """扁横条 + OCR 空输出 → 补「一」。实测「一」宽高比 4.9~6.9。"""
    assert _bar_rule(_bar(100, 16), []) == [("一", 0.9)]


def test_bar_rule_keeps_confident_output():
    """OCR 有把握的输出不动——规则只兜空/低置信。"""
    assert _bar_rule(_bar(100, 16), [("二", 0.95)]) == [("二", 0.95)]


def test_bar_rule_ignores_square_patch():
    """普通方块字（宽高比 ~1）不该被改成「一」。非「一」的 596 字里 0 个超过 3.0。"""
    sq = np.full((64, 64), 255, np.uint8)
    sq[8:56, 8:56] = 0
    assert _bar_rule(sq, []) == []


def test_bar_rule_threshold_sane():
    assert 3.0 <= BAR_ASPECT <= 4.5


# ── CNN 候选源 ─────────────────────────────────────────────────────
def test_cnn_unavailable_is_silent(tmp_path):
    """没有 checkpoint 时 available=False、topk 返回空——界面退回 HOG，不报错。"""
    c = CnnCandidates(tmp_path / "nope.pt")
    assert not c.available
    assert c.topk(np.zeros((64, 64), np.uint8), ["甲"], k=3) == []


@needs_cnn
def test_cnn_topk_contract():
    """有模型时：只返回字表内的字、概率降序、条数 ≤ k。"""
    c = CnnCandidates()
    q = np.zeros((64, 64), np.uint8)
    q[20:44, 8:56] = 1
    cs = ["一", "二", "三", "十", "土"]
    out = c.topk(q, cs, k=3)
    assert len(out) <= 3
    assert all(ch in cs for ch, _ in out)
    assert all(out[i][1] >= out[i + 1][1] for i in range(len(out) - 1))


#: 批处理 vs 逐次的分数容差。**只放宽分数，字与名次照旧严格比**。
#:
#: 1e-4 在 r4 上够（实测最大 6.4e-05），换 r5 后超了（3.3e-04）：
#: 权重变了，GPU 上批处理的累加顺序差异被放大一个量级。同一份图跑三次
#: 分差完全相同——是确定性的求和顺序偏差，不是随机噪声。
#: 按设备拆：cuda 3.3e-04、cpu 2.4e-07，确认来源是 GPU 批处理。
#:
#: 与 `tests/test_console_routes.py` 的 `_SCORE_TOL = 5e-4` 同一类问题、同一个值。
#: ⚠️ 别用「round 到更少位数再比」那招——噪声骑在进位边界上照样不等
#: （那边 2026-09-15 栽过），要吃掉噪声只能比差值。
_BATCH_SCORE_TOL = 5e-4


@needs_cnn
def test_topk_batch_matches_sequential():
    """`topk_batch` 必须与逐次调用 `topk` 位级相同（2026-09-10 生僻字候选
    提速：整页字块一次前向，不能悄悄改变候选或排名）。"""
    c = CnnCandidates()
    cs = ["一", "二", "三", "十", "土", "王"]
    qs = [np.zeros((64, 64), np.uint8) for _ in range(3)]
    qs[0][20:44, 8:56] = 1
    qs[1][10:30, 10:30] = 1
    qs[2][30:50, 20:60] = 1
    seq = [c.topk(q, cs, k=4) for q in qs]
    batch = c.topk_batch(qs, cs, k=4)
    # 批处理与逐次调用的矩阵运算求和顺序不同，允许浮点噪声，
    # 但字符与排名必须完全一致。
    for s, b in zip(seq, batch):
        assert [ch for ch, _ in s] == [ch for ch, _ in b]
        for (_, ps), (_, pb) in zip(s, b):
            assert abs(ps - pb) < _BATCH_SCORE_TOL


@needs_cnn
def test_emb_topk_batch_matches_sequential(cnn_test_ckpt):
    """同上，`emb_topk_batch` 对 `emb_topk`。

    ⚠️ 用 `cnn_test_ckpt`（tmp 拷贝）不用裸 `CnnCandidates()`——`emb_topk`/
    `emb_topk_batch` 会把模板索引落盘到 `<ckpt 所在目录>/emb_*.npz`，裸用真实
    `DEFAULT_CKPT` 会把这个测试小字表的索引写进真实 `models/glyph_cnn_r5/`
    （2026-09-28，任务书-R-rare前向去重与测试隔离；见 `conftest.py::cnn_test_ckpt`）。"""
    c = CnnCandidates(cnn_test_ckpt)
    cs = ["一", "二", "三", "十", "土", "王"]
    qs = [np.zeros((64, 64), np.uint8) for _ in range(3)]
    qs[0][20:44, 8:56] = 1
    qs[1][10:30, 10:30] = 1
    qs[2][30:50, 20:60] = 1
    seq = [c.emb_topk(q, cs, k=4) for q in qs]
    batch = c.emb_topk_batch(qs, cs, k=4)
    for s, b in zip(seq, batch):
        assert [ch for ch, _ in s] == [ch for ch, _ in b]
        for (_, ps), (_, pb) in zip(s, b):
            assert abs(ps - pb) < _BATCH_SCORE_TOL


def test_rrf_weights_tilt_toward_heavier_source():
    """权重：CNN=2 时，CNN 第一名要压过 HOG 第一名（两源不一致的情形）。

    生产取 CNN_WEIGHT=2.0：HOG 在最难那撮上只有 47.6% top-1，等权会把 CNN 的
    正确答案拖出 top-10（rare-char 90.5% → 加权后 100%）。
    """
    from open_guji_cv.clustering.cnn_candidates import (CNN_WEIGHT, EMB_WEIGHT,
                                                         HOG_WEIGHT)
    # 两源**完全不一致**时：等权是平手（各自第一名同分），加权后重的那源第一名领先。
    # 注意 RRF 奖励「两源都靠前」——若两源在某字上一致，它会压过任一源的第一名，
    # 这是设计（见 test_rrf_prefers_agreement），不是权重的反例。
    hog = ["甲", "乙", "丙"]
    cnn = ["丁", "戊", "己"]
    wt = rrf(hog, cnn, k=3, weights=(1.0, 2.0))
    assert wt[0] == "丁", f"加权后重的那源第一名该领先：{wt}"
    rev = rrf(hog, cnn, k=3, weights=(2.0, 1.0))
    assert rev[0] == "甲", f"权重反过来该换边：{rev}"
    # 生产权重的序：embedding 检索最强（91.9%）、HOG 最弱且怕磨损——扫描定的
    # 2026-09-07 起 HOG_WEIGHT 改为 0.0（不是账本漂移，是有意关停）：换真刻本切图
    # 模板后 embedding 已完全覆盖 HOG 能给的信号，HOG 检索不再参与 RRF 加权；
    # checkpoint 缺席时仍保留兜底调用路径，旧权重可随时调回（见
    # cnn_candidates.py 模块 docstring "HOG/CNN 检索批处理化" 一节）。
    assert EMB_WEIGHT >= CNN_WEIGHT >= HOG_WEIGHT >= 0


@needs_cnn
def test_emb_topk_contract_and_cache(cnn_test_ckpt):
    """embedding 检索：只返回字表内的字、相似度降序；模板向量落盘复用。

    ⚠️ 用 `cnn_test_ckpt`（tmp 拷贝），理由同 `test_emb_topk_batch_matches_sequential`。"""
    c = CnnCandidates(cnn_test_ckpt)
    cs = ["一", "二", "三", "十", "土", "王"]
    q = np.zeros((64, 64), np.uint8)
    q[20:44, 8:56] = 1
    out = c.emb_topk(q, cs, k=4)
    assert 0 < len(out) <= 4
    assert all(ch in cs for ch, _ in out)
    assert all(out[i][1] >= out[i + 1][1] for i in range(len(out) - 1))
    # 第二次走缓存，结果一致
    assert [ch for ch, _ in c.emb_topk(q, cs, k=4)] == [ch for ch, _ in out]


@needs_cnn
def test_emb_index_caches_multiple_charsets_without_evicting(cnn_test_ckpt):
    """`_emb_index` 的内存缓存必须能同时留住两档字表（基集＋升级档），不能只留
    「最近一档」——`rare_panel.rare_for_batch` 的阶梯**在同一页内**先后查两档
    字表，两档字表对象在一本书的所有页里都稳定（`book_charsets` 的 lru_cache），
    单槽缓存会导致每一页都要把上一档挤掉、重新从磁盘读另一档的大矩阵（unicode-
    cjk-a/unicode-ext-b 级别 28~44MB），来回颠簸（2026-09-28，CV 总管报服务器
    `rare_candidates` 单进程内存随页数线性上涨，任务书-R 追加件；生产大字表
    40 页合成基准实测：改前每页都重建、改后 `emb_cache` 恒为 2 档、全部复用，
    RSS 从持续小幅攀升变成打平）。这里用两个不同的小字表模拟「基集/升级档」
    交替访问，钉住「都在缓存里，互不驱逐」。"""
    c = CnnCandidates(cnn_test_ckpt)
    c._ensure()
    cs_a = ("一", "二", "三")
    cs_b = ("十", "土", "王")
    q = np.zeros((64, 64), np.uint8)
    q[20:44, 8:56] = 1

    mat_a, _ = c._emb_index(cs_a)
    mat_b, _ = c._emb_index(cs_b)
    ids_after_first_round = {id(mat) for (_cs, mat, _names) in c._emb_cache}
    assert len(c._emb_cache) == 2

    # 交替访问 6 轮（模拟 6 页，每页先查 cs_a 再查 cs_b）：不该有新矩阵被建出来。
    for _ in range(6):
        mat_a2, names_a2 = c._emb_index(cs_a)
        mat_b2, names_b2 = c._emb_index(cs_b)
        assert mat_a2 is mat_a and mat_b2 is mat_b, "不该重建，该命中同一份对象"

    assert len(c._emb_cache) == 2
    assert {id(mat) for (_cs, mat, _names) in c._emb_cache} == ids_after_first_round


@needs_cnn
def test_emb_index_cache_evicts_oldest_beyond_max(cnn_test_ckpt):
    """超过 `_EMB_CACHE_MAX` 档字表时按 LRU 淘汰最久未用的那档，不是无界增长。"""
    c = CnnCandidates(cnn_test_ckpt)
    c._ensure()
    charsets = [tuple(chr(ord("一") + i)) for i in range(c._EMB_CACHE_MAX + 2)]
    for cs in charsets:
        c._emb_index(cs)
    assert len(c._emb_cache) == c._EMB_CACHE_MAX
    cached = {cs_obj for (cs_obj, _mat, _names) in c._emb_cache}
    # 最早那几档（超出上限的部分）该被淘汰掉了
    for cs in charsets[:-c._EMB_CACHE_MAX]:
        assert cs not in cached
    # 最近用的几档还在
    for cs in charsets[-c._EMB_CACHE_MAX:]:
        assert cs in cached


@needs_cnn
def test_topk_batch_and_emb_topk_batch_share_one_forward(cnn_test_ckpt):
    """`topk_batch`/`emb_topk_batch` 对同一批图（同一个 list 对象）只该跑一次
    `self._net(x)`——此前各自独立前向，`rare_panel.rare_for_batch` 对同一批
    字块图先后调两次，网络前向白白翻倍（2026-09-28，任务书-R-rare前向去重与
    测试隔离，K 引擎卡手 #54 cross 单：warm-cache 单页实测 `topk_batch` 1.95s +
    `emb_topk_batch` 1.93s，几乎是同一件事算了两遍）。换一批（新 list 对象）
    必须重新前向，不能沿用上一批的缓存。"""
    c = CnnCandidates(cnn_test_ckpt)
    c._ensure()
    calls = []
    orig_forward = c._net.forward

    def counted(x):
        calls.append(1)
        return orig_forward(x)

    c._net.forward = counted

    cs = ["一", "二", "三", "十", "土", "王"]
    qs = [np.zeros((64, 64), np.uint8) for _ in range(3)]
    qs[0][20:44, 8:56] = 1
    qs[1][10:30, 10:30] = 1
    qs[2][30:50, 20:60] = 1

    c.topk_batch(qs, cs, k=4)
    c.emb_topk_batch(qs, cs, k=4)
    assert len(calls) == 1, f"同一批该只前向一次，实际 {len(calls)} 次"

    qs2 = [np.zeros((64, 64), np.uint8) for _ in range(2)]
    c.topk_batch(qs2, cs, k=4)
    assert len(calls) == 2, "换新批次该重新前向，不能沿用上一批的缓存"


@needs_cnn
def test_emb_topk_batch_subset_matches_direct_call_without_extra_forward(cnn_test_ckpt):
    """升级档子集复用（`rare_panel.rare_for_batch` 的 escalate）：
    `emb_topk_batch_subset` 对已经前向过的批次里的子集重查另一档字表，必须与
    直接对那几张子集图单独调 `emb_topk_batch` 结果逐位相同，且不再触发新的
    `self._net(x)` 前向（2026-09-28，同上任务书）。"""
    c = CnnCandidates(cnn_test_ckpt)
    c._ensure()
    cs_base = ("一", "二", "三")
    cs_esc = ("十", "土", "王", "人", "之")
    qs = [np.zeros((64, 64), np.uint8) for _ in range(4)]
    qs[0][20:44, 8:56] = 1
    qs[1][10:30, 10:30] = 1
    qs[2][30:50, 20:60] = 1
    qs[3][15:49, 15:49] = 1

    c.emb_topk_batch(qs, cs_base, k=3)   # 建立前向缓存
    c.emb_topk_batch(qs, cs_esc, k=3)    # 顺带把 cs_esc 的模板矩阵建出来（下面不测这个）

    calls = []
    orig_forward = c._net.forward

    def counted(x):
        calls.append(1)
        return orig_forward(x)

    c._net.forward = counted

    # ⚠️ `charset` 必须是上面刚用过的**同一个 tuple 对象**（`_emb_index` 按
    # `is charset` 记忆化，见其模块头）——否则这里会先重建 cs_esc 的字体模板
    # 矩阵（跟本测试要盯的「查询 embedding 前向」无关，会把调用数误判成没省下）。
    idx = [1, 3]
    via_subset = c.emb_topk_batch_subset(qs, idx, cs_esc, k=3)
    assert len(calls) == 0, "子集复用不该再前向"

    c._net.forward = orig_forward
    direct = c.emb_topk_batch([qs[i] for i in idx], cs_esc, k=3)
    assert via_subset == direct


@needs_cnn
def test_emb_topk_batch_subset_falls_back_when_cache_misses(cnn_test_ckpt):
    """防御性兜底：`norm_patches_full` 不是上一次前向缓存的那个 list 对象时
    （比如没有先调 `topk_batch`/`emb_topk_batch`），照样能算对，只是拿不到
    复用的省时——正确性不受影响。"""
    c = CnnCandidates(cnn_test_ckpt)
    c._ensure()
    cs_esc = ("十", "土", "王")
    qs = [np.zeros((64, 64), np.uint8) for _ in range(3)]
    qs[0][20:44, 8:56] = 1
    qs[1][10:30, 10:30] = 1
    qs[2][30:50, 20:60] = 1

    via_subset = c.emb_topk_batch_subset(qs, [0, 2], cs_esc, k=3)
    direct = c.emb_topk_batch([qs[0], qs[2]], cs_esc, k=3)
    assert via_subset == direct


def test_cls_gate_weight():
    """分类头门控：emb 前 3 名落在 classes 内的比例决定 cls 权重。

    类外字位上分类头的输出全是错的（`cache/oov_bench` 314 条实测 top-10 = 0%），
    恒权会把 embedding 的正确答案压下去——同集 emb 单源 top-1 67.8%，
    两路恒权 RRF 只剩 26.4%。
    """
    from open_guji_cv.clustering.cnn_candidates import CNN_WEIGHT, cls_gate_weight

    S = {"一", "二", "三"}
    # 前三名全在类内 → 满权重
    assert cls_gate_weight(["一", "二", "三", "x"], S) == CNN_WEIGHT
    # 全在类外 → 归零，分类头不参与
    assert cls_gate_weight(["𠀀", "𠀁", "𠀂"], S) == 0.0
    # 各半 → 按比例插值
    w = cls_gate_weight(["一", "𠀀", "二"], S)
    assert 0.0 < w < CNN_WEIGHT
    # 空 order（emb 没给候选）不该把分类头也关掉
    assert cls_gate_weight([], S) == CNN_WEIGHT
    # 空 classes（没 checkpoint）：分类头本来也没输出，给 lo 不影响结果
    assert cls_gate_weight(["一"], set()) == 0.0


@pytest.mark.needs_r2   # R2 按 sha 钉死的 CNN checkpoint models/glyph_cnn_r5（conftest 开跑前取回，缺了失败不跳过）
def test_comp_probs_batch_contract():
    """部件袋头的概率输出：键是 checkpoint 里的 `comps`，值在 [0,1]，一图一字典。"""
    pytest.importorskip("torch")          # torch 是可选件，缺了跳过；checkpoint 是 R2 钉死件，缺了就失败
    from open_guji_cv.clustering.cnn_candidates import shared
    cnn = shared()
    assert cnn.available, "缺 CNN checkpoint"
    q = np.zeros((64, 64), np.uint8); q[16:48, 16:48] = 1
    out = cnn.comp_probs_batch([q, q])
    assert len(out) == 2 and set(out[0]) == set(cnn.comps) and cnn.comps
    assert all(0.0 <= v <= 1.0 for v in out[0].values())
    assert cnn.comp_probs_batch([]) == []

