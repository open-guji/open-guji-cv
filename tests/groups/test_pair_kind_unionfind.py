"""VariantMap._apply_pair_kinds 用并查集：一个字有两个以上 V 伙伴时不互相覆盖（CV4 12-24；CV3 发现 㢤哉 加上后冲掉 㦲哉）。"""
import itertools

from open_guji_cv.clustering.variants import VariantMap, _apply_pair_kinds
from open_guji_cv.pair_kind import C, V


def kinds(*rows):
    return {frozenset(r[:2]): r[2] for r in rows}


def run(mapping, *rows):
    m = dict(mapping)
    _apply_pair_kinds(m, kinds(*rows))
    return VariantMap(m)


def test_one_char_two_v_partners_all_merge():
    vm = run({}, ("㦲", "哉", V), ("㢤", "哉", V))
    assert vm.semantic("㦲") == vm.semantic("哉") == vm.semantic("㢤")


def test_result_independent_of_row_order():
    rows = [("㦲", "哉", V), ("㢤", "哉", V), ("哉", "𠯄", V)]
    outs = {tuple(sorted(run({}, *p)._map.items())) for p in itertools.permutations(rows)}
    assert len(outs) == 1


def test_single_pair_same_as_old_rule():
    """只有一对时：码位大的字归到码位小的字的语义正字上。"""
    vm = run({}, ("㑹", "會", V))
    assert vm.semantic("會") == "㑹" and vm.semantic("㑹") == "㑹"
    vm = run({"甲": "乙"}, ("丙", "丁", V))          # 无关映射不动；丁(U+4E01)<丙(U+4E19)
    assert vm.semantic("甲") == "乙" and vm.semantic("丙") == "丁"


def test_existing_variants_follow_their_semantic_form():
    """b 本来是别的字形的语义正字：这些字形跟着归过去（旧写法只改 b，陈→陳 而 陳→敶，语义表自相矛盾）。"""
    vm = run({"陈": "陳"}, ("敶", "陳", V))
    assert vm.semantic("陈") == vm.semantic("陳") == vm.semantic("敶") == "敶"


def test_two_blocks_merge_through_a_bridge_pair():
    vm = run({"乙": "甲", "丁": "丙"}, ("甲", "丙", V))
    assert {vm.semantic(c) for c in "甲乙丙丁"} == {"丙"}      # 块里码位最小的字（丙 U+4E19 < 甲 U+7532）的语义正字


def test_c_pair_is_not_rejoined_by_unrelated_v():
    vm = run({"砂": "沙"}, ("砂", "沙", C), ("丙", "丁", V))
    assert vm.semantic("砂") != vm.semantic("沙")


def test_real_table_v_pairs_have_no_chain():
    """现行字对表里 V 对涉及的字，套完后语义正字自己不再映射到别处（旧写法只改 b：陈→陳 而 陳→敶）。自动表自带的链不在此列。"""
    from open_guji_cv.pair_kind import load_pair_kinds
    vm = VariantMap.load()
    touched = {c for k, v in load_pair_kinds().items() if v == V for c in k}
    bad = [(c, vm._map.get(c, c)) for c in touched if vm._map.get(vm._map.get(c, c), vm._map.get(c, c)) != vm._map.get(c, c)]
    assert not bad, bad[:10]


def test_no_v_row_bridges_two_semantic_classes_through_a_member():
    """桥接字守卫（2026-12-24 CV3）：V 行里若有一方是某语义类的非正字成员、另一方在别的语义类，并查集会把两个类并到一起。
    典型：绛綘 V 行 + 自动表里 綘→縫，会把意思不同的 絳 与 縫 连成同义。「一形通两字」的一律不登 V，走『不走文意、只看字形』那一档。"""
    from open_guji_cv.clustering import variants as vm
    from open_guji_cv.pair_kind import V, load_pair_kinds
    # 查证过两个类本来就是同一个字、连起来没错的，逐对写明出处：
    same_word = {frozenset("隷𨽾"), frozenset("鄽𫑮"), frozenset("闗𮤚")}      # 鄽 自动归 廛，𫑮 自成一类；玉篇「廛亦作鄽」，汉典 𫑮 同 㕓（廛），都是 廛（hanzi 12-28 查证）。闗 自动归 關，𮤚 自成一类；漢語大字典、教育部（A04398）𮤚 是 關 的异体，都是 關（Sheldon 12-29 定 𮤚 进 闗關 组）。𨽾 自动归 隸，隷 自成一类；教育部 隷 是 隸 的异体，漢語大字典 𨽾 同隷（hanzi 12-28 查证）
    base: dict[str, str] = {}
    vm._read_tsv(vm.DEFAULT_AUTO_PATH, base)
    vm._drop_never(base, vm.never_group_pairs())
    vm._read_tsv(vm.DEFAULT_VARIANTS_PATH, base)
    bad = []
    for key, kind in load_pair_kinds().items():
        if kind != V or key in same_word:
            continue
        a, b = sorted(key)
        sa, sb = base.get(a, a), base.get(b, b)
        if sa != sb and ((sa not in (a, b)) or (sb not in (a, b))):
            bad.append((a, b, sa, sb))
    assert not bad, f"V 行经成员字桥接了两个语义类：{bad}"


def test_never_group_blocks_transitive_bridge_via_v_row():
    """帔／被、庥／休 释义不同（never_group）；被／𬒳、休／𫹎 仍算异体，帔、庥 不能经 𬒳、𫹎 又连回同组（CV3 12-24，CV0 同意）。"""
    vm = VariantMap.load()
    assert vm.semantic("被") == vm.semantic("𬒳")
    assert vm.semantic("休") == vm.semantic("𫹎")
    assert vm.semantic("帔") != vm.semantic("被") and vm.semantic("帔") != vm.semantic("𬒳")
    assert vm.semantic("庥") != vm.semantic("休") and vm.semantic("庥") != vm.semantic("𫹎")
