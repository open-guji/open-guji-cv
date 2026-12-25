"""发版资源包（scripts/build_release_assets.py）必须带全代码按 `cv_root()/config/…` 读的数据文件。
wheel 只有代码；config/ 靠资源包。缺了会悄悄变成空表（异体拦、登记表读不到＝拦截等于没开）。12-25 GM2 提醒 manager 同类漏打包，这里给 cv 加测试。"""
import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _build_mod():
    spec = importlib.util.spec_from_file_location("build_release_assets", ROOT / "scripts" / "build_release_assets.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# 代码按缺省路径读、缺了会出错或悄悄变空的数据文件（新增读口就加到这里；pair_clf_passlist.tsv 等「按参数点名、缺了拒跑」的清单文件不在此列，提交进仓后再加）
REQUIRED = (
    "config/near_groups/v2.json",
    "config/near_groups/wenyi.json",
    "config/dicts/variants.pairkind.tsv",
    "config/variants/never_group.json",
    "config/variants/form_freq.tsv",
    "config/corpus-registry.json",
    "config/near_groups/shape_pairs.json",
)


def _in_git() -> bool:
    return subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True).returncode == 0


@pytest.mark.skipif(not _in_git(), reason="要在 git 检出里跑（资源包按 git ls-files 打）")
def test_release_data_files_include_required_config():
    files = set(_build_mod().data_files())
    missing = [f for f in REQUIRED if f not in files]
    assert not missing, f"资源包缺这些必需数据文件（没提交进 git，或被 SKIP_PREFIXES 挡了）：{missing}"


def test_required_files_exist_in_checkout():
    assert [f for f in REQUIRED if not (ROOT / f).exists()] == []


def test_missing_config_dir_is_loud_not_silent(tmp_path, monkeypatch):
    """装了 wheel 没装资源包＝连 config/ 目录都没有：读字对表要报错，不能悄悄当空表。"""
    from open_guji_cv import pair_kind
    monkeypatch.setenv("GUJI_CV_ROOT", str(tmp_path))
    pair_kind._load.cache_clear()
    try:
        with pytest.raises(FileNotFoundError):
            pair_kind._load(str(tmp_path / "config" / "dicts" / "variants.pairkind.tsv"))
        (tmp_path / "config").mkdir()
        assert pair_kind._load(str(tmp_path / "config" / "dicts" / "variants.pairkind.tsv")) == {}   # 有 config/ 只是没这张表：照旧当空（测试用）
    finally:
        pair_kind._load.cache_clear()
