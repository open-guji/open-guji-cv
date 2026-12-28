# -*- coding: utf-8 -*-
"""排除名单行带 `page_sha256`：与本页现行原图对得上才按它排除（换页图后旧格号会套到新图别处）。"""
from __future__ import annotations

import hashlib
import json

import pytest

import open_guji_cv.steps  # noqa: F401
from helpers import make_book, page_align_ref, page_match, write_product
from open_guji_cv.clustering.exclusions import load_exclusions, page_gate
from open_guji_cv.core.step import STEPS, RunContext
from open_guji_cv.feedback import lookup
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.kinds.chars import CharRec, ColumnChars, PageChars
from open_guji_cv.products.kinds.gate import GateManifest
from open_guji_cv.products.store import ProductStore
from open_guji_cv.steps import seed_admit_prep
from open_guji_cv.steps.seed_admit import SeedAdmitParams

BOOK, PAGE, COL = "tbook", 1, 1
CID = f"{BOOK}:{PAGE}:{COL}:2"
NOW, OLD = "a" * 64, "b" * 64
pytestmark = pytest.mark.usefixtures("seed_admit_switches_off")   # 读字块图的后处理遍与本测试无关
CHARS = {1: "山", 2: "水", 3: "木"}


def _row(sha=None, origin="gate", evidence=("not_text", "banxin_col:題")):
    r = {"instance_id": CID, "origin": origin, "reason": "not_text", "evidence": list(evidence)}
    if sha:
        r["page_sha256"] = sha
    return r


