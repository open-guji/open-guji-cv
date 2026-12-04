"""旧路径：人裁写锁已于 2026-12-04 挪到 `core/feedback_lock.py`（cv 深度清理，消 `gold.store -> feedback.lock` 向上依赖）。

只为外部调用方（guji-manager `_cv` 名字表、manager `tools/zhengli`、散脚本）留这层转发；cv 内部新代码一律 import `core.feedback_lock`；`feedback/events.py` 仍从这里取（它进 decide_gate 指纹，不为改 import 动它）。
"""
from ..core.feedback_lock import book_feedback_lock, feedback_write_lock, write_lock_path  # noqa: F401
