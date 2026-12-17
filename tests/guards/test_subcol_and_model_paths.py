# -*- coding: utf-8 -*-
"""守卫（CV3，2026-12-17 复盘）：① 格位子列只走 utils/cellkey 口径；② cv config/ 里引用的 models/ 文件都在模型表。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "open_guji_cv"

# 单字母子列旧写法（嵌套小注 ba／bb 会被拆坏）；rstrip("ab") 是集合剥离、结果对，不在此列。
_BAD = [
    re.compile(r"\[ab\]\?"),
    re.compile(r"\[-1\]\s+in\s+[\"']ab[\"']"),
    re.compile(r"fullmatch\([^)]*\\d\+\(\[ab\]\)"),
]
# 现存的、人工核过不影响嵌套小注的位置（新增别往这里加，改走 utils.cellkey）
_ALLOW: set[str] = set()


def test_no_single_letter_subcolumn_patterns():
    hits = []
    for f in PKG.rglob("*.py"):
        rel = f.relative_to(ROOT).as_posix()
        if rel.endswith("utils/cellkey.py") or rel in _ALLOW:
            continue
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if line.lstrip().startswith("#") or "SUB_RE" in line:
                continue
            if any(p.search(line) for p in _BAD):
                hits.append(f"{rel}:{i}: {line.strip()[:100]}")
    assert not hits, "子列口径请用 utils/cellkey（split_slot／SUB_RE）：\n" + "\n".join(hits)


def test_config_model_paths_registered():
    reg = (ROOT / "config" / "model-registry.json").read_text(encoding="utf-8")
    globs = [p.rstrip("*") for p in re.findall(r'"path":\s*"([^"]+\*)"', reg)]
    miss = []
    for f in (ROOT / "config").rglob("*"):
        if f.is_file() and f.suffix in (".json", ".yaml", ".yml") and f.name != "model-registry.json":
            for m in set(re.findall(r"models/[A-Za-z0-9_\-./]+\.(?:pt|json|pkl|joblib|onnx|safetensors|bin)",
                                    f.read_text(encoding="utf-8", errors="ignore"))):
                if m not in reg and not any(m.startswith(g) for g in globs):
                    miss.append(f"{f.relative_to(ROOT).as_posix()}: {m}")
    assert not miss, "config 引用的模型没登记 config/model-registry.json（组配置挂新模型前先发版）：\n" + "\n".join(miss)
