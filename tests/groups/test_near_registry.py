"""形近字组登记表 `near_groups/2`（W1 第一期，2026-11-28）：生成脚本的合表规则、读口、`ref` 展开，以及
「提交的 config/near_groups/v2.json 与生成脚本输出一致」的守卫。

合表规则与读口都用自造数据测；只有守卫读仓里的来源（`config/` 下的表和 `groups/registry.py`，不读活数据）。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _script():
    spec = importlib.util.spec_from_file_location("build_near_groups_v2", REPO / "scripts" / "build_near_groups_v2.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B = _script()


def _reg(gid, chars, typ="near", **kw):
    return {"id": gid, "chars": sorted(chars), "type": typ, "name": "".join(chars), "methods": kw.pop("methods", []), **kw}


def _p(*src, **extra):
    return {"src": set(src), **extra}


REG = [
    _reg("guan", "官宫宮", fold={"宮": "宫"}, families=["官", "宫宮"], methods=["near_p", "ctx"]),
    _reg("wm", "未末", methods=["ctx", "bars"]),
    _reg("sz", "宋朱未", methods=["ids"]),
    _reg("ce", "冊册", "variant", canon="冊", methods=["freq", "ids"]),
]


# ── 合表 ──────────────────────────────────────────────────────────────


def test_build_dedups_pairs_and_merges_src():
    t = B.build(REG, {"未末": _p("hand", "near_groups", core=True), "天夭": _p("near_groups", ng_src=["lib:qtw"]),
                      "侯𠋫": _p("near_groups", ng_src=["variant"])},
                evidence={"侯𠋫": {"fams": ["hydzd", "moe"]}})
    g = t["groups"]
    assert t["format"] == "near_groups/2"
    assert g["wm"]["pairs"]["未末"]["src"] == ["hand", "near_groups"]
    assert g["wm"]["src"] == ["hand", "near_groups", "registry"]
    assert g["p:天夭"]["type"] == "near" and g["p:天夭"]["chars"] == ["天", "夭"] and g["p:天夭"]["methods"] == []
    assert g["p:侯𠋫"]["type"] == "variant"
    assert list(g)[-2:] == ["p:侯𠋫", "p:天夭"]               # 注册组在前，单立字对在后
    assert t["n_pairs"] == 3 and t["n_registry"] == 4 and t["n_pair_groups"] == 2


def test_pair_attaches_to_every_group_holding_both_chars():
    t = B.build(REG, {"宋未": _p("font", font=0.99)})
    assert "宋未" in t["groups"]["sz"]["pairs"] and "p:宋未" not in t["groups"]
    assert "宋未" not in (t["groups"]["wm"].get("pairs") or {})          # wm 只有「未」，不挂
    t = B.build([*REG, _reg("wz", "未末朱")], {"未末": _p("hand")})
    assert "未末" in t["groups"]["wm"]["pairs"] and "未末" in t["groups"]["wz"]["pairs"]


def test_build_is_deterministic_regardless_of_input_order():
    pairs = {"未末": _p("hand"), "天夭": _p("near_groups"), "冊册": _p("near_groups", ng_src=["variant"])}
    a = B.dumps(B.build(REG, pairs))
    b = B.dumps(B.build(list(reversed(REG)), dict(reversed(list(pairs.items())))))
    assert a == b


def test_book_pair_clf_and_glyph_near(tmp_path):
    pc = tmp_path / "pair_clf.json"
    pc.write_text(json.dumps({"pairs": {"官宫": {"a": "官", "b": "宫", "tier": 3}, "天夭": {"a": "天", "b": "夭", "tier": 2}},
                              "context": ["己已"]}, ensure_ascii=False), encoding="utf-8")
    gn = tmp_path / "book.yaml"
    gn.write_text("params:\n  glyph_near:\n    groups:\n      gong:\n        chars: [宫, 宮, 官]\n"
                  "        methods: {cnn_small: models/glyph_near_gong}\n        trigger: member\n", encoding="utf-8")
    t = B.build(REG, {}, {"bk": B.book_pair_clf("bk", pc)}, {"bk": B.book_glyph_near(gn)})
    g = t["groups"]
    assert g["guan"]["books"]["bk"]["pair_clf"]["pairs"] == {"官宫": 3}
    assert g["guan"]["books"]["bk"]["glyph_near"] == {"id": "gong", "methods": {"cnn_small": "models/glyph_near_gong"},
                                                     "trigger": "member"}
    assert g["p:天夭"]["src"] == ["pair_clf:bk"] and g["p:天夭"]["books"]["bk"]["pair_clf"]["pairs"] == {"天夭": 2}
    jy = B.pair_key("己", "已")
    assert g["p:" + jy]["books"]["bk"]["pair_clf"]["pairs"] == {jy: "context"}
    assert t["books"] == ["bk"]


def test_repo_pair_sources_drop_list_spares_hand_and_human(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "confusable_human.json").write_text(json.dumps({"pairs": {"甲乙": 1.0}}, ensure_ascii=False), encoding="utf-8")
    (cfg / "confusable_font_degraded.json").write_text(json.dumps({"pairs": {"丙丁": 0.99, "戊己": 0.5}}, ensure_ascii=False),
                                                       encoding="utf-8")
    (cfg / "near_groups.json").write_text(json.dumps({"pairs": {"甲乙": {"src": ["human"], "core": True},
                                                                "庚辛": {"src": ["lib:x"], "near": {"x": 0.98}}}},
                                                     ensure_ascii=False), encoding="utf-8")
    (cfg / "near_groups_drop.tsv").write_text("# 注释\n甲乙\t人裁过的不受管\n丙丁\t假对\n壬癸\t手工核过的不受管\n", encoding="utf-8")
    (cfg / "near_groups").mkdir()
    (cfg / "near_groups" / "registry.json").write_text(json.dumps(
        {"groups": [{"id": "ry", "members": "日曰", "veto_pairs": [{"a": "曰", "b": "日"}]}],
         "veto_pair_groups": [{"id": "p:壬癸", "a": "壬", "b": "癸"}]}, ensure_ascii=False), encoding="utf-8")
    got = B.repo_pair_sources(tmp_path)
    k = B.pair_key
    assert got[k("甲", "乙")]["src"] == {"human", "near_groups"}
    assert k("丙", "丁") not in got and k("戊", "己") not in got  # 剔除名单／低于 τ
    assert got[k("庚", "辛")]["near"] == {"x": 0.98} and got[k("庚", "辛")]["ng_src"] == ["lib:x"]
    assert got[k("曰", "日")]["src"] == {"hand"}  # 否决对来自 <root>/config/near_groups/registry.json 的 veto_pairs／veto_pair_groups（12-04 起；原 hand.json）
    assert got[k("壬", "癸")]["src"] == {"hand"}


def test_repo_pair_sources_shape_pairs(tmp_path):
    """来源 7 `shape_pairs.json`（第四步刻形判法的字对，2026-11-28）：src＝shape，剔除名单也不剔。"""
    cfg = tmp_path / "config"
    (cfg / "near_groups").mkdir(parents=True)
    for f, d in (("confusable_human.json", {"pairs": {}}), ("confusable_font_degraded.json", {"pairs": {}}),
                 ("near_groups.json", {"pairs": {"之矣": {"src": ["lib:x"]}}})):
        (cfg / f).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    (cfg / "near_groups_drop.tsv").write_text("之矣\t假对\n", encoding="utf-8")
    (cfg / "near_groups" / "registry.json").write_text(json.dumps({"groups": []}), encoding="utf-8")
    (cfg / "near_groups" / "shape_pairs.json").write_text(json.dumps({"pairs": [{"a": "矣", "b": "之"}]}, ensure_ascii=False),
                                                         encoding="utf-8")
    got = B.repo_pair_sources(tmp_path)
    assert got["之矣"]["src"] == {"shape", "near_groups"}
    (cfg / "near_groups" / "shape_pairs.json").unlink()                  # 没这个文件：照旧（被剔除名单剔掉）
    assert "之矣" not in B.repo_pair_sources(tmp_path)


def test_type_override_for_pair_groups(tmp_path):
    """单立字对组的类型人定覆盖（Sheldon 11-28）：pair_clf 来的 侣侶 记 variant、凊淸 保持 near；成员、来源、别的组不变。"""
    ov = B.read_type_override(B.ROOT / "config" / "near_groups" / "type_override.json")
    assert ov["侣侶"] == "variant" and ov["凊淸"] == "near"
    # 隷隸𨽾 扩充（2026-12-06）：𨽻、𨽹 是另外的字，与组内各字都记 near；隸𨽻 2026-12-28 按字义查证改同字，由字对关系表定
    assert {ov[k] for k in ("隷𨽻", "隷𨽹", "隸𨽹", "𨽹𨽻", "𨽹𨽾")} == {"near"} and "隸𨽻" not in ov
    assert not {k: v for k, v in B.read_decided().items() if ov.get(k, v) != v}      # 与字对关系表打架的行不留
    f = tmp_path / "clf.json"
    f.write_text(json.dumps({"pairs": {"侣侶": {"a": "侣", "b": "侶", "tier": 2}, "凊淸": {"a": "凊", "b": "淸", "tier": 1},
                                       "戊庚": {"a": "戊", "b": "庚", "tier": 1}}}, ensure_ascii=False), encoding="utf-8")
    bp = {"qtw": B.book_pair_clf("qtw", f)}
    plain = B.build(REG, {}, bp)
    got = B.build(REG, {}, bp, type_override=ov)
    assert plain["groups"]["p:侣侶"]["type"] == "near" and got["groups"]["p:侣侶"]["type"] == "variant"
    assert got["groups"]["p:凊淸"]["type"] == "near" and got["groups"]["p:" + B.pair_key("戊", "庚")]["type"] == "near"
    for gid in plain["groups"]:                                         # 除 type 与由它定的文意缺省外逐键相同
        a, b = got["groups"][gid], plain["groups"][gid]
        assert {k: v for k, v in a.items() if k not in ("type", "handling", "context_from")} == \
            {k: v for k, v in b.items() if k not in ("type", "handling", "context_from")}
        assert {**a["handling"], "context": 0} == {**b["handling"], "context": 0}
    assert got["n_by_type"] == {**plain["n_by_type"], "near": plain["n_by_type"]["near"] - 1,
                                "variant": plain["n_by_type"].get("variant", 0) + 1}
    human = {"侣侶": "near"}
    assert B.build(REG, {}, bp, type_override=ov, decided=human)["groups"]["p:侣侶"]["type"] == "near"      # 人定表压过覆盖表
    assert B.build(REG, {}, type_override=ov) == B.build(REG, {})       # 对没进表：不起作用（仓里的表不带 pair_clf）
    bad = tmp_path / "ov.json"
    bad.write_text(json.dumps({"types": {"甲乙": "weird"}}), encoding="utf-8")
    with pytest.raises(ValueError):
        B.read_type_override(bad)


def test_pair_dict_classes_and_derived_type():
    """字对的 `dict`（2026-11-30）：人定优先于字典；≥2 个字典家族或刻本实证才算同字；单立字对组的类型由它派生。"""
    assert B.pair_dict(None) == {"class": "none"}
    assert B.pair_dict({"fams": ["hydzd", "moe"]}) == {"class": "same", "fams": ["hydzd", "moe"]}
    assert B.pair_dict({"fams": ["keben"]})["class"] == "same"                     # 刻本实证一家就够
    assert B.pair_dict({"fams": ["yitizi"]})["class"] == "one"
    assert B.pair_dict({"other": ["simp"]}) == {"class": "related", "other": ["simp"]}
    assert B.pair_dict({"human": "V"}) == {"class": "same", "human": "V"}
    veto = B.pair_dict({"fams": ["hydzd", "moe"], "human": "C"})                   # 字典多家说异体，人定不是：人定赢
    assert veto == {"class": "veto", "fams": ["hydzd", "moe"], "human": "C"}
    assert B.pair_dict({"fams": ["hydzd", "moe"], "distinct": True})["class"] == "veto"
    assert set(B.DICT_CLASSES) == {"same", "one", "related", "veto", "none"}
    ev = {"且旦": {"fams": ["hydzd", "moe"], "human": "C"}, "却卻": {"fams": ["hydzd", "moe"]}, "専專": {"fams": ["yitizi"]}}
    t = B.build(REG, {k: _p("near_groups", ng_src=["variant"]) for k in [*ev, "天夭"]}, evidence=ev)
    g = t["groups"]
    assert [g["p:" + k]["type"] for k in ("且旦", "却卻", "専專", "天夭")] == ["near", "variant", "near", "near"]
    assert g["p:且旦"]["pairs"]["且旦"]["dict"] == {"class": "veto", "fams": ["hydzd", "moe"], "human": "C"}
    assert t["n_pairs_by_class"] == {"same": 1, "one": 1, "related": 0, "veto": 1, "none": 1}
    over = B.build(REG, {"専專": _p("near_groups")}, evidence=ev, type_override={"専專": "variant"})
    assert over["groups"]["p:専專"]["type"] == "variant"                           # 人定覆盖是最后一层
    reg = B.build(REG, {"冊册": _p("near_groups")}, evidence={"冊册": {"human": "C"}})["groups"]["ce"]
    assert reg["type"] == "variant" and reg["pairs"]["冊册"]["dict"]["class"] == "veto"   # 注册组的类型不派生，只把说法记在对上


def test_pair_scope_priority():
    """`scope`：字体级 → 结构级 → 只在几部书里近 → 人工登记 → 无字形证据，取第一条成立的。"""
    assert B.pair_scope({"src": {"near_groups"}, "ng_src": ["lib:qtw"]}, {"font": 0.95, "ids": True}) == ("font", [])
    assert B.pair_scope({"src": {"font"}, "font": 0.99}, None) == ("font", [])
    assert B.pair_scope({"src": {"near_groups"}, "ng_src": ["lib:qtw"]}, {"ids": True}) == ("ids", [])
    assert B.pair_scope({"src": {"near_groups", "pair_clf:sj"}, "ng_src": ["lib:qtw", "lib:sk", "human"]}, None) == \
        ("books", ["qtw", "sj", "sk"])
    assert B.pair_scope({"src": {"hand"}}, {}) == ("hand", [])
    assert B.pair_scope({"src": {"near_groups"}, "ng_src": ["variant"]}, None) == ("none", [])
    assert list(B.SCOPES) == ["font", "ids", "books", "hand", "none"]
    t = B.build(REG, {"仙山": _p("near_groups", ng_src=["lib:qtw"]), "天夭": _p("near_groups", ng_src=["lib:qtw", "lib:sk"])},
                evidence={"天夭": {"ids": True}})
    e = t["groups"]["p:仙山"]["pairs"]["仙山"]
    assert e["scope"] == "books" and e["scope_books"] == ["qtw"]                   # 只在一部书的刻形里近
    assert "scope_books" not in t["groups"]["p:天夭"]["pairs"]["天夭"]
    assert t["n_pairs_by_scope"] == {"font": 0, "ids": 1, "books": 1, "hand": 0, "none": 0}


def test_repo_pair_evidence_reads_repo_tables(tmp_path):
    """证据读法：关系库核心包按来源家族去重（Unihan 两个属性算一家）、非字典来源的异体记 `variant?`、负边、人定字对表、字体全表、IDS 形近对表。"""
    from open_guji_cv.hanzi import families as F
    cfg = tmp_path / "config"
    for d in ("hanzi/core", "dicts", "ids"):
        (cfg / d).mkdir(parents=True)
    rows = [("甲", "乙", "variant", "0", "unihan:kSemanticVariant"), ("乙", "甲", "z", "0", "unihan:kZVariant"),
            ("丙", "丁", "variant", "1", "twedu"), ("丁", "丙", "variant", "1", "hydzd"), ("丙", "丁", "simp", "1", "cjkvi-simplified"),
            ("戊", "己", "variant", "0", "zi:戊"), ("戊", "己", "distinct", "0", "local:never"),
            ("庚", "辛", "variant", "1", "dypytz")]
    (cfg / "hanzi" / "core" / "edges.tsv").write_text("".join("\t".join(r) + "\t\t\t\n" for r in rows), encoding="utf-8")
    (cfg / "dicts" / "variants.pairkind.tsv").write_text("# 注释\n丙\t丁\tC\t人定\t\n", encoding="utf-8")
    (cfg / "confusable_font_degraded.json").write_text(json.dumps({"pairs": {"甲乙": 0.94}}, ensure_ascii=False), encoding="utf-8")
    (cfg / "ids" / "confusable_pairs_v1.tsv").write_text("# 头\na\tb\tkind\tcos\tdetail\n辛\t庚\tslot\t0.99\tx\n", encoding="utf-8")
    k = B.pair_key
    got = B.repo_pair_evidence([k("甲", "乙"), k("丙", "丁"), k("戊", "己"), k("庚", "辛"), k("壬", "癸")], tmp_path)
    assert got[k("甲", "乙")] == {"fams": ["unihan"], "font": 0.94}                 # 两个 Unihan 属性只算一家
    assert got[k("丙", "丁")] == {"fams": ["hydzd", "moe"], "other": ["simp"], "human": "C"}
    assert got[k("戊", "己")] == {"other": ["variant?"], "distinct": True}
    assert got[k("庚", "辛")] == {"other": ["variant?"], "ids": True}                # 整理表不算异体字典
    assert k("壬", "癸") not in got
    assert B.pair_dict(got[k("甲", "乙")])["class"] == "one" and B.pair_dict(got[k("丙", "丁")])["class"] == "veto"
    assert F.confirmed(["hydzd", "moe"]) and F.confirmed(["keben"]) and not F.confirmed(["unihan"])
    assert F.families(["twedu", "unihan:kZVariant", "unihan:kSemanticVariant", "dypytz"]) == ("moe", "unihan")


def test_committed_v2_dropped_zhiyi():
    """之矣 2026-11-29 移出登记表（Sheldon：两字形状差距大，不是形近字；CV0 同意）：没有组 `p:之矣`，现役护栏／对手表也没有。"""
    from open_guji_cv.clustering import confusable as C
    from open_guji_cv.groups import near_registry as NR
    with pytest.raises(KeyError):
        NR.load().get("p:之矣")
    for src in ("hand", "human", "font"):
        assert ("之", "矣") not in C.registry_pairs(src)
    assert "矣" not in C.partners().get("之", frozenset())


# ── 读口 ──────────────────────────────────────────────────────────────


@pytest.fixture
def reg_path(tmp_path):
    t = B.build(REG, {"未末": _p("hand"), "天夭": _p("near_groups"), "宋未": _p("font")},
                book_gn={"bk": {"gong": {"chars": ["宫", "宮", "官"], "methods": {"cnn_small": "m/g"}, "delta": 0.05}}})
    p = tmp_path / "v2.json"
    p.write_text(B.dumps(t), encoding="utf-8")
    return p


def test_load_lookup_and_filter(reg_path):
    from open_guji_cv.groups import near_registry as NR
    reg = NR.load(reg_path)
    assert len(reg) == 5 and "guan" in reg
    assert reg.get("guan").chars == ("官", "宫", "宮") and reg.get("guan").canon("宮") == "宫"
    assert [g.id for g in reg.groups_of("未")] == ["sz", "wm"]
    assert [g.id for g in reg.groups_of("天")] == ["p:天夭"] and not reg.get("p:天夭").registered
    assert [g.id for g in reg.groups_of("宮", "near")] == ["guan"] and reg.groups_of("宮", "variant") == []
    assert {g.id for g in reg.by_type("variant")} == {"ce"}
    with pytest.raises(ValueError):
        reg.by_type("形近")
    with pytest.raises(ValueError):                      # 2026-11-28 起只分 near／variant 两类
        reg.by_type("fold")
    with pytest.raises(KeyError):
        reg.get("nope")


def test_rejects_unknown_format_and_type(tmp_path):
    from open_guji_cv.groups.near_registry import NearRegistry
    with pytest.raises(ValueError):
        NearRegistry({"format": "near_groups/1", "groups": {}})
    with pytest.raises(ValueError):
        NearRegistry({"format": "near_groups/2", "groups": {"x": {"chars": ["甲", "乙"], "type": "形近"}}})


def test_glyph_near_spec(reg_path):
    from open_guji_cv.groups import near_registry as NR
    reg = NR.load(reg_path)
    assert reg.glyph_near_spec("guan") == {"chars": ["官", "宫", "宮"], "fold": {"宮": "宫"}, "methods": {}}
    assert reg.glyph_near_spec("guan", book="bk") == {"chars": ["官", "宫", "宮"], "fold": {"宮": "宫"},
                                                      "methods": {"cnn_small": "m/g"}, "delta": 0.05}
    assert reg.glyph_near_spec("wm", trigger="member") == {"chars": ["未", "末"], "methods": {}, "trigger": "member"}
    with pytest.raises(ValueError):
        reg.glyph_near_spec("wm", colour="red")


def test_expand_refs_without_ref_is_identity_and_hash_unchanged(reg_path):
    from open_guji_cv.core.engine import params_hash
    from open_guji_cv.groups import near_registry as NR
    from open_guji_cv.steps.glyph_near import GlyphNearParams
    plain = {"gong": {"chars": ["宫", "宮", "官"], "fold": {"宮": "宫"}, "trigger": "close", "delta": 0.03}}
    assert NR.expand_refs(plain, path=reg_path) is plain
    assert NR.expand_refs({}, path=reg_path) == {}
    assert params_hash(GlyphNearParams(groups=NR.expand_refs(plain, path=reg_path))) == params_hash(GlyphNearParams(groups=plain))


def test_expand_refs_feeds_3b_trigger(reg_path):
    from open_guji_cv.groups import near_registry as NR
    from open_guji_cv.steps.glyph_near import trigger_group
    got = NR.expand_refs({"gong": {"ref": "guan", "trigger": "member"}, "x": {"chars": ["天", "夭"]}}, book="bk",
                         path=reg_path)
    assert got["gong"] == {"chars": ["官", "宫", "宮"], "fold": {"宮": "宫"}, "methods": {"cnn_small": "m/g"},
                           "delta": 0.05, "trigger": "member"}
    assert got["x"] == {"chars": ["天", "夭"]}
    assert trigger_group([("宮", 0.9)], "宮", {"gong": got["gong"]}) == ("gong", "member")


# ── 守卫：提交的表与生成脚本一致 ─────────────────────────────────────


def test_committed_v2_matches_generator():
    committed = REPO / "config" / "near_groups" / "v2.json"
    assert committed.read_text(encoding="utf-8") == B.dumps(B.build_from_repo()), (
        "config/near_groups/v2.json 与来源（注册字组表、confusable、near_groups.json…）不同步："
        "跑 python scripts/build_near_groups_v2.py 再提交")


def test_committed_v2_loads_and_covers_registry():
    from open_guji_cv.groups import near_registry as NR
    from open_guji_cv.groups.registry import FLOW_GROUPS
    reg = NR.load()
    assert set(FLOW_GROUPS) <= set(reg.groups)
    assert reg.meta["books"] == []                       # 仓里的版本不带书级输入
    for gid, g in FLOW_GROUPS.items():
        assert set(reg.get(gid).chars) == set(g.members)


# ── 两类类型与处理方式 handling（2026-11-28 Sheldon 定）─────────────────


def test_default_handling_follows_current_flow():
    """缺省规则：形近异义组都许文意（2026-12-28），异体组看 flow 有没有 ctx；flow 有看图解法（IMG_SOLVERS＋near_p）或挂了会放行的 3b 方法 → admit；aspect 关。"""
    t = B.build(REG, {"天夭": _p("near_groups")})
    h = {gid: g["handling"] for gid, g in t["groups"].items()}
    assert h["guan"] == {"methods": ["pair_clf", "group_disc"], "context": True, "aspect": False, "action": "admit", "threshold": None}   # near_p；各组都许 pair_clf（A4）
    assert h["wm"] == {"methods": ["flow_shape", "flow_solver.bars", "pair_clf", "group_disc"], "context": True, "aspect": False, "action": "admit",
                       "threshold": None}   # bars；有字形方法 → flow_shape（A4）；主数组的看图解法 → flow_solver.<解法>（4d 清理）
    assert h["sz"]["context"] is True and h["sz"]["action"] == "admit"                                          # ids
    assert t["groups"]["sz"]["context_from"] == "default" and t["groups"]["wm"]["context_from"] == "flow"
    assert h["p:天夭"] == {"methods": ["pair_clf", "group_disc"], "context": True, "aspect": False, "action": "evidence", "threshold": None}
    ctx_only = B.build([_reg("ry", "日曰", methods=["ctx"])], {})["groups"]["ry"]["handling"]
    assert ctx_only["context"] is True and ctx_only["action"] == "evidence"
    assert B.default_handling({"methods": []}, ["stroke_veto"])["action"] == "evidence"     # 只降审的方法不算放行
    assert B.default_handling({"methods": []}, ["rr_shape"])["action"] == "admit"


def test_handling_override_and_validation(tmp_path):
    t = B.build(REG, {"天夭": _p("near_groups")},
                handling={"guan": {"methods": ["cnn_small"], "note": "x"},
                          "wm": {"methods": [], "context": True, "aspect": False, "action": "evidence"},
                          "p:天夭": {"methods": ["pair_shape"], "threshold": 0.9}})
    g = t["groups"]
    assert g["guan"]["handling"] == {"methods": ["cnn_small"], "context": True, "aspect": False, "action": "admit",
                                     "threshold": None, "note": "x"}
    assert g["wm"]["handling"]["action"] == "evidence"                                    # 人定值盖过缺省规则
    assert g["p:天夭"]["handling"]["action"] == "admit" and g["p:天夭"]["handling"]["threshold"] == 0.9
    with pytest.raises(ValueError, match="nope"):
        B.build(REG, {}, handling={"nope": {"methods": []}})
    for bad in ({"methods": ["vis_llm"]}, {"context": "yes"}, {"action": "veto"}, {"threshold": "high"}, {"colour": 1}):
        f = tmp_path / "h.json"
        f.write_text(json.dumps({"groups": {"wm": bad}}), encoding="utf-8")
        with pytest.raises(ValueError):
            B.read_handling(f)
    assert B.read_handling(tmp_path / "missing.json") == {}


def test_committed_v2_two_types_and_handling():
    """只有 near／variant 两类；原 fold 组（带 families 的 near_form 组）归 near、组内异体归并 `fold` 照旧；
    日曰、己已巳不配看图方法（含 stroke_veto）、走文意；宽高比只有日曰开（Sheldon 11-28 订正：按现役，书级可覆盖），
    己已巳关；handling.json 里人定的 methods 原样进表。"""
    from open_guji_cv.groups import near_registry as NR
    from open_guji_cv.groups.near_methods import METHODS
    raw = json.loads((REPO / "config" / "near_groups" / "v2.json").read_text(encoding="utf-8"))
    assert set(raw["types"]) == {"near", "variant"} and set(raw["n_by_type"]) == {"near", "variant"}
    assert {g["type"] for g in raw["groups"].values()} == {"near", "variant"}
    reg = NR.load()
    old_fold = {"guan", "hou", "kgc", "tsh", "xz"}      # zh 2026-12-22 起不再有 fold（㑹 移出）
    assert {g.id for g in reg.groups.values() if g.fold and g.registered} == old_fold
    assert all(reg.get(gid).type == "near" for gid in old_fold)
    assert reg.get("guan").fold == {"宮": "宫"}
    for gid, aspect, action in (("jys", False, "evidence"), ("ry", True, "admit")):
        assert reg.handling_of(gid) == {"methods": [], "context": True, "aspect": aspect, "action": action,
                                        "threshold": None, "note": reg.handling_of(gid)["note"]}
    from open_guji_cv.groups.shape_stage import shape_methods
    want = B.read_handling(B.HANDLING)
    for gid, g in reg.groups.items():
        h = reg.handling_of(gid)
        assert set(h["methods"]) <= set(METHODS)
        dflt = (["flow_shape"] if shape_methods(gid) else []) + B.flow_solvers(gid) + ["pair_clf", "group_disc"]   # 有 5a.2 字形方法的注册组缺省挂 flow_shape、主数组看图解法挂 flow_solver.<解法>，各组许 pair_clf 与 group_disc
        assert h["methods"] == want.get(gid, {}).get("methods", dflt)
        assert h["aspect"] is (gid == "ry")                               # 现役宽高比只有 ry
    assert "cnn_small" in reg.handling_of("guan")["methods"]              # 殿本 gong（宫宮官）挂 cnn_small 不受影响
    assert "stroke_veto" in reg.handling_of("zy")["methods"]              # qg（千干）挂在 zy 下


def test_type_and_handling_feed_no_current_reader(tmp_path):
    """fold→near 与新加的 handling 不改任何现役读口：把表改回旧类型（带 fold 字段的注册 near 组记 fold）、去掉 handling，
    `registry_pairs`（→ NEVER_MATCH_FAMILIES／partners／_PARTNER／NEAR_FORM_CHARS／manager N01）、`glyph_near_spec`、
    `groups_of`、`canon`、`expand` 逐项相同。"""
    from open_guji_cv.clustering import confusable as C
    from open_guji_cv.groups import near_registry as NR
    raw = json.loads((REPO / "config" / "near_groups" / "v2.json").read_text(encoding="utf-8"))
    old = json.loads(json.dumps(raw))
    for g in old["groups"].values():
        g.pop("handling")
        if g.get("fold") and "registry" in g["src"]:
            g["type"] = "fold"
    p_old = tmp_path / "old.json"
    p_old.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    new, legacy = NR.load(), NR.load(p_old)
    assert sum(g["type"] == "fold" for g in old["groups"].values()) == 5
    assert all(g.type == "near" for g in legacy.groups.values() if g.fold and g.registered)   # 旧表的 fold 读成 near
    assert legacy.handling_of("jys") == NR.DEFAULT_HANDLING                                  # 没写 handling：缺省
    for src in ("hand", "human", "font", "near_groups", "shape"):
        assert C.registry_pairs(src) == C.registry_pairs(src, path=p_old)
    assert list(new.groups) == list(legacy.groups)
    for gid, g in new.groups.items():
        o = legacy.get(gid)
        assert (g.chars, g.fold, g.methods, g.src, g.books, g.pairs) == (o.chars, o.fold, o.methods, o.src, o.books, o.pairs)
        assert new.glyph_near_spec(gid) == legacy.glyph_near_spec(gid)
        assert {c: g.canon(c) for c in g.chars} == {c: o.canon(c) for c in o.chars}
    for c in new._by_char:
        assert [g.id for g in new.groups_of(c)] == [g.id for g in legacy.groups_of(c)]
    spec = {"gong": {"ref": "guan", "trigger": "member"}, "qg": {"ref": "zy", "chars": ["千", "干"]}}
    assert new.expand(spec, "bk") == legacy.expand(spec, "bk")


def test_committed_v2_derived_type_dict_scope():
    """仓里的表（2026-11-30 Sheldon 同意类型改派生）：单立字对组的类型＝`dict.class` 是不是 same（人定覆盖除外）；
    人定纯形近的 且旦、土士 一类不再记成异体，字典多家认同字的 却卻、強强 记成异体；每个字对都有 dict 与 scope。"""
    raw = json.loads((REPO / "config" / "near_groups" / "v2.json").read_text(encoding="utf-8"))
    ov = B.read_type_override(B.ROOT / "config" / "near_groups" / "type_override.json")
    seen: dict[str, dict] = {}
    for gid, g in raw["groups"].items():
        for k, e in (g.get("pairs") or {}).items():
            assert e["dict"]["class"] in B.DICT_CLASSES and e["scope"] in B.SCOPES
            assert ("scope_books" in e) == (e["scope"] == "books") and e.get("scope_books", ["x"])
            assert seen.setdefault(k, e) == e                                       # 同一对挂在几个组里，说法一样
        if gid.startswith(B.PAIR_PREFIX):
            k = gid[len(B.PAIR_PREFIX):]
            assert g["type"] == ov.get(k, "variant" if g["pairs"][k]["dict"]["class"] == "same" else "near")
    assert sum(raw["n_pairs_by_class"].values()) == raw["n_pairs"] == sum(raw["n_pairs_by_scope"].values()) == len(seen)
    typ = {gid[2:]: g["type"] for gid, g in raw["groups"].items() if gid.startswith("p:")}
    assert [typ[k] for k in ("且旦", "丹舟", "刀刁", "壬王", "東柬")] == ["near"] * 5
    assert [typ[k] for k in ("却卻", "強强", "冰氷", "乗乘")] == ["variant"] * 4
    assert seen["且旦"]["dict"]["class"] == "veto" and seen["且旦"]["dict"]["fams"]   # 字典把它列成了异体，人定压住
    assert seen["仙山"]["scope"] == "books" and seen["仙山"]["scope_books"] == ["qtw"]


def test_derived_fields_feed_no_current_reader(tmp_path):
    """类型派生与 dict／scope 不改任何现役读口：把单立字对组的类型全翻过来、去掉字对的派生字段，
    `registry_pairs`（→ NEVER_MATCH_FAMILIES／partners／NEAR_FORM_CHARS／manager N01）、`glyph_near_spec`、`handling_of`、
    `groups_of`、`canon`、`expand` 逐项相同。"""
    from open_guji_cv.clustering import confusable as C
    from open_guji_cv.groups import near_registry as NR
    raw = json.loads((REPO / "config" / "near_groups" / "v2.json").read_text(encoding="utf-8"))
    old = json.loads(json.dumps(raw))
    for gid, g in old["groups"].items():
        if gid.startswith(B.PAIR_PREFIX):
            g["type"] = "near" if g["type"] == "variant" else "variant"
        for e in (g.get("pairs") or {}).values():
            for f in ("dict", "scope", "scope_books"):
                e.pop(f, None)
    p_old = tmp_path / "old.json"
    p_old.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    new, legacy = NR.load(), NR.load(p_old)
    for src in ("hand", "human", "font", "near_groups", "shape"):
        assert C.registry_pairs(src) == C.registry_pairs(src, path=p_old)
    assert list(new.groups) == list(legacy.groups)
    for gid, g in new.groups.items():
        o = legacy.get(gid)
        assert (g.chars, g.fold, g.methods, g.src, g.books) == (o.chars, o.fold, o.methods, o.src, o.books)
        assert {k: e["src"] for k, e in g.pairs.items()} == {k: e["src"] for k, e in o.pairs.items()}
        assert new.glyph_near_spec(gid) == legacy.glyph_near_spec(gid) and new.handling_of(gid) == legacy.handling_of(gid)
        assert {c: g.canon(c) for c in g.chars} == {c: o.canon(c) for c in o.chars}
    for c in new._by_char:
        assert [g.id for g in new.groups_of(c)] == [g.id for g in legacy.groups_of(c)]
    spec = {"gong": {"ref": "guan", "trigger": "member"}, "qg": {"ref": "zy", "chars": ["千", "干"]}}
    assert new.expand(spec, "bk") == legacy.expand(spec, "bk")


# ── 3b 守 handling.methods ──────────────────────────────────────────


def test_resolve_skips_methods_outside_handling(caplog):
    import logging

    from open_guji_cv.groups import near_registry as NR
    assert NR.STRICT_METHODS is False                                      # 过渡期：警告、跳过、计数
    reg = NR.load()
    groups = {"jys": {"ref": "jys", "trigger": "cands", "methods": {"stroke_veto": {"path": "m.json", "group": "jys"}}},
              "ryx": {"chars": ["日", "曰"], "methods": {"rr_shape": "m.json"}},                 # 没 ref：按 chars 对到 ry
              "rr": {"ref": "rr", "methods": {"rr_shape": "r.json", "wu_shape": "w.json"}},
              "_guard": {"trigger": "guard", "methods": {"near_knn": "k.json"}},               # 伪组不核
              "x": {"chars": ["天", "地"], "methods": {"cnn_small": "c"}}}                      # 哪组都不包含：不核
    with caplog.at_level(logging.WARNING, logger="open_guji_cv.groups.near_registry"):
        got, skipped = reg.resolve(groups, "bk")
    assert skipped == [("jys", "jys", "stroke_veto"), ("rr", "rr", "wu_shape"), ("ryx", "ry", "rr_shape")]
    assert "jys" not in got and "ryx" not in got                           # 方法全被跳过的组整组不跑
    assert got["rr"]["methods"] == {"rr_shape": "r.json"} and got["rr"]["chars"] == ["人", "入", "八"]
    assert got["_guard"] == groups["_guard"] and got["x"] == groups["x"]
    assert "跳过 3 个" in caplog.text
    with pytest.raises(ValueError, match=r"组 jys（登记表 jys，允许 \[\]）挂了 stroke_veto"):
        reg.resolve(groups, "bk", strict=True)
    assert reg.registry_group_of("gong", {"chars": ["宫", "宮", "官"]}) == "guan"
    assert reg.match_chars(["千", "干"]) == "zy" and reg.match_chars([]) is None


def test_resolve_keeps_dianben_gong_and_hash():
    """殿本现有写法（gong 组只写 chars、挂 cnn_small）：不跳过，原样返回同一个对象，参数哈希逐位不变。"""
    from open_guji_cv.core.engine import params_hash
    from open_guji_cv.groups import near_registry as NR
    from open_guji_cv.steps.glyph_near import GlyphNearParams, _expand
    gong = {"gong": {"chars": ["宫", "宮", "官"], "fold": {"宮": "宫"}, "trigger": "close",
                     "methods": {"cnn_small": "models/glyph_near_gong"}}}
    got, skipped = NR.resolve(gong, "bk")
    assert got is gong and skipped == []
    p = GlyphNearParams(groups=gong)
    q = _expand(p, "bk")
    assert q is p and params_hash(q) == params_hash(GlyphNearParams(groups=gong)) and q._skipped == ()
    ref = {"gong": {"ref": "guan", "methods": {"cnn_small": "models/glyph_near_gong"}}}
    assert NR.resolve(ref, "bk")[1] == []
    assert NR.resolve({}, "bk") == ({}, [])


def test_handling_book_override():
    """书配置优先、登记表 handling 是缺省（Sheldon 11-28）：书级可盖 context／aspect／action／threshold，methods 不许放宽。"""
    from open_guji_cv.groups import near_registry as NR
    assert NR.handling_of("ry")["aspect"] is True
    got = NR.handling_of("ry", {"aspect": False, "threshold": 0.9})
    assert got["aspect"] is False and got["threshold"] == 0.9 and got["methods"] == [] and got["context"] is True
    assert NR.handling_of("ry")["aspect"] is True                        # 覆盖不改表
    assert NR.handling_of("jys", {}) == NR.handling_of("jys")
    for bad in ({"methods": ["stroke_veto"]}, {"aspect": "yes"}, {"action": "veto"}, {"threshold": "high"}, {"colour": 1}):
        with pytest.raises(ValueError):
            NR.handling_of("ry", bad)


def test_ref_missing_group_names_book_group_and_ref():
    """书配置 ref 指的组登记表里没有（如 11-29 移出的 p:之矣）：报 UnknownGroupRef，写清书、书配置组、ref；仍是 KeyError。"""
    from open_guji_cv.groups import near_registry as NR
    groups = {"zy": {"ref": "p:之矣", "trigger": "cands", "methods": {"pair_shape": {}}}}
    for call in (lambda: NR.resolve(groups, "988g3f0wsu"), lambda: NR.expand_refs(groups, "988g3f0wsu"),
                 lambda: NR.load().check_methods(groups, book="988g3f0wsu")):
        with pytest.raises(NR.UnknownGroupRef) as ei:
            call()
        msg = str(ei.value)
        assert "988g3f0wsu" in msg and "'zy'" in msg and "p:之矣" in msg
        assert isinstance(ei.value, KeyError) and isinstance(ei.value, ValueError)


def test_registered_queries_match_flow_groups_and_exclude_pairs(tmp_path):
    """SA19 迁移等价契约：near_registry 按 g.registered 过滤后的只读查询与 FLOW_GROUPS 191 组 100% 等价，且不混入 p:* 单立对。"""
    from types import SimpleNamespace
    from open_guji_cv.feedback import llm_queue
    from open_guji_cv.groups import ids_online, ids_retrain, near_registry as NR
    from open_guji_cv.groups.registry import FLOW_GROUPS

    reg = NR.load()
    registered = {gid: g for gid, g in reg.groups.items() if g.registered}
    pairs = [gid for gid, g in reg.groups.items() if not g.registered]
    assert pairs and all(gid.startswith(NR.PAIR_PREFIX) for gid in pairs)
    sample_pair = pairs[0]

    assert len(registered) == len(FLOW_GROUPS) == 191
    assert set(registered) == set(FLOW_GROUPS)
    assert not any(gid.startswith(NR.PAIR_PREFIX) for gid in registered)

    expected = {gid: {"name": g.name, "kind": g.kind, "members": g.members} for gid, g in FLOW_GROUPS.items()}
    actual = {gid: {"name": g.raw.get("name"), "kind": g.raw["registry"]["kind"], "members": frozenset(g.chars)}
              for gid, g in reg.groups.items() if g.registered}
    assert actual == expected

    for gid, g in FLOW_GROUPS.items():
        assert ids_online._members(gid) == g.members
        assert ids_retrain._members(gid) == g.members
    for bad in (sample_pair, "__nonexistent__"):
        with pytest.raises(KeyError):
            ids_online._members(bad)
        with pytest.raises(KeyError):
            ids_retrain._members(bad)

    # llm_queue.collect：注册组返回排序成员，p:* 单立对返回空
    reg_gid = next(iter(FLOW_GROUPS))
    page = tmp_path / "p0001.json"
    page.write_text(json.dumps({"columns": [{"chars": [
        {"id": "v:1:1:1", "char": "甲", "evidence": {"group": {"id": reg_gid, "solvers": [
            {"why": llm_queue.PENDING, "ask": {"ver": "v1", "l": "左", "r": "右"}}]}} },
        {"id": "v:1:1:2", "char": "乙", "evidence": {"group": {"id": sample_pair, "solvers": [
            {"why": llm_queue.PENDING, "ask": {"ver": "v1", "l": "左", "r": "右"}}]}} },
    ]}]}, ensure_ascii=False), encoding="utf-8")
    by_group = {r["group"]: r["members"] for r in llm_queue.collect([page])}
    assert by_group[reg_gid] == sorted(FLOW_GROUPS[reg_gid].members)
    assert by_group[sample_pair] == []

    # eval_near.knn_settle：注册组生效跳过，skip_groups 里的 p:* 单立对不得当作跳过组
    spec = importlib.util.spec_from_file_location("eval_near", REPO / "scripts" / "eval_near.py")
    en = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(en)
    reg_cs = list(FLOW_GROUPS[reg_gid].members)[:2]
    res_reg = en.knn_settle(SimpleNamespace(model={"skip_groups": [reg_gid], "skip_chars": set()}),
                            {"evidence": {}}, {"char": reg_cs[0], "candidates": [(reg_cs[1], 0.9)]})
    assert res_reg["why"] == "abstain:skip"
    reg_chars = {c for g in FLOW_GROUPS.values() for c in g.members}
    pair_only_pair = next(gid for gid in pairs if set(reg.groups[gid].chars).isdisjoint(reg_chars))
    pc = list(reg.groups[pair_only_pair].chars)
    res_pair = en.knn_settle(SimpleNamespace(model={"skip_groups": [pair_only_pair], "skip_chars": set()}),
                             {"evidence": {"why": "abstain:no_ink"}}, {"char": pc[0], "candidates": [(pc[1], 0.9)]})
    assert res_pair["why"] == "abstain:no_ink"


def test_sa23_registered_queries_match_flow_groups_and_exclude_pairs(monkeypatch):
    """SA23 迁移等价契约：10 处迁移点按 g.registered 过滤，结果与 FLOW_GROUPS 191 组完全一致且排除 p:* 单立对。"""
    from types import SimpleNamespace
    from open_guji_cv.groups import edge_pairs, near_knn, near_registry as NR, release_gate
    from open_guji_cv.groups.registry import FLOW_GROUPS
    from open_guji_cv.steps import seed_admit_common as SAC, seed_admit_groups as SAG, seed_admit_veto as SAV

    reg = NR.load()
    pairs = [gid for gid, g in reg.groups.items() if not g.registered]
    assert pairs and all(gid.startswith(NR.PAIR_PREFIX) for gid in pairs)
    reg_chars = frozenset(c for g in FLOW_GROUPS.values() for c in g.members)
    sample_pair = pairs[0]
    pair_only_pair = next(gid for gid in pairs if set(reg.groups[gid].chars).isdisjoint(reg_chars))
    pc = list(reg.groups[pair_only_pair].chars)

    # edge_pairs._group_chars / _group_kinds (#4, #5)
    edge_pairs._group_chars.cache_clear()
    edge_pairs._group_kinds.cache_clear()
    assert edge_pairs._group_chars() == reg_chars
    exp_kinds: dict[str, set[str]] = {}
    for g in FLOW_GROUPS.values():
        for c in g.members:
            exp_kinds.setdefault(c, set()).add(getattr(g, "kind", None) or "")
    assert edge_pairs._group_kinds() == {k: frozenset(v) for k, v in exp_kinds.items()}

    # release_gate._near_group_mates (#6)
    release_gate._near_group_mates.cache_clear()
    exp_mates: dict[str, set[str]] = {}
    for g in FLOW_GROUPS.values():
        if getattr(g, "kind", "near_form") != "near_form":
            continue
        mem = set(g.members)
        for c in mem:
            exp_mates.setdefault(c, set()).update(d for d in mem if reg.get(g.id).related(c, d))    # 拆了小组的只算同一小组
    assert release_gate._near_group_mates() == exp_mates

    # seed_admit_common._fold_hold / _pair_facts (#14, #15)
    reg_gid = next(iter(FLOW_GROUPS))
    reg_c = next(iter(FLOW_GROUPS[reg_gid].members))
    assert SAC._fold_hold(SimpleNamespace(evidence={"fold_pending": {"group": reg_gid}}), reg_c) is True
    assert SAC._fold_hold(SimpleNamespace(evidence={"fold_pending": {"group": sample_pair}}), reg.groups[sample_pair].chars[0]) is False
    assert SAC._fold_hold(SimpleNamespace(evidence={"fold_pending": {"group": pair_only_pair}}), pc[0]) is False

    SAC._pair_facts.cache_clear()
    reg_pair_gid = next(gid for gid, g in FLOW_GROUPS.items() if len(g.members) >= 2)
    ra, rb = sorted(FLOW_GROUPS[reg_pair_gid].members)[:2]
    exp_pg = tuple(sorted((gid, getattr(g, "kind", "") or "") for gid, g in FLOW_GROUPS.items()
                          if ra in g.members and rb in g.members))
    assert SAC._pair_facts(ra, rb, False).groups == exp_pg
    assert SAC._pair_facts(pc[0], pc[1], False).groups == ()

    # seed_admit_groups._group_members / _group_variant / _override_ok (#16, #17, #18)
    for gid, g in FLOW_GROUPS.items():
        assert SAG._group_members(gid) == g.members
        assert SAG._group_variant(gid) == (g.kind == "variant")
    assert SAG._group_members(sample_pair) == frozenset()
    assert SAG._group_members(None) == frozenset()
    assert SAG._group_variant(sample_pair) is False
    assert SAG._override_ok([reg_pair_gid], ra, rb) is True
    assert SAG._override_ok([pair_only_pair], pc[0], pc[1]) is False

    # seed_admit_groups._fold_pass (#19)：p:* 单立对不得当作注册折叠组放行
    rec = SimpleNamespace(
        id="v:1:1:1", slot=1, char=pc[0], admit=False, provenance="match", channel=None,
        doubts=[], evidence={"group": {"id": pair_only_pair}},
    )
    p = SimpleNamespace(
        fold_groups=(pair_only_pair,), fold_ref_char=True, fold_ruling_first=False,
        fold_occluded=False, fold_occluded_lib_max_cov=None, fold_coord_ref=False,
        fold_lib_top_in_group=False, fold_aspect=None, fold_aspect_ctx_veto=None,
        fold_ctx_vias=(), group_flow_llm_model="",
    )
    assert SAG._fold_pass(p, [SimpleNamespace(col=1, chars=[rec])], {rec.id: (pc[0],)}) == 0
    assert rec.admit is False

    # seed_admit_veto._witness3_knn_veto_fn (#21)：skip_groups 里的 p:* 单立对不得触发跳过
    seen = {}
    fake_model = {
        "skip_groups": [pair_only_pair, reg_pair_gid],
        "skip_chars": set(),
        "votes_min": 3, "full_votes_min": 3, "guard": 1.0,
    }
    monkeypatch.setattr(near_knn, "load", lambda _p: fake_model)
    monkeypatch.setattr(SAV._C, "_page_patch", lambda *_a: "img")

    def fake_judge(_img, _m, cs):
        seen["cs"] = cs
        return {"pick": cs[0], "votes": 3, "ratio": 1.0, "full": cs[0], "full_votes": 3, "nn": 0.1}

    monkeypatch.setattr(near_knn, "judge", fake_judge)
    veto = SAV._witness3_knn_veto_fn(SimpleNamespace(group_flow_near_knn="dummy"), None, 1)
    assert veto(1, SimpleNamespace(slot=1, sub=None), ra, rb) is None  # 注册组跳过
    assert "cs" not in seen
    res = veto(1, SimpleNamespace(slot=1, sub=None), pc[0], pc[1])  # p:* 不跳过
    assert res is not None and res["pick"] == pc[0] and seen["cs"] == [pc[0], pc[1]]


