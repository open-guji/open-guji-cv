"""配置组层（2026-11-28，CV0）：代码缺省 < 组 < 书（基础配置）< 册 < 运行覆盖。见 core/book_config.py 模块头。"""
from __future__ import annotations

import json

import pytest
import yaml

from open_guji_cv.core import book_config as bc

VOL = {"id": "v1", "title": "t", "raw_dir": "raw"}


@pytest.fixture
def ws(tmp_path, monkeypatch):
    (tmp_path / "books").mkdir()
    (tmp_path / "config").mkdir()
    monkeypatch.delenv(bc.OVERRIDE_ENV, raising=False)
    monkeypatch.delenv("GUJI_DATA_BRANCH", raising=False)
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "data_home"))
    monkeypatch.delenv("GUJI_WORKSPACE", raising=False)
    return tmp_path


def _w(p, doc):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    return p


def _group(name, ver, doc):
    return _w(bc.group_config_path(name, ver), doc)


def test_group_sits_between_code_and_book(ws):
    _group("wyg", 1, {"meta": {"title": "文渊阁写本"}, "expected_cols": 8, "chars_per_line": 21,
                      "params": {"align_ref": {"coord_dp": True, "coord_relaxed": True}}})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1", "glyph": ["wyg"]}, "chars_per_line": 22,
                                               "params": {"align_ref": {"coord_relaxed": False}}})
    p = _w(ws / "books" / "v1.yaml", VOL)
    d = bc.effective_book_dict(p)
    assert d["expected_cols"] == 8                       # 只组里有
    assert d["chars_per_line"] == 22                     # 书压组
    assert d["params"]["align_ref"] == {"coord_dp": True, "coord_relaxed": False}
    assert "meta" not in d
    assert bc.provenance(p)["expected_cols"] == "组 wyg@1"
    prov = bc.params_provenance(p, {})
    assert prov["align_ref.coord_dp"] == (True, "组 wyg@1") and prov["align_ref.coord_relaxed"][1] == "基础配置"


def test_same_effective_when_book_keeps_duplicates(ws):
    """入组时书里与组同值的键先不删（旧 cv 不认组层）：生效字典除 groups 外与入组前逐键相同。"""
    book = {"expected_cols": 8, "params": {"align_ref": {"coord_dp": True}}}
    _w(ws / "config" / "book_defaults.yaml", book)
    p = _w(ws / "books" / "v1.yaml", VOL)
    before = bc.effective_book_dict(p)
    _group("wyg", 1, book)
    _w(ws / "config" / "book_defaults.yaml", {**book, "groups": {"config": "wyg@1"}})
    after = bc.effective_book_dict(p)
    after.pop("groups")
    assert after == before


def test_missing_group_copy_is_an_error(ws):
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@2"}})
    p = _w(ws / "books" / "v1.yaml", VOL)
    with pytest.raises(bc.BookConfigError, match="guji db pull"):
        bc.effective_book_dict(p)


@pytest.mark.parametrize("doc", [
    {"book_id": "x"}, {"corpus": 3}, {"references": []}, {"codepoints": ["别"]}, {"src_w": 1600},
    {"outer_gap": {"top": 1}}, {"params": {"char_decide": {"follow_ref": "a=b"}}},
    {"params": {"row_segment": {"roster_title_anchor": "前漢書"}}},
    {"params": {"row_segment": {"layout_prior": "corpus/daizhige/layout_slots.jsonl"}}},
    {"params": {"group_decision": {"handling": {"x": {"methods": ["a"]}}}}},
])
def test_group_forbidden_keys(ws, doc):
    _group("wyg", 1, doc)
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"}})
    p = _w(ws / "books" / "v1.yaml", VOL)
    with pytest.raises(bc.BookConfigError):
        bc.effective_book_dict(p)


def test_group_convention_ref_keys_allowed_and_overridable(ws):
    _group("wenyuange", 28, {
        "params": {
            "align_ref": {"page_pins": "page_pins.jsonl"},
            "row_segment": {
                "roster_ref_corpus": "daizhige",
                "roster_ref_pins": "page_pins.jsonl",
                "use_dzg_runs_spec": True,
            },
        },
    })
    _w(ws / "config" / "book_defaults.yaml", {
        "groups": {"config": "wenyuange@28"},
        "params": {"row_segment": {"roster_title_anchor": "宋史"}},
    })
    p = _w(ws / "books" / "001.yaml", {**VOL, "id": "001"})
    eff = bc.effective_book_dict(p)
    assert eff["params"]["align_ref"]["page_pins"] == "page_pins.jsonl"
    rs = eff["params"]["row_segment"]
    assert rs["roster_ref_corpus"] == "daizhige"
    assert rs["roster_ref_pins"] == "page_pins.jsonl"
    assert rs["use_dzg_runs_spec"] is True
    assert rs["roster_title_anchor"] == "宋史"
    # Book layer can still override group default
    _w(ws / "config" / "book_defaults.yaml", {
        "groups": {"config": "wenyuange@28"},
        "params": {"align_ref": {"page_pins": "custom_pins.jsonl"}},
    })
    assert bc.effective_book_dict(p)["params"]["align_ref"]["page_pins"] == "custom_pins.jsonl"


