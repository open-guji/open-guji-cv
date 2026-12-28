"""过期的切分类旧票（`feedback/stale_cut.py`）：从冻结原图起跑到 seed_admit，两种版式各一册。

Step1–4 在原图上真跑；识字证据按字块造（`glyph_match`），整理本是一段两两不同的汉字。工作区里放三类事件：
甲格＝切坏票带别的字，之后只有 AI 按现图写了别的字（账里查不到重切，整格待审）；乙格＝切坏票带别的字，身份账里这个 u 投票后框挪了；丙格＝普通定字票。
"""
from __future__ import annotations

import json

import pytest

from helpers import FIXTURE_RAW, make_book, make_event_h, run_keben_from_raw, run_steps

from open_guji_cv.core.decide_names import ADMIT_STEP_ACTIVE
from open_guji_cv.core.ref_profile import load_reference_profile
from open_guji_cv.feedback.events import EventLog, EventTarget
from open_guji_cv.products.kinds.recog import ColumnMatch, MatchRec, PageMatch

pytestmark = pytest.mark.e2e

FIX = FIXTURE_RAW.parent.parent
LAYOUTS = {"keben": FIXTURE_RAW / "keben" / "1.png", "jiazhu_sgz05_41": FIX / "jiazhu_sgz05" / "05_41.png"}


@pytest.mark.needs_r2   # 收尾缺省开 shadow_veto，要读 R2 上的影子模型
@pytest.mark.parametrize("name", list(LAYOUTS))
def test_stale_cut_vote_from_raw_to_admit(name, monkeypatch, tmp_path):
    import cv2

    from open_guji_cv.core.workspace import feedback_root

    gray = cv2.imread(str(LAYOUTS[name]), cv2.IMREAD_GRAYSCALE)
    assert gray is not None
    bid = f"e2e_stale_{name}"
    corpus_path = tmp_path / "ref.txt"
    refs = [{"file": str(corpus_path)}]
    book = make_book(bid, expected_cols=8, chars_per_line=21, references=refs,
                     params={"align_ref": {"corpus": str(corpus_path)}},
                     reference_profile=load_reference_profile({"default": "text"}, refs))
    monkeypatch.setenv("GUJI_WORKSPACE", str(tmp_path / "ws"))
    (tmp_path / "ws").mkdir()

    def run(tag, events=(), ledger=None):
        ctx, prods = run_keben_from_raw(tmp_path / tag, monkeypatch, book=book, gray=gray, through="cell_shrink")
        cols = {c.col: [x for x in c.chars if x.patch_key] for c in prods["char_index"].columns if c.ok}
        order = [c for col in sorted(cols) for c in cols[col]]
        want = {c.id: chr(0x4E00 + 7 * i) for i, c in enumerate(order)}
        corpus_path.write_text("".join(want.values()) + "".join(chr(0x8000 + i) for i in range(40)), encoding="utf-8")
        pm = PageMatch(page=1, db_fingerprint="testdb", columns=[ColumnMatch(col=col, ok=True, chars=[
            MatchRec(id=c.id, slot=c.slot, sub=c.sub, verdict="same", char=want[c.id], cov=0.99,
                     candidates=[(want[c.id], 0.99)], matched_id=f"lib:{want[c.id]}", cand_id=f"lib:{want[c.id]}",
                     n_verified=3) for c in cs]) for col, cs in cols.items()])
        ctx.store.write(bid, "glyph_match", "p0001", {"glyph_match": pm})
        # 绑定表读缺省的产物／字块库：指到这一趟的目录
        monkeypatch.setenv("GUJI_PRODUCTS_DIR", str(tmp_path / tag / "products"))
        monkeypatch.setenv("GUJI_CACHE_DIR", str(tmp_path / tag / "cache"))
        # `run_steps` 不写产物 manifest，绑定表算不出切分指纹：给定一个固定值，身份账按它记
        monkeypatch.setattr("open_guji_cv.feedback.bindings.page_state", lambda *_a, **_k: ("cur", "patch"))
        root = feedback_root()
        if events:
            EventLog(root).append(events(order, want))
        if ledger:
            (root / "uid").mkdir(parents=True, exist_ok=True)
            (root / "uid" / f"{bid}.jsonl").write_text(ledger(order, ctx, prods), encoding="utf-8")
        out = run_steps(ctx, 1, ["align_ref", "context_decide", "cell_state", "group_decision", ADMIT_STEP_ACTIVE])
        adm = next(v for v in out.values() if type(v).__name__ == "PageAdmit")
        return order, want, {r.id: r for col in adm.columns for r in col.chars}

    order, want, base = run("base")
    a, b, c = [x.id for x in order if base[x.id].admit and not x.sub][:3]

    def ev(cid, seq, payload, *, actor="user", ts):
        _, pg, col, slot = cid.split(":")
        # 网站票的样子：只带 u、没有框（`decision_rows.row_to_event_dict`）
        return make_event_h("b", seq, "confirm",
                            EventTarget(step="web", unit="cell", key=cid, book=bid, page=int(pg), col=int(col),
                                        slot=int(slot), anchor={"u": payload["u"]}), payload, actor=actor,
                            source_format="server", ts=ts)

    def events(_order, _want):
        cut = {"v": "seg_defect", "shape": "馭", "level": "human"}
        return [ev(a, 1, {**cut, "u": 1}, ts="2026-12-27T00:00:00Z"),
                ev(a, 2, {"v": "confirm", "shape": want[a], "level": "ai", "channel": "llm", "u": 1},
                   actor="model", ts="2026-12-28T00:00:00Z"),
                ev(b, 3, {**cut, "u": 2}, ts="2026-12-27T00:00:00Z"),
                ev(c, 4, {"v": "confirm", "shape": "乎", "level": "human", "u": 3}, ts="2026-12-27T00:00:00Z")]

    def ledger(order, ctx, prods):
        u = {a: 1, b: 2, c: 3}
        umap = {x.id: u.get(x.id, 100 + i) for i, x in enumerate(order)}
        now = {k: [0, 100 * v, 100, 100 * v + 90] for k, v in umap.items()}
        old = {**now, b: [0, 100 * 2 + 80, 100, 100 * 2 + 170]}
        return "".join(json.dumps({"v": 1, "book": bid, "page": 1, "cells_sha": cs, "ts": ts, "map": umap,
                                   "boxes": boxes}) + "\n"
                       for cs, ts, boxes in (("old", "2026-12-01T00:00:00Z", old), ("cur+patch", "2026-12-28T00:00:00Z", now)))

    _, _, got = run("votes", events=events, ledger=ledger)
    assert not got[a].admit and "seg_defect" in got[a].doubts and got[a].char != "馭"   # 旧票、AI 字都不直接出
    assert got[a].evidence["stale_cut_vote"]["why"] == "later_record"
    assert not got[b].admit and "seg_defect" in got[b].doubts and got[b].char != "馭"
    assert got[b].evidence["stale_cut_vote"]["why"] == "recut"
    assert got[c].char == "乎" and got[c].admit                     # 普通定字票照旧
    others = [k for k in base if k not in (a, b, c)]
    assert [(got[k].admit, got[k].char) for k in others] == [(base[k].admit, base[k].char) for k in others]
