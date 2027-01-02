"""册配置分层与运行覆盖（doc/design/册配置分层与运行覆盖.md）。"""
from __future__ import annotations

import json

import pytest
import yaml

from open_guji_cv.core import book_config as bc
from open_guji_cv.core.book import load_book

BOOK = {"id": "v1", "title": "t", "raw_dir": "raw", "corpus": 22, "cv_version": "0.5.19", "expected_cols": 9,
        "params": {"char_decide": {"shadow_veto": True, "x": 1}}}


@pytest.fixture
def ws(tmp_path, monkeypatch):
    (tmp_path / "books").mkdir()
    (tmp_path / "config").mkdir()
    monkeypatch.delenv(bc.OVERRIDE_ENV, raising=False)
    return tmp_path


def _w(ws, name, doc, sub="books"):
    p = ws / sub / name
    p.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    return p


def test_merge_rules():
    base = {"a": {"b": 1, "c": 2}, "l": [1, 2], "s": 1, "params": {"char_decide": {"p": 1, "q": 2}}}
    over = {"a": {"b": 9}, "l": [3], "s": None, "params": {"char_decide": {"p": None}}}
    out = bc.merge(base, over)
    assert out["a"] == {"b": 9, "c": 2}
    assert out["l"] == [3]                      # 列表整体替换
    assert out["s"] is None                     # 普通字段的 null 就是 null（expected_cols: null 有意义）
    assert out["params"]["char_decide"] == {"q": 2}   # params 里的 null = 去掉、回 Step 默认
    assert base["a"]["b"] == 1                  # 不改入参


def test_no_layers_is_identity(ws):
    p = _w(ws, "v1.yaml", BOOK)
    assert bc.effective_book_dict(p) == BOOK


def test_defaults_then_book_then_override(ws, monkeypatch):
    p = _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw", "corpus": 23})
    _w(ws, "book_defaults.yaml", {"cv_version": "0.5.21", "corpus": 22, "expected_cols": 9,
                                  "params": {"char_decide": {"shadow_veto": True}}}, sub="config")
    d = bc.effective_book_dict(p)
    assert (d["cv_version"], d["corpus"], d["expected_cols"]) == ("0.5.21", 23, 9)   # 册覆盖基础
    assert d["params"]["char_decide"]["shadow_veto"] is True
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"corpus": 24, "params": {"char_decide": {"shadow_veto": False}}}))
    d = bc.effective_book_dict(p)
    assert d["corpus"] == 24 and d["params"]["char_decide"]["shadow_veto"] is False
    assert bc.provenance(p)["corpus"] == "运行覆盖" and bc.provenance(p)["cv_version"] == "基础配置"


def test_defaults_forbid_identity_and_measured(ws):
    p = _w(ws, "v1.yaml", BOOK)
    _w(ws, "book_defaults.yaml", {"bottom_gap": 10.0}, sub="config")
    with pytest.raises(bc.BookConfigError, match="bottom_gap"):
        bc.effective_book_dict(p)



def test_period_prior_allowed_in_defaults_not_group(ws):
    """12-17：period_prior 书层可写（册层仍可覆盖），组层仍禁。"""
    p = _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw", "corpus": 22})
    _w(ws, "book_defaults.yaml", {"period_prior": 118}, sub="config")
    assert load_book("v1", ws / "books").period_prior == 118.0
    assert bc.provenance(p)["period_prior"] == "基础配置"
    _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw", "corpus": 22, "period_prior": 115})
    assert load_book("v1", ws / "books").period_prior == 115.0
    with pytest.raises(bc.BookConfigError, match="period_prior"):
        bc.check_group_layer({"period_prior": 118}, "组 wenyuange")

def test_override_forbids_identity(ws, monkeypatch):
    p = _w(ws, "v1.yaml", BOOK)
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"raw_dir": "x"}))
    with pytest.raises(bc.BookConfigError, match="raw_dir"):
        bc.effective_book_dict(p)
    monkeypatch.setenv(bc.OVERRIDE_ENV, "{bad")
    with pytest.raises(bc.BookConfigError, match="JSON"):
        bc.effective_book_dict(p)


def test_load_book_uses_layers(ws, monkeypatch):
    _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw", "corpus": 22})
    _w(ws, "book_defaults.yaml", {"cv_version": "0.5.21", "params": {"char_decide": {"shadow_veto": True}}}, sub="config")
    b = load_book("v1", ws / "books")
    assert b.cv_version == "0.5.21" and b.corpus == 22
    assert b.params["char_decide"]["shadow_veto"] is True
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"cv_version": "0.5.20"}))
    assert load_book("v1", ws / "books").cv_version == "0.5.20"


def test_explicit_param_false_beats_book_true():
    """修坑：册 yaml 写 shadow_veto: true，调用方显式传 false（恰是默认值）要生效。"""
    from open_guji_cv.core.step import _with_book_params
    from pydantic import BaseModel

    class P(BaseModel):
        shadow_veto: bool = False
        x: int = 0

    class S:                                    # 最小的 Step／ctx 替身
        class spec:
            id = "char_decide"
            params = P

    class Ctx:
        class book:
            params = {"char_decide": {"shadow_veto": True, "x": 5}}

    got = _with_book_params(P(shadow_veto=False), S, Ctx)
    assert got.shadow_veto is False and got.x == 5      # 显式的 false 不被改回；没传的 x 仍取册值
    assert _with_book_params(P(), S, Ctx).shadow_veto is True   # 没显式传：册值生效（行为同以前）


