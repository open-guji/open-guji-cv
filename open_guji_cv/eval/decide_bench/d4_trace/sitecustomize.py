"""d4 证据来源追踪垫片（CV4，2026-11-28）：只在环境变量 `GUJI_D4_TRACE=<文件>` 时生效，且只在 decide bench 的子进程里
（`eval/benches/decide.py` 把本目录放进 PYTHONPATH）。

作用：不改 `steps/seed_admit_shapes.py`（改了它，所有书的 seed_admit 产物都要判过期重跑），在它被 import 之后包住三个函数，把
「每页每个看图方法的判法结果从哪来」追加成 JSONL 写进 `GUJI_D4_TRACE`：

  {"k":"tally","page":P,"method":"rr_shape","3b":n,"local":n,"alt":n,"why":"mismatch|nopack|nomodel|null"}
  {"k":"why","page":P,"method":"rr_shape","why":"..."}

`tally` 是收尾各遍原有的分流计数（`_log_tally`：读 3b｜本地现算｜备选切法列）；`why` 说明「本地现算」里 3b 为什么没给：
`nopack` 没有 3b 产物、`mismatch` 3b 与书级参数的模型指纹不一致（读口自己会警告）、`nomodel` 3b 产物里没有这个方法的模型指纹
（按模型取的读口，没配或不一致都落这里），其余（`null`）是 3b 配了但这格没触发。汇总见 `eval/decide_bench/d4_evidence.py`。
进程可并行，每条一次 O_APPEND 写入（<4KB，原子）。
"""
import importlib.abc
import importlib.machinery
import json
import os
import sys

_TARGET = "open_guji_cv.steps.seed_admit_shapes"
_FILE = os.environ.get("GUJI_D4_TRACE")


def _w(rec: dict) -> None:
    line = (json.dumps({"pid": os.getpid(), **rec}, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(_FILE, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def patch(m) -> None:
    orig_log = m._log_tally
    why_of: dict = {}

    def _log_tally(ctx, page, method, tally):
        base = method.split("(")[0]
        _w({"k": "tally", "page": page, "method": method, "why": why_of.pop((page, base), None), **tally})
        return orig_log(ctx, page, method, tally)

    def _wrap(fn, by_model: bool):
        def w(ctx, page, method, *a, **kw):
            use_gd = kw.get("use_gd", True)
            if use_gd and m._gd_near(ctx, page, method) is not None:      # 走 4d 快照：原因在 4d 步里记过
                return fn(ctx, page, method, *a, **kw)
            cap, old = [], getattr(ctx, "log", None)
            if old is not None:
                try:
                    ctx.log = lambda s: (cap.append(str(s)), old(s))[1]
                except Exception:        # noqa: BLE001 —— ctx 不让改就拿不到警告文字，原因归「没触发」
                    old = None
            try:
                got = fn(ctx, page, method, *a, **kw)
            finally:
                if old is not None:
                    ctx.log = old
            if not got:
                why = None
                try:
                    pn = ctx.product("glyph_near", page)
                except Exception:        # noqa: BLE001
                    why = "nopack"
                else:
                    if any("不是同一份" in s for s in cap):
                        why = "mismatch"
                    elif by_model and not any(f"{method}=" in x for x in (getattr(pn, "methods_sha", "") or "").split(";")):
                        why = "nomodel"
                if why:
                    why_of[(page, method)] = why
                    _w({"k": "why", "page": page, "method": method, "why": why})
            return got
        return w

    m._log_tally = _log_tally
    m._near_from_3b = _wrap(m._near_from_3b, False)
    m._near_by_model_from_3b = _wrap(m._near_by_model_from_3b, True)


class _Loader(importlib.abc.Loader):
    def __init__(self, inner):
        self._inner = inner

    def create_module(self, spec):
        return self._inner.create_module(spec)

    def exec_module(self, module):
        self._inner.exec_module(module)
        patch(module)


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname != _TARGET:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is not None and spec.loader is not None:
            spec.loader = _Loader(spec.loader)
        return spec


if _FILE:
    sys.meta_path.insert(0, _Finder())
