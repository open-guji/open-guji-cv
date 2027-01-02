# -*- coding: utf-8 -*-
"""书仓可选覆写钩子（零开关）：`<workspace_root>/admit_override.py`。

为什么这样做（2026-12-30 用户定）：
- 不在 `open-guji-cv` 的 `SeedAdmitParams` 里堆大量书级小开关；
- 书特有的双证一致／字典类自动放行规则直接放在对应书仓根目录的 `admit_override.py` 里，
  随书仓版本管理、按书覆盖、互不影响。

安全边界（由本模块硬执行，书仓脚本绕不开）：
1. 书仓无 `admit_override.py` → 立即返回 0，零开销、零行为变更；
2. 仅向 `apply(ctx, page, candidates, info)` 暴露**仍待审（admit=False）且非锁定**的格的只读字典；
   已放行、人裁（human/vis_ruling）、人裁绑丢（human_unbound）、AI 否决（ai_veto）、
   撤库（evict_review）、人跳过（human_skip）、表格格（table_hold）、开集（open_set）一律永不传入、永不覆盖；
3. 脚本仅返回 `{cell_id: {"char": 单字, "rule": 规则名, "note": 可选说明}}` 字典，不直接改 `rec`；
   本模块校验单字有效且非占位符后才写入 `admit=True`、`channel="book_override"`、
   `provenance="book_override"`，并在 `evidence["book_override"]` 记录脚本 `sha256[:12]` 以备审计追溯。
"""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from types import ModuleType

from ..core.admit_override_token import OVERRIDE_FILENAME, override_fingerprint  # noqa: F401 —— 指纹键在 core，引擎也用

LOCKED_CHANNELS = frozenset({"human", "vis_ruling", "ai_veto", "human_skip", "table_hold", "open_set"})
#: AI 否决在产物里记的是 `ai_not_a_char`（`seed_admit_lanes._ai_veto_pass`），开集记在 `evidence.guard`（`decide.open_set_pass`）
LOCKED_DOUBTS = frozenset({"human_unbound", "table_hold", "ai_veto", "ai_not_a_char", "human_skip", "evict_review"})
LOCKED_EV_KEYS = ("table_hold", "human_unbound", "vis_ruling", "ai_veto", "ai_not_a_char", "human_skip", "evict_review")
PLACEHOLDERS = frozenset({"", "□", "〓", "?", "？", "\ufffd"})

_CACHE: dict[tuple[str, int, int], tuple[str, ModuleType]] = {}


def _load_override(path: Path) -> tuple[str, ModuleType] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    raw = path.read_bytes()
    sha12 = hashlib.sha256(raw).hexdigest()[:12]
    spec = importlib.util.spec_from_file_location(f"guji_book_override_{sha12}", str(path))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, "apply", None)):
        return None
    _CACHE[key] = (sha12, mod)
    return sha12, mod


def _is_locked(rec, *, evict_rv, human_skip, ai_veto, os_claims) -> bool:
    if getattr(rec, "admit", False) or getattr(rec, "excluded", False):
        return True
    cid = rec.id
    if (evict_rv and cid in evict_rv) or (human_skip and cid in human_skip) or (ai_veto and cid in ai_veto) or (os_claims and cid in os_claims):
        return True
    if getattr(rec, "channel", None) in (LOCKED_CHANNELS | {"excluded"}):
        return True
    doubts = set(getattr(rec, "doubts", None) or ())
    if doubts & LOCKED_DOUBTS:
        return True
    ev = getattr(rec, "evidence", None) or {}
    if ev.get("guard") == "open_set" or any(ev.get(k) for k in LOCKED_EV_KEYS):
        return True
    return False


def _opt_dump(ctx, kind: str, page: int) -> dict | None:
    """可选上游产物 → dict；缺了给 None（如没开 `glyph_ocr` 的书）。"""
    if ctx is None or not hasattr(ctx, "product"):
        return None
    from .decide import _opt
    pr = _opt(ctx, kind, page)
    if pr is None:
        return None
    return pr.model_dump(mode="json") if hasattr(pr, "model_dump") else (pr if isinstance(pr, dict) else None)


