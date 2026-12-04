"""`glyph_match.near_shape` 三态（字典／布尔／None）在书层与册层类型不同时的合层（CV0 2026-12-01，殿本升钉 ≥0.10.9 之前核）。

殿本将来书层 `config/book_defaults.yaml` 要写旧值 `near_shape: false`，册 02 已经写着 `near_shape: {allow_guarded: true}`。
要求：册层**整体覆盖**书层，不报错、不把字典和布尔合出怪值；册 02 的参数与指纹和没有书层那一行时逐位相同。
两处合层都守：产线 `core.book_config.merge`→`resolve_params`，bench 的 `eval/book_cfg`（`BenchCtx.real_kv`／`real_params`）。"""
import json

import pytest

from open_guji_cv.core.book import load_book
from open_guji_cv.core.engine import params_hash
from open_guji_cv.core.pipeline import pipeline_for, resolve_params
from open_guji_cv.eval import bench as B
from open_guji_cv.steps.glyph_match import GlyphMatchParams

GUARDED = {"allow_guarded": True}


def _yaml(v) -> str:
    return json.dumps(v)                # JSON 就是合法的 YAML 流式写法（null／true／false／{…}）


def _ws(tmp_path, book_layer, vol_layer):
    """book_layer／vol_layer：`...`＝这一层不写 near_shape；其余原样写进 yaml（None 写成 null）。"""
    data = tmp_path / "data"
    (data / "books").mkdir(parents=True)
    (data / "config").mkdir()
    if book_layer is not ...:
        (data / "config" / "book_defaults.yaml").write_text(
            f"params:\n  glyph_match:\n    knn_k: 15\n    near_shape: {_yaml(book_layer)}\n", encoding="utf-8")
    vol = "id: '02'\nraw_dir: raw\n"
    if vol_layer is not ...:
        vol += f"params:\n  glyph_match:\n    near_shape: {_yaml(vol_layer)}\n"
    (data / "books" / "02.yaml").write_text(vol, encoding="utf-8")
    return data


def _both(tmp_path, book_layer, vol_layer):
    """→（产线参数对象, bench real_kv 里的 near_shape 或 `...`＝没这个键, bench real_params 对象）。"""
    data = _ws(tmp_path, book_layer, vol_layer)
    book = load_book("02", data / "books")
    prod = resolve_params(pipeline_for(book), book)
    prod = prod.get("glyph_match") or GlyphMatchParams()
    ctx = B.BenchCtx("bk", ["02"], tmp_path / "w", {"data": str(data)})
    return prod, ctx.real_kv("glyph_match").get("near_shape", ...), ctx.real_params("glyph_match")


def _hash(p) -> str:
    return params_hash(p.model_copy(update={"db_path": "x.db", "db_fingerprint": "fp", "borrow_fingerprint": ""}))


def test_book_bool_vol_dict_vol_wins_whole(tmp_path):
    """殿本的情形：书层 false＋册 02 字典 → 就是册的字典；与没有书层那一行时参数、指纹逐位相同。"""
    prod, kv, bp = _both(tmp_path / "a", False, GUARDED)
    assert prod.near_shape == GUARDED and kv == GUARDED and bp == prod
    alone, _, _ = _both(tmp_path / "b", ..., GUARDED)
    assert alone.near_shape == GUARDED
    assert prod.model_copy(update={"knn_k": alone.knn_k}).model_dump(mode="json", context={"hash": True}) == \
        alone.model_dump(mode="json", context={"hash": True})
    assert _hash(prod.model_copy(update={"knn_k": alone.knn_k})) == _hash(alone)


def test_book_dict_vol_bool_vol_wins_whole(tmp_path):
    """书层字典＋册层 false → false（关），不留书层字典的任何键；指纹同「没写 near_shape 的旧册」（False 不进指纹）。"""
    prod, kv, bp = _both(tmp_path, {"allow_guarded": True, "tau": 0.9}, False)
    assert prod.near_shape is False and kv is False and bp == prod
    assert "near_shape" not in prod.model_dump(mode="json", context={"hash": True})


def test_book_dict_vol_true_vol_wins_whole(tmp_path):
    prod, kv, bp = _both(tmp_path, {"allow_guarded": True}, True)
    assert prod.near_shape is True and kv is True and bp == prod


@pytest.mark.parametrize("book_layer", [False, True, {"allow_guarded": True}])
def test_book_value_vol_null_drops_to_step_default(tmp_path, book_layer):
    """册层写 null＝去掉下层的值（`params:` 里一贯的语义）：回到 Step 默认（0.10.9 起是 True），不是 None、也不报错。"""
    prod, kv, bp = _both(tmp_path, book_layer, None)
    assert kv is ... and prod.near_shape is GlyphMatchParams.model_fields["near_shape"].default is True and bp == prod


def test_book_bool_vol_unset_keeps_book(tmp_path):
    """册层不写：书层的 false 生效（殿本其余各册），指纹里没有 near_shape，与升钉前逐位相同。"""
    prod, kv, bp = _both(tmp_path, False, ...)
    assert prod.near_shape is False and kv is False and bp == prod
    assert "near_shape" not in prod.model_dump(mode="json", context={"hash": True})


def test_dict_over_dict_merges_by_key(tmp_path):
    """两层都是字典时按键合（`params:` 里字典一贯按键合，册只写要改的键）；类型不同才整体覆盖。记下现状，改它要进 CHANGELOG。"""
    prod, kv, bp = _both(tmp_path, {"allow_guarded": True, "tau": 0.9}, {"tau": 0.8})
    assert prod.near_shape == {"allow_guarded": True, "tau": 0.8} == kv and bp == prod
