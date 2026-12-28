"""alt_cells_first 缺省开（2026-12-26，CV0 补）：从冻结原图起跑到 seed_admit，两种版式各一册；夹注版式那一页模型备选表的列胜出。

原图上 Step1–4 是真跑（同 `tests/cut/test_alt_cells_first_default_e2e.py`）；识字证据没有库和模型可用，按第四步的字块造 `glyph_match`
（这是本用例唯一造出来的产物），整理本是一段两两不同的汉字按读序铺到主切法各格上。目标列主切法下半列读错、备选那份全对，
于是第四步之后 align_ref、context_decide、cell_state、group_decision、seed_admit 都是真跑，列由准入按整理本相合数换过去。
"""
from __future__ import annotations

import pytest

from helpers import FIXTURE_RAW, make_book, run_keben_from_raw, run_steps

from open_guji_cv.core.decide_names import ADMIT_STEP_ACTIVE
from open_guji_cv.core.ref_profile import load_reference_profile
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch

pytestmark = pytest.mark.e2e

FIX = FIXTURE_RAW.parent.parent
SHIFT = 20
#: {名: (原图, 模型那份这一列应否胜出)}。keben 页造出来的切法吞掉了主切法两格，准入的护栏不换（model_swallowed）。
LAYOUTS = {
    "keben": (FIXTURE_RAW / "keben" / "1.png", False),
    "jiazhu_sgz05_41": (FIX / "jiazhu_sgz05" / "05_41.png", True),
}


def _corpus(n):
    """n 个两两不同的汉字（8-gram 处处唯一）。"""
    return [chr(0x4E00 + 7 * i) for i in range(n)]


def _rec(c, char):
    return MatchRec(id=c.id, slot=c.slot, sub=c.sub, verdict="same", char=char, cov=0.99,
                    candidates=[(char, 0.99)], matched_id=f"lib:{char}", cand_id=f"lib:{char}", n_verified=3)


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型 models/shadow_admit
@pytest.mark.parametrize("name", list(LAYOUTS))
def test_model_table_column_from_raw_to_admit(name, monkeypatch, tmp_path):
    import cv2
    import test_alt_cells_first_default_e2e as layout_e2e

    path, wins = LAYOUTS[name]
    gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    assert gray is not None
    bid = f"e2e_admit_{name}"
    corpus_path = tmp_path / "ref.txt"

    def book_of(params):
        refs = [{"file": str(corpus_path)}]
        return make_book(bid, expected_cols=8, chars_per_line=21, params=params, references=refs,
                         reference_profile=load_reference_profile({"default": "text"}, refs))

    ctx0, base = run_keben_from_raw(tmp_path / "base", monkeypatch, book=book_of({}), gray=gray, through="cell_shrink")
    tab = tmp_path / "alt_cells.jsonl"
    hs = sorted(c.y1 - c.y0 for col in base["cells"].columns for c in col.cells)
    monkeypatch.setattr(layout_e2e, "SHIFT", int(0.6 * hs[len(hs) // 2]))     # 挪过半格以上才算另一种切法（`_same_cut`）
    layout_e2e._table(tab, bid, ctx0, base)
    prm = {"row_segment": {"alt_cuts": str(tab)}, "align_ref": {"corpus": str(corpus_path), "alt_select": "admit"}}
    ctx, prods = run_keben_from_raw(tmp_path / "run", monkeypatch, book=book_of(prm), gray=gray, through="cell_shrink")
    ci = prods["char_index"]
    # 和真识字一样，只有出了字块的格才有 glyph_match 记录
    main = {c.col: [x for x in c.chars if x.patch_key] for c in ci.columns if c.ok}
    alt = {c.col: [x for x in c.chars if x.patch_key] for c in ci.alt_columns}
    same_len = [col for col in sorted(alt) if len(alt[col]) == len(main[col]) >= 12]
    # 不该胜出的那种版式固定看第一列（备选吞了主切法已放行的格）；dev 上第 7 列也有备选、那份确实更好，会胜出，不是这条要测的
    target = same_len[0] if same_len and wins else sorted(alt)[0]

    order = [c for col in sorted(main) for c in main[col]]
    text = _corpus(len(order) + 40)
    want = {c.id: ch for c, ch in zip(order, text)}
    corpus_path.write_text("".join(text), encoding="utf-8")
    half = len(main[target]) // 2
    wrong = {c.id: chr(0x6000 + 3 * i) for i, c in enumerate(main[target][half:])}
    pm = PageMatch(
        page=1, db_fingerprint="testdb",
        columns=[ColumnMatch(col=col, ok=True, chars=[_rec(c, wrong.get(c.id, want[c.id])) for c in cs]) for col, cs in main.items()],
        alt_columns=[ColumnMatch(col=target, ok=True, chars=[_rec(c, want.get(m.id if m else "", "〇")) for c, m in
                                                             zip(alt[target], main[target] + [None] * len(alt[target]))])])
    ctx.store.write(bid, "glyph_match", "p0001", {"glyph_match": pm})

    out = run_steps(ctx, 1, ["align_ref", "context_decide", "cell_state", "group_decision", ADMIT_STEP_ACTIVE])
    ref = out["align_ref"]
    assert ref.anchored and target in ref.alt_cand, ref.note
    adm = next(v for v in out.values() if type(v).__name__ == "PageAdmit")
    got = adm.column(target).chars
    if not wins:
        assert not dict.fromkeys(adm.alt_cols)
        assert [r.id for r in got] == [c.id for c in main[target]]
        return
    assert list(dict.fromkeys(adm.alt_cols)) == [target]                       # 备选那份胜出，别的列不动
    assert [r.id for r in got] == [c.id for c in alt[target]]
    half = len(main[target]) // 2
    assert [r.char for r in got[half:]] == [want[m.id] for m in main[target][half:]]   # 下半列不再是主切法读错的字
