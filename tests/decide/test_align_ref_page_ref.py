"""同一册按页段换参校本：`reference_profile` 页段的 `ref:`。"""
from open_guji_cv.core.book import load_book  # noqa: F401
from open_guji_cv.core.ref_profile import load_reference_profile
from open_guji_cv.core.step import STEPS
from open_guji_cv.steps.align_ref import alt_refs
from tests.helpers import make_book, make_ctx, page_match, write_product

BOOK, PAGE, COL = "vol01", 24, 1
TOC = "全上古三代文十六卷二百六人全秦文一卷十六人"
MAIN = "文華殿大學士臣紀昀等奉敕撰欽定四庫全書總目卷一經部易類一"


def _ctx(tmp_path, monkeypatch, ws, *, segments, chars=TOC[:12]):
    (ws / "corpus" / "main.txt").write_text(MAIN * 30, encoding="utf-8")
    (ws / "corpus" / "toc.txt").write_text(TOC * 30, encoding="utf-8")
    refs = [{"file": "main.txt", "label": "正文"}, {"file": "toc.txt", "label": "目录"}]
    book = make_book(BOOK, references=refs,
                     reference_profile=load_reference_profile({"segments": segments} if segments else None, refs))
    ctx = make_ctx(tmp_path, book, monkeypatch=monkeypatch)
    recs = [dict(slot=i + 1, verdict="same", char=ch, cov=0.999, matched_id=f"g{i}")
            for i, ch in enumerate(chars)]
    write_product(ctx, "glyph_match", PAGE, glyph_match=page_match(PAGE, BOOK, recs=recs, col=COL))
    return ctx


def test_segment_ref_is_primary_on_its_pages(tmp_path, monkeypatch, ws):
    ctx = _ctx(tmp_path, monkeypatch, ws, segments=[{"pages": PAGE, "kind": "text", "ref": "目录"}])
    ar = STEPS["align_ref"].run_page(ctx, PAGE)["align_ref"]
    assert ar.anchored, ar.note
    got = "".join(c.align_char for c in sorted(ar.chars, key=lambda c: c.slot))
    assert got == TOC[:12]
    assert all(c.src == "" for c in ar.chars)          # 是本页主本，不是备用本


def test_segment_ref_is_not_a_backup_elsewhere(tmp_path, monkeypatch, ws):
    ctx = _ctx(tmp_path, monkeypatch, ws, segments=[{"pages": PAGE + 1, "kind": "text", "ref": "目录"}])
    assert alt_refs(ctx.book, PAGE) == [] and [n for n, _ in alt_refs(ctx.book)] == ["目录"]
    ar = STEPS["align_ref"].run_page(ctx, PAGE)["align_ref"]
    assert not ar.anchored


def test_unscoped_extra_ref_still_backs_up(tmp_path, monkeypatch, ws):
    ctx = _ctx(tmp_path, monkeypatch, ws, segments=None)
    ar = STEPS["align_ref"].run_page(ctx, PAGE)["align_ref"]
    assert ar.anchored and ar.anchor_via == "ref2"


def test_page_token_moves_only_on_switched_pages():
    refs = [{"file": "a", "label": "a"}, {"file": "b", "label": "b"}]
    prof = load_reference_profile({"segments": [{"pages": "3-4", "kind": "column", "ref": "b"},
                                                {"pages": 5, "kind": "column", "ref": "a"}]}, refs)
    assert [prof.page_token(k) for k in (2, 3, 5)] == [None, "column:1", None]
