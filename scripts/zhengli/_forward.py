"""scripts/zhengli/ 已于 2026-12-04 整目录搬进 guji-manager `tools/zhengli/`（cv 深度清理 B7，GM2 接）。

这里只剩转发：同名脚本到 manager 检出里找 `tools/zhengli/<名>.py`，照原参数跑。
过渡两周（约 2026-12-18）后删；删前 GM2 查一遍执行机与各书 NEXT.md／runbook 还有没有写旧路径。
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path


def target(name: str) -> Path:
    try:
        import guji_manager
    except ImportError:
        sys.exit(f"scripts/zhengli/{name}.py 已搬进 guji-manager tools/zhengli/：先装 manager（uv pip install -e ../guji-manager）")
    p = Path(guji_manager.__file__).resolve().parents[1] / "tools" / "zhengli" / f"{name}.py"
    if not p.is_file():
        sys.exit(f"scripts/zhengli/{name}.py 已搬进 guji-manager tools/zhengli/，但没找到 {p}："
                 "manager 要源码检出可编辑安装，且已含 tools/zhengli（拉一下 manager）")
    return p


def run(name: str) -> None:
    p = target(name)
    print(f"⚠ scripts/zhengli/{name}.py 已搬到 guji-manager {p}，请改用新路径（旧路径约 12-18 删）", file=sys.stderr)
    sys.argv[0] = str(p)
    sys.path.insert(0, str(p.parent))
    runpy.run_path(str(p), run_name="__main__")
