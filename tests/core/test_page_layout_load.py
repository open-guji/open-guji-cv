"""page_layout 接进 book_config（第 3 步）：新写法与旧写法指纹逐位相同，冲突报错，没写的册什么都不变。"""
from __future__ import annotations

import pytest
import yaml

from open_guji_cv.core import book_config as bc
from open_guji_cv.core.book import load_book
from open_guji_cv.core.step import STEPS

BOOK = {"title": "t", "raw_dir": "raw", "expected_cols": 9}
OLD_KINDS = {"cover": [1], "table": ["8-10"], "roster": [20, 21], "guanxian": [21], "table_cols": {30: ["1-3"]},
             "banxin_cols": {30: [9]}}
NEW_LAYOUT = {"pages": {"1": "cover", "8-10": {"preset": "table"}, "20": {"preset": "roster"},
                        "21": {"preset": "guanxian", "roster": "on"},
                        "30": {"columns": {"1-3": "table", "9": "banxin"}}}}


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


def _fps(tmp_path, book, pages):
    from open_guji_cv.core.engine import Engine
    from open_guji_cv.core.pipeline import load_pipeline
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore
    e = Engine(book, load_pipeline("keben_body_v2"), store=ProductStore(tmp_path / "p"),
               cache=ImageCache(tmp_path / "c"), log=lambda s: None)
    e.upstream_shas = lambda step, page: {"up": "0"}
    return {(sid, p): e.fingerprint(STEPS[sid], p)[0]
            for sid in ("border_detect", "border_detect_gate", "column_geometry", "column_gate", "row_segment", "cut_gate")
            for p in pages}


def test_new_layout_same_fingerprint_as_page_kinds(ws, tmp_path):
    old = load_book(_w(ws, "old.yaml", {**BOOK, "id": "old", "page_kinds": OLD_KINDS}).stem, ws / "books")
    new = load_book(_w(ws, "new.yaml", {**BOOK, "id": "new", "page_layout": NEW_LAYOUT}).stem, ws / "books")
    pages = [1, 2, 8, 9, 10, 20, 21, 30, 31]
    assert _fps(tmp_path, old, pages) == _fps(tmp_path, new, pages)
    assert new.page_kinds == {"cover": [1], "table": [8, 9, 10], "roster": [20, 21], "guanxian": [21]}


def test_expected_cols_and_rows(ws, tmp_path):
    steps = ("border_detect", "border_detect_gate", "column_geometry", "column_gate", "cut_gate")
    old = load_book(_w(ws, "old.yaml", {**BOOK, "id": "old", "chars_per_line_pages": {"5": 14},
                                        "params": {s: {"expected_cols_pages": {5: 10}} for s in steps}}).stem, ws / "books")
    new = load_book(_w(ws, "new.yaml", {**BOOK, "id": "new",
                                        "page_layout": {"pages": {"5": {"cols": 10, "rows": 14}}}}).stem, ws / "books")
    assert new.chars_per_line_pages == old.chars_per_line_pages == {5: 14}
    assert _fps(tmp_path, old, [4, 5, 6]) == _fps(tmp_path, new, [4, 5, 6])


def test_mixed_old_and_new_union_and_conflict(ws):
    b = load_book(_w(ws, "a.yaml", {**BOOK, "id": "a", "page_kinds": {"cover": [1]},
                                    "page_layout": {"pages": {"2": "cover"}}}).stem, ws / "books")
    assert sorted(b.page_kinds["cover"]) == [1, 2]
    with pytest.raises(bc.BookConfigError, match="同页值不同"):
        load_book(_w(ws, "b.yaml", {**BOOK, "id": "b", "params": {s: {"expected_cols_pages": {5: 10}} for s in
                                    ("border_detect", "border_detect_gate", "column_geometry", "column_gate", "cut_gate")},
                                    "page_layout": {"pages": {"5": {"cols": 11}}}}).stem, ws / "books")


