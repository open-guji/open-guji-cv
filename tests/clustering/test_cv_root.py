# -*- coding: utf-8 -*-
"""`cv_root()`：环境变量 GUJI_CV_ROOT 指定 cv 仓根（config/、models/、fonts/ 随仓走的数据按它找）；没设走仓内。

模块级常量在 import 时取值，所以「设了环境变量」的断言放子进程里做（新进程才会在 import 前就有该变量）。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from open_guji_cv.cv_root import ENV, cv_root

REPO = Path(__file__).resolve().parents[2]

#: 代表性模块：(模块, 属性, 属性相对仓根的路径；None＝属性本身就是仓根)
CASES = [
    ("open_guji_cv.hanzi.symbols", "TSV", "config/charset/symbols.tsv"),
    ("open_guji_cv.clustering.charset_spec", "REPO_ROOT", None),
    ("open_guji_cv.clustering.confusable", "_CFG", "config"),
    ("open_guji_cv.groups.ids", "_CFG", "config"),
    ("open_guji_cv.core.workspace", "REPO_ROOT", None),
    ("open_guji_cv.core.model_pack", "REPO_ROOT", None),
    ("open_guji_cv.core.corpus_pin", "REPO_ROOT", None),
    ("open_guji_cv.steps.seal_detect", "SEAL_TPL_DIR", "config/seal_templates"),
    ("open_guji_cv.seg.cut_select", "DEFAULT_CKPT", "models/partition_unet_v2/model.pt"),
    ("open_guji_cv.shadow.model", "DEFAULT_MODEL", "models/shadow_admit/shadow_gate_v1.joblib"),
    ("open_guji_cv.clustering.match", "_FONTS_DIR", "fonts/jigmo"),
    ("open_guji_cv.variants", "DEFAULT_VARIANTS_JSON", None),
]

_PROBE = """
import importlib, json, sys
out = {}
for mod, attr, _ in json.loads(sys.argv[1]):
    out[mod + ":" + attr] = str(getattr(importlib.import_module(mod), attr))
print("@@" + json.dumps(out))
"""


def _probe(env_root: Path | None) -> dict[str, str]:
    import os
    env = {k: v for k, v in os.environ.items() if k != ENV}
    if env_root is not None:
        env[ENV] = str(env_root)
    r = subprocess.run([sys.executable, "-c", _PROBE, json.dumps(CASES)], env=env, cwd=str(REPO),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.rsplit("@@", 1)[1])


def test_unset_uses_checkout():
    assert cv_root() == REPO
    got = _probe(None)
    for mod, attr, rel in CASES:
        v = Path(got[f"{mod}:{attr}"])
        if rel is not None:
            assert v == REPO / rel, (mod, attr, v)
        else:
            assert REPO in (v, *v.parents), (mod, attr, v)


def test_env_points_readers_to_that_dir(tmp_path):
    # 有的模块 import 时就读 config（如 groups/registry.json），给临时根软链仓内的 config／models／fonts，
    # 常量仍然落在临时根下（不 resolve），读口读的是该目录
    for d in ("config", "models", "fonts"):
        (tmp_path / d).symlink_to(REPO / d, target_is_directory=True)
    got = _probe(tmp_path)
    for mod, attr, rel in CASES:
        v = Path(got[f"{mod}:{attr}"])
        want = tmp_path / rel if rel is not None else tmp_path
        if rel is not None:
            assert v == want, (mod, attr, v)
        else:
            assert tmp_path in (v, *v.parents), (mod, attr, v)


def test_env_blank_falls_back(monkeypatch):
    monkeypatch.setenv(ENV, "  ")
    assert cv_root() == REPO


def test_function_level_reads_env_each_call(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, str(tmp_path))
    assert cv_root() == tmp_path
    monkeypatch.delenv(ENV)
    assert cv_root() == REPO


def test_symbols_table_read_from_env_dir(tmp_path):
    """config 类读口真的读该目录里的文件（不只是常量变了）。"""
    (tmp_path / "config" / "charset").mkdir(parents=True)
    (tmp_path / "config" / "charset" / "symbols.tsv").write_text("☆\t星标\n", encoding="utf-8")
    import os
    r = subprocess.run(
        [sys.executable, "-c",
         "from open_guji_cv.hanzi.symbols import symbols; print(sorted(symbols().items()))"],
        env={**os.environ, ENV: str(tmp_path)}, cwd=str(REPO), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "('☆', '星标')" in r.stdout and "○" not in r.stdout