def test_split_roundtrip(ws):
    """拆分：共用部分进基础配置，各册只留不同的；合并结果与拆前逐字段相等。"""
    from open_guji_cv.core.book_split import SplitError, split
    common = {"cv_version": "0.5.21", "corpus": 23, "expected_cols": 9,
              "params": {"char_decide": {"shadow_veto": True, "x": 1}}}
    for i in (1, 2, 3):
        doc = {"id": f"v{i}", "title": f"t{i}", "raw_dir": f"raw/{i}", "dev_set": [], **common}
        if i == 3:
            doc["params"] = {"char_decide": {"shadow_veto": True, "x": 2}}      # 一册单独调参
        _w(ws, f"v{i}.yaml", doc)
    res = split(ws / "books", ["v1", "v2", "v3"])
    base = yaml.safe_load(res["base"])
    assert base["cv_version"] == "0.5.21" and "id" not in base and "raw_dir" not in base
    assert base["params"]["char_decide"] == {"shadow_veto": True}                # x 不共用，留在各册
    assert yaml.safe_load(res["books"]["v3"])["params"]["char_decide"] == {"x": 2}
    assert yaml.safe_load(res["books"]["v1"])["params"]["char_decide"] == {"x": 1}
    with pytest.raises(SplitError):
        split(ws / "books", ["v1"])


def test_params_provenance_layers(ws, monkeypatch):
    p = _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw",
                           "params": {"char_decide": {"a": 2}, "column_gate": {"width_tol": None}}})
    _w(ws, "book_defaults.yaml", {"params": {"char_decide": {"a": 1, "b": 1}}}, sub="config")
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"params": {"char_decide": {"b": 3}}}))
    src = bc.params_provenance(p, {"column_gate": {"count_mode": "detected", "width_tol": 0.5}})
    assert src["char_decide.a"] == (2, "册 yaml")
    assert src["char_decide.b"] == (3, "运行覆盖")
    assert src["column_gate.count_mode"] == ("detected", "管线 yaml")
    assert "column_gate.width_tol" not in src          # 册 yaml 写 null = 回 Step 默认


def test_override_forbids_volume_identity(ws, monkeypatch):
    p = _w(ws, "v1.yaml", BOOK)
    monkeypatch.setenv(bc.OVERRIDE_ENV, json.dumps({"book_id": "x"}))
    with pytest.raises(bc.BookConfigError):
        bc.effective_book_dict(p)


def test_iron_gate_default_on_when_unwritten(ws):
    """10-23 定缺省开：册 yaml 与基础配置都没写 `iron_gate` 时，load_book 读出来是开（与 BookSpec 缺省一致）。"""
    _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw"})
    assert load_book("v1", books_dir=ws / "books").iron_gate is True
    _w(ws, "v2.yaml", {"id": "v2", "title": "t", "raw_dir": "raw", "iron_gate": False})
    assert load_book("v2", books_dir=ws / "books").iron_gate is False


def test_book_placeholder_layout_prior(ws):
    """基础配置写 `{book}` 占位，按册展开；与逐册写死的生效值相同（2026-11-06 三套书配置归并）。"""
    _w(ws, "book_defaults.yaml",
       {"params": {"row_segment": {"layout_prior": "corpus/daizhige/layout_slots_qiefen_{book}.jsonl"}}}, sub="config")
    p = _w(ws, "vol50.yaml", {**BOOK, "id": "vol50"})
    d = bc.effective_book_dict(p)
    assert d["params"]["row_segment"]["layout_prior"] == "corpus/daizhige/layout_slots_qiefen_vol50.jsonl"
    # 缓存里的基础配置没被改掉：另一册展开成自己的
    q = _w(ws, "vol51.yaml", {**BOOK, "id": "vol51"})
    assert bc.effective_book_dict(q)["params"]["row_segment"]["layout_prior"].endswith("_vol51.jsonl")
    assert bc.load_defaults(p)["params"]["row_segment"]["layout_prior"].endswith("_{book}.jsonl")
    # 册 yaml 写死的照旧压过基础配置
    r = _w(ws, "vol52.yaml", {**BOOK, "id": "vol52", "params": {"row_segment": {"layout_prior": "x.jsonl"}}})
    assert bc.effective_book_dict(r)["params"]["row_segment"]["layout_prior"] == "x.jsonl"


def test_layers_mixing_legacy_and_new_admit_key_fold_to_one(ws):
    """基础配置写旧键 seed_admit、册 yaml 的页型表(no_ref)并进新键 char_decide：合层后只剩 char_decide，不报「同时写了」（P3a-3）。"""
    _w(ws, "book_defaults.yaml", {"params": {"seed_admit": {"shadow_veto": True}}}, sub="config")
    p = _w(ws, "v1.yaml", {"id": "v1", "title": "t", "raw_dir": "raw", "page_layout": {"pages": {"3-4": {"ref": "none"}}}})
    d = bc.effective_book_dict(p)
    assert "seed_admit" not in d["params"]
    assert d["params"]["char_decide"]["shadow_veto"] is True and d["params"]["char_decide"]["no_ref_pages"] == [3, 4]
