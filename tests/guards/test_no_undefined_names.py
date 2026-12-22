# -*- coding: utf-8 -*-
"""守卫：包里没有未定义的名字（ruff F821）。

起因（2026-12-22）：把一笔提交单独摘进修复批（`decision_rows` 用了 `logging`，`import logging` 在另一笔提交里）→ 一调就 NameError，
所有读决定表的步都失败，而 dev 上因为两笔都在没人发现。摘提交会拆开「用」与「导入」，这个检查在摘完的树上跑就能抓到。
没装 ruff（`[dev]` 才带）就跳过。
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_package_has_no_undefined_names():
    cmd = [shutil.which("ruff")] if shutil.which("ruff") else [sys.executable, "-m", "ruff"]
    try:
        r = subprocess.run(cmd + ["check", "--select", "F821", "--no-cache", "--output-format", "concise", str(ROOT / "open_guji_cv")],
                           capture_output=True, text=True, timeout=300)
    except FileNotFoundError:
        pytest.skip("没装 ruff")
    if r.returncode != 0 and "No module named ruff" in (r.stderr or ""):
        pytest.skip("没装 ruff")
    assert r.returncode == 0, "有未定义的名字（多半是摘提交漏了 import）：\n" + r.stdout[-3000:]