def _align_map(ctx, page: int, alt_cols=None) -> dict[str, tuple[str, str]]:
    from .char_decide_reasons import _align_for_seed
    ar = _opt_dump(ctx, "align_ref", page) or {}
    ar = (_align_for_seed(alt_cols, ar) if alt_cols else ar) or {}
    out: dict[str, tuple[str, str]] = {}
    for c in ar.get("chars") or []:
        if c.get("align_char"):
            out[c["id"]] = (str(c["align_char"]), str(c.get("align_op") or ""))
    for c in ar.get("coord") or []:
        if c.get("ref_char") and c["id"] not in out:
            out[c["id"]] = (str(c["ref_char"]), "coord")
    return out


def _gm_map(ctx, page: int, alt_cols=None) -> dict[str, dict]:
    from .char_decide_reasons import _gm_for_seed
    gm = _gm_for_seed(alt_cols, _opt_dump(ctx, "glyph_match", page)) or {}
    out: dict[str, dict] = {}
    for col in gm.get("columns") or []:
        for ch in col.get("chars") or []:
            out[ch["id"]] = ch
    return out


def _ocr_map(ctx, page: int) -> dict[str, list]:
    go = _opt_dump(ctx, "glyph_ocr", page) or {}
    out: dict[str, list] = {}
    for col in go.get("columns") or []:
        for ch in col.get("chars") or []:
            cs = ch.get("cands") or []
            if cs:
                out[ch["id"]] = [[str(x[0]), float(x[1])] for x in cs[:5] if x and len(x) >= 2]
    return out


def _hint_map(ctx, page: int) -> dict[str, str]:
    ar = _opt_dump(ctx, "align_ref", page) or {}
    return dict(ar.get("ref_hint") or {})


def _box_map(ctx, page: int, alt_cols=None) -> dict[str, list[int]]:
    """{格 id: [x, y, w, h]}：`char_index` 的 `bbox_page`（原图坐标、右上原点的 x0,y0,x1,y1）换成左角加宽高。"""
    from .char_decide_reasons import _gm_for_seed
    ci = _gm_for_seed(alt_cols, _opt_dump(ctx, "char_index", page)) or {}
    out: dict[str, list[int]] = {}
    for col in ci.get("columns") or []:
        for ch in col.get("chars") or []:
            bx = ch.get("bbox_page")
            if bx and len(bx) == 4:
                x0, y0, x1, y1 = (float(v) for v in bx)
                out[ch["id"]] = [round(x0), round(y0), round(x1 - x0), round(y1 - y0)]
    return out


