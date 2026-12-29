# -*- coding: utf-8 -*-
"""Unit tests and offline recall benchmark for U14: scripts/rare_ngram_scan.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import proper_noun_check as PNC  # noqa: E402
import rare_ngram_scan as RNS  # noqa: E402


def _make_char_doc(
    columns: list[list[dict]], *, vol: int = 98, book_id: str = "qtw", page_meta: dict | None = None
) -> dict:
    page: dict = {
        "page": 61,
        "columns": [
            {"col": c_idx + 1, "cells": cells}
            for c_idx, cells in enumerate(columns)
        ],
    }
    if page_meta:
        page.update(page_meta)
    return {
        "$schema": "https://open-guji.org/schema/char/v0.6.json",
        "version": "0.1.0",
        "book_id": book_id,
        "volume": vol,
        "pages": [page],
    }


def _cells(
    text: str,
    *,
    page: int = 61,
    col: int = 1,
    reasons_by_idx: dict[int, str] | None = None,
    cands_by_idx: dict[int, list[str]] | None = None,
) -> list[dict]:
    out: list[dict] = []
    for i, ch in enumerate(text):
        cell: dict = {"a": f"{page}:{col}:{i + 1}", "c": ch, "u": i + 1}
        if reasons_by_idx and i in reasons_by_idx:
            cell["reason"] = reasons_by_idx[i]
        if cands_by_idx and i in cands_by_idx:
            cell["cands"] = cands_by_idx[i]
        out.append(cell)
    return out


def _build_qtw_benchmark_corpus(corpus_dir: Path) -> None:
    """Write a synthetic classical-Chinese reference corpus mirroring QTW idioms."""
    corpus_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        # 苫塊 (mourning mat and clod)
        "居喪寢苫塊之中哀毀骨立",
        "伏在苫塊涕淚交流",
        "昔居苫塊禮不可廢",
        "苫塊餘生不敢言仕",
        "枕戈寢苫塊以終喪制",
        # 矰繳 (corded hunting arrow)
        "鴻飛冥冥弋人何慕矰繳",
        "不受矰繳之禍",
        "畏矰繳而高飛",
        "羅網矰繳無所施其巧",
        "鳥避矰繳魚避鉤餌",
        # 欽定全唐文
        "欽定全唐文卷六十一",
        "欽定全唐文卷七十二",
        "欽定全唐文卷八十三",
        "欽定全唐文卷九十八",
        "欽定全唐文目錄",
        # 鄭湟湟
        "唐鄭湟湟撰碑銘",
        "鄭湟湟墓誌銘并序",
        "鄭湟湟字某滎陽人",
        "司馬鄭湟湟上表",
        # 三祖諱璨
        "三祖諱璨禪師塔銘",
        "三祖諱璨號鑑智",
        "禮拜三祖諱璨大師",
        "記三祖諱璨法統",
        # 天醜
        "天醜其德而降罰",
        "誠天醜之所棄也",
        "天醜奸回必誅之",
        "皇天醜惡不道之君",
        # 黛葉 / 碎葉 / 奕葉
        "春風吹黛葉照青苔",
        "黛葉凝翠晚山明",
        "奕葉相承世濟其美",
        "碎葉城西望大漠",
        # Distractor / background classical lines so 由/泉/全/增/etc. are real common chars
        "由是觀之天下大定",
        "清泉石上流明月照松",
        "歲月增輝德業日新",
        "飲酒一斗醉眼看天",
        "見賢思齊焉不賢而內自省",
    ]
    # Write part as plain text and part as .char.json to exercise both loaders.
    (corpus_dir / "ref_prose.txt").write_text("\n".join(lines[:24]), encoding="utf-8")
    char_cols = [_cells(line, page=1, col=i + 1) for i, line in enumerate(lines[24:])]
    (corpus_dir / "001.char.json").write_text(
        json.dumps(_make_char_doc(char_cols, vol=1), ensure_ascii=False),
        encoding="utf-8",
    )


def test_load_real_shape_pairs_and_cands_formats(tmp_path: Path):
    shape_map = RNS.load_shape_pairs()
    assert len(shape_map) > 100
    assert "葉" in shape_map.get("葈", set())
    assert "葈" in shape_map.get("葉", set())

    cands_path = tmp_path / "cands.json"
    cands_path.write_text(
        json.dumps(
            {
                "由": ["塊", "甲", "申"],
                "pairs": [
                    {"old": "璙", "new": "璨"},
                    {"a": "仝", "b": "全"},
                ],
                "by_cell": {"61:1:2": ["醜", "觀"]},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    by_text, by_cell = RNS.load_cands_map(cands_path)
    assert by_text["由"] == {"塊", "甲", "申"}
    assert by_text["璙"] == {"璨"}
    assert "全" in by_text["仝"] and "仝" in by_text["全"]
    assert by_cell["61:1:2"] == {"醜", "觀"}


def test_qtw_061_120_hard_tail_top3_recall_benchmark(tmp_path: Path):
    """Offline recall benchmark proving Top-3 recall on all QTW 061-120 hard-tail patterns."""
    corpus_dir = tmp_path / "corpus"
    _build_qtw_benchmark_corpus(corpus_dir)

    # Extra candidates with multiple distractors per character so ranking is non-trivial.
    cands_path = tmp_path / "cands.json"
    cands_path.write_text(
        json.dumps(
            {
                "由": ["塊", "甲", "申", "田", "用"],
                "增": ["矰", "僧", "曾", "贈"],
                "皦": ["繳", "皎", "曒", "激"],
                "仝": ["全", "同", "企", "金"],
                "泉": ["湟", "皇", "原", "白"],
                "璙": ["璨", "療", "燎", "遼"],
                "覼": ["醜", "羅", "觀", "覽"],
                "釃": ["醜", "麗", "酒", "灑"],
                # Note: 葈 -> 葉 is intentionally omitted here to verify recall from real shape_pairs.json!
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    cases = [
        ("苫由→苫塊", "居喪寢苫由之中哀毀", "由", "塊", {4: "ref_gap"}),
        ("增皦→矰繳", "鴻飛不受增皦之禍", "增皦", "矰繳", {4: "ref_lacuna", 5: "ref_lacuna"}),
        ("仝→全", "欽定仝唐文卷九十八", "仝", "全", {2: "ref_gap"}),
        ("鄭泉泉→鄭湟湟", "唐鄭泉泉撰碑銘", "泉泉", "湟湟", {2: "ref_gap", 3: "ref_gap"}),
        ("三祖諱璙→璨", "禮拜三祖諱璙大師", "璙", "璨", {5: "ref_lacuna"}),
        ("天覼→天醜", "誠天覼之所棄也", "覼", "醜", {2: "ref_gap"}),
        ("天釃→天醜", "誠天釃之所棄也", "釃", "醜", {2: "ref_gap"}),
        ("葈→葉", "春風吹黛葈照青苔", "葈", "葉", {4: "ref_gap"}),
    ]

    cols = [
        _cells(text, page=61, col=idx + 1, reasons_by_idx=rmap)
        for idx, (_, text, _, _, rmap) in enumerate(cases)
    ]
    target_path = tmp_path / "098.char.json"
    raw_target = json.dumps(_make_char_doc(cols, vol=98), ensure_ascii=False)
    target_path.write_text(raw_target, encoding="utf-8")

    lm = RNS.build_ngram_lm([corpus_dir], alpha=0.05)
    shape_map = RNS.load_shape_pairs()
    cands_map, cell_cands_map = RNS.load_cands_map(cands_path)

    report = RNS.scan_targets(
        [target_path],
        lm,
        shape_map=shape_map,
        cands_map=cands_map,
        cell_cands_map=cell_cands_map,
        top_k=3,
        min_gain=1.5,
        only_flagged=True,
    )

    # Strictly read-only: target file must remain byte-for-byte identical.
    assert target_path.read_text(encoding="utf-8") == raw_target
    assert report["read_only"] is True

    recalled_top3 = 0
    recalled_top1 = 0
    for col_idx, (label, _, expected_old, expected_new, _) in enumerate(cases):
        col_no = col_idx + 1
        matching_groups = [
            g for g in report["groups"] if g["col"] == col_no and g["old_text"] == expected_old
        ]
        assert matching_groups, f"Missing group for benchmark case {label}"
        cands = matching_groups[0]["candidates"]
        assert len(cands) <= 3
        top_news = [c["new_text"] for c in cands]
        assert expected_new in top_news, f"{label}: expected {expected_new} in top-3 {top_news}"
        recalled_top3 += 1
        if top_news[0] == expected_new:
            recalled_top1 += 1
        top_hit = next(c for c in cands if c["new_text"] == expected_new)
        assert top_hit["score_gain"] > 1.5
        assert f"【{expected_old}】" in top_hit["old_ctx"]
        assert f"【{expected_new}】" in top_hit["new_ctx"]
        if label == "葈→葉":
            assert "shape_pair" in top_hit["source"]

    assert recalled_top3 == len(cases)
    assert recalled_top1 == len(cases)


def test_only_flagged_skips_clean_cells_and_supports_inline_cands(tmp_path: Path):
    corpus_dir = tmp_path / "corpus"
    _build_qtw_benchmark_corpus(corpus_dir)
    lm = RNS.build_ngram_lm([corpus_dir], alpha=0.05)

    # Col 1 is unflagged; Col 2 has a ref_gap cell with inline candidate ["塊", "申"].
    col1 = _cells("居喪寢苫由之中", page=61, col=1)
    col2 = _cells(
        "居喪寢苫由之中",
        page=61,
        col=2,
        reasons_by_idx={4: "ref_gap"},
        cands_by_idx={4: ["塊", "申"]},
    )
    target_path = tmp_path / "099.char.json"
    target_path.write_text(json.dumps(_make_char_doc([col1, col2], vol=99), ensure_ascii=False), encoding="utf-8")

    report = RNS.scan_targets([target_path], lm, top_k=3, min_gain=1.5, only_flagged=True)
    assert report["positions_flagged"] == 1
    hit = report["suggestions"][0]
    assert hit["col"] == 2
    assert hit["old_text"] == "由"
    assert hit["new_text"] == "塊"
    assert hit["source"] == "cell_cands"
    assert hit["reasons"] == ["ref_gap"]


def test_cli_json_and_compose_with_proper_noun_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    # Contrived corpus strongly favoring 祗 so LM would suggest 祇->祗 inside 李祇.
    (corpus_dir / "ref.txt").write_text("\n".join(["王李祗奏事"] * 10), encoding="utf-8")

    cands_path = tmp_path / "cands.json"
    cands_path.write_text(json.dumps({"祇": ["祗"]}, ensure_ascii=False), encoding="utf-8")

    target_path = tmp_path / "077.char.json"
    target_path.write_text(
        json.dumps(_make_char_doc([_cells("嗣吳王李祇奏", page=10, col=1)], vol=77), ensure_ascii=False),
        encoding="utf-8",
    )

    rc = RNS.main(
        [
            "--corpus",
            str(corpus_dir),
            "--target",
            str(target_path),
            "--no-shape-pairs",
            "--cands",
            str(cands_path),
            "--top-k",
            "3",
            "--min-gain",
            "0.5",
            "--json",
        ]
    )
    assert rc == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema"] == "rare_ngram_scan/v1"
    assert report["read_only"] is True
    assert report["suggestions"]

    # Pipe U14 suggestions straight into U15 proper_noun_check to block corrupting 李祇!
    conflicts = PNC.check_cards(report["suggestions"], book="qtw")
    assert any(c["guard_id"] == "li_zhi" and c["severity"] == "block" for c in conflicts)
