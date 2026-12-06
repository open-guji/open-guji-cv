"""没给 --pages 时照旧只跑 dev_set，但开跑前要说出来（MJ 12-02：`step char_decide --force` 不带 --pages 只重跑了 4 页）。"""
import argparse

import pytest

from open_guji_cv import cli_v2
from open_guji_cv.core.book import BookSpec as Book


class _Stop(Exception):
    pass


def _run(monkeypatch, pages_arg, dev_set, n_all):
    bk = Book.__new__(Book)
    bk.dev_set, bk.sets = dev_set, {}
    monkeypatch.setattr(Book, "all_pages", lambda self: list(range(1, n_all + 1)))
    eng = argparse.Namespace(book=bk)
    seen = {}
    monkeypatch.setattr("open_guji_cv.core.workspace.assert_workspace_declared", lambda: None)
    monkeypatch.setattr(cli_v2, "_engine", lambda *a, **k: eng)
    monkeypatch.setattr(cli_v2, "_guard_cv_version", lambda *a, **k: None)
    monkeypatch.setattr(cli_v2, "cli_steps", lambda *a, **k: ["char_decide"])

    def stop(e, steps, allow=False):
        seen["pages"] = bk.resolve_pages(args.pages)
        raise _Stop
    monkeypatch.setattr(cli_v2, "_preflight_deps", stop)
    p = argparse.ArgumentParser()
    p.add_argument("book")
    p.add_argument("--pipeline", default="x")
    p.add_argument("--no-prep", action="store_true")
    cli_v2._add_pages(p)
    args = p.parse_args(["b", "--no-prep", *(["--pages", pages_arg] if pages_arg else [])])
    args.from_step = args.to_step = "char_decide"
    with pytest.raises(_Stop):
        cli_v2.cmd_pipeline(args)
    return args, seen


def test_no_pages_runs_dev_set_and_warns(monkeypatch, capsys):
    args, seen = _run(monkeypatch, None, [3, 4, 5, 6], 78)
    assert args.pages == "dev_set" and seen["pages"] == [3, 4, 5, 6]
    err = capsys.readouterr().err
    assert "只跑 dev_set 4 页（全册 78 页）" in err and "--pages all" in err


def test_explicit_pages_no_warning(monkeypatch, capsys):
    _, seen = _run(monkeypatch, "all", [3, 4], 10)
    assert seen["pages"] == list(range(1, 11))
    _, seen = _run(monkeypatch, "dev_set", [3, 4], 10)
    assert seen["pages"] == [3, 4]
    assert "没给 --pages" not in capsys.readouterr().err


def test_no_pages_without_dev_set_is_whole_book_silent(monkeypatch, capsys):
    _, seen = _run(monkeypatch, None, [], 5)
    assert seen["pages"] == [1, 2, 3, 4, 5]
    assert "没给 --pages" not in capsys.readouterr().err


def test_always_prints_actual_page_count(monkeypatch, capsys):
    """GM2 12-06：每次开跑都在标准输出说实际跑几页，给了 --pages 也说。"""
    _run(monkeypatch, "3-5", [3, 4], 10)
    assert "页：--pages 3-5 → 3 页（全册 10 页）" in capsys.readouterr().out
    _run(monkeypatch, None, [3, 4], 10)
    assert "页：--pages dev_set → 2 页（全册 10 页）" in capsys.readouterr().out
