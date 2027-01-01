"""4 定字：每册生产遥测（CV4 2026-12-22，仿 `eval/read_stats.py`）。

纯函数：读一册已有的产物（`<产物根>/<册>/<步>/pNNNN.json`、`_manifest.jsonl`、`_deps.json`），返回 `{(section, key): Stat}`。
**不写库、不重跑任何步、不读金标**；manager 收轮时转成 `progress_metric` 行（section＝`decide_final`…，writer＝`cv4`），
或用 `to_tvq` 转成 GM3《接入格式 v1》的 jsonl 行（`domain/GM/GM3/metrics/接入格式-v1.md`）推给 scada。cv 不碰数据库。

口径（同 read_stats）：
- 比率一律 0–1 小数（unit `rate`）；分母放 `Stat.n`，进 TVQ 的 `n`，n<20 在 `to_tvq` 里置 UNCERTAIN。
- 步的产物不在就不出该 section 的键（不写 0，免得「没跑」读成「全是 0」）。
- **放行通道指标不重算**：`decide_evidence.admit_ne_libtop.*` 等直接复用 CV3 的 `eval/read_admit.py::admit_stats`（只搬运，口径以它为准）。
- 键名登记在 ai-team `domain/CV/CV4/数据驱动报告-2026-12-22.md` 4.2；一经登记不改，要改加别名。

section：
- `decide_final`：收尾 `char_decide` 的格数、放行率、各放行通道占放行格的比例（channel_share.*）、送审原因占送审格的比例（reason_share.*）、人裁占比。
- `decide_evidence`：放行格里带文意证据（`evidence.wenyi`）的占比，以及 read_admit 的 `admit_ne_libtop.<通道>`（放行字≠库首位率）及其中异体对／形近对／推算 tie_gap 占放行格比。
- `decide_env`：本册产物的环境记录（`ab_guard.env_record`）：cv 提交、字形库刻例数与指纹、各步 self_hash、是否可比（`comparable`＝1／0，缺项写进 text）。
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..core.decide_names import final_dir, final_page_dict
from ..core.ruling_class import ruling_class_of_rec
from . import read_admit
from .decide_bench import ab_guard

#: section → TVQ 的 STATION（按 CV0《接入契约》v0.2 §3：CV4 统一用 DEC，不再用旧名 CV4F/CV4E）
STATION = {"decide_final": "DEC", "decide_evidence": "DEC", "decide_env": "DEC", "cell_state": "DEC"}

_CELL_STATES = ("char", "blank", "occluded", "seal", "seg_bad", "non_char")
_TRAIL_ACT_MAP = {"+": "plus", "-": "minus", "c": "char_fix", "r": "review_fix"}


@dataclass(frozen=True)
class Stat:
    value: float | int | None
    unit: str = "rate"
    n: int | None = None         # 分母（比率类）；计数类填同口径总数
    text: str = ""
    detail: dict | None = None


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 6) if b else None


def _scorer_admit(sc: dict) -> bool | None:
    """从 `decision_trace.scorer` 紧凑字典推导 shadow scorer 放行判定。"""
    if isinstance(sc.get("admit"), bool):
        return sc["admit"]
    if sc.get("rail"):
        return False
    p_err = sc.get("p_err")
    thr = sc.get("thr")
    if (
        isinstance(p_err, (int, float))
        and not isinstance(p_err, bool)
        and isinstance(thr, (int, float))
        and not isinstance(thr, bool)
    ):
        return float(p_err) <= float(thr)
    return None


def _pages(vol: Path):
    d = final_dir(vol.parent, vol.name)
    if d is None:
        return
    for f in sorted(d.glob("p*.json")):
        try:
            yield final_page_dict(json.loads(f.read_text(encoding="utf-8")), strict=False)
        except (OSError, ValueError, KeyError):
            continue


def _cell_state_pages(vol: Path) -> list[dict]:
    d = vol / "cell_state"
    if not d.is_dir():
        return []
    out: list[dict] = []
    for f in sorted(d.glob("p*.json")):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(raw, dict):
            cs = raw.get("cell_state", raw)
            if isinstance(cs, dict):
                out.append(cs)
    return out


def _cells(vol: Path):
    for page in _pages(vol):
        for col in page.get("columns") or []:
            for r in col.get("chars") or []:
                yield r


def decide_stats(vol_dir: str | Path, ai_cells: set | None = None) -> dict[tuple[str, str], Stat]:
    vol = Path(vol_dir)
    out: dict[tuple[str, str], Stat] = {}
    pages = list(_pages(vol))
    cells = [r for page in pages for col in (page.get("columns") or []) for r in (col.get("chars") or [])]
    if cells:
        n = len(cells)
        adm = [r for r in cells if r.get("admit") and r.get("char")]
        rev = [r for r in cells if not (r.get("admit") and r.get("char"))]
        out[("decide_final", "cells")] = Stat(n, "count", n)
        out[("decide_final", "admit_rate")] = Stat(_rate(len(adm), n), "rate", n)
        out[("decide_final", "review_rate")] = Stat(_rate(len(rev), n), "rate", n)
        seg_def = sum(1 for r in rev if r.get("pending_reason") == "seg_defect")
        out[("decide_final", "seg_defect_pending_rate")] = Stat(_rate(seg_def, n), "rate", n, detail={"cells": seg_def})
        ch = Counter((r.get("channel") or "?") for r in adm)
        for k, v in sorted(ch.items()):
            out[("decide_final", f"channel_share.{k}")] = Stat(_rate(v, len(adm)), "rate", len(adm), detail={"cells": v})
        rs = Counter((r.get("pending_reason") or "none") for r in rev)
        for k, v in sorted(rs.items()):
            out[("decide_final", f"reason_share.{k}")] = Stat(_rate(v, len(rev)), "rate", len(rev), detail={"cells": v})
        hum = sum(1 for r in cells if r.get("channel") == "human" or r.get("provenance") == "human")
        out[("decide_final", "human_share")] = Stat(_rate(hum, n), "rate", n)
        # 一等来源分层（复用 core.ruling_class，把 user / member / ai / seed / machine 拆开）
        rc_cnt = Counter(ruling_class_of_rec(r) for r in adm)
        for cls, v in sorted(rc_cnt.items()):
            out[("decide_final", f"ruling_class.{cls}")] = Stat(_rate(v, len(adm)), "rate", len(adm), detail={"cells": v})
        unk_hum = sum(1 for r in adm if (r.get("channel") == "human" or r.get("provenance") == "human")
                      and not (r.get("evidence") or {}).get("pin_level"))
        out[("decide_final", "ruling_unknown_level_cells")] = Stat(unk_hum, "cells", len(adm))
        ai_adm = sum(1 for r in adm if ruling_class_of_rec(r) == "ai")
        out[("decide_final", "ai_pin_admit_cells")] = Stat(ai_adm, "cells", len(adm))
        pc_adm_recs = [r for r in adm if r.get("channel") == "pair_clf" or (r.get("evidence") or {}).get("pair_clf_admit")]
        out[("decide_final", "pair_clf_admit_cells")] = Stat(len(pc_adm_recs), "cells", len(adm))
        pc_diff = 0
        pc_same = 0
        pc_legacy = 0
        for r in pc_adm_recs:
            ev_pca = (r.get("evidence") or {}).get("pair_clf_admit") or {}
            kind = ev_pca.get("kind") if isinstance(ev_pca, dict) else None
            if kind == "diff":
                pc_diff += 1
            elif kind == "same" or (isinstance(ev_pca, dict) and ev_pca.get("variant_policy")):
                pc_same += 1
            else:
                pc_legacy += 1
        out[("decide_final", "pair_clf_admit_diff_cells")] = Stat(pc_diff, "cells", len(adm))
        out[("decide_final", "pair_clf_admit_same_cells")] = Stat(pc_same, "cells", len(adm))
        out[("decide_final", "pair_clf_admit_legacy_cells")] = Stat(pc_legacy, "cells", len(adm))
        cv_var = sum(1 for r in adm if r.get("channel") == "clear_vis_var")
        cv_gap = sum(1 for r in adm if r.get("channel") == "clear_vis_gap")
        out[("decide_final", "clear_vis_var_cells")] = Stat(cv_var, "cells", len(adm))
        out[("decide_final", "clear_vis_gap_cells")] = Stat(cv_gap, "cells", len(adm))
        co_mixed = co_agree = co_over = 0
        for r in adm:
            ev_co = (r.get("evidence") or {}).get("ctx_override")
            if isinstance(ev_co, dict):
                k = ev_co.get("kind")
                if k == "mixed":
                    co_mixed += 1
                elif k == "agree_ref":
                    co_agree += 1
                elif k == "over_ref":
                    co_over += 1
        out[("decide_final", "ctx_override_mixed_cells")] = Stat(co_mixed, "cells", len(adm))
        out[("decide_final", "ctx_override_agree_ref_cells")] = Stat(co_agree, "cells", len(adm))
        out[("decide_final", "ctx_override_over_ref_cells")] = Stat(co_over, "cells", len(adm))
        bo_adm = sum(1 for r in adm if r.get("channel") == "book_override" or (r.get("evidence") or {}).get("book_override"))
        out[("decide_final", "book_override_admit_cells")] = Stat(bo_adm, "cells", len(adm))
        alt_cols = sum(len(page.get("alt_cols") or ()) for page in pages)
        out[("decide_final", "alt_col_count")] = Stat(alt_cols, "cols", len(pages))
        # 非 match_ref 且非用户亲裁的放行格占比（已知错放集中区，常驻监控）
        risky_adm = sum(1 for r in adm if r.get("channel") != "match_ref" and ruling_class_of_rec(r) != "user")
        out[("decide_evidence", "non_match_ref_admit_rate")] = Stat(_rate(risky_adm, len(adm)), "rate", len(adm), detail={"cells": risky_adm})
        # 从 evidence.trail 统计各道放行闸的命中（`-` 降级步）格数及动作步数/多翻格数
        gate_hits: Counter[str] = Counter()
        trail_acts: Counter[str] = Counter()
        trail_multiflip = 0
        for r in cells:
            trail = (r.get("evidence") or {}).get("trail") or ()
            if len(trail) >= 2:
                trail_multiflip += 1
            seen_g: set[str] = set()
            for step in trail:
                if isinstance(step, (list, tuple)) and len(step) >= 2:
                    act_key = _TRAIL_ACT_MAP.get(str(step[1]))
                    if act_key:
                        trail_acts[act_key] += 1
                    if step[1] == "-":
                        seen_g.add(str(step[0]))
            for gname in seen_g:
                gate_hits[gname] += 1
        for gname, cnt in sorted(gate_hits.items()):
            out[("decide_evidence", f"gate_hit.{gname}")] = Stat(cnt, "cells", n)
        trail_total_steps = sum(trail_acts.values())
        for act_key in ("plus", "minus", "char_fix", "review_fix"):
            out[("decide_evidence", f"trail_act.{act_key}")] = Stat(trail_acts[act_key], "count", trail_total_steps)
        out[("decide_evidence", "trail_multiflip_cells")] = Stat(trail_multiflip, "cells", n)
        # 漏记改动计数（PageAdmit.trail_untracked）：仅新产物落盘了整型值时出计数，旧包缺字段出 None + MISSING
        untracked_vals = [
            page["trail_untracked"] for page in pages
            if isinstance(page.get("trail_untracked"), int) and not isinstance(page.get("trail_untracked"), bool)
        ]
        if untracked_vals:
            out[("decide_evidence", "trail_untracked_cells")] = Stat(
                sum(untracked_vals), "cells", n, detail={"pages": len(untracked_vals)}
            )
        else:
            out[("decide_evidence", "trail_untracked_cells")] = Stat(None, "cells", n, text="missing trail_untracked")
        # 策略引擎 decision_trace 聚合（缺键时省略不伪造 0）
        signal_hits: Counter[str] = Counter()
        policy_hits: Counter[str] = Counter()
        policy_1_to_0_reasons: Counter[str] = Counter()
        for r in cells:
            dt = (r.get("evidence") or {}).get("decision_trace")
            if not isinstance(dt, dict):
                continue
            for sname in set(dt.get("ind") or ()):
                signal_hits[str(sname)] += 1
            for hname in set(dt.get("hits") or ()):
                policy_hits[str(hname)] += 1
            if dt.get("compat") is True and dt.get("shadow") is False and dt.get("reason"):
                policy_1_to_0_reasons[str(dt["reason"])] += 1
        for sname, cnt in sorted(signal_hits.items()):
            out[("decide_evidence", f"signal_hit.{sname}")] = Stat(cnt, "cells", n)
        for hname, cnt in sorted(policy_hits.items()):
            out[("decide_evidence", f"policy_hit.{hname}")] = Stat(cnt, "cells", n)
        for rname, cnt in sorted(policy_1_to_0_reasons.items()):
            out[("decide_evidence", f"policy_1_to_0_reason.{rname}")] = Stat(cnt, "cells", n)
        # 放行证据账（evidence.ledger，char_decide_reasons.build_ledger）：仅对 admit=True 且带 ledger 的格统计精确类 c
        ledgers = [
            led for r in adm
            if isinstance((led := (r.get("evidence") or {}).get("ledger")), dict)
        ]
        if ledgers:
            n_led = len(ledgers)
            single_ev = sum(1 for led in ledgers if len(led.get("c") or ()) == 1)
            multi_ev = sum(1 for led in ledgers if len(led.get("c") or ()) >= 2)
            out[("decide_evidence", "ledger_single_ev_share")] = Stat(_rate(single_ev, n_led), "rate", n_led, detail={"cells": single_ev})
            out[("decide_evidence", "ledger_multi_ev_share")] = Stat(_rate(multi_ev, n_led), "rate", n_led, detail={"cells": multi_ev})
        elif adm:
            out[("decide_evidence", "ledger_single_ev_share")] = Stat(None, "rate", 0, text="missing ledger")
            out[("decide_evidence", "ledger_multi_ev_share")] = Stat(None, "rate", 0, text="missing ledger")
        # ai_pin probe（若产物里有 probe_ai_pin 才出计数）
        if any("probe_ai_pin" in (r.get("evidence") or {}) for r in cells):
            p_pair = sum(1 for r in cells if "pair_check" in ((r.get("evidence") or {}).get("probe_ai_pin") or ()))
            p_sec = sum(1 for r in cells if "second_evidence_missing" in ((r.get("evidence") or {}).get("probe_ai_pin") or ()))
            out[("decide_evidence", "probe_ai_pin_pair_check_cells")] = Stat(p_pair, "cells", n)
            out[("decide_evidence", "probe_ai_pin_second_ev_cells")] = Stat(p_sec, "cells", n)
        # edge_clip_suspect probe（W12，只记不拦）：缺 probe_edge_clip / decision_trace 时出 None + MISSING
        has_decision_trace = any(
            isinstance((r.get("evidence") or {}).get("decision_trace"), dict)
            for r in cells
        )
        has_edge_clip_field = has_decision_trace or any(
            "probe_edge_clip" in (r.get("evidence") or {})
            for r in cells
        )
        if has_edge_clip_field:
            p_clip = sum(
                1 for r in cells
                if bool((ev := (r.get("evidence") or {})).get("probe_edge_clip"))
                or (
                    isinstance((dt := ev.get("decision_trace")), dict)
                    and "edge_clip_suspect" in (dt.get("hits") or ())
                )
            )
            out[("decide_evidence", "probe_edge_clip_suspect_cells")] = Stat(p_clip, "cells", n)
        else:
            out[("decide_evidence", "probe_edge_clip_suspect_cells")] = Stat(
                None, "cells", n, text="missing probe_edge_clip/decision_trace"
            )
        # W15 精度探针（只记不拦）：缺 decision_trace 时出 None + MISSING，绝不伪造 0
        if has_decision_trace:
            out[("decide_evidence", "probe_ai_lib_channel_cells")] = Stat(
                policy_hits.get("ai_lib_in_lib_channel", 0), "cells", n
            )
            out[("decide_evidence", "probe_split_ref_oppose_cells")] = Stat(
                policy_hits.get("split_ref_lib_oppose", 0), "cells", n
            )
        else:
            out[("decide_evidence", "probe_ai_lib_channel_cells")] = Stat(
                None, "cells", n, text="missing decision_trace"
            )
            out[("decide_evidence", "probe_split_ref_oppose_cells")] = Stat(
                None, "cells", n, text="missing decision_trace"
            )
        # W15 Shadow CalibratedScorecard 遥测：缺 decision_trace.scorer 时出 None + MISSING
        scored_pairs: list[tuple[bool, bool]] = []
        for r in cells:
            dt = (r.get("evidence") or {}).get("decision_trace")
            if not isinstance(dt, dict):
                continue
            sc = dt.get("scorer")
            if not isinstance(sc, dict):
                continue
            sc_admit = _scorer_admit(sc)
            if sc_admit is None:
                continue
            scored_pairs.append((bool(r.get("admit")), sc_admit))
        if scored_pairs:
            n_scored = len(scored_pairs)
            sc_disagree = sum(1 for target_admit, sc_admit in scored_pairs if sc_admit != target_admit)
            sc_traced_agree = n_scored - sc_disagree
            full_agree = max(0, n - sc_disagree)
            sc_high_risk = sum(1 for target_admit, sc_admit in scored_pairs if target_admit and not sc_admit)
            out[("decide_evidence", "scorer_shadow_agree_rate")] = Stat(
                _rate(full_agree, n),
                "rate",
                n,
                detail={
                    "agree": full_agree,
                    "disagree": sc_disagree,
                    "traced_scored": n_scored,
                    "traced_agree": sc_traced_agree,
                },
            )
            out[("decide_evidence", "scorer_high_risk_admit_cells")] = Stat(
                sc_high_risk,
                "cells",
                n,
                detail={"scored_cells": n_scored},
            )
        else:
            out[("decide_evidence", "scorer_shadow_agree_rate")] = Stat(
                None, "rate", 0, text="missing decision_trace.scorer"
            )
            out[("decide_evidence", "scorer_high_risk_admit_cells")] = Stat(
                None, "cells", n, text="missing decision_trace.scorer"
            )
        machine = [r for r in adm if r.get("channel") != "human" and r.get("provenance") != "human"]
        wen = sum(1 for r in machine if (r.get("evidence") or {}).get("wenyi"))
        out[("decide_evidence", "admit_with_wenyi_rate")] = Stat(_rate(wen, len(machine)), "rate", len(machine))
    if final_dir(vol.parent, vol.name) is not None:
        try:
            st = read_admit.admit_stats(vol, ai_cells)
        except Exception:                                                   # noqa: BLE001 —— read_admit 读不了就不出这几项，不拖整册
            st = {}
        for chn, r in sorted(st.items()):
            if r.with_top:
                out[("decide_evidence", f"admit_ne_libtop.{chn}")] = Stat(
                    _rate(r.diff_top, r.with_top), "rate", r.with_top,
                    detail={"diff": r.diff_top, "variant": r.variant, "near": r.near, "other": r.other,
                            "tie_inferred": r.tie_inferred, "out_of_top5": r.out_of_top5})
                for kk in ("variant", "near", "tie_inferred"):
                    out[("decide_evidence", f"admit_{kk}.{chn}")] = Stat(_rate(getattr(r, kk), r.admitted), "rate", r.admitted)
    # 4c 格况产物（可选 `<vol>/cell_state/p*.json`）：缺文件时写 None + MISSING，绝不用 0/-1 冒充
    cs_pages = _cell_state_pages(vol)
    if cs_pages:
        cov = _rate(len(cs_pages), len(pages)) if pages else None
        out[("cell_state", "cell_state_coverage")] = Stat(
            cov, "rate", len(pages) if pages else None,
            text="" if pages else "no char_decide pages",
        )
        alt_ran_pages = sum(1 for cp in cs_pages if cp.get("alt_ran"))
        out[("cell_state", "cell_state_alt_ran_pages")] = Stat(alt_ran_pages, "pages", len(cs_pages))
        cs_states: Counter[str] = Counter()
        cs_total = 0
        det_occ = det_sb = det_seg = det_ink_seal = det_ink_speck = det_jz = det_hl = 0
        for cp in cs_pages:
            for cr in cp.get("cells") or ():
                if isinstance(cr, dict):
                    cs_states[str(cr.get("state") or "char")] += 1
                    cs_total += 1
            det_occ += len(cp.get("occluded") or {})
            det_sb += len(cp.get("seal_blank") or ())
            det_seg += len(cp.get("seg_box") or {})
            for fls in (cp.get("ink_flags") or {}).values():
                if isinstance(fls, (list, tuple, set)):
                    if "ink_seal" in fls:
                        det_ink_seal += 1
                    if "ink_speck" in fls:
                        det_ink_speck += 1
            det_jz += len(cp.get("jiazhu_uneven") or {})
            det_hl += len(cp.get("header_lines") or {})
        for sname in _CELL_STATES:
            cnt = cs_states[sname]
            out[("cell_state", f"cell_state_share.{sname}")] = Stat(
                _rate(cnt, cs_total), "rate", cs_total, detail={"cells": cnt}
            )
        for dname, val, unit, denom in (
            ("occluded", det_occ, "cells", cs_total),
            ("seal_blank", det_sb, "cells", cs_total),
            ("seg_box", det_seg, "cells", cs_total),
            ("ink_seal", det_ink_seal, "cells", cs_total),
            ("ink_speck", det_ink_speck, "cells", cs_total),
            ("jiazhu_uneven", det_jz, "cols", len(cs_pages)),
            ("header_lines", det_hl, "cols", len(cs_pages)),
        ):
            out[("cell_state", f"cell_state_detector.{dname}")] = Stat(val, unit, denom)
    elif pages:
        out[("cell_state", "cell_state_coverage")] = Stat(None, "rate", len(pages), text="missing cell_state")
    env = ab_guard.env_record(vol.parent, vol.name)
    ok, miss = ab_guard.comparable(env)
    if env.get("steps") or env.get("glyph_db"):
        g = env.get("glyph_db") or {}
        out[("decide_env", "comparable")] = Stat(1 if ok else 0, "flag", None, text="" if ok else "缺 " + "、".join(miss))
        out[("decide_env", "glyph_db_instances")] = Stat(g.get("n_instances"), "count", g.get("n_instances"), text=g.get("file") or "")
        out[("decide_env", "glyph_db_fingerprint")] = Stat(1 if g.get("db_fingerprint") else 0, "flag", None, text=g.get("db_fingerprint") or "")
        out[("decide_env", "cv_commit")] = Stat(1 if env.get("cv_commit") else 0, "flag", None, text=env.get("cv_commit") or "")
    # 裁定位置核对指标（PATCH E，SA4 设计）：读取收尾步目录 `_ruling_pos.json`；缺文件不伪造 0（留给需要时显式出 MISSING 或不写）。
    fdir = final_dir(vol.parent, vol.name)
    if fdir is not None:
        rp_path = fdir / "_ruling_pos.json"
        if rp_path.exists():
            try:
                rp = json.loads(rp_path.read_text(encoding="utf-8"))
                rp_detail = rp.get("detail") if isinstance(rp.get("detail"), dict) else None
                rp_total = rp.get("total") if rp.get("total") is not None else (rp_detail or {}).get("total_checked")
                out[("decide_evidence", "ruling_pos_mismatch_cells")] = Stat(rp.get("mismatch_cells"), "cells", rp_total, detail=rp_detail)
                out[("decide_evidence", "ruling_pos_none_cells")] = Stat(rp.get("none_cells"), "cells", rp_total)
            except (OSError, ValueError):
                pass
    return out


def to_rows(stats: dict[tuple[str, str], Stat]) -> list[dict]:
    """转成 `progress_metric` 行（manager 补 book_id、vol、writer＝cv4、label）。"""
    return [{"section": s, "key": k, "value": v.value, "unit": v.unit, "value_text": v.text or None,
             "detail": json.dumps({**(v.detail or {}), **({"n": v.n} if v.n is not None else {})}, ensure_ascii=False) or None}
            for (s, k), v in sorted(stats.items())]


def to_tvq(book: str, vol: str, stats: dict[tuple[str, str], Stat], ts: str, src: str = "cv4_decide_stats@v2",
           window: str = "latest", station_map: dict[str, str] | None = None) -> list[dict]:
    """转成 CV0《接入契约》v0.2 的 TVQ jsonl 行：`{ts, tag, value, n, window, unit, quality, src, detail}`。
    tag＝`BOOK.<ws>.<册>.DEC.<SIGNAL>`；比率 n<20 → UNCERTAIN；值 None → `value: None` + `MISSING`（禁止用 −1/0 冒充）。"""
    st_map = station_map or STATION
    rows = []
    for (sec, key), v in sorted(stats.items()):
        sig = key.upper().replace(".", "_").replace("-", "_")
        tag = f"BOOK.{book}.{vol}.{st_map.get(sec, 'DEC')}.{sig}"
        missing = v.value is None
        n = v.n
        q = "MISSING" if missing else ("UNCERTAIN" if v.unit == "rate" and (n or 0) < 20 else "GOOD")
        detail = {"section": sec, "key": key, **(v.detail or {})}
        if v.text:
            detail["text"] = v.text
        if missing:
            detail["note"] = "读不到／分母为 0"
        rows.append({"ts": ts, "tag": tag, "value": None if missing else v.value, "n": n, "window": window,
                     "unit": {"rate": "ratio", "count": "count", "flag": "count"}.get(v.unit, v.unit), "quality": q, "src": src,
                     "detail": detail})
    return rows
