"""切分筛查跑法 `eval/seg_screen_run.py`：拿冻结样页从原图跑到 cell_shrink，整册筛一遍、出报告（清理 B4b，2026-12-04）。

判据本身在 `test_seg_screen*.py` 逐条测；这里只看跑法把产物、缓存图、钉子、跳页、--pages 接对，
各检查都有表、计数与报告一致。不对样页的筛查结果数目做断言（那是评测的事），只断言结构与不变量。
"""
from __future__ import annotations

import pytest

from open_guji_cv.eval import seg_screen as SS
from open_guji_cv.eval import seg_screen_run as SR
from helpers import run_keben_from_raw


@pytest.fixture
def screened(ws, keben_book, fixture_page, monkeypatch):
    run_keben_from_raw(ws, monkeypatch, book=keben_book, gray=fixture_page, through="cell_shrink")
    monkeypatch.setattr(SR, "_pins", lambda book: {})
    rows, counts = {}, {}
    SR.screen_book("keben", None, False, rows, counts)
    return rows, counts


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_screen_book_structure(screened):
    rows, counts = screened
    assert set(rows) == set(SR.CHECKS)
    c = counts["keben"]
    assert c["pages"] == 1
    assert c.get("cut_through_off", 0) in (0, 1) and rows["seal_blank"] == []      # 没要 seal_blank
    for k in SR.CHECKS:
        assert all(r[0] == "keben" and r[1] == 1 for r in rows[k]), k
        if k != "colnet_page":                                                    # colnet_page 按页计、按列出行
            assert c[k] == len(rows[k]), k


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_write_report(screened, tmp_path):
    rows, counts = screened
    text = SR.write_report(rows, counts, tmp_path / "rep")
    assert text.startswith("# 切分筛查") and "| keben | 1 |" in text
    assert not (tmp_path / "rep" / "seal_blank.tsv").exists()
    assert (tmp_path / "rep" / "edge_ink.tsv").read_text(encoding="utf-8").startswith("book\tpage\tcol\tvalue\tnote\n")
    t2 = SR.write_report(rows, {"x": {**counts["keben"], "cut_through_off": 1}}, tmp_path / "rep2", seal_blank=True)
    assert (tmp_path / "rep2" / "seal_blank.tsv").exists() and "cut_through 没跑" in t2 and "seal_blank" in t2


@pytest.mark.needs_r2   # 要 R2 上按 sha 钉死的模型文件（缺了跳过，见 conftest）
@pytest.mark.e2e     # 从冻结原图真跑（run_keben_from_raw），慢；快测 -m "not e2e" 不选
def test_skip_and_pages_filter(ws, keben_book, fixture_page, monkeypatch):
    run_keben_from_raw(ws, monkeypatch, book=keben_book, gray=fixture_page, through="cell_shrink")
    monkeypatch.setattr(SR, "_pins", lambda book: {(1, 3): [{"slot": 1}]})
    rows, counts = {}, {}
    SR.screen_book("keben", {2}, False, rows, counts)
    assert counts["keben"]["pages"] == 0
    SR.screen_book("keben", None, False, rows, counts, skip={1})
    assert counts["keben"]["pages"] == 0
    rows, counts = {}, {}
    SR.screen_book("keben", None, False, rows, counts, cell_checks=False, ref_check=False)
    assert counts["keben"]["pages"] == 1
    assert [r[2] for r in rows["pin_stale"]] == [3]          # 有钉子、产物没用上


