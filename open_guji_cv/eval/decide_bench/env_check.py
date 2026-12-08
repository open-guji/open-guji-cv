"""decide-bench／exp 路径的缺件拒跑与失败判定（CV4 2026-12-02，CV0 定）。

背景：脉经 decide 在缺 torch／没 pull-rare-index 的机器上重放，3c glyph_candidate 60 页全失败，下游 char_decide 一页没写，
score 见 char_decide 为空就退回读冻结快照里带人裁的旧 seed_admit，human_leak 1474/1520，却没有任何报错。
这里把两件事卡死：
1. 起跑前查依赖（torch、joblib／sklearn、CNN 权重、全字表向量索引），缺了直接退出码 2，不降级跑（同 `guji pipeline` 的 preflight，
   `--allow-missing-deps` 或 `GUJI_ALLOW_MISSING_DEPS=1` 放行，只提醒）；
2. exp 跑完后查每个变体：任一步这批页全失败、或最终步（char_decide）一页产物都没有，整个变体判失败，不往下评。
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

ALLOW_ENV = "GUJI_ALLOW_MISSING_DEPS"


def _have(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def missing_deps() -> list[str]:
    """本机缺什么（一条一句人话）；空表＝齐了。"""
    out: list[str] = []
    if not _have("torch"):
        out.append("没装 torch（python -c \"import torch\" 失败）：3c glyph_candidate 会整步失败，下游 char_decide 写不出来")
    gone = [m for m in ("joblib", "sklearn") if not _have(m)]
    if gone:
        out.append(f"没装 {'、'.join(gone)}：shadow_veto 开着时 char_decide 会整页失败（装 `.[shadow]`）")
    if _have("torch"):
        # 只查 CNN 权重，不查按书的向量索引（CV0 12-03）；3c glyph_candidate 要的全字表向量包由 preflight.check 查（CV0 12-08）：
        # 3c 用的是按书算的字表索引（`rare_panel.book_charsets`），
        # 不是 read-rare bench 的 unicode-cjk-ab 那份；拿后者当前置条件会误拦（v0.10.27 decide 重标 12 单全被拒，
        # 而同机 3c 照常全过）。索引真缺时 3c 整步失败，由下面 `variant_problems` 判变体失败，不会静默。
        try:
            from ...clustering.cnn_candidates import DEFAULT_CKPT, CnnCandidates
            why = None if CnnCandidates(str(DEFAULT_CKPT)).available else f"缺 CNN 权重 {DEFAULT_CKPT}（guji model fetch）"
        except Exception as e:                                                       # noqa: BLE001
            why = f"查 CNN 权重时出错：{type(e).__name__}: {e}"
        if why:
            out.append(why)
    return out


def require_deps(allow: bool = False, err=None) -> None:
    """缺件就拒跑（退出码 2）。`allow` 或环境变量放行时只提醒。"""
    import sys
    err = err or sys.stderr
    allow = allow or os.environ.get(ALLOW_ENV) == "1"
    miss = missing_deps()
    if not miss:
        return
    print(("⚠ 本机缺依赖（放行，照跑）：" if allow else "✗ 本机缺依赖，decide-bench 拒跑（退出码 2）："), file=err)
    for m in miss:
        print(f"  - {m}", file=err)
    print("  装齐：uv pip install -e \".[torch,dev,shadow]\"，`guji model fetch`；"
          f"确实要在缺东西的机器上跑设 {ALLOW_ENV}=1", file=err)
    if not allow:
        raise SystemExit(2)


def step_tally(vol_root: Path) -> dict[str, dict]:
    """变体目录 `<变体>/<册>` 下各步 `_manifest.jsonl` 的 ok／failed 页数（后写覆盖前写）。"""
    out: dict[str, dict] = {}
    for mf in sorted(Path(vol_root).glob("*/_manifest.jsonl")):
        last: dict[str, dict] = {}
        for line in mf.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            last[str(e.get("key"))] = e
        ok = [k for k, e in last.items() if e.get("status") == "ok"]
        bad = [k for k, e in last.items() if e.get("status") == "failed"]
        if ok or bad:
            out[mf.parent.name] = {"ok": len(ok), "failed": len(bad),
                                   "error": next((e.get("error") for e in last.values() if e.get("status") == "failed"), None)}
    return out


def optional_off_steps(params: dict | None) -> frozenset[str]:
    """声明了 `StepSpec.enabled_by` 的可选步骤里，这个变体的 `--params` 没打开的那些。

    exp 框架给 `from…to` 区间点名跑所有步骤（不看 enabled），起跑步早于 3f／3c／3e 时，没开的可选步骤会因上游没产物
    （如 glyph_vis 缺 glyph_near）全页失败。它们本来就不该跑、第四步也不读，`variant_problems` 对它们的「上游缺失」放行。
    只看 `--params`，册配置自己打开的不在此列（册层打开又缺上游的步骤照旧判失败）。"""
    import open_guji_cv.steps  # noqa: F401  —— 注册各步骤；run.py 里没先导入时 STEPS 是空的，会把没打开的可选步骤漏掉
    from open_guji_cv.core.step import STEPS
    params = params or {}
    out = set()
    for sid, st in STEPS.items():
        eb = st.spec.enabled_by
        if eb and not (params.get(sid) or {}).get(eb):
            out.add(st.spec.id)
    return frozenset(out)


def variant_problems(vol_root: Path, final_step: str = "char_decide", tolerate_missing_upstream: frozenset[str] = frozenset()) -> list[str]:
    """一个变体的一册产物目录有什么问题：某步全页失败；最终步目录在而页空、或根本没产出。空表＝可以往下评。

    `tolerate_missing_upstream`：这些步骤若失败原因是「上游缺失」不算问题（见 `optional_off_steps`）；缺省空＝同原行为。"""
    vol_root = Path(vol_root)
    bad = []
    for sid, d in step_tally(vol_root).items():
        if d["failed"] and not d["ok"]:
            if sid in tolerate_missing_upstream and (str(d["error"] or "").startswith("上游缺失") or "pull-rare-index" in str(d["error"] or "")):   # 没打开的可选步骤（3c）在执行机缺 r5 向量包也不算变体失败
                continue
            err = f"（首条错误：{str(d['error'])[:120]}）" if d["error"] else ""
            bad.append(f"{sid} 全部 {d['failed']} 页失败{err}")
    if final_step and not any((vol_root / final_step).glob("p*.json")):
        bad.append(f"{final_step} 一页产物都没有（{'目录在而页空' if (vol_root / final_step).is_dir() else '没有该步目录'}）")
    return bad
