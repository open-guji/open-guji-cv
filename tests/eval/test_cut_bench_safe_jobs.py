"""cut_bench.run 的进程数封顶：按核数、上限 4、可用内存取小，可用环境变量强指定。"""
from open_guji_cv.eval import cut_bench as CB


def test_safe_jobs_cap_and_override(monkeypatch):
    monkeypatch.delenv("GUJI_CUTBENCH_JOBS", raising=False)
    monkeypatch.setattr(CB.os, "cpu_count", lambda: 64)
    assert 1 <= CB._safe_jobs() <= 4
    monkeypatch.setattr(CB.os, "cpu_count", lambda: 2)
    assert CB._safe_jobs() <= 2
    monkeypatch.setenv("GUJI_CUTBENCH_JOBS", "7")
    assert CB._safe_jobs() == 7
