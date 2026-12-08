# -*- coding: utf-8 -*-
"""页级并行登记（`core/parallel.py`）与并行时的缓存戳（2026-10-20）。

- 登记在 Step 模块之外，改登记不动任何 Step 的代码指纹；
- 进程数按可用内存压；
- 几个进程同时给同一种类的不同页记戳：不丢戳、不因共用临时文件名而失败。"""

from __future__ import annotations

import multiprocessing as mp

import numpy as np
import pytest

import open_guji_cv.steps  # noqa: F401  —— 注册全部 Step
from open_guji_cv.core import parallel
from open_guji_cv.core.engine import _longest_first
from open_guji_cv.core.step import STEPS
from open_guji_cv.products.cache import ImageCache
from open_guji_cv.products.manifest import ManifestEntry


def test_audited_steps_exist_and_count_as_safe():
    for sid in parallel.AUDITED:
        assert sid in STEPS, sid
        assert parallel.is_parallel_safe(STEPS[sid])
    assert parallel.is_parallel_safe(STEPS["border_detect"])     # 标在 Step 上的照旧认
    assert not parallel.is_parallel_safe(STEPS["page_survey"])       # 没登记的一律串行


def test_serial_when_switch_falls_back_to_serial():
    """context_decide 开了在线大模型（写盘上缓存、按次限流）就退回串行；缺省关时可并行。"""
    from open_guji_cv.steps.context_decide import ContextDecideParams
    step = STEPS["context_decide"]
    off = ContextDecideParams()
    assert parallel.is_parallel_safe(step, off)
    assert not parallel.is_parallel_safe(step, off.model_copy(update={"enable_online_llm": True}))
    assert parallel.is_parallel_safe(step)                            # 不给参数：只看登记


def test_registry_is_not_a_code_dep():
    """登记表要是进了某步的 code_deps，改登记就会让那一步各书产物整体过期——正是放在这里要躲开的。"""
    for sid, st in STEPS.items():
        mods = {type(st).__module__, *st.spec.code_deps}
        assert "open_guji_cv.core.parallel" not in mods, sid
        assert "open_guji_cv.core.engine" not in mods, sid


def test_effective_jobs_caps_by_memory(monkeypatch):
    step = STEPS["glyph_match"]
    gb = parallel.AUDITED["glyph_match"].mem_gb
    monkeypatch.setattr(parallel.os, "cpu_count", lambda: 8)
    monkeypatch.setattr(parallel, "available_memory_gb", lambda: gb * 3.5)
    n, why = parallel.effective_jobs(step, 8)
    assert n == 2 and "内存" in why                  # 3 份装得下，留 1 份给主进程
    monkeypatch.setattr(parallel, "available_memory_gb", lambda: None)
    assert parallel.effective_jobs(step, 8) == (8, None)
    assert parallel.effective_jobs(step, 1) == (1, None)
    monkeypatch.setattr(parallel, "available_memory_gb", lambda: 0.1)
    assert parallel.effective_jobs(step, 8)[0] == 1


