# -*- coding: utf-8 -*-
"""只读开放待审分流与聚类压缩（CV4）。

严格纯只读：零数据库、零网络、零文件写入。
复用 `steps.cell_signals` 与 `steps.admit_policy`（含 Bug #1/#2/#3/#4 修复后的口径），
把开放待审格（`not admit`）按 4 层策略引擎结论分为 A / B1 / B2 / C 桶，
并支持按多种键进行聚类压缩汇总。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..core.decide_names import ADMIT_STEPS, final_page_dict
from ..steps.admit_policy import (
    POLICY_RULES,
    PolicyAction,
    PolicyRule,
    decide_admit,
    pick_char,
    rules_by_id,
)
from ..steps.admit_scorer import CalibratedScorecard, score_cell
from ..steps.cell_signals import (
    CellSignals,
    build_page_signals,
    independent_count,
    independent_groups,
    strip_borrow_prefix,
)

BUCKET_A_LOCKED_HOLD = "A_LOCKED_HOLD"
BUCKET_A_HARD_VETO = "A_HARD_VETO"
BUCKET_A_COMBO_RULE = "A_COMBO_RULE"
BUCKET_A_PAIR_CLF_OPPOSE = "A_PAIR_CLF_OPPOSE"
BUCKET_B1_STRICT_DUAL = "B1_STRICT_DUAL"
BUCKET_B2_SPECIAL_IND1 = "B2_SPECIAL_IND1"
BUCKET_C_IND0_NO_EVIDENCE = "C_IND0_NO_EVIDENCE"
BUCKET_C_IND1_AUTO_OR_AI_LIB = "C_IND1_AUTO_OR_AI_LIB"
BUCKET_C_IND1_SOFT_RISK = "C_IND1_SOFT_RISK"
BUCKET_C_IND1_NO_SUPPORT = "C_IND1_NO_SUPPORT"
BUCKET_C_IND1_UNKNOWN_LVL = "C_IND1_UNKNOWN_LVL"
BUCKET_ALREADY_ADMITTED = "ALREADY_ADMITTED"

ALL_BUCKETS: tuple[str, ...] = (
    BUCKET_A_LOCKED_HOLD,
    BUCKET_A_HARD_VETO,
    BUCKET_A_COMBO_RULE,
    BUCKET_A_PAIR_CLF_OPPOSE,
    BUCKET_B1_STRICT_DUAL,
    BUCKET_B2_SPECIAL_IND1,
    BUCKET_C_IND0_NO_EVIDENCE,
    BUCKET_C_IND1_AUTO_OR_AI_LIB,
    BUCKET_C_IND1_SOFT_RISK,
    BUCKET_C_IND1_NO_SUPPORT,
    BUCKET_C_IND1_UNKNOWN_LVL,
)

CLUSTER_KEYS: tuple[str, ...] = (
    "ws_char_reason",
    "ws_pair_reason",
    "book_char_reason",
    "book_pair_reason",
    "book_reason",
)

_AUX_KINDS: tuple[str, ...] = (
    "glyph_match",
    "align_ref",
    "context_decide",
    "cell_state",
    "cell_shrink",
    "cut_gate",
)

_MIN_CLEAN_LIB_GAP = 0.03
_PUA_START = 0xE000
_PUA_END = 0xF8FF


def normalize_db_lib_origin(provenance: Any, level: Any) -> str:
    """按 W6 实测口径严格归一 `(provenance, evidence.level)` 为 `LibOrigin`。

    规则：
    - `level == "human"`（无论 `provenance` 是 `"human"` 还是 `"promote"`）→ `"human"`
    - `level == "auto"`（含 `"promote"` + `"auto"`）→ `"auto"`
    - `level == "ai"`（即便 `provenance == "human"`）→ `"ai"`
    - `level == "voided"` → `"voided"`
    - 其它：`provenance` 或 `level` 非空 → `"unknown"`，否则 `"missing"`
    """
    pv = str(provenance or "").strip().lower()
    lv = str(level or "").strip().lower()
    if lv == "human":
        return "human"
    if lv == "auto":
        return "auto"
    if lv == "ai":
        return "ai"
    if lv == "voided":
        return "voided"
    if pv or lv:
        return "unknown"
    return "missing"


def resolve_origins_with_borrow(
    origins: Mapping[str, str] | None,
    key_id: str | None,
) -> str | None:
    """查刻例来源（兼容借库 `<ws>:` 前缀与裸 ID 双向回退；精确命中优先，多工作区冲突不猜）。"""
    if not origins or not key_id:
        return None
    if key_id in origins:
        return origins[key_id]
    bare = strip_borrow_prefix(key_id)
    if bare is not None and bare in origins:
        return origins[bare]
    suffix = f":{key_id}"
    matched = {
        v
        for k, v in origins.items()
        if isinstance(k, str) and k.endswith(suffix) and strip_borrow_prefix(k) == key_id
    }
    if len(matched) == 1:
        return next(iter(matched))
    return None


def _expand_origins_with_bare(origins: Mapping[str, str] | None) -> dict[str, str] | None:
    """保留原始键，并将无歧义的借库前缀键 `<ws>:<bare_id>` 补一份裸 ID 别名（不覆盖已有精确裸键）。"""
    if origins is None:
        return None
    out = dict(origins)
    bare_values: dict[str, set[str]] = defaultdict(set)
    for k, v in origins.items():
        bare = strip_borrow_prefix(str(k))
        if bare is not None and bare not in out:
            bare_values[bare].add(v)
    for bare, vals in bare_values.items():
        if len(vals) == 1:
            out[bare] = next(iter(vals))
    return out


def _is_pua_text(text: str | None) -> bool:
    if not text:
        return False
    return any(_PUA_START <= ord(ch) <= _PUA_END for ch in text)


def _pair_signature(
    pick_c: str | None,
    current_char: str | None,
    sig: CellSignals,
) -> str:
    chars = sorted(
        {
            c
            for c in (
                pick_c,
                current_char,
                sig.candidates.ref.char,
                sig.candidates.lib_top,
                sig.candidates.coord,
            )
            if c
        }
    )
    if not chars:
        return "-"
    return "".join(chars)


def _format_scorer_reasons(top_negative: tuple[Any, ...], limit: int = 3) -> list[str]:
    """将打分卡负向风险贡献压缩为最多 `limit` 条可读原因字符串。"""
    return [f"{c.feature}({c.delta:+.3f})" for c in top_negative[:limit]]


def triage_cell(
    sig: CellSignals,
    *,
    current_admit: bool = False,
    current_char: str | None = None,
    current_channel: str | None = None,
    pending_reason: str | None = None,
    book: str = "",
    ws: str = "",
    rules: tuple[PolicyRule, ...] = POLICY_RULES,
    scorecard: CalibratedScorecard | None = None,
) -> dict[str, Any]:
    """对单个开放待审格做只读策略分流，返回可 JSON 序列化的字典。"""
    pick = pick_char(
        sig,
        current_char=current_char,
        current_channel=current_channel,
        mode="engine",
    )
    eng = decide_admit(
        sig,
        rules,
        pick=pick,
        mode="engine",
        current_admit=bool(current_admit),
    )
    ind_groups = independent_groups(sig.candidates, sig.supports, sig.risks, char=pick.char)
    ind_n = independent_count(ind_groups)
    rule_map = rules_by_id(rules)

    reason_code = eng.reason_code
    hold_rule_id = reason_code.split(":", 1)[1] if reason_code.startswith("hold:") else ""
    hold_rule = rule_map.get(hold_rule_id) if hold_rule_id else None
    hold_action = hold_rule.action if hold_rule is not None else None

    target_char = pick.char or current_char or ""
    pair_key = _pair_signature(pick.char, current_char, sig)
    reason_key = str(pending_reason or reason_code or "none")
    b1_strict_dual_clean = False

    if current_admit:
        bucket = BUCKET_ALREADY_ADMITTED
    elif hold_action == PolicyAction.LOCKED_HOLD:
        bucket = BUCKET_A_LOCKED_HOLD
    elif hold_action == PolicyAction.HARD_VETO:
        bucket = BUCKET_A_HARD_VETO
    elif hold_action == PolicyAction.COMBO_RULE:
        bucket = BUCKET_A_COMBO_RULE
    elif (
        hold_rule_id in ("pair_clf_oppose", "pair_clf_opposite")
        or "risk:pair_clf_oppose" in sig.risks
        or "risk:pair_clf_opposite" in sig.risks
    ):
        bucket = BUCKET_A_PAIR_CLF_OPPOSE
    elif eng.admit:
        if ind_n >= 2:
            bucket = BUCKET_B1_STRICT_DUAL
            is_song = (pick.char == "宋") or (current_char == "宋")
            is_pua = _is_pua_text(pick.char) or _is_pua_text(current_char)
            low_gap_unbacked = (
                sig.candidates.lib_gap is not None
                and sig.candidates.lib_gap < _MIN_CLEAN_LIB_GAP
                and "PAIR_CLF" not in ind_groups
            )
            b1_strict_dual_clean = not (is_song or is_pua or low_gap_unbacked)
        else:
            bucket = BUCKET_B2_SPECIAL_IND1
    else:
        if ind_n == 0:
            bucket = BUCKET_C_IND0_NO_EVIDENCE
        elif sig.candidates.lib_origin in ("auto", "ai"):
            bucket = BUCKET_C_IND1_AUTO_OR_AI_LIB
        elif sig.candidates.lib_origin == "unknown":
            bucket = BUCKET_C_IND1_UNKNOWN_LVL
        elif hold_action == PolicyAction.SOFT_RISK:
            bucket = BUCKET_C_IND1_SOFT_RISK
        else:
            bucket = BUCKET_C_IND1_NO_SUPPORT

    out: dict[str, Any] = {
        "cell_id": sig.cell_id,
        "ws": ws,
        "book": book,
        "char": target_char,
        "current_char": current_char,
        "pick_char": pick.char,
        "pair": pair_key,
        "pending_reason": reason_key,
        "bucket": bucket,
        "b1_strict_dual_clean": b1_strict_dual_clean,
        "engine_admit": bool(eng.admit),
        "engine_reason": reason_code,
        "ind": sorted(ind_groups),
        "ind_n": ind_n,
        "lib_origin": sig.candidates.lib_origin,
        "lib_gap": sig.candidates.lib_gap,
        "triggered_rules": list(eng.triggered_rules),
        "overridden_risks": list(eng.overridden_risks),
    }
    if scorecard is not None:
        # W15 evaluation: raw calibrated p_error (no geometric rail_block) yields superior triage ROC (0.8285 vs 0.7657).
        sc_trace = score_cell(sig, scorecard, char=pick.char or current_char, rail_block=None)
        out["scorer_p_error"] = round(float(sc_trace.p_error), 6)
        out["scorer_top_reasons"] = _format_scorer_reasons(sc_trace.top_negative, limit=3)
    return out


def _cluster_tuple(item: Mapping[str, Any], key: str) -> tuple[str, ...]:
    ws = str(item.get("ws") or "")
    book = str(item.get("book") or "")
    ch = str(item.get("char") or item.get("pick_char") or item.get("current_char") or "")
    pair = str(item.get("pair") or ch or "-")
    reason = str(item.get("pending_reason") or item.get("engine_reason") or "none")
    if key == "ws_char_reason":
        return (ws, ch, reason)
    if key == "ws_pair_reason":
        return (ws, pair, reason)
    if key == "book_char_reason":
        return (book, ch, reason)
    if key == "book_pair_reason":
        return (book, pair, reason)
    if key == "book_reason":
        return (book, reason)
    raise ValueError(f"Unsupported cluster key {key!r}; expected one of {CLUSTER_KEYS}")


def cluster_open_items(
    items: Iterable[Mapping[str, Any]],
    key: str = "ws_pair_reason",
    *,
    top_n: int = 25,
) -> dict[str, Any]:
    """按指定键聚类压缩开放待审项，返回精确压缩比与 top 簇。"""
    if key not in CLUSTER_KEYS:
        raise ValueError(f"Unsupported cluster key {key!r}; expected one of {CLUSTER_KEYS}")

    rows = list(items)
    total_cells = len(rows)
    grouped: dict[tuple[str, ...], list[Mapping[str, Any]]] = defaultdict(list)
    for it in rows:
        grouped[_cluster_tuple(it, key)].append(it)

    total_clusters = len(grouped)
    ratio = round(total_cells / total_clusters, 4) if total_clusters else 0.0
    reduction_pct = round((1.0 - total_clusters / total_cells) * 100.0, 2) if total_cells else 0.0

    ranked = sorted(grouped.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    top_clusters: list[dict[str, Any]] = []
    for ckey, members in ranked[: max(0, int(top_n))]:
        cnt = len(members)
        b_cnt = Counter(str(m.get("bucket") or "") for m in members)
        sample_ids = [str(m.get("cell_id") or "") for m in members[:5] if m.get("cell_id")]
        top_clusters.append(
            {
                "cluster": list(ckey),
                "count": cnt,
                "share_pct": round(cnt / total_cells * 100.0, 2) if total_cells else 0.0,
                "buckets": dict(sorted(b_cnt.items())),
                "sample_ids": sample_ids,
            }
        )

    return {
        "key": key,
        "total_cells": total_cells,
        "total_clusters": total_clusters,
        "ratio": ratio,
        "reduction_pct": reduction_pct,
        "top_clusters": top_clusters,
    }


def _resolve_pack_dir(pack_dir: str | Path, book: str) -> tuple[Path, Path]:
    base = Path(pack_dir)
    for step in ADMIT_STEPS:
        d = base / step
        if d.is_dir():
            return base, d
    if book:
        sub = base / book
        for step in ADMIT_STEPS:
            d = sub / step
            if d.is_dir():
                return sub, d
    raise FileNotFoundError(f"No char_decide or seed_admit directory found under {base}")


def _resolve_page_files(vol_dir: Path) -> tuple[list[tuple[str, Path]], dict[str, int]]:
    """逐页合并 `ADMIT_STEPS`（`char_decide` 优先于 `seed_admit`），避免混合产物包漏页。"""
    by_name: dict[str, tuple[str, Path]] = {}
    for step in ADMIT_STEPS:
        d = vol_dir / step
        if not d.is_dir():
            continue
        for pf in sorted(d.glob("p*.json")):
            if pf.name not in by_name:
                by_name[pf.name] = (step, pf)
    counts: Counter[str] = Counter()
    entries: list[tuple[str, Path]] = []
    for pname in sorted(by_name):
        step, pf = by_name[pname]
        counts[step] += 1
        entries.append((step, pf))
    return entries, dict(sorted(counts.items()))


def _load_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _unwrap_kind(doc: Any, kind: str) -> Any | None:
    if not isinstance(doc, dict):
        return None
    inner = doc.get(kind, doc)
    return inner if isinstance(inner, dict) else None


def triage_workspace(
    pack_dir: str | Path,
    *,
    ws: str = "",
    book: str = "",
    open_ids: Iterable[str] | None = None,
    origins: dict[str, str] | None = None,
    pending_reasons: Mapping[str, str] | None = None,
    cluster_key: str = "ws_pair_reason",
    top_n: int = 25,
    rules: tuple[PolicyRule, ...] = POLICY_RULES,
    scorecard: CalibratedScorecard | None = None,
) -> dict[str, Any]:
    """只读扫描产物目录（逐页优先 `char_decide`，兜底 `seed_admit`），输出分流与聚类报告。"""
    vol_dir, decide_dir = _resolve_pack_dir(pack_dir, book)
    eff_book = book or vol_dir.name
    open_set: set[str] | None = set(str(x) for x in open_ids) if open_ids is not None else None
    pr_map: Mapping[str, str] = pending_reasons or {}
    eff_origins = _expand_origins_with_bare(origins)

    aux_present: dict[str, int] = {}
    for kind in _AUX_KINDS:
        kdir = vol_dir / kind
        if kdir.is_dir():
            aux_present[kind] = sum(1 for _ in kdir.glob("p*.json"))
        else:
            aux_present[kind] = 0

    page_entries, decide_sources = _resolve_page_files(vol_dir)
    from ..steps.admit_policy import default_same_semantic_variant

    same_sem_fn = default_same_semantic_variant()
    items: list[dict[str, Any]] = []
    bucket_counts: Counter[str] = Counter()
    ind_dist: Counter[str] = Counter()
    total_cells = 0
    skipped_admitted = 0
    clean_b1_count = 0

    for _step_name, pf in page_entries:
        raw_doc = _load_json(pf)
        if not isinstance(raw_doc, dict):
            continue
        page_dict = final_page_dict(raw_doc, strict=False)
        if not isinstance(page_dict, dict):
            continue

        pname = pf.name
        gm = _unwrap_kind(_load_json(vol_dir / "glyph_match" / pname), "glyph_match") if aux_present["glyph_match"] else None
        align = _unwrap_kind(_load_json(vol_dir / "align_ref" / pname), "align_ref") if aux_present["align_ref"] else None
        raw_ctx = _load_json(vol_dir / "context_decide" / pname) if aux_present["context_decide"] else None
        ctx = (_unwrap_kind(raw_ctx, "context_decision") or _unwrap_kind(raw_ctx, "context_decide")) if raw_ctx is not None else None
        cstate = _unwrap_kind(_load_json(vol_dir / "cell_state" / pname), "cell_state") if aux_present["cell_state"] else None
        cshrink = _unwrap_kind(_load_json(vol_dir / "cell_shrink" / pname), "cell_shrink") if aux_present["cell_shrink"] else None
        cgate = _unwrap_kind(_load_json(vol_dir / "cut_gate" / pname), "cut_gate") if aux_present["cut_gate"] else None

        recs = [
            rec
            for col in (page_dict.get("columns") or ())
            if isinstance(col, dict)
            for rec in (col.get("chars") or ())
            if isinstance(rec, dict)
        ]
        sigs = build_page_signals(
            page_dict,
            cstate=cstate,
            gm=gm,
            align=align,
            ctx=ctx,
            origins=eff_origins,
            same_semantic_variant=same_sem_fn,
        )

        # Optional read-only aux presence markers (never mutate inputs)
        shrink_ids = set((cshrink or {}).get("cells") or ()) if isinstance((cshrink or {}).get("cells"), (list, tuple, dict)) else set()
        gate_ids = set((cgate or {}).get("cells") or ()) if isinstance((cgate or {}).get("cells"), (list, tuple, dict)) else set()

        for rec, sig in zip(recs, sigs):
            total_cells += 1
            cid = sig.cell_id
            if open_set is not None and cid not in open_set:
                continue
            cur_admit = bool(rec.get("admit") and rec.get("char"))
            if cur_admit:
                skipped_admitted += 1
                continue
            res = triage_cell(
                sig,
                current_admit=False,
                current_char=rec.get("char"),
                current_channel=rec.get("channel"),
                pending_reason=pr_map.get(cid) or rec.get("pending_reason"),
                book=eff_book,
                ws=ws,
                rules=rules,
                scorecard=scorecard,
            )
            if cid in shrink_ids or cid in gate_ids:
                res["aux_flags"] = sorted(
                    flag
                    for flag, hit in (("cell_shrink", cid in shrink_ids), ("cut_gate", cid in gate_ids))
                    if hit
                )
            items.append(res)
            bucket_counts[res["bucket"]] += 1
            ind_dist[str(res["ind_n"])] += 1
            if res["b1_strict_dual_clean"]:
                clean_b1_count += 1

    if scorecard is not None:
        items.sort(key=lambda it: (-float(it["scorer_p_error"]), str(it["cell_id"])))
        for rank, it in enumerate(items, start=1):
            it["high_risk_rank"] = rank

    clusters = cluster_open_items(items, key=cluster_key, top_n=top_n)
    report: dict[str, Any] = {
        "ws": ws,
        "book": eff_book,
        "pack_dir": str(vol_dir),
        "decide_dir": decide_dir.name,
        "decide_sources": decide_sources,
        "pages_scanned": len(page_entries),
        "total_cells": total_cells,
        "open_cells": len(items),
        "skipped_admitted": skipped_admitted,
        "bucket_counts": dict(sorted(bucket_counts.items())),
        "b1_strict_dual_clean_count": clean_b1_count,
        "ind_count_dist": dict(sorted(ind_dist.items())),
        "aux_products": aux_present,
        "clusters": clusters,
        "items": items,
    }
    if scorecard is not None:
        report["scorer"] = {
            "fingerprint": scorecard.fingerprint(),
            "threshold_p_error": scorecard.threshold_p_error,
            "high_risk_count": sum(
                1 for it in items if float(it["scorer_p_error"]) > scorecard.threshold_p_error
            ),
        }
    return report
