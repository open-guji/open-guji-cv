"""cv 仓根的唯一出处（2026-11-30，CV0 定）。

config/、models/、fonts/ 这类**随仓走的数据**都按「仓根」往下找。过去各处各写一遍
`Path(__file__).resolve().parents[N]`；cv 以 pip 包装在服务器上时，`__file__` 在 site-packages 里，
上两级根本没有 config/，于是缺配置。

规则：环境变量 `GUJI_CV_ROOT`（指向含 config/、models/、fonts/ 的目录）优先；没设就用源码检出所在的仓根
（`open_guji_cv/` 的上一级），与旧写法逐值相同。

注意：模块级常量（如 `_CFG = cv_root() / "config"`）在 import 时取值，环境变量要在进程启动前设；
函数里现取的（`cv_root()` 写在函数体内）每次调用都读环境变量。
"""
from __future__ import annotations

import os
from pathlib import Path

ENV = "GUJI_CV_ROOT"

#: 源码检出时的仓根（没设环境变量时的缺省）
_DEFAULT = Path(__file__).resolve().parent.parent


def cv_root() -> Path:
    """cv 仓根：`$GUJI_CV_ROOT`，没设（或为空）时是源码所在的仓根。"""
    env = os.environ.get(ENV, "").strip()
    return Path(env) if env else _DEFAULT
