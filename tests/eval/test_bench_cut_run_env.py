"""切字 bench 的子进程环境把图片缓存钉在冻结工作区里（CV0 12-14：执行机设了共用 GUJI_CACHE_DIR，
cut-lattice-cover 读 pred/ws/cache/<册>/column_image 全找不到）。"""
from pathlib import Path

from open_guji_cv.eval.benches.cut import run_env


def test_run_env_pins_cache_dir_into_pred_ws(monkeypatch, tmp_path):
    monkeypatch.setenv("GUJI_CACHE_DIR", "/somewhere/shared-jobs-cache")
    env = run_env(tmp_path / "pred")
    assert Path(env["GUJI_CACHE_DIR"]) == tmp_path / "pred" / "ws" / "cache"
    assert Path(env["GUJI_WORKSPACE"]) == tmp_path / "pred" / "ws"