def test_pages_only_in_volume_and_no_compiled_keys_in_default(ws):
    _w(ws, "book_defaults.yaml", {"page_layout": {"pages": {"1": "cover"}}}, sub="config")
    with pytest.raises(bc.BookConfigError, match="只能写在册 yaml"):
        load_book(_w(ws, "c.yaml", {**BOOK, "id": "c"}).stem, ws / "books")
    _w(ws, "book_defaults.yaml", {"page_layout": {"default": {"roster": "on"}}}, sub="config")
    with pytest.raises(bc.BookConfigError, match="只能写在 pages"):
        load_book(_w(ws, "d.yaml", {**BOOK, "id": "d"}).stem, ws / "books")


def test_book_level_presets_usable_in_volume(ws):
    _w(ws, "book_defaults.yaml", {"page_layout": {"presets": {"nianbiao": {"extends": "table", "fmt": "mixed"}},
                                                  "default": {"frame": "single"}}}, sub="config")
    b = load_book(_w(ws, "e.yaml", {**BOOK, "id": "e", "page_layout": {"pages": {"8": {"preset": "nianbiao"}}}}).stem,
                  ws / "books")
    assert b.page_kinds == {"table": [8]}


def test_grid_rejects_block_params(ws):
    with pytest.raises(bc.BookConfigError, match="分块类参数"):
        load_book(_w(ws, "f.yaml", {**BOOK, "id": "f", "page_layout": {"pages": {"3": {"pitch": 120}}}}).stem, ws / "books")


def test_free_layout_compiles_layout_hints(ws):
    b = load_book(_w(ws, "g.yaml", {**BOOK, "id": "g", "layout": "free",
                                    "page_layout": {"pages": {"1-2": {"cut": "off"},
                                                              "5": {"blocks": [{"cols": 8, "pitch": 242, "fmt": "mixed"},
                                                                               {"kind": "skip"}]}}}}).stem, ws / "books")
    from open_guji_cv.utils.layout_hints import parse_layout_hints
    h = parse_layout_hints(b.layout_hints)
    assert h[1].type == "skip" and h[5].cols_for(0) == 8 and h[5].kind_for(1) == "skip" and h[5].fmt_for(0) == "mixed"


def test_block_detect_layout_hints_per_page_fingerprint(ws, tmp_path):
    """自由版式分块：layout_hints 按页进指纹，改一页只过期那一页；旧口径（整表）指纹照认。"""
    import hashlib
    import json

    from open_guji_cv.core import engine as E
    from open_guji_cv.core.engine import Engine
    from open_guji_cv.core.pipeline import load_pipeline
    from open_guji_cv.products.cache import ImageCache
    from open_guji_cv.products.store import ProductStore

    def eng(hints, name):
        b = load_book(_w(ws, f"{name}.yaml", {**BOOK, "id": name, "layout": "free", "layout_hints": hints}).stem, ws / "books")
        e = Engine(b, load_pipeline("guji_default", book=b), store=ProductStore(tmp_path / name),
                   cache=ImageCache(tmp_path / "c"), log=lambda s: None)
        e.upstream_shas = lambda step, page: {"up": "0"}
        return e

    st = STEPS["block_detect"]
    a = eng({"1-3": "skip", "5": {"cols": 8}}, "a")
    b = eng({"1-3": "skip", "5": {"cols": 9}}, "b")
    assert a.fingerprint(st, 6)[0] == b.fingerprint(st, 6)[0]          # 别页不动
    assert a.fingerprint(st, 5)[0] != b.fingerprint(st, 5)[0]
    c = eng({"1": "skip", "2": "skip", "3": "skip", "5": {"cols": 8}}, "c")   # 写法不同、逐页相同 → 指纹相同
    assert all(a.fingerprint(st, p)[0] == c.fingerprint(st, p)[0] for p in range(1, 7))
    # 旧口径：整表进指纹（改动前的算法），fp_match 认作 legacy
    p = a._params(st)
    ph = E.params_hash(p, st.spec.soft_params, st.spec.path_params)
    old = {**E._self_payload(st, a.book, ph), "upstream": {"up": "0"}, **E._page_tokens(st, a.book, 6, p)}
    old_fp = hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest()[:24]
    assert a.legacy_fingerprint(st, 6) == old_fp != a.fingerprint(st, 6)[0]


