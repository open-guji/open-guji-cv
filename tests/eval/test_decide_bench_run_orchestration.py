"""decide-bench 一键跑分 `run.py` 的编排（清理 B4b，2026-12-04）：取快照核 digest、按变体调 `guji exp run`、
变体判失败就停、选页、按变体打分出翻转清单。

`run.py` 是命令行脚本（模块级 argparse），这里子进程跑它，`--guji` 指向一个假 `guji`：`products pack fetch`
写 `.pack.json`，`exp run` 按 yaml 给每个要跑的变体写一页 char_decide 产物（变体 B 的字由环境变量决定），
argv 逐行记进日志。打分走真的 `score.py`。不碰真书、不连中心库。
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

FAKE_GUJI = textwrap.dedent('''\
    import json, os, sys
    from pathlib import Path
    import yaml
    log = os.environ["FAKE_GUJI_LOG"]
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\\n")
    args = sys.argv[1:]
    if args[:3] == ["products", "pack", "fetch"]:
        vol, to = args[3], Path(args[args.index("--to") + 1])
        (to / vol).mkdir(parents=True, exist_ok=True)
        (to / vol / ".pack.json").write_text(json.dumps({"digest": os.environ.get("FAKE_DIGEST", "d1")}))
        sys.exit(0)
    if args[:2] == ["uid", "advance"]:                  # 往 GUJI_FEEDBACK_DIR 下的账追加一行 advance，lineage 里按 FAKE_UID_GONE 记 gone
        led = Path(os.environ["GUJI_FEEDBACK_DIR"]) / "uid" / (args[2] + ".jsonl")
        n = len(led.read_text(encoding="utf-8").splitlines()) if led.exists() else 0
        gone = [int(x) for x in os.environ.get("FAKE_UID_GONE", "").split(",") if x]
        with open(led, "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": f"adv{n}", "page": 1, "src": "advance",
                                "lineage": [{"u": u, "gone": True} for u in gone]}) + "\\n")
        sys.exit(0)
    if args[:2] == ["exp", "run"]:
        cfg = yaml.safe_load(open(args[2], encoding="utf-8"))
        root = Path(args[args.index("--root") + 1]) / cfg["name"]
        only = [args[i + 1] for i, x in enumerate(args) if x == "--only"] or ["A", *cfg["variants"]]   # 不给 --only：现行 A 加各变体
        skip = set(os.environ.get("FAKE_EMPTY_VARIANTS", "").split(","))
        for v in only:
            for vol in cfg["books"]:
                d = root / v / vol / "char_decide"
                d.mkdir(parents=True, exist_ok=True)
                if v in skip:
                    continue
                pages = cfg["pages"] if cfg["pages"] != "all" else [1, 2]
                for pg in pages:
                    ch = os.environ.get("FAKE_CHAR_" + v, "字")
                    cells = [{"id": f"{vol}:{pg}:1:1", "char": ch, "admit": True, "channel": "match_ref", "evidence": {}}]
                    (d / f"p{pg:04d}.json").write_text(json.dumps(
                        {"char_decide": {"page": pg, "columns": [{"col": 1, "chars": cells}]}}, ensure_ascii=False),
                        encoding="utf-8")
        sys.exit(0)
    sys.exit(f"假 guji 不认识：{args}")
''')


def _setup(tmp_path, *, gold=(("v1", 1, "字"), ("v1", 2, "字"))):
    shard = tmp_path / "shard"
    shard.mkdir()
    (shard / "bench.yaml").write_text(yaml.safe_dump({
        "from": "char_decide", "to": "char_decide", "eval": {"params": {"char_decide": {"k": 1}}},
        "books": [{"ws": "w", "vol": "v1", "pack": "bench-1", "digest": "d1"},
                  {"ws": "other", "vol": "v9", "pack": "x", "digest": "d9"}]}), encoding="utf-8")
    rows = [{"id": f"w:{vol}:{pg}:1:1", "anchor": {"ws": "w", "book": vol, "page": pg, "key_at_freeze": f"{vol}:{pg}:1:1"},
             "expected": {"char": ch}, "status": "active", "book_title": "书"} for vol, pg, ch in gold]
    (shard / "items.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    ws = tmp_path / "ws"
    ws.mkdir()
    guji = tmp_path / "bin" / "guji"
    guji.parent.mkdir()
    guji.write_text(f"#!{sys.executable}\n" + FAKE_GUJI, encoding="utf-8")
    guji.chmod(guji.stat().st_mode | stat.S_IEXEC)
    return shard, ws, guji


def _run(tmp_path, shard, ws, guji, *extra, env_extra=None):
    log = tmp_path / "guji.log"
    env = {k: v for k, v in os.environ.items() if not k.startswith("GUJI_")}
    env.update({"FAKE_GUJI_LOG": str(log), "PYTHONIOENCODING": "utf-8", **(env_extra or {})})
    cmd = [sys.executable, "-m", "open_guji_cv.eval.decide_bench.run", "--shard", str(shard), "--ws", f"w={ws}",
           "--work", str(tmp_path / "work"), "--name", "t", "--guji", str(guji), "--no-warm-check",
           "--allow-missing-deps", "--jobs", "1", *extra]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(tmp_path))
    calls = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return r, calls


def _outcomes(p: Path) -> dict:
    return {json.loads(x)["id"]: json.loads(x)["outcome"] for x in p.read_text(encoding="utf-8").splitlines()}


def test_current_code_only_runs_variant_a_and_scores(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, calls = _run(tmp_path, shard, ws, guji)
    assert r.returncode == 0, r.stdout + r.stderr
    # 只给了工作区 w：另一本书跳过；先取快照，再只跑 A
    assert calls[0][:4] == ["products", "pack", "fetch", "v1"] and "--label" in calls[0] and "bench-1" in calls[0]
    assert calls[1][:2] == ["exp", "run"] and calls[1][-2:] == ["--only", "A"] and len(calls) == 2
    cfg = yaml.safe_load((tmp_path / "work" / "t-w-v1.yaml").read_text(encoding="utf-8"))
    assert cfg["pages"] == "all" and cfg["eval"]["use_human_verdicts"] is False          # 评测一律关人裁
    assert cfg["eval"]["params"]["seed_admit"]["vis_ruling_skip_human"] is True
    assert cfg["variants"] == {"B": {"params": {}}}
    assert set(_outcomes(tmp_path / "work" / "t-A.jsonl").values()) == {"放对"}
    # 快照已在：再跑不再取
    r2, calls2 = _run(tmp_path, shard, ws, guji)
    assert r2.returncode == 0 and not any(c[:3] == ["products", "pack", "fetch"] for c in calls2[2:])


def test_digest_mismatch_stops_before_exp(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, calls = _run(tmp_path, shard, ws, guji, env_extra={"FAKE_DIGEST": "zzz"})
    assert r.returncode != 0 and "digest 不符" in r.stderr
    assert not any(c[:2] == ["exp", "run"] for c in calls)


def test_params_runs_a_and_b_and_lists_flips(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, calls = _run(tmp_path, shard, ws, guji, "--params", '{"char_decide": {"x": 1}}', env_extra={"FAKE_CHAR_B": "宇"})
    assert r.returncode == 0, r.stdout + r.stderr
    exp = [c for c in calls if c[:2] == ["exp", "run"]][0]
    assert "--only" not in exp                                                          # A、B 都跑
    work = tmp_path / "work"
    assert set(_outcomes(work / "t-A.jsonl").values()) == {"放对"}
    assert set(_outcomes(work / "t-B.jsonl").values()) == {"放错字"}
    assert (work / "t-B-flips.tsv").read_text(encoding="utf-8").count("\n") >= 2


def test_b_only_scores_b_as_a(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, calls = _run(tmp_path, shard, ws, guji, "--params", '{"char_decide": {"x": 1}}', "--b-only",
                    env_extra={"FAKE_CHAR_B": "宇"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert [c for c in calls if c[:2] == ["exp", "run"]][0][-2:] == ["--only", "B"]
    assert set(_outcomes(tmp_path / "work" / "t-A.jsonl").values()) == {"放错字"}
    assert not (tmp_path / "work" / "t-B.jsonl").exists()


def test_params_a_runs_p_and_q(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, calls = _run(tmp_path, shard, ws, guji, "--params", '{"a": 1}', "--params-a", '{"b": 2}',
                    env_extra={"FAKE_CHAR_Q": "宇"})
    assert r.returncode == 0, r.stdout + r.stderr
    exp = [c for c in calls if c[:2] == ["exp", "run"]][0]
    assert exp[-4:] == ["--only", "P", "--only", "Q"]
    work = tmp_path / "work"
    assert yaml.safe_load((work / "t-w-v1.yaml").read_text(encoding="utf-8"))["variants"] == {
        "P": {"params": {"b": 2}}, "Q": {"params": {"a": 1}}}
    assert set(_outcomes(work / "t-B.jsonl").values()) == {"放错字"}


def test_variant_without_final_pages_fails_before_scoring(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, _ = _run(tmp_path, shard, ws, guji, env_extra={"FAKE_EMPTY_VARIANTS": "A"})
    assert r.returncode != 0 and "判失败" in r.stderr and "char_decide 一页产物都没有" in r.stderr
    assert not (tmp_path / "work" / "t-A.jsonl").exists()


def test_gold_pages_limits_pages_and_items(tmp_path):
    shard, ws, guji = _setup(tmp_path, gold=(("v1", 2, "字"), ("v1", 5, "字")))
    r, _ = _run(tmp_path, shard, ws, guji, "--gold-pages")
    assert r.returncode == 0, r.stdout + r.stderr
    work = tmp_path / "work"
    assert yaml.safe_load((work / "t-w-v1.yaml").read_text(encoding="utf-8"))["pages"] == [2, 5]
    assert len((work / "items-pages.jsonl").read_text(encoding="utf-8").splitlines()) == 2


def test_group_pages_picks_pages_with_most_group_chars(tmp_path):
    gold = (("v1", 1, "字"), ("v1", 2, "己"), ("v1", 3, "日"), ("v1", 3, "曰"))
    shard, ws, guji = _setup(tmp_path, gold=gold)
    r, _ = _run(tmp_path, shard, ws, guji, "--group-pages", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    work = tmp_path / "work"
    assert yaml.safe_load((work / "t-w-v1.yaml").read_text(encoding="utf-8"))["pages"] == [3]   # 字组格最多的一页
    kept = [json.loads(x)["anchor"]["page"] for x in (work / "items-pages.jsonl").read_text(encoding="utf-8").splitlines()]
    assert kept == [3, 3]


def test_books_filter_skips_others(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    r, calls = _run(tmp_path, shard, ws, guji, "--books", "02")
    assert not any(c[:2] == ["exp", "run"] for c in calls)


@pytest.mark.parametrize("flag", ["--strict-uid"])
def test_strict_uid_flag_is_accepted(tmp_path, flag):
    """没有身份账的册不算缺口：--strict-uid 照常退出 0。"""
    shard, ws, guji = _setup(tmp_path)
    r, _ = _run(tmp_path, shard, ws, guji, flag)
    assert r.returncode == 0, r.stdout + r.stderr


def _uid_fb(tmp_path, ruled: bool) -> Path:
    fb = tmp_path / "fb"
    (fb / "uid").mkdir(parents=True)
    (fb / "uid" / "v1.jsonl").write_text(json.dumps({"id": "l0", "page": 1, "src": "advance", "lineage": []}) + "\n",
                                          encoding="utf-8")
    (fb / "events").mkdir()
    if ruled:
        (fb / "events" / "e.jsonl").write_text(json.dumps({"u": 7, "book": "v1", "char": "字"}) + "\n", encoding="utf-8")
    return fb


def test_uid_preflight_stops_before_exp_when_gone_u_is_ruled(tmp_path):
    """两段走、起点不重切：快照切分上挂裁定的旧 u 接不上 → 起跑前就停，不跑 exp（CV0 12-08 性能复查）。"""
    shard, ws, guji = _setup(tmp_path)
    fb = _uid_fb(tmp_path, ruled=True)
    r, calls = _run(tmp_path, shard, ws, guji, env_extra={"GUJI_BENCH_UID_ADVANCE": "1", "GUJI_FEEDBACK_DIR": str(fb),
                                                           "FAKE_UID_GONE": "7"})
    assert r.returncode != 0 and "身份账接不上的裁定 1 格" in r.stderr and "u7(p1)" in r.stderr
    assert any(c[:2] == ["uid", "advance"] for c in calls)
    assert not any(c[:2] == ["exp", "run"] for c in calls)
    assert len((fb / "uid" / "v1.jsonl").read_text(encoding="utf-8").splitlines()) == 1      # 真账没被动


def test_uid_preflight_passes_when_gone_u_unruled(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    fb = _uid_fb(tmp_path, ruled=False)
    r, calls = _run(tmp_path, shard, ws, guji, env_extra={"GUJI_BENCH_UID_ADVANCE": "1", "GUJI_FEEDBACK_DIR": str(fb),
                                                           "FAKE_UID_GONE": "7"})
    assert "身份账预检" in r.stdout, r.stdout + r.stderr
    i_adv = next(i for i, c in enumerate(calls) if c[:2] == ["uid", "advance"])
    i_exp = next(i for i, c in enumerate(calls) if c[:2] == ["exp", "run"])
    assert i_adv < i_exp


def test_uid_preflight_skipped_without_two_stage(tmp_path):
    shard, ws, guji = _setup(tmp_path)
    fb = _uid_fb(tmp_path, ruled=True)
    r, calls = _run(tmp_path, shard, ws, guji, env_extra={"GUJI_FEEDBACK_DIR": str(fb), "FAKE_UID_GONE": "7"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert not any(c[:2] == ["uid", "advance"] for c in calls)
