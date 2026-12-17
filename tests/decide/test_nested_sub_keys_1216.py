# -*- coding: utf-8 -*-
"""嵌套小注键（`5ba`／`5bb`，两字母子列，utils/cellkey.SUB_RE）在第四步两处解析不被当成单字母子列（2026-12-16，CV4）。

①decide_gate.ref_shift 的参校本对位表键；②seed_admit 铁证对照图取格（`_iron_decide.raw_of`）。自造数据。
"""
from __future__ import annotations

import numpy as np
import pytest

import open_guji_cv.steps  # noqa: F401
import open_guji_cv.steps.seed_admit as sa
from open_guji_cv.gates.decide_gate import DecideGateParams, detect_page
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.kinds.recog import (AdmitRec, AlignRec, ColumnAdmit, ColumnMatch, CoordRec, MatchRec,
                                               PageAdmit, PageAlignRef, PageMatch)
from open_guji_cv.utils import cellkey

PAGE = 7
TEXT = "天地玄黃宇宙洪荒"


@pytest.mark.parametrize("tail,want", [
    ("5", (5, "")), ("-1", (-1, "")), ("5a", (5, "a")), ("5b", (5, "b")),
    ("5ba", (5, "ba")), ("12bb", (12, "bb")), ("5aa", (5, "aa")),
    ("", None), ("a", None), ("5bab", None), ("5c", None), ("b5", None), (None, None),
])
def test_split_slot(tail, want):
    assert cellkey.split_slot(tail) == want


def _page_with_sub(sub: str, shifted: bool):
    """一列 8 个夹注格（子列 sub），放行字相对参校本错开一位（shifted）或原样。"""
    ids = [f"v:{PAGE}:1:{i + 1}{sub}" for i in range(len(TEXT) - 1)]
    chars = [TEXT[i + 1] if shifted and 1 <= i <= 5 else TEXT[i] for i in range(len(TEXT) - 1)]
    recs = [AdmitRec(id=ids[i], slot=i + 1, sub=sub or None, admit=True, channel="match_ref", char=chars[i],
                     provenance="match", evidence={}) for i in range(len(ids))]
    admit = PageAdmit(page=PAGE, n_auto=len(recs), columns=[ColumnAdmit(col=1, chars=recs)])
    align = PageAlignRef(page=PAGE, anchored=True,
                         coord=[CoordRec(id=ids[i], col=1, slot=i + 1, ref_char=TEXT[i]) for i in range(len(ids))],
                         chars=[AlignRec(id=ids[i], col=1, slot=i + 1, sub=sub or None, align_char=TEXT[i], align_op="equal")
                                for i in range(len(ids))])
    match = PageMatch(page=PAGE, columns=[ColumnMatch(col=1, chars=[
        MatchRec(id=ids[i], slot=i + 1, verdict="same", char=TEXT[i], candidates=[(TEXT[i], 0.99)])
        for i in range(len(ids))])])
    return admit, align, match


@pytest.mark.parametrize("sub", ["", "a", "b", "ba", "bb"])
def test_ref_shift_sees_every_sub_depth(sub):
    admit, align, match = _page_with_sub(sub, shifted=True)
    res = detect_page(PAGE, admit, align=align, match=match, params=DecideGateParams(check_group=False))
    shifts = [c for c in res.checks if c.name == "ref_shift"]
    assert len(shifts) == 1 and shifts[0].level == "fail", sub          # 嵌套键修前取不到参校本字，漏报
    admit, align, match = _page_with_sub(sub, shifted=False)
    assert "ref_shift" not in {c.name for c in detect_page(PAGE, admit, align=align, match=match,
                                                           params=DecideGateParams(check_group=False)).checks}


def test_iron_raw_of_nested_key(tmp_path, monkeypatch):
    """对照刻例 id 是嵌套小注 `7ba`：字块缓存键 `p0005c03s7ba`（修前 rstrip 把 `ba` 全剥成 `7`、子列只取 `a`，键成 `s7a`，取到外层右行的图）。"""
    import open_guji_cv.clustering.iron_evidence as ie
    import open_guji_cv.clustering.normalize as nm
    import open_guji_cv.steps.seed_admit_common as _sac

    cache_root = tmp_path / "cache"
    monkeypatch.setenv("GUJI_CACHE_DIR", str(cache_root))
    cache = ImageCache(cache_root)
    cache.put("vol02", "char_patch", "p0005c03s7ba", np.full((20, 20), 200, np.uint8))
    cache.put("vol02", "char_patch", "p0005c03s7a", np.full((20, 20), 100, np.uint8))      # 同格号的外层右行：不许取到它

    class _Match:
        verdict, char, cov = "unsure", None, 0.5
        candidates = [("山", 0.5)]

    class _Matcher:
        def match(self, *a, **k):
            return _Match()

    monkeypatch.setattr(_sac, "_page_patch", lambda *a, **k: np.zeros((20, 20), np.uint8))
    monkeypatch.setattr(nm, "normalize_patch", lambda img, **k: img)
    seen = {}

    def fake_iron_with_disc(cands, human_chars_set, partners_map, img, ex_raws, scale):
        seen["raws"] = ex_raws("山")
        return "山", None, None, None, None

    monkeypatch.setattr(ie, "iron_with_disc", fake_iron_with_disc)
    r = type("R", (), dict(id="tbook:1:1:1", slot=1, sub=None))()
    ctx = (_Matcher(), {"山"}, {}, {"山": ["vol02:5:3:7ba", "vol02:5:3:-1"]})
    missing: list = []
    assert sa._iron_decide(object(), 1, 1, r, ctx, 1.0, None, missing) == "山"
    assert missing == [] and len(seen["raws"]) == 1 and int(seen["raws"][0].mean()) == 200   # 取到 7ba 的图；负格号照旧跳过不算缺


def test_id_sub_in_wenyi_cols():
    from open_guji_cv.steps.seed_admit_groups import _id_sub
    assert [_id_sub(x) for x in ("v:1:2:5", "v:1:2:5a", "v:1:2:5b", "v:1:2:5ba", "v:1:2:-1", None)] == \
        [None, "a", "b", "ba", None, None]
