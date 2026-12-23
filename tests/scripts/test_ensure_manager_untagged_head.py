"""ensure_manager 在 set -e 下遇到「种子仓 HEAD 不在 tag 上」「仓里没有任何 tag」不能退出（2026-12-22 manager v0.8.73 合 main 到打 tag 之间）。"""
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ensure_manager.sh"


def _git(d, *a):
    subprocess.run(["git", "-C", str(d), "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True, capture_output=True)


def _run(tmp_path, tag: bool, head_on_tag: bool):
    d = tmp_path / "seed"
    d.mkdir()
    _git(d, "init", "-q")
    (d / "pyproject.toml").write_text('version = "0.0.1"\n')
    _git(d, "add", "-A")
    _git(d, "commit", "-qm", "a")
    if tag:
        _git(d, "tag", "-a", "v0.0.1", "-m", "x")
    if not head_on_tag:
        (d / "x").write_text("1")
        _git(d, "add", "-A")
        _git(d, "commit", "-qm", "b")           # HEAD 在 tag 之后、没有 tag
    py = tmp_path / "py"
    py.write_text("#!/bin/sh\nexit 0\n")
    py.chmod(0o755)
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(tmp_path), "GUJI_MANAGER_DIR": str(d),
           "GUJI_MANAGER_PY": str(py), "GUJI_JOBS_HOME": str(tmp_path / "jobs")}
    return subprocess.run(["bash", "-c", f"set -euo pipefail; . {SCRIPT}; ensure_manager; echo DONE"],
                          capture_output=True, text=True, env=env)


def test_head_not_on_tag_does_not_exit(tmp_path):
    r = _run(tmp_path, tag=True, head_on_tag=False)
    assert r.returncode == 0 and "DONE" in r.stdout, r.stderr


def test_no_tags_does_not_exit(tmp_path):
    r = _run(tmp_path, tag=False, head_on_tag=False)
    assert r.returncode == 0 and "DONE" in r.stdout, r.stderr