def apply_book_override(
    ctx,
    page: int,
    out: list,
    *,
    amap: dict | None = None,
    mmap: dict | None = None,
    alt_cols=None,
    mmap_raw: dict | None = None,
    evict_rv: dict | None = None,
    human_skip: dict | None = None,
    ai_veto: dict | None = None,
    os_claims: dict | None = None,
    override_path: Path | None = None,
    ocr_by_id: dict[str, list] | None = None,
    hint_by_id: dict[str, str] | None = None,
    box_by_id: dict[str, list[int]] | None = None,
) -> int:
    """若书仓存在 `admit_override.py`，调用其 `apply(...)` 并把校验通过的待审格升为放行。→ 升级格数。"""
    if override_path is None:
        from ..core.workspace import workspace_root
        ws = workspace_root()
        if not ws:
            return 0
        override_path = Path(ws) / OVERRIDE_FILENAME
    loaded = _load_override(override_path)
    if loaded is None:
        return 0
    sha12, mod = loaded

    if amap is None:
        amap = _align_map(ctx, page, alt_cols)
    if mmap is None:
        mmap = _gm_map(ctx, page, alt_cols)
    mmap_raw = mmap_raw or {}
    if ocr_by_id is None:
        ocr_by_id = _ocr_map(ctx, page)
    if hint_by_id is None:
        hint_by_id = _hint_map(ctx, page)
    if box_by_id is None:
        box_by_id = _box_map(ctx, page, alt_cols)

    eligible_recs: dict[str, object] = {}
    candidates: list[dict] = []
    for col in out:
        for rec in col.chars or []:
            if _is_locked(rec, evict_rv=evict_rv, human_skip=human_skip, ai_veto=ai_veto, os_claims=os_claims):
                continue
            cid = rec.id
            eligible_recs[cid] = rec
            aref = amap.get(cid)
            ref_ch = aref[0] if (isinstance(aref, (tuple, list)) and aref) else (aref if isinstance(aref, str) else "")
            ref_op = aref[1] if (isinstance(aref, (tuple, list)) and len(aref) >= 2) else ""
            mrec = mmap.get(cid) or mmap_raw.get(cid)
            lib_cands = []
            if isinstance(mrec, dict):
                lib_cands = list(mrec.get("candidates") or [])
            elif hasattr(mrec, "candidates"):
                lib_cands = list(getattr(mrec, "candidates") or [])
            norm_lib = []
            for c in lib_cands[:5]:
                if isinstance(c, (list, tuple)) and len(c) >= 2:
                    norm_lib.append([str(c[0]), float(c[1])])
                elif isinstance(c, dict) and (c.get("char") or c.get("c")):
                    norm_lib.append([str(c.get("char") or c.get("c")), float(c.get("coverage") if c.get("coverage") is not None else (c.get("score") or 0))])
                elif hasattr(c, "char"):
                    norm_lib.append([str(c.char), float(getattr(c, "coverage", getattr(c, "score", 0.0)) or 0.0)])
            ev = dict(rec.evidence or {})
            reason = str(getattr(rec, "pending_reason", None) or ev.get("pending_reason") or "")
            candidates.append({
                "id": cid,
                "char": rec.char or "",
                "reason": reason,
                "doubts": list(rec.doubts or ()),
                "evidence": ev,
                "ref": ref_ch or "",
                "ref_op": ref_op or "",
                "ref_hint": hint_by_id.get(cid) or "",
                "ocr": ocr_by_id.get(cid) or [],
                "lib": norm_lib,
                "box": box_by_id.get(cid),
            })

    if not candidates:
        return 0

    info = {"sha": sha12, "path": str(override_path), "page": page}
    decisions = mod.apply(ctx, page, candidates, info) or {}
    if not isinstance(decisions, dict):
        return 0

    book_obj = getattr(ctx, "book", None)
    canon = book_obj.canonical_char if (book_obj is not None and getattr(book_obj, "codepoints", None)) else None

    upgraded = 0
    for cid, d in decisions.items():
        rec = eligible_recs.get(cid)
        if rec is None or not isinstance(d, dict):
            continue
        ch = str(d.get("char") or "")
        if len(ch) != 1 or ch in PLACEHOLDERS:
            continue
        if canon is not None:
            ch = canon(ch)
        rule = str(d.get("rule") or "custom")
        note = str(d.get("note") or "")
        rec.admit = True
        rec.char = ch
        rec.channel = "book_override"
        rec.provenance = "book_override"
        if hasattr(rec, "pending_reason"):
            rec.pending_reason = None
        if hasattr(rec, "pending_reason_detail"):
            rec.pending_reason_detail = None
        rec.evidence = {
            **(rec.evidence or {}),
            "book_override": {"rule": rule, "sha": sha12, **({"note": note} if note else {})},
        }
        upgraded += 1

    if upgraded and ctx is not None and hasattr(ctx, "log"):
        ctx.log(f"seed_admit p{page}: book_override ({sha12}) 放行 {upgraded} 格")
    return upgraded