def test_group_decision_handling_without_methods_ok(ws):
    _group("wyg", 1, {"params": {"group_decision": {"handling": {"x": {"mode": "a"}}}}})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"},
                                               "params": {"group_decision": {"handling": {"y": {"mode": "b"}}}}})
    p = _w(ws / "books" / "v1.yaml", VOL)
    h = bc.effective_book_dict(p)["params"]["group_decision"]["handling"]
    assert h == {"x": {"mode": "a"}, "y": {"mode": "b"}}           # 映射深合并


def test_old_admit_key_in_group_folds(ws):
    """组里写旧键 seed_admit、书里写新键 char_decide：合层后只剩 char_decide（CV4 11-28）。"""
    _group("wyg", 1, {"params": {"seed_admit": {"alt_require_matched": True}}})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"},
                                               "params": {"char_decide": {"lane_header_formula": True}}})
    p = _w(ws / "books" / "v1.yaml", VOL)
    ps = bc.effective_book_dict(p)["params"]
    assert "seed_admit" not in ps
    assert ps["char_decide"] == {"alt_require_matched": True, "lane_header_formula": True}


def test_groups_only_in_book_layer(ws, monkeypatch):
    p = _w(ws / "books" / "v1.yaml", {**VOL, "groups": {"config": "wyg@1"}})
    with pytest.raises(bc.BookConfigError, match="groups"):
        bc.effective_book_dict(p)
    _w(ws / "books" / "v1.yaml", VOL)
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"groups": {"config": "wyd@1"}}))
    with pytest.raises(bc.BookConfigError):
        bc.effective_book_dict(p)


@pytest.mark.parametrize("v", ["wyg", "wyg@0", "Wyg@1", "wyg@x", ["wyg@1", "wyd@1"]])
def test_bad_group_ref(v):
    with pytest.raises(bc.BookConfigError):
        bc.book_groups({"groups": {"config": v}})


def test_book_groups_and_effective_defaults(ws):
    assert bc.book_groups({}) == {"config": None, "glyph": [], "corpus": [], "model": []}
    g = bc.book_groups({"groups": {"config": "wyg@1", "glyph": "wyg", "model": ["wyg"]}})
    assert g == {"config": ("wyg", 1), "glyph": ["wyg"], "corpus": [], "model": ["wyg"]}
    _group("wyg", 1, {"expected_cols": 8, "chars_per_line": 21})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"}, "chars_per_line": 22})
    d = bc.effective_defaults(ws)
    assert (d["expected_cols"], d["chars_per_line"]) == (8, 22)
    assert bc.effective_defaults(ws / "books" / "v1.yaml") == d


def test_group_codepoints_under_book(ws, monkeypatch):
    """组里的 codepoints:（12-09，Book T24）：几部书共用，垫在书级码位最底下——
    组 < config/codepoints.yaml < 基础配置 < 册 yaml，逐条覆盖。"""
    from open_guji_cv.core.book import load_book
    monkeypatch.setenv("GUJI_WORKSPACE", str(ws))
    _group("hanshu", 1, {"codepoints": {"别": "別", "晩": "晚", "屛": "屏", "巻": "卷"}})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "hanshu@1"}, "codepoints": {"屛": "屛"}})
    _w(ws / "config" / "codepoints.yaml", {"codepoints": {"晩": "晩", "内": "內"}})
    p = _w(ws / "books" / "v1.yaml", {**VOL, "codepoints": {"巻": "卷x"}})
    assert bc.group_codepoints(p) == {"别": "別", "晩": "晚", "屛": "屏", "巻": "卷"}
    assert "codepoints" not in bc.effective_book_dict(p) or bc.effective_book_dict(p)["codepoints"] == {
        "屛": "屛", "巻": "卷x"}                         # 合层字典里只有书、册层的
    book = load_book("v1", ws / "books")
    assert book.codepoints == {"别": "別", "晩": "晩", "屛": "屛", "巻": "卷x", "内": "內"}


