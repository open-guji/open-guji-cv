import json

import pytest

from open_guji_cv.eval import pin_check


def _ledger(tmp_path, book):
    d = tmp_path / "seg" / "manual-cells"
    d.mkdir(parents=True)
    (d / "items.jsonl").write_text(json.dumps({"anchor": {"book": book, "page": 3, "col": 1}, "status": "active"}) + "\n")
    return tmp_path / "seg"


def _prod(tmp_path, vol, flagged):
    d = tmp_path / "prod" / vol / "row_segment"
    d.mkdir(parents=True)
    (d / "p0003.json").write_text('{"flags": ["manual_cells"]}' if flagged else "{}")
    return tmp_path / "prod"


def test_pass(tmp_path):
    assert "通过" in pin_check.check(_ledger(tmp_path, "2"), _prod(tmp_path, "2", True), "2", {3})


def test_pinned_but_product_empty(tmp_path):
    with pytest.raises(SystemExit):
        pin_check.check(_ledger(tmp_path, "2"), _prod(tmp_path, "2", False), "2", {3})


def test_key_mismatch(tmp_path):
    with pytest.raises(SystemExit):
        pin_check.check(_ledger(tmp_path, "2"), _prod(tmp_path, "02", False), "02", {3})


def test_no_pins_skips(tmp_path):
    assert "跳过" in pin_check.check(tmp_path / "none", tmp_path, "2", {3})
