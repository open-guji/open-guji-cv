"""第二大步自动配页（`steps/row_segment_pagemap.py`）的拦截门槛、缓存复用与跳过页口径（清理 B4，2026-12-04）。

真配页（墨量×daizhige 对齐）要整册原图与语料，另有 `test_page_align.py`、`test_dzg_layout.py`；这里只测外面那层：
strict 什么时候拦、缓存键没变就不重算、没声明跳过页时指纹逐位不变、钉位档的两种报错。数据全自造。
"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest

from open_guji_cv.steps import row_segment_pagemap as PM


def _summary(bad=0, text=100, mean=0.98):
    return {"bad_text_pages": list(range(bad)), "text_pages": text, "mean_score": mean,
            "pages": text, "mapped": text - bad, "unsure_pages": [], "rolls": [1], "missing_halves": [], "dup_pages": []}


# ── strict 拦截门槛 ──────────────────────────────────────────────────

@pytest.mark.parametrize("bad,text,mean,blocked", [
    (2, 10, 0.98, False),     # 至少容 2 页
    (3, 10, 0.98, True),
    (6, 200, 0.98, False),    # 3% × 200 = 6
    (7, 200, 0.98, True),
    (0, 100, 0.949, True),    # 平均得分低于 0.95：起点配错整册将就（vol11 实例 0.93）
    (0, 100, 0.95, False),
])
def test_strict_thresholds(bad, text, mean, blocked):
    s = _summary(bad, text, mean)
    if blocked:
        with pytest.raises(ValueError, match="自动配页没配上"):
            PM._check(s, "strict", "b")
    else:
        PM._check(s, "strict", "b")
    PM._check(s, "loose", "b")        # loose 只记报告，从不拦


def test_strict_message_points_to_coltext_pins():
    with pytest.raises(ValueError, match="page_map_pins"):
        PM._check({**_summary(50, 100), "ref": "column_text"}, "strict", "b")


# ── 跳过页并进指纹 ───────────────────────────────────────────────────

def test_skip_pages_fold_into_fingerprint_only_when_declared():
    assert PM._with_skip("abc", ()) == "abc"           # 没声明的册：指纹、缓存键与原来逐位相同
    assert PM._with_skip("", [3]) == ""                # 没语料（指纹空）时不凭空生出指纹
    a, b = PM._with_skip("abc", [3, 1]), PM._with_skip("abc", [1, 3])
    assert a == b and a != "abc" and len(a) == 16
    assert PM._with_skip("abc", [1, 4]) != a


# ── 缓存复用 ─────────────────────────────────────────────────────────

class _Store:
    def __init__(self, root):
        self.root = root

    def step_dir(self, book, sid):
        return self.root / book / sid


def _ctx(tmp_path):
    logs = []
    return NS(book=NS(id="vb"), store=_Store(tmp_path), log=logs.append, logs=logs)


@pytest.fixture
def fake_build(monkeypatch):
    """配页本身换成计数的假函数；缓存键由 `_inputs` 给。"""
    st = {"key": "k1", "calls": 0, "summary": _summary()}

    def build(ctx, sid, pages, key, skip=()):
        st["calls"] += 1
        return {"key": key, "version": PM.ALGO_VERSION, "summary": st["summary"], "layout": [{"page": 1}]}

    monkeypatch.setattr(PM, "skip_pages", lambda book, pages=None: [])
    monkeypatch.setattr(PM, "_inputs", lambda ctx, skip=(): ("column_geometry", [1, 2], st["key"]))
    monkeypatch.setattr(PM, "build", build)
    return st


def test_cache_reused_until_key_changes(tmp_path, fake_build):
    ctx = _ctx(tmp_path)
    d1 = PM.ensure(ctx, "strict")
    cache = tmp_path / "vb" / "row_segment" / PM.CACHE_NAME
    assert fake_build["calls"] == 1 and json.loads(cache.read_text(encoding="utf-8"))["key"] == "k1"
    assert PM.ensure(ctx, "strict") == d1 and fake_build["calls"] == 1          # 输入没变：读缓存
    fake_build["key"] = "k2"                                                    # 列窗口或语料变了：重算
    assert PM.ensure(ctx, "strict")["key"] == "k2" and fake_build["calls"] == 2
    cache.write_text("{坏", encoding="utf-8")                                   # 缓存坏了：重算，不报错
    PM.ensure(ctx, "strict")
    assert fake_build["calls"] == 3 and not cache.with_suffix(".tmp").exists()


def test_strict_checks_cached_summary_too(tmp_path, fake_build):
    """缓存里的配页结果照样过 strict 门槛：先用 loose 跑出一份配不准的，改 strict 不能因为命中缓存就放过。"""
    fake_build["summary"] = _summary(bad=50)
    ctx = _ctx(tmp_path)
    PM.ensure(ctx, "loose")
    with pytest.raises(ValueError, match="自动配页没配上"):
        PM.ensure(ctx, "strict")
    assert fake_build["calls"] == 1


# ── 钉位档 ───────────────────────────────────────────────────────────

def test_pins_conflict_with_declared_no_reference_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(PM, "fingerprint", lambda *a, **k: "fp")
    monkeypatch.setattr(PM, "build_from_pins", lambda book, pins: [{"page": 3}, {"page": 4}])
    with pytest.raises(ValueError, match="两处只留一处"):
        PM._ensure_pins(_ctx(tmp_path), "pins.jsonl", skip=[4, 9])


def test_pins_empty_refuses_and_cache_reused(tmp_path, monkeypatch):
    monkeypatch.setattr(PM, "fingerprint", lambda *a, **k: "fp")
    monkeypatch.setattr(PM, "build_from_pins", lambda book, pins: [])
    with pytest.raises(ValueError, match="没有一行"):
        PM._ensure_pins(_ctx(tmp_path), "pins.jsonl")
    calls = []
    monkeypatch.setattr(PM, "build_from_pins", lambda book, pins: calls.append(1) or [{"page": 2, "col": 1}, {"page": 2, "col": 2}])
    d = PM._ensure_pins(_ctx(tmp_path), "pins.jsonl")
    assert d["how"] == "pins" and d["summary"] == {"pages_with_layout": 1, "columns": 2}
    assert PM._ensure_pins(_ctx(tmp_path), "pins.jsonl") == d and calls == [1]


# ── 语料缺失／为空时的清晰报错（R5-4）──────────────────────────────────

def test_halves_missing_corpus_raises_clear_error(tmp_path, monkeypatch):
    missing = tmp_path / "daizhige"
    monkeypatch.setattr(PM, "_dz_dir", lambda: missing)
    with pytest.raises(FileNotFoundError, match=r"daizhige corpus not found.*\[0-9\]\[0-9\]\[0-9\]\[0-9\]\.jsonl") as exc:
        PM._halves()
    assert str(missing) in str(exc.value)


def test_halves_empty_corpus_raises_clear_error(tmp_path, monkeypatch):
    dz = tmp_path / "daizhige"
    dz.mkdir()
    (dz / "0001.jsonl").write_text("", encoding="utf-8")
    monkeypatch.setattr(PM, "_dz_dir", lambda: dz)
    PM._HALVES.clear()
    with pytest.raises(ValueError, match="produced no half-leaves") as exc:
        PM._halves()
    assert str(dz) in str(exc.value) and "0001.jsonl" in str(exc.value)

