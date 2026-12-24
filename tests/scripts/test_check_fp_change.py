"""scripts/check_fp_change.py 的纯函数部分（比指纹、书面放行口径）；起 worktree 算真指纹的部分由 CI 工作流自己跑。"""
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[2] / "scripts" / "check_fp_change.py"
_spec = importlib.util.spec_from_file_location("check_fp_change", _p)
FC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(FC)


def test_diff_lists_changed_added_removed():
    base = {"a": "1", "b": "2", "c": "3"}
    head = {"a": "1", "b": "9", "d": "4"}
    assert FC.diff(base, head) == [("b", "2", "9"), ("d", None, "4"), ("c", "3", None)]
    assert FC.diff(base, dict(base)) == []


def test_allow_needs_explicit_note():
    assert FC.ALLOW.search("殿本 patch 线：v0.7.97＋…\n指纹变更：seed_admit 起过期，随统一重跑")
    assert FC.ALLOW.search("随 #1813 统一重跑，不与旧产物混批")
    assert not FC.ALLOW.search("殿本 patch 线：v0.7.97＋裁定键三件＋#1838 ruling_anchor_loose")
    assert not FC.ALLOW.search("PATCH（缺省关，产物逐字节不变，code_equiv 登记）")


def test_diff_profiles_lists_only_changed_profiles_per_step():
    base = {"default": {"a": "1", "b": "2"}, "wenben": {"a": "1", "b": "2"}, "free": {"a": "1", "b": "2"}}
    head = {"default": {"a": "1", "b": "2"}, "wenben": {"a": "1", "b": "9"}, "free": {"a": "1", "b": "2"}}
    assert FC.diff_profiles(base, head) == {"b": {"wenben": ("2", "9")}}      # 旧口径（default）看不到的变化也要报
    assert FC.diff_profiles(base, base) == {}


def test_diff_profiles_skips_profile_missing_on_one_side():
    base = {"default": {"a": "1"}}
    head = {"default": {"a": "2"}, "wenben": {"a": "5"}}
    assert FC.diff_profiles(base, head) == {"a": {"default": ("1", "2")}}


def test_profiles_cover_wenben_overlay_and_it_changes_row_segment_hash():
    """wenben 代表册的 row_segment 指纹必须不同于不带 book 的（覆盖进了指纹）——这是 12-22 旧口径漏报 12afaff6 的根源。"""
    import os
    import tempfile
    from types import SimpleNamespace
    os.environ.setdefault("GUJI_WORKSPACE", tempfile.mkdtemp(prefix="fpws-"))
    import open_guji_cv.steps  # noqa: F401
    from open_guji_cv.core.engine import code_hash
    from open_guji_cv.core.step import STEPS
    st = STEPS["row_segment"]
    wen = SimpleNamespace(**{"id": "t", "seg_set": None, "seg_impl": None, "pipeline": None, **FC.PROFILES["wenben"]})
    keb = SimpleNamespace(**{"id": "t", "seg_set": None, "seg_impl": None, "pipeline": None, **FC.PROFILES["keben"]})
    assert code_hash(st, wen) != code_hash(st)
    assert code_hash(st, keb) == code_hash(st)