def test_no_group_codepoints_unchanged(ws, monkeypatch):
    """组里没写 codepoints:：书级码位与以前逐位相同（不影响指纹）。"""
    from open_guji_cv.core.book import load_book
    _group("wyg", 1, {"expected_cols": 8})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"}})
    _w(ws / "config" / "codepoints.yaml", {"codepoints": {"别": "別"}})
    p = _w(ws / "books" / "v1.yaml", VOL)
    assert bc.group_codepoints(p) == {}
    assert load_book("v1", ws / "books").codepoints == {"别": "別"}


def test_group_model_files_fall_back_to_group_copy(ws):
    """组里放的模型文件（config/groups/…）：本书数据目录没有时回落到组副本，书里有就盖过组里的（待办 #38）。"""
    from pathlib import Path
    from open_guji_cv.core.workspace import borrowed_root
    from open_guji_cv.groups.prompt_template import book_prompt_vars
    from open_guji_cv.steps.glyph_stages import _resolve
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"}})
    _group("wyg", 1, {"expected_cols": 8})
    groot = borrowed_root("group-wyg")
    assert bc.group_data_root(ws) == groot
    assert bc.data_roots(ws) == [ws, groot]
    gf = groot / "config" / "groups" / "pair_clf.json"
    gf.parent.mkdir(parents=True, exist_ok=True)
    gf.write_text("{}", encoding="utf-8")
    (groot / "config" / "groups" / "book_prompt.json").write_text(json.dumps({"book_desc": "组"}), encoding="utf-8")
    import os
    os.environ["GUJI_WORKSPACE"] = str(ws)
    try:
        assert _resolve("config/groups/pair_clf.json") == str(gf)          # 书里没有 → 组里的
        assert book_prompt_vars(ws) == {"book_desc": "组"}
        own = ws / "config" / "groups" / "pair_clf.json"
        own.parent.mkdir(parents=True)
        own.write_text("{}", encoding="utf-8")
        (ws / "config" / "groups" / "book_prompt.json").write_text(json.dumps({"book_desc": "书"}), encoding="utf-8")
        assert _resolve("config/groups/pair_clf.json") == str(own)         # 书里有 → 盖过组
        assert book_prompt_vars(ws) == {"book_desc": "书"}
    finally:
        os.environ.pop("GUJI_WORKSPACE", None)


def test_no_group_means_no_fallback(ws):
    _w(ws / "config" / "book_defaults.yaml", {"chars_per_line": 20})
    assert bc.group_data_root(ws) is None and bc.data_roots(ws) == [ws]


# ---------------------------------------------------------------- 列表加减（2026-12-28，形近字线）

def _eff(ws, group, book, vol=None):
    _group("wyg", 1, {"params": group})
    _w(ws / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1"}, "params": book})
    return _w(ws / "books" / "v1.yaml", {**VOL, **({"params": vol} if vol else {})})


def test_list_delta_equals_full_list(ws):
    """加减写法合出来的生效字典，与整份抄写逐字节相同（指纹只看生效值）。"""
    g = {"char_decide": {"group_flow_exclude": ["shi", "mn", "ry"]}}
    p = _eff(ws, g, {"char_decide": {"group_flow_exclude": {"+": ["rr", "ry"], "-": ["mn"]}}})
    d = bc.effective_book_dict(p)
    assert d["params"]["char_decide"]["group_flow_exclude"] == ["shi", "ry", "rr"]
    prov = bc.params_provenance(p, {})
    assert prov["char_decide.group_flow_exclude"] == (["shi", "ry", "rr"], "组 wyg@1＋基础配置")
    assert bc.effective_defaults(p)["params"] == d["params"]
    p = _eff(ws, g, {"char_decide": {"group_flow_exclude": ["shi", "ry", "rr"]}})
    assert json.dumps(bc.effective_book_dict(p), ensure_ascii=False) == json.dumps(d, ensure_ascii=False)


def test_list_delta_stacks_through_layers_and_old_admit_name(ws):
    p = _eff(ws, {"char_decide": {"group_flow_exclude": ["a"]}}, {"seed_admit": {"group_flow_exclude": {"+": ["b"]}}},
             {"char_decide": {"group_flow_exclude": {"+": ["c"], "-": ["a"]}}})
    assert bc.effective_book_dict(p)["params"]["char_decide"]["group_flow_exclude"] == ["b", "c"]


@pytest.mark.parametrize("group,book", [
    ({"char_decide": {"group_flow_exclude": ["shi"]}}, {"char_decide": {"group_flow_exclude": {"-": ["没有"]}}}),
    ({"char_decide": {}}, {"char_decide": {"group_flow_exclude": {"+": ["rr"]}}}),
    ({"char_decide": {"group_flow_exclude": ["shi"]}}, {"char_decide": {"group_flow_exclude": {"+": "rr"}}}),
])
def test_list_delta_errors_are_loud(ws, group, book):
    p = _eff(ws, group, book)
    with pytest.raises(bc.BookConfigError):
        bc.effective_book_dict(p)


def test_list_delta_only_in_params_and_not_in_override(ws, monkeypatch):
    assert bc.merge({"sets": [1]}, {"sets": {"+": [2]}}) == {"sets": {"+": [2]}}          # params 之外不认，原样
    p = _eff(ws, {"char_decide": {"group_flow_exclude": ["shi"]}}, {})
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"params": {"char_decide": {"group_flow_exclude": {"+": ["rr"]}}}}))
    with pytest.raises(bc.BookConfigError):
        bc.effective_book_dict(p)