def test_table_preset_turns_on_table_steps(ws):
    b = load_book(_w(ws, "t1.yaml", {**BOOK, "id": "t1", "page_layout": {"pages": {"8-10": {"preset": "table"}}}}).stem,
                  ws / "books")
    assert b.layout == "grid_table" and b.page_kinds == {"table": [8, 9, 10]}
    from open_guji_cv.core.pipeline import load_pipeline
    pl = load_pipeline("guji_default", book=b)
    assert "table_chars" in pl.steps
    # 写明不切：照旧整页跳过，版式不变
    b2 = load_book(_w(ws, "t2.yaml", {**BOOK, "id": "t2",
                                      "page_layout": {"pages": {"8-10": {"preset": "table", "cut": "off"}}}}).stem, ws / "books")
    assert b2.layout in (None, "grid") and b2.page_kinds == {"table": [8, 9, 10]}
    with pytest.raises(bc.BookConfigError, match="要么都切"):
        load_book(_w(ws, "t3.yaml", {**BOOK, "id": "t3", "page_kinds": {"table": [20]},
                                     "page_layout": {"pages": {"8": {"preset": "table"}}}}).stem, ws / "books")
    with pytest.raises(bc.BookConfigError, match="格网版式"):
        load_book(_w(ws, "t4.yaml", {**BOOK, "id": "t4", "layout": "print",
                                     "page_layout": {"pages": {"8": {"preset": "table"}}}}).stem, ws / "books")


def test_migrate_rewrite_same_effective(ws):
    from open_guji_cv.core.page_layout_compat import effective_diff, rewrite_layer
    old = {**BOOK, "id": "m1", "page_kinds": {"cover": [1, 2], "table": ["8-9"], "no_ref": ["1-20"],
                                              "roster_cols": {"5": [1, 2]}}, "chars_per_line_pages": {"4": 14}}
    a = bc.effective_book_dict(_w(ws, "m1.yaml", old))
    new = rewrite_layer(old)
    assert new["page_layout"]["pages"] and new["page_kinds"] == {"no_ref": ["1-20"]}
    assert "chars_per_line_pages" not in new
    b = bc.effective_book_dict(_w(ws, "m2.yaml", {**new, "id": "m2"}))
    assert effective_diff(a, b) == []
    c = bc.effective_book_dict(_w(ws, "m3.yaml", {**new, "id": "m3", "page_layout": {"pages": {"8-9": {"preset": "table"}}}}))
    assert any("layout" in x for x in effective_diff(a, c))


def test_page_layout_keys_token_only_pages_that_write(ws):
    from types import SimpleNamespace
    from open_guji_cv.core.engine import page_layout_token
    b = load_book(_w(ws, "k1.yaml", {**BOOK, "id": "k1", "page_layout": {
        "presets": {"jz": {"fmt": "mixed", "note": {"big_min_w": 0.8}}},
        "pages": {"5": {"preset": "jz"}, "6": {"cols": 9}, "7": {"columns": {"2": {"fmt": "plain"}}}}}}).stem, ws / "books")
    assert b.page_layout_at(5)["fmt"] == "mixed" and b.page_layout_at(5)["note"] == {"big_min_w": 0.8}
    st = SimpleNamespace(spec=SimpleNamespace(page_layout_keys=("fmt", "note")))
    assert page_layout_token(st, b, 5) and page_layout_token(st, b, 7)
    assert page_layout_token(st, b, 6) is None and page_layout_token(st, b, 1) is None
    assert page_layout_token(SimpleNamespace(spec=SimpleNamespace(page_layout_keys=())), b, 5) is None
    plain = load_book(_w(ws, "k2.yaml", {**BOOK, "id": "k2"}).stem, ws / "books")
    assert plain.page_layout_at(5) is None and page_layout_token(st, plain, 5) is None
