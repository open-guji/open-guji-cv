# -*- coding: utf-8 -*-
"""`guji-cv book show／split`、`status`、`version`、`migrate-name --dry-run` 几条命令走一遍（清理 B4b，2026-12-04）。

用 conftest 的 `ws` 夹具（冻结的三册测试配置，产物从空开始），不跑任何 Step：只看命令把配置、
状态、计划报得对不对，以及错用法的退出码。
"""
from __future__ import annotations

import json

import pytest

import open_guji_cv.steps  # noqa: F401  注册 Step
from open_guji_cv import cli_v2


def _main(argv, capsys):
    cli_v2.main(argv, plugins=False)
    return capsys.readouterr()


def test_expand_books_ranges():
    assert cli_v2._expand_books("vol08-vol11") == ["vol08", "vol09", "vol10", "vol11"]
    assert cli_v2._expand_books("vol8-10, a, ") == ["vol8", "vol9", "vol10", "a"]
    assert cli_v2._expand_books("v001-003") == ["v001", "v002", "v003"]


def test_book_show_json_and_text(ws, capsys):
    out = _main(["book", "show", "keben", "-w", str(ws), "--json"], capsys).out
    d = json.loads(out)
    assert d["book"] == "keben" and d["effective"]["expected_cols"] == 8
    assert d["source"]["expected_cols"] and "reference_profile" in d and "glyph_sources" in d
    txt = _main(["book", "show", "keben", "-w", str(ws)], capsys).out
    assert "# 册 keben 生效配置" in txt and "expected_cols: 8" in txt
    assert "参校本属性" in txt and "字形库来源" in txt


def test_book_show_needs_book(ws, capsys):
    with pytest.raises(SystemExit) as ei:
        _main(["book", "show", "-w", str(ws)], capsys)
    assert ei.value.code == 2


def test_book_split_dry_run_and_apply(ws, capsys):
    books = ws / "books"
    for i in (1, 2, 3):
        (books / f"vol0{i}.yaml").write_text(
            f"id: vol0{i}\nraw_dir: raw/keben\nexpected_cols: 8\nchars_per_line: 21\nedition: keben\npages: [1]\n",
            encoding="utf-8")
    with pytest.raises(SystemExit) as ei:
        _main(["book", "split", "-w", str(ws)], capsys)
    assert ei.value.code == 2
    out = _main(["book", "split", "-w", str(ws), "--books", "vol01-vol03"], capsys).out
    assert "共 3 册" in out and "干跑" in out
    assert "expected_cols" in (books / "vol01.yaml").read_text(encoding="utf-8")       # 干跑不写
    out = _main(["book", "split", "-w", str(ws), "--books", "vol01-vol03", "--apply"], capsys).out
    assert "已写本机数据目录" in out
    assert "expected_cols" not in (books / "vol02.yaml").read_text(encoding="utf-8")   # 共用字段挪进基础配置
    from open_guji_cv.core.book import load_book
    assert load_book("vol02").expected_cols == 8                                       # 合并结果不变


def test_status_on_empty_products(ws, capsys):
    out = _main(["status", "keben", "-w", str(ws)], capsys).out
    # 产物全空：第一步缺失、下游阻塞（dev_set 两页）；收尾闸照报
    import re
    assert re.search(r"border_detect\s+新鲜\s+0\s+过期\s+0\s+缺失\s+2", out)
    assert re.search(r"char_decide\s+新鲜\s+0.*阻塞\s+2", out)
    import importlib.util
    if importlib.util.find_spec("guji_manager"):     # 收尾闸一行由 manager 注册的状态钩子出
        assert "收尾闸" in out


def test_status_json(ws, capsys):
    d = json.loads(_main(["status", "keben", "-w", str(ws), "--json"], capsys).out)
    assert d["book"] == "keben" and d["pages"] == [1, 2]
    assert d["steps"]["border_detect"]["counts"]["missing"] == 2
    assert d["steps"]["char_decide"]["counts"]["blocked"] == 2
    assert {g["kind"] for g in d["steps"]["char_decide"]["optional_gaps"]} >= {"rare_candidates"}


def test_migrate_name_dry_run_on_empty(ws, capsys):
    rep = json.loads(_main(["migrate-name", "keben", "-w", str(ws), "--dry-run", "--json"], capsys).out)
    assert rep == {"book": "keben", "state": "nothing", "pages": 0, "downstream": []}


def test_version(capsys):
    out = _main(["version"], capsys).out
    assert out.startswith("cv ") and "契约 v" in out and "个 Step" in out