def test_effective_jobs_mem_env_override(monkeypatch):
    step = STEPS["row_segment"]
    monkeypatch.setattr(parallel.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(parallel, "available_memory_gb", lambda: 10.0)
    assert parallel.AUDITED["row_segment"].mem_gb == 1.5
    assert parallel.effective_jobs(step, 4)[0] == 4          # 10//1.5-1=5 → 受核数 4
    monkeypatch.setenv("GUJI_PARALLEL_MEM_GB_ROW_SEGMENT", "4")
    assert parallel.effective_jobs(step, 4)[0] == 1          # 大页书调回 4 GB：10//4-1
    monkeypatch.setenv("GUJI_PARALLEL_MEM_GB_ROW_SEGMENT", "abc")
    assert parallel.effective_jobs(step, 4)[0] == 4


def test_effective_jobs_book_param_wins(monkeypatch):
    step = STEPS["row_segment"]

    class P:
        mem_gb = 4.0

    monkeypatch.setattr(parallel.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(parallel, "available_memory_gb", lambda: 10.0)
    monkeypatch.setenv("GUJI_PARALLEL_MEM_GB_ROW_SEGMENT", "0.5")
    assert parallel.effective_jobs(step, 4, P())[0] == 1     # 书层 4 GB 压过环境变量 0.5
    P.mem_gb = None
    assert parallel.effective_jobs(step, 4, P())[0] == 4     # 没写书层 → 环境变量
    monkeypatch.delenv("GUJI_PARALLEL_MEM_GB_ROW_SEGMENT")
    assert parallel.effective_jobs(step, 4, P())[0] == 4     # 缺省 1.5


def test_row_segment_mem_gb_not_in_fingerprint():
    from open_guji_cv.core.engine import params_hash
    spec = STEPS["row_segment"].spec
    a, b = spec.params(), spec.params()
    object.__setattr__(b, "mem_gb", 4.0)
    assert params_hash(a, spec.soft_params, spec.path_params) == params_hash(b, spec.soft_params, spec.path_params)


def test_worker_threads_split_cores(monkeypatch):
    monkeypatch.setattr(parallel.os, "cpu_count", lambda: 8)
    assert parallel.worker_threads(4) == 2
    assert parallel.worker_threads(16) == 1


def test_longest_first_orders_by_last_elapsed(tmp_path):
    from open_guji_cv.products.store import ProductStore
    m = ProductStore(tmp_path).manifest("b", "s")
    for pg, el in ((1, 2.0), (2, 30.0), (3, 5.0)):
        m.put(ManifestEntry(key=f"p{pg:04d}", fingerprint="x", elapsed=el))
    assert _longest_first([1, 2, 3, 4], m) == [4, 2, 3, 1]     # 没记过耗时的当最难


def _stamp_many(root, pages):
    c = ImageCache(root)
    img = np.zeros((4, 4), np.uint8)
    for pg in pages:
        c.put("b", "char_patch", f"p{pg:04d}_c01_s01", img, stamp=f"sha{pg}")


@pytest.mark.skipif("fork" not in mp.get_all_start_methods(), reason="要 fork")
def test_concurrent_stamps_not_lost(tmp_path):
    ctx = mp.get_context("fork")
    procs = [ctx.Process(target=_stamp_many, args=(tmp_path, range(i, 200, 4))) for i in range(4)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
        assert p.exitcode == 0
    c = ImageCache(tmp_path)
    got = c._read_stamps("b", "char_patch")
    assert got == {f"p{pg:04d}": f"sha{pg}" for pg in range(200)}
    # 锁文件、戳文件不算缓存图：整种类清空不删锁、LRU 不淘汰它们
    assert c.usage()[1] == 200
    c.invalidate("b", "char_patch")
    assert (tmp_path / "b" / "char_patch" / ".stamps.lock").exists()


def test_set_blas_threads_reaches_bundled_openblas():
    """fork 出的 worker 里设环境变量不生效，必须能调到轮子自带 OpenBLAS 的运行期接口。"""
    n = parallel.set_blas_threads(1)
    try:
        if n == 0:
            pytest.skip("这台机器的 numpy 不带 OpenBLAS（如 MKL 版）")
        assert n >= 1
    finally:
        parallel.set_blas_threads(parallel.os.cpu_count() or 1)


def test_available_memory_respects_cgroup_limit(tmp_path, monkeypatch):
    """云容器：/proc/meminfo 报整机，进程按 cgroup 上限被杀；可用内存取两者小的，页缓存不算占用。"""
    G = 1 << 30
    cg = tmp_path / "sys/fs/cgroup/memory/box"
    cg.mkdir(parents=True)
    (tmp_path / "proc/self").mkdir(parents=True)
    (tmp_path / "proc/self/cgroup").write_text("4:memory:/box\n0::/\n", encoding="ascii")
    (cg / "memory.limit_in_bytes").write_text(str(14 * G), encoding="ascii")
    (cg / "memory.usage_in_bytes").write_text(str(6 * G), encoding="ascii")
    (cg / "memory.stat").write_text(f"cache {4 * G}\ntotal_cache {4 * G}\n", encoding="ascii")
    assert parallel._cgroup_headroom_gb(str(tmp_path)) == 12.0
    (cg / "memory.limit_in_bytes").write_text(str(1 << 62), encoding="ascii")        # v1 不限
    assert parallel._cgroup_headroom_gb(str(tmp_path)) is None
    v2 = tmp_path / "v2"
    (v2 / "sys/fs/cgroup").mkdir(parents=True)
    (v2 / "proc/self").mkdir(parents=True)
    (v2 / "proc/self/cgroup").write_text("0::/\n", encoding="ascii")
    (v2 / "sys/fs/cgroup/memory.max").write_text(str(8 * G), encoding="ascii")
    (v2 / "sys/fs/cgroup/memory.current").write_text(str(3 * G), encoding="ascii")
    (v2 / "sys/fs/cgroup/memory.stat").write_text(f"anon {2 * G}\nfile {1 * G}\n", encoding="ascii")
    assert parallel._cgroup_headroom_gb(str(v2)) == 6.0
    (v2 / "sys/fs/cgroup/memory.max").write_text("max", encoding="ascii")
    assert parallel._cgroup_headroom_gb(str(v2)) is None
    if parallel.os.name != "nt":                                                   # Windows 走 GlobalMemoryStatusEx
        monkeypatch.setattr(parallel, "_cgroup_headroom_gb", lambda: 2.0)
        assert parallel.available_memory_gb() <= 2.0
