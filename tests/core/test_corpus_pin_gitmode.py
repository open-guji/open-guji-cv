"""git 模式书仓（workspace.yaml 顶格 storage: git，没有 .central.json）：语料清单在 config/corpus-pack/，
底库借 corpus-base 的只读副本（2027-01-01 #33249 陈书 03、#33244 宋書 15 找不到 corpus-pack/v2/manifest.json）。"""
from __future__ import annotations

import json
from pathlib import Path

from open_guji_cv.core import corpus_pin as cp
from open_guji_cv.core import workspace as W


def _repo(tmp_path: Path, git: bool = True) -> Path:
    ws = tmp_path / "repo"
    (ws / "config" / "corpus-pack" / "v1").mkdir(parents=True)
    (ws / "config" / "corpus-pack" / "v1" / "manifest.json").write_text(json.dumps({"items": [], "base": 1}))
    (ws / "workspace.yaml").write_text("id: 988g65z4zr\n" + ("storage: git\n" if git else ""))
    return ws


def test_git_marker_reads_id_and_branch(tmp_path, monkeypatch):
    monkeypatch.delenv("GUJI_DATA_BRANCH", raising=False)
    ws = _repo(tmp_path)
    m = W.git_marker(ws)
    assert m and m["ws"] == "988g65z4zr" and m["branch"] == "main"
    monkeypatch.setenv("GUJI_DATA_BRANCH", "exp/x")
    assert W.git_marker(ws)["branch"] == "exp/x"
    assert W.central_marker(ws) is None          # 数据根仍不是数据目录


def test_not_git_mode_has_no_git_marker(tmp_path):
    ws = _repo(tmp_path, git=False)
    assert W.git_marker(ws) is None
    assert W.borrow_marker(ws) is None


def test_pack_root_in_git_repo_is_config_corpus_pack(tmp_path):
    ws = _repo(tmp_path)
    assert cp.pack_root(ws) == ws / "config" / "corpus-pack"
    assert cp.manifest_path(ws, 1).is_file()


def test_pack_root_old_layout_unchanged(tmp_path):
    ws = _repo(tmp_path, git=False)
    assert cp.pack_root(ws) == ws / "corpus-pack"


def test_base_root_git_mode_borrows_corpus_base(tmp_path, monkeypatch):
    monkeypatch.setenv("GUJI_DATA_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GUJI_DATA_BRANCH", raising=False)
    ws = _repo(tmp_path)
    assert cp.base_root(ws) == W.borrowed_root(cp.BASE_WS, "main") / cp.BASE_DIR
    assert cp.base_root(_repo(tmp_path / "x", git=False)) is None


def test_git_fallback_marker_is_ignored_by_new_cv(tmp_path):
    """rerun_prep.sh 给旧 cv 放的 .central.json（带 git_fallback）：新 cv 不当作迁到中心库，数据根仍是书仓。"""
    ws = _repo(tmp_path)
    (ws / ".central.json").write_text(json.dumps({"ws": "988g65z4zr", "branch": "main", "git_fallback": True}))
    assert W.central_marker(ws) is None
    assert W.data_root(ws) == ws
    assert W.git_marker(ws) is not None
    (ws / ".central.json").write_text(json.dumps({"ws": "988g65z4zr", "branch": "main"}))   # 真的迁过的标记照旧认
    assert W.central_marker(ws) is not None
