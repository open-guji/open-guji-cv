"""字对关系表：语义表与关系图对同一对字答案一致（sheldon 2026-11-21）。"""
from open_guji_cv.clustering.variants import VariantMap
from open_guji_cv.pair_kind import C, V, load_pair_kinds, pair_kind
from open_guji_cv.variants import VariantGraph


def test_pair_kind_lookup_unordered():
    assert pair_kind("土", "士") == C and pair_kind("士", "土") == C
    assert pair_kind("會", "㑹") == V
    assert pair_kind("甲", "乙") is None


def test_semantic_and_graph_agree_with_table():
    vm, g = VariantMap.load(), VariantGraph.load()
    for key, kind in load_pair_kinds().items():
        a, b = sorted(key)
        assert (vm.semantic(a) == vm.semantic(b)) == (kind == V), (a, b, kind)
        assert g.are_variants(a, b) == (kind == V), (a, b, kind)


def test_explicit_path_ignores_table():
    assert VariantMap.load("/nonexistent.tsv").semantic("士") == "士"


def test_v_pair_keeps_original_sources():
    """V 对补 local:pairkind 边时不能盖掉原来源（原文件常只存一个方向；QTW 11-22 #1781 对比后查出 74 对 n_bridge 掉到 1）。"""
    from open_guji_cv.pair_kind import TAG
    g = VariantGraph.load()
    src = g.sources_of("㑹", "會")
    assert TAG in src and "twedu" in src and "hydzd" in src, src
    assert g.sources_of("會", "㑹") == src


def test_look_alike_covers_c_pairs():
    """C 对删了关系图的边，但「形取谁说不准」的护栏照样拦（QTW 11-22 052:11:8:11 冲→沖）。"""
    from open_guji_cv.variants import are_variants, look_alike
    from open_guji_cv.steps.seed_admit import rare_ref_decide
    assert not are_variants("冲", "沖") and look_alike("冲", "沖")
    assert look_alike("會", "㑹") and not look_alike("甲", "乙") and not look_alike("沖", "沖")
    kw = dict(doubts=[], guard=None, verdict="unsure", lib_char=None, lib_top="冲", ref="沖", op="replace", rare_top="沖")
    assert rare_ref_decide(**kw, are_variants=look_alike) is None


def test_v_pairs_sharing_larger_char_are_all_recognized(tmp_path, monkeypatch):
    """一个字有两个 V 伙伴、且是两对里码位大的一方（㦲哉＋㢤哉）：并查集合并，不能互相覆盖（2026-12-24）。"""
    from open_guji_cv import pair_kind as PK
    from open_guji_cv.clustering import variants as VM
    p = tmp_path / "pk.tsv"
    p.write_text("㦲\t哉\tV\t测试\t\n㢤\t哉\tV\t测试\t\n", encoding="utf-8")
    monkeypatch.setattr(PK, "PAIR_KIND_PATH", p)
    PK._load.cache_clear()
    try:
        m: dict[str, str] = {}
        VM._apply_pair_kinds(m)
        assert len({m.get(c, c) for c in "㦲㢤哉"}) == 1
        # 没有冲突的表：与旧写法一致（只有 V 行涉及的字被改）
        assert set(m) <= set("㦲㢤哉")
    finally:
        PK._load.cache_clear()


def test_yuan_is_registered_variant_of_yuan_for_the_variant_hold():
    """原／厡 登记为同义异体（CV0 12-24 20:26Z）：脉经 6:41:2:15b 在 ref2_fill_gaps 缺省开后靠异体拦退待审。"""
    from open_guji_cv.steps.seed_admit_pick import is_variant_pair, variant_partners
    assert pair_kind("原", "厡") == V
    assert is_variant_pair("原", "厡") and is_variant_pair("厡", "原")
    assert "厡" in variant_partners("原") and "原" in variant_partners("厡")


def test_every_registered_v_row_is_visible_to_variant_hold():
    """variants.pairkind.tsv 的每个 V 行，is_variant_pair 都要认（登了却不生效会让异体拦、#2433 待核池悄悄漏掉）。
    例外只许在下面登记，新增例外要写原因。"""
    from open_guji_cv.steps.seed_admit_pick import is_variant_pair
    NEAR_FIRST = {"賓賔", "宫宮", "塡填", "宼寇", "候𠉀"}  # 同属 near 组，设计上 near 优先
    LEGACY = {"㓂寇", "侯𠋫", "象𧰼", "隸𨽻",  # 早于 #2915 的 V 行，v2 里不在 variant 组（待 CV0 定）
              "㸔看", "被𬒳", "踳蹖"}  # 同上；若让 build_near_groups_v2 把 V 行都当候选，这三对会进异体拦（CV3 建议 4，待 CV0 定）
    bad = []
    for key, kind in load_pair_kinds().items():
        a, b = sorted(key)
        if kind == V and not ({a + b, b + a} & (NEAR_FIRST | LEGACY)) and not is_variant_pair(a, b):
            bad.append(a + b)
    assert not bad, bad


# 要删、要改类的已登记字对：{字对(两字): 原因（谁定、哪天）}。没写在这里的行少了或改了类，下面的测试就红。
INTENDED_CHANGES: dict = {}


def test_registered_pairkind_rows_are_never_dropped_or_reclassified():
    """防 pairkind 被旧文件整批覆盖（12-24 #2924 一个提交把 136 行删掉）：地板表 pairkind_registered.tsv 里的每一对，现行表里都要在、类也一样；
    例外只许写进 INTENDED_CHANGES 并写明原因。新登记的行不用写进地板（要锁就追加到地板表里）。"""
    from pathlib import Path
    floor = {}
    for ln in (Path(__file__).parent / "data" / "pairkind_registered.tsv").read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.startswith("#"):
            p, k = ln.split("\t")
            floor[frozenset(p)] = k
    cur = load_pair_kinds()
    gone = [("".join(sorted(k)), k2, cur.get(k)) for k, k2 in floor.items() if cur.get(k) != k2 and "".join(sorted(k)) not in INTENDED_CHANGES]
    assert not gone, f"已登记的字对被删或改类（字对, 原类, 现类）：{gone}；要改请写进 INTENDED_CHANGES 并说明原因"