def _run(tmp_path, monkeypatch, row, page_sha=NOW):
    products, cache, ex = tmp_path / "products", tmp_path / "cache", tmp_path / "crop_exclusions.jsonl"
    ex.write_text(json.dumps(row, ensure_ascii=False) + "\n" if row else "", encoding="utf-8")
    if row and row.get("origin") in ("human", "rule", "gate", "pipeline") and not (ex.parent / "exclusion_lift.json").exists():       # 人裁排除行要有新鲜的排除失效名单（空表＝没有要放开的格），见 exclusion_lift.py
        from datetime import datetime, timezone
        from open_guji_cv.clustering import exclusion_lift as _el
        _el.lift_path(ex).write_text(json.dumps({"schema": 1, "made_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                 "exclusions_sha256": _el.file_sha(ex), "cells": []}), encoding="utf-8")
    monkeypatch.setenv("GUJI_PRODUCTS_DIR", str(products))
    monkeypatch.setenv("GUJI_CACHE_DIR", str(cache))
    monkeypatch.setattr(lookup, "human_chars", lambda book, log=None, stale=None, bind=None, lost=None, **_kw: {})
    monkeypatch.setattr(seed_admit_prep, "_page_sha", lambda ctx, page: page_sha)
    load_exclusions.cache_clear()
    ctx = RunContext(make_book(BOOK), ProductStore(products), ImageCache(cache),
                     params={"char_decide": SeedAdmitParams(exclusions=str(ex))}, log=lambda s: None)
    recs = [dict(slot=s, verdict="same", cov=1.0, wmax=0.0, char=c, candidates=[(c, 1.0)]) for s, c in CHARS.items()]
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(PAGE, BOOK, recs=recs, col=COL))
    write_product(ctx, "align_ref", PAGE, align_ref=page_align_ref(
        PAGE, BOOK, recs=[dict(slot=s, align_char=c) for s, c in CHARS.items()], col=COL))
    write_product(ctx, "cut_gate", PAGE, gate_manifest=GateManifest(
        page=PAGE, admitted=True, period=100.0, ref_w=90.0, column_widths=[90.0], median_width=90.0, columns=[]))
    boxes = [CharRec(id=f"{BOOK}:{PAGE}:{COL}:{s}", slot=s, pos=s, idx=s - 1, cell_type="char",
                     bbox_col=(0, 100 * (s - 1), 90, 100 * (s - 1) + 90), bbox_page=(0, 100 * (s - 1), 90, 100 * (s - 1) + 90),
                     height=90, width=90, flags=[]) for s in CHARS]
    write_product(ctx, "cell_shrink", PAGE, char_index=PageChars(page=PAGE, columns=[ColumnChars(col=COL, ok=True, chars=boxes)]))
    st = STEPS["cell_state"].run_page(ctx, PAGE)["cell_state"]
    write_product(ctx, "cell_state", PAGE, cell_state=st)
    out = STEPS["char_decide"].run_page(ctx, PAGE)["char_decide"]
    load_exclusions.cache_clear()
    return {r.id: r for cc in out.columns for r in cc.chars}[CID], out


def _excluded(rec):
    return "excluded" in (rec.doubts or []) or "excluded" in (rec.evidence or {})


def test_matching_sha_still_excludes(tmp_path, monkeypatch):
    rec, _ = _run(tmp_path, monkeypatch, _row(NOW))
    assert _excluded(rec) and not rec.admit and "exclusion_stale" not in rec.evidence


def test_changed_image_drops_rule_row(tmp_path, monkeypatch):
    rec, _ = _run(tmp_path, monkeypatch, _row(OLD))
    plain, _ = _run(tmp_path, monkeypatch, None)
    assert not _excluded(rec) and (rec.admit, rec.char) == (plain.admit, plain.char)
    assert rec.evidence["exclusion_stale"]["row_sha"] == OLD[:12]


def test_row_without_sha_unchanged_and_no_digest_read(tmp_path, monkeypatch):
    rec, _ = _run(tmp_path, monkeypatch, _row(), page_sha=None)
    assert _excluded(rec) and "exclusion_page_sha" not in rec.evidence and "exclusion_stale" not in rec.evidence
    assert page_gate({CID: _row()}, PAGE, lambda: pytest.fail("没带摘要的行不该读原图摘要")) == ({}, {}, frozenset())


def test_human_row_on_changed_image_goes_to_review(tmp_path, monkeypatch):
    row = _row(OLD, origin="human", evidence=("figure",))
    rec, out = _run(tmp_path, monkeypatch, row)
    assert not _excluded(rec) and not rec.admit and rec.channel is None
    assert "excl_page_changed" in rec.doubts and rec.evidence["exclusion_stale"]["human"] is True
    assert out.n_review == sum(1 for c in out.columns for r in c.chars if not r.admit)


def test_unknown_page_sha_keeps_exclusion_and_flags(tmp_path, monkeypatch):
    rec, _ = _run(tmp_path, monkeypatch, _row(OLD), page_sha=None)
    assert _excluded(rec) and rec.evidence["exclusion_page_sha"] == "unknown"


def test_page_sha_reads_original_image(tmp_path):
    raw = tmp_path / "1.png"
    raw.write_bytes(b"page")

    class _Book:
        id = BOOK

        def raw_path(self, page):
            return raw if page == 1 else tmp_path / "missing.png"

    ctx = type("C", (), {"book": _Book(), "store": ProductStore(tmp_path / "p")})()
    assert seed_admit_prep._page_sha(ctx, 1) == hashlib.sha256(b"page").hexdigest()
    assert seed_admit_prep._page_sha(ctx, 2) is None


def test_changed_rows_for_eviction():
    """撤库用：换过图的只列不撤；没摘要的不列；查不到现行摘要的单列出来。"""
    from open_guji_cv.clustering.exclusions import changed_rows
    recs = {"1:2:3:4": {"page_sha256": "AA"}, "v2:1:3:1:1": {"page_sha256": "bb"},
            "1:4:1:1": {"page_sha256": "cc"}, "1:2:1:1": {}, "bad": {"page_sha256": "dd"}}
    shas = {("1", 2): "aa", ("1", 3): "zz"}
    assert changed_rows(recs, lambda v, p: shas.get((v, p))) == (["v2:1:3:1:1"], ["1:4:1:1", "bad"])


def test_page_changed_doubt_is_not_taken_by_other_reasons():
    """`excl_page_changed` 归 manager 写（owner CV0）：cv 收尾留空，不让后面的原因抢走。"""
    from open_guji_cv.steps import char_decide_reasons as R
    assert "excl_page_changed" in R.reason_names() and "excl_page_changed" in R.RULES
    cell = R.Cell(id="b:1:1:1", char="甲", ref="乙", cands=[["甲", 0.9]], doubts=["excl_page_changed"])
    assert R.RULES["excl_page_changed"](cell, None)
