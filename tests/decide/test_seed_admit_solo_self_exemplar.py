"""`solo_self_exemplar`：match_solo 系的刻例就在本页本列时不放行（殿本 vol01:88:6:9b 管→總、vol02:150:3:14 鶴→號）。"""
from open_guji_cv.steps.seed_admit import _same_column_exemplar
from open_guji_cv.steps.seed_admit_params import SeedAdmitParams


def test_same_page_column_hits():
    assert _same_column_exemplar("vol01:88:6:9b", "v2:vol01:88:6:6b")
    assert _same_column_exemplar("vol02:143:5:8a", "v2~r2~vol02~143~5~7a")


def test_other_page_or_column_or_missing_not_hit():
    assert not _same_column_exemplar("vol01:88:6:9b", "v2:vol01:12:6:6b")
    assert not _same_column_exemplar("vol01:88:6:9b", "v2:vol01:88:5:6b")
    assert not _same_column_exemplar("vol01:88:6:9b", "v2:vol03:88:6:6b")
    assert not _same_column_exemplar("vol01:88:6:9b", None)
    assert not _same_column_exemplar("vol01:88:6:9b", "")


def test_default_on_and_not_in_hash():
    """2026-12-21 起缺省开：没写或写 true 的册指纹不变（进 _DUMP_DROP_HASH）；写 false 的册仍关。"""
    from open_guji_cv.steps.seed_admit_params import _DUMP_DROP_HASH
    assert SeedAdmitParams().solo_self_exemplar is True
    drop = {k for cond, keys in _DUMP_DROP_HASH if cond(SeedAdmitParams()) for k in keys}
    assert "solo_self_exemplar" in drop
    drop = {k for cond, keys in _DUMP_DROP_HASH if cond(SeedAdmitParams(solo_self_exemplar=False)) for k in keys}
    assert "solo_self_exemplar" not in drop
    assert SeedAdmitParams(solo_self_exemplar=False).model_dump()["solo_self_exemplar"] is False


def test_cell_id_without_vol_prefix():
    """现行格号不带 vol 前缀（`01:88:6:9b`），库刻例带（`v2:vol01:88:6:6b`）：两边剥 vol 与前导 0 再比。"""
    assert _same_column_exemplar("01:88:6:9b", "v2:vol01:88:6:6b")
    assert _same_column_exemplar("01:88:6:9b", "v2:01:88:6:6b")
    assert _same_column_exemplar("2:143:5:8a", "v2~r2~vol02~143~5~7a")
    assert not _same_column_exemplar("01:88:6:9b", "v2:vol02:88:6:6b")
    assert not _same_column_exemplar("01:88:6:9b", "v2:vol01:88:5:6b")
    assert not _same_column_exemplar("10:88:6:9b", "v2:vol01:88:6:6b")


# ---- 端到端：两种版式各一例（殿本 `01:…` 格号配 `vol01:` 刻例；脉经/通用 `tbook:…` 格号配同名刻例）----
import open_guji_cv.steps  # noqa: E402,F401
from helpers import make_book, make_ctx, page_match, write_product  # noqa: E402
from open_guji_cv.core.step import STEPS  # noqa: E402


def _run_solo(tmp_path, monkeypatch, book, matched_id, params=None, page=88, col=6, slot=9):
    ctx = make_ctx(tmp_path, make_book(book), monkeypatch=monkeypatch)
    write_product(ctx, "glyph_match", page, glyph_match=page_match(
        page, book, col=col, recs=[dict(slot=slot, verdict="same", cov=0.9995, wmax=1.4, char="總",
                                        matched_id=matched_id, candidates=[("總", 0.9995), ("管", 0.9519)])]))
    ctx.params["char_decide"] = SeedAdmitParams(**{"shadow_veto": False, "patch_missing": "skip",
                                                   "solo_coord_dissent": False, **(params or {})})
    (c,) = STEPS["char_decide"].run_page(ctx, page)["char_decide"].columns
    (r,) = c.chars
    return r


def test_e2e_dianben_style_blocks_same_column_exemplar(tmp_path, monkeypatch):
    """殿本 vol01:88:6:9b 管→總：格号 `01:88:6:9b`、刻例 `v2:vol01:88:6:6b`（册段写法不同，修前不触发）。"""
    r = _run_solo(tmp_path, monkeypatch, "01", "v2:vol01:88:6:6b")
    assert not r.admit and "solo_self_exemplar" in r.doubts, (r.channel, r.doubts)
    r = _run_solo(tmp_path, monkeypatch, "01", "v2:vol01:88:6:6b", {"solo_self_exemplar": False})
    assert r.admit and r.channel == "match_solo" and r.char == "總"
    # 别页的刻例照放
    r = _run_solo(tmp_path, monkeypatch, "01", "v2:vol01:12:6:6b")
    assert r.admit and r.channel == "match_solo"


def test_e2e_generic_style_blocks_same_column_exemplar(tmp_path, monkeypatch):
    """通用格号 `tbook:88:6:9`、刻例 `v2:tbook:88:6:6`（脉经、全唐文等无 vol 前缀的版式）。"""
    r = _run_solo(tmp_path, monkeypatch, "tbook", "v2:tbook:88:6:6")
    assert not r.admit and "solo_self_exemplar" in r.doubts, (r.channel, r.doubts)
    r = _run_solo(tmp_path, monkeypatch, "tbook", "v2:tbook:88:5:6")
    assert r.admit and r.channel == "match_solo"
