"""已搬进 guji-manager `tools/zhengli/backfill_pending_reason.py`（2026-12-04，cv 深度清理 B7）；这里只转发，约 12-18 删。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _forward import run  # noqa: E402

if __name__ == "__main__":
    run("backfill_pending_reason")
else:
    raise ImportError("scripts/zhengli/backfill_pending_reason.py 已搬进 guji-manager tools/zhengli/，请从那里导入")
