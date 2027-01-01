"""rerun_prep.sh 的 locate_book_yaml：git 模式的书册 yaml 在书仓里，不能去旧数据目录找（2027-01-01 #33248 陈书 03 册以 2 退出）。

从脚本里抽出 `# >>> locate_book_yaml` 到 `# <<< locate_book_yaml` 那段，在临时目录上用 bash 跑。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "rerun_prep.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="要 bash")


def _func() -> str:
    m = re.search(r"^# >>> locate_book_yaml.*?^# <<< locate_book_yaml$", SCRIPT.read_text(encoding="utf-8"), re.S | re.M)
    assert m, "rerun_prep.sh 里找不到 locate_book_yaml 段"
    return m.group(0)


def _run(ws: Path, home: Path, vol: str = "03") -> subprocess.CompletedProcess:
    env = {**os.environ, "GUJI_DATA_HOME": str(home)}
    env.pop("GUJI_DATA_BRANCH", None)
    code = ("set -euo pipefail\n" + _func() +
            '\nlocate_book_yaml "$1" "$2" && echo "GITMODE=$GITMODE WSID=$WSID Y=$Y"')
    return subprocess.run(["bash", "-c", code, "x", str(ws), vol], capture_output=True, text=True, env=env)


def test_git_mode_finds_yaml_in_repo_not_old_data_dir(tmp_path):
    ws = tmp_path / "ws"
    (ws / "books").mkdir(parents=True)
    (ws / "workspace.yaml").write_text("id: 988g65z4zr\nstorage: git   # 书仓为真源\n")
    (ws / "books" / "03.yaml").write_text("id: '03'\n")
    home = tmp_path / "home"
    (home / "main" / "someotherbook" / "books").mkdir(parents=True)            # 旧数据目录里别的书的同名册：不能被拿来用
    (home / "main" / "someotherbook" / "books" / "03.yaml").write_text("id: 'WRONG'\n")
    r = _run(ws, home)
    assert r.returncode == 0, r.stderr
    assert f"GITMODE=1 WSID=988g65z4zr Y={ws}/books/03.yaml" in r.stdout


def test_git_mode_missing_yaml_prints_reason_and_fails(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "workspace.yaml").write_text("id: 988g65z4zr\nstorage: git\n")
    r = _run(ws, tmp_path / "home")
    assert r.returncode == 1 and "找不到册 03 的册 yaml" in r.stderr and "git 模式" in r.stderr


def test_central_mode_unchanged_and_missing_prints_reason(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "workspace.yaml").write_text("id: 988gxxxxxx\n")
    (ws / ".central.json").write_text('{"ws": "988gxxxxxx", "branch": "main"}')
    home = tmp_path / "home"
    (home / "main" / "988gxxxxxx" / "books").mkdir(parents=True)
    (home / "main" / "988gxxxxxx" / "books" / "03.yaml").write_text("id: '03'\n")
    r = _run(ws, home)
    assert r.returncode == 0 and f"GITMODE=0 WSID=988gxxxxxx Y={home}/main/988gxxxxxx/books/03.yaml" in r.stdout
    (home / "main" / "988gxxxxxx" / "books" / "03.yaml").unlink()
    r = _run(ws, home)
    assert r.returncode == 1 and "找不到册 03 的册 yaml" in r.stderr                 # 不再静默退出 2