# ---------------------------------------------------------------- 组共用模型：书点名才用

def _models_env(tmp_path, monkeypatch, model):
    dd = tmp_path
    _w(dd / "config" / "book_defaults.yaml", {"groups": {"config": "wyg@1", **({"model": model} if model else {})}})
    _w(dd / "books" / "v1.yaml", VOL)
    _group("wyg", 1, {})
    monkeypatch.setenv("GUJI_WORKSPACE", str(tmp_path))
    from open_guji_cv.core.workspace import data_root
    assert data_root() == dd
    return dd


def test_group_models_only_for_books_that_name_them(ws, monkeypatch):
    from open_guji_cv.groups import ids_online as O
    _models_env(ws, monkeypatch, None)
    base_roots, base_bank, base_fp = bc.data_roots(), O.bank_path("rr"), O.fingerprint(["rr"])
    f = bc.group_models_path("wyg", 1) / "config" / "groups" / "ids" / "rr.json"
    _w(f, {"x": 1})
    assert bc.data_roots() == base_roots and O.bank_path("rr") == base_bank and O.fingerprint(["rr"]) == base_fp   # 没点名：组里放了也不变
    _models_env(ws, monkeypatch, ["wyg"])                                    # 不带版本只登记
    assert bc.data_roots() == base_roots and O.fingerprint(["rr"]) == base_fp
    dd = _models_env(ws, monkeypatch, ["wyg@1"])
    assert O.bank_path("rr") == f and bc.data_roots()[1] == bc.group_models_path("wyg", 1)
    fp = O.fingerprint(["rr"])
    assert fp != base_fp
    own = dd / "config" / "groups" / "ids" / "rr.json"                        # 书里同内容的一份：指纹相同，优先用书里的
    own.parent.mkdir(parents=True)
    own.write_bytes(f.read_bytes())
    assert O.bank_path("rr") == own and O.fingerprint(["rr"]) == fp


def test_group_models_named_but_missing_is_an_error(ws, monkeypatch):
    _models_env(ws, monkeypatch, ["wyg@7"])
    with pytest.raises(bc.BookConfigError):
        bc.data_roots()


def test_group_config_brings_its_shared_models(ws, monkeypatch):
    """组配置写 `shared_models: N`：书只升组版本就用上，不用再逐本写 `groups.model`；书点名的优先；键不进生效配置。"""
    dd = _models_env(ws, monkeypatch, None)
    base = bc.effective_book_dict(dd / "books" / "v1.yaml")
    _group("wyg", 1, {bc.SHARED_MODELS_KEY: 2})
    with pytest.raises(bc.BookConfigError):                                  # 写了而模型没拉下来：报错，不悄悄退回
        bc.data_roots()
    for n in (2, 3):
        _w(bc.group_models_path("wyg", n) / "config" / "groups" / "ids" / "rr.json", {"x": n})
    assert bc.data_roots()[1] == bc.group_models_path("wyg", 2)
    assert bc.effective_book_dict(dd / "books" / "v1.yaml") == base
    dd = _models_env(ws, monkeypatch, ["wyg@3"])
    _group("wyg", 1, {bc.SHARED_MODELS_KEY: 2})
    assert bc.group_model_refs(bc.load_defaults(dd / "books" / "_.yaml")) == [("wyg", 3)]
    _group("wyg", 1, {bc.SHARED_MODELS_KEY: "v2"})
    with pytest.raises(bc.BookConfigError):
        bc.load_group("wyg", 1)
