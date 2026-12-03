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


def glyph_candidate_missing() -> str | None:
    """3c glyph_candidate 真正用的是 `emb_pack`（全字表向量包，`load_current` 会按版本取）；
    不是旧 Step5-b 的 `emb_<key>.npz`（`benches.read.rare_index_missing`，查它会把能跑的机器拒掉，2026-12-03 GM2）。
    只看：CNN 权重在、本机现役规格有对应的已发布包（块缺了 `load_current(download=True)` 会自取）。"""
    from ...clustering.cnn_candidates import DEFAULT_CKPT, shared
    from ...clustering.emb_pack import current_spec, find
    if not shared().available:
        return f"缺 CNN 权重 {DEFAULT_CKPT}（guji model fetch）"
    if find(current_spec()) is None:
        return "本机现役规格没有对应的全字表向量包（emb-*.json）：先 `guji cache pull-rare-index --charset unicode-cjk-ab`，或升到有该包的 cv 版本"
    return None


def missing_deps() -> list[str]:
    """本机缺什么（一条一句人话）；空表＝齐了。"""
    out: list[str] = []
    if not _have("torch"):
        out.append("没装 torch（python -c \"import torch\" 失败）：3c glyph_candidate 会整步失败，下游 char_decide 写不出来")
    gone = [m for m in ("joblib", "sklearn") if not _have(m)]
    if gone:
        out.append(f"没装 {'、'.join(gone)}：shadow_veto 开着时 char_decide 会整页失败（装 `.[shadow]`）")
    if _have("torch"):
        try:
            why = glyph_candidate_missing()
        except Exception as e:                                                       # noqa: BLE001
            why = f"查 CNN 权重／向量索引时出错：{type(e).__name__}: {e}"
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
    print("  装齐：uv pip install -e \".[torch,dev,shadow]\"，再 `guji cache pull-rare-index --charset unicode-cjk-ab`；"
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


def variant_problems(vol_root: Path, final_step: str = "char_decide") -> list[str]:
    """一个变体的一册产物目录有什么问题：某步全页失败；最终步目录在而页空、或根本没产出。空表＝可以往下评。"""
    vol_root = Path(vol_root)
    bad = []
    for sid, d in step_tally(vol_root).items():
        if d["failed"] and not d["ok"]:
            err = f"（首条错误：{str(d['error'])[:120]}）" if d["error"] else ""
            bad.append(f"{sid} 全部 {d['failed']} 页失败{err}")
    if final_step and not any((vol_root / final_step).glob("p*.json")):
        bad.append(f"{final_step} 一页产物都没有（{'目录在而页空' if (vol_root / final_step).is_dir() else '没有该步目录'}）")
    return bad