@pytest.mark.needs_r2
@pytest.mark.e2e
@pytest.mark.parametrize("ok", [True, False])
def test_block_tall_ref_confirmed_goes_to_geo_ref_ok(ws, keben_book, fixture_page, monkeypatch, ok):
    """字块过高但参校字证实、邻格无反证（格线压过长笔、字块收全了）→ 只记 geo_ref_ok，不进 block_tall；没证实的照报（三史 12-29）。"""
    run_keben_from_raw(ws, monkeypatch, book=keben_book, gray=fixture_page, through="cell_shrink")
    monkeypatch.setattr(SR, "_pins", lambda book: {})
    monkeypatch.setattr(SS, "block_tall", lambda bh, ch, **k: 1.4)
    monkeypatch.setattr(SR, "_geo_ref_ok", lambda conf, shifted, col, o: ok)
    rows, counts = {}, {}
    SR.screen_book("keben", None, False, rows, counts)
    exempt = [r for r in rows["geo_ref_ok"] if r[3] == "block_tall"]
    assert bool(exempt) is ok and bool(rows["block_tall"]) is not ok
    assert counts["keben"]["block_tall"] == len(rows["block_tall"])


def test_small_helpers():
    assert SR._page_y(None, 12.4) == "列图 y≈12"
    assert SR._chain_note(None, []) == ""
    assert SR._chain_note(None, [{"slot_above": 2, "slot_below": 3, "y": 40}]) == "；同段窄缝线 2|3@列图 y≈40"
    assert SR._geo_ref_ok({}, set(), 1, {"slot": 1, "sub": ""}) is False
    rows, c = {"geo_ref_ok": []}, {"geo_ref_ok": 0}
    SR._geo_exempt(rows, c, "b", 1, 2, "cell_size", [{"slot": 3, "sub": None, "ratio": 1.9}])
    assert rows["geo_ref_ok"] == [("b", 1, 2, "cell_size", "3×1.9")] and c["geo_ref_ok"] == 1


def test_pins_read_failure_is_reported(monkeypatch, capsys):
    import open_guji_cv.feedback.lookup as L

    def boom(book):
        raise RuntimeError("库坏了")
    monkeypatch.setattr(L, "resolved_manual_cells", boom)
    assert SR._pins("keben") == {}
    assert "读 manual-cells 失败" in capsys.readouterr().err


def test_write_report_no_column_image(tmp_path):
    """缺列图缓存：计数键必须预置（曾 KeyError 'no_column_image'，汉书 04/13/15/16/18/19），报告里要提示。"""
    c = {k: 0 for k in SR.CHECKS} | {"pages": 3, "layout_same_count": 0, "no_column_image": 5}
    text = SR.write_report({k: [] for k in SR.CHECKS}, {"b": c}, tmp_path / "r")
    assert "没有列图缓存" in text and "b 5" in text


def test_write_report_notes_missing_layout_and_pins(tmp_path):
    """格位表读不到／钉子读失败：counts 里留标记，summary 里写明，让上层不把没查当没问题。"""
    c = {k: 0 for k in SR.CHECKS} | {"pages": 3, "layout_same_count": 0, "no_column_image": 0,
                                     "layout_prior_missing": 1, "pins_read_failed": 1}
    text = SR.write_report({k: [] for k in SR.CHECKS}, {"b": c}, tmp_path)
    assert "格位表读不到" in text and "读 manual-cells 失败" in text


@pytest.mark.needs_r2
@pytest.mark.e2e
def test_page_pitch_clean_cut_counter_is_created(ws, keben_book, fixture_page, monkeypatch):
    """偏短格被干净切缝豁免时记 `page_pitch_clean_cut` 计数：counts 只预建了 CHECKS 的键，这个键用 `+=` 会 KeyError
    （全上古文 0.11.3 轮检试闸 #26949 实例）。"""
    run_keben_from_raw(ws, monkeypatch, book=keben_book, gray=fixture_page, through="cell_shrink")
    monkeypatch.setattr(SR, "_pins", lambda book: {})
    monkeypatch.setattr(SS, "pitch_outliers", lambda cc, pitch: {"cells": [{"slot": 1, "sub": None, "kind": "short"}], "col_ratio": 1.0})
    monkeypatch.setattr(SS, "clean_cut_short_cells", lambda gray, cc, odd: {(1, None)})
    rows, counts = {}, {}
    SR.screen_book("keben", None, False, rows, counts)
    assert counts["keben"].get("page_pitch_clean_cut", 0) >= 1
