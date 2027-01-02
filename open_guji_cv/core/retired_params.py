"""退役参数登记表（CV0 2026-12-23，开关清理）：删掉的开关固定成原值，指纹逐位不变。

## 为什么

用户 12-23 令清理各步开关：大部分册都开的、过期的删掉，行为固定成原值。可是有的字段**取缺省值时也进参数指纹**
（开关清理底表「缺省值进指纹」列＝进），删掉字段参数 dump 就少一个键，`params_hash` 变，全部册从这一步起过期。
收尾步早有一套（`steps/seed_admit_params_tables.py` 的 `_RETIRED`／`_CONSTANTS`，11-24 收 68 个门槛），本表把它提成
全步骤共用，各步代码不用改。方案：ai-team `domain/CV/CV0/开关清理-1223/退役键机制-方案.md`。

## 三处接入

1. **读配置**（`check_layer`）：组、书、册各层（`book_config.effective_book_dict`）、管线 yaml 与套书缺省
   （`pipeline.base_params`）、运行覆盖与交单 params（`pipeline.resolve_params`）、页级开关表的 `set`
   （`page_switch.load`）：写的值等于登记值 → 丢掉；不等 → 报错（不让某本书写着的开关悄悄失效）。
2. **算指纹**（`hash_extra`）：`engine.params_hash`／`param_parts` 里把 `in_dump="always"` 的项按登记值补回 dump，
   哈希与退役前逐位相同。普通 dump（重建参数用）不补。
3. **到期自动清**：`tests/core/test_retired_params.py` 比 `step_version` 与该步当前 `spec.version`：该步版本升了
   （全册本来就要从这一步过期），它名下的退役项必须删掉，不删测试红。退役键再出现在参数字段里也红（不许复活）。

本表只管参数哈希；删开关时一并删掉的代码分支，照旧要 `scripts/code_equiv.py check` 逐字节同才登 code_equiv。
登记前跑 `scripts/retired_check.py`：全库每册合层后的生效值都等于登记值、新旧 `params_hash` 逐册逐步 0 差。

条件进 dump 的字段（随别的开关才进）不收，只收 always／never 两种。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Retired:
    value: object
    #: 退役前这个键取 `value` 时进不进参数 dump：always（补回）／never（只做读配置校验）。
    in_dump: str
    #: 登记时该步的 `spec.version`；该步版本一升，这一项必须删（测试守着）。
    step_version: str
    #: 哪一版 cv 起退役（写进报错消息）。
    since: str
    #: 出处：盘点表行或 PR。
    why: str


_AR = "CV4 开关清理 12-23：align_ref 固定开（盘点 ai-team domain/CV/CV4/开关清理-1223/盘点.tsv；全库生效值全同）"

#: `"步.字段"` → 退役项。缺省为空：没有退役项时一切与旧版逐位相同。
_BD = "开关清理 12-23：全库 25 册自由版式没有一册改过，收成 steps/block_detect.py 里的常量（ai-team domain/CV/CV0/开关清理-1223/总表.md）"

_CD = "CV4 开关清理 12-23：context_decide 固定为原缺省值（盘点 ai-team domain/CV/CV4/开关清理-1223/盘点.tsv）"
_DG = "CV4 开关清理 12-23：decide_gate 固定为原缺省值（盘点 ai-team domain/CV/CV4/开关清理-1223/盘点.tsv）"
_LATE = "CV3 12-22 删开关、行为固化为缺省开"
_BDET = "开关清理 12-23 CV1 盘点（border_detect，缺省值不进指纹、全库生效值＝缺省）"
_SDET = "开关清理 12-23 CV1 盘点（seal_detect，缺省值不进指纹、全库生效值＝缺省）"
_ALW = "开关清理 12-23 CV1 盘点（缺省值进指纹的一组，全库生效值＝缺省）"

_GM = "开关清理 12-23 CV3 批 4（glyph_match，全库 1365 册都取缺省、缺省值进指纹；盘点 ai-team domain/CV/CV3/开关清理-1223/盘点.tsv）"

RETIRED: dict[str, Retired] = {
    "glyph_match.exclude_self": Retired(True, "always", "1.1", "0.12.22", _GM),
    "glyph_match.batch_knn": Retired(True, "always", "1.1", "0.12.22", _GM),
    "align_ref.agree_as_unsure": Retired(True, "never", "2.9", "0.12.22", _AR),
    "align_ref.alt_more": Retired(True, "never", "2.9", "0.12.22", _AR),
    "align_ref.coord_neighbor": Retired(True, "always", "2.9", "0.12.22", _AR),
    "align_ref.coord_ref_hint": Retired(True, "never", "2.9", "0.12.22", _AR),
    "align_ref.edge_noref": Retired(True, "never", "2.9", "0.12.22", _AR),
    "align_ref.gap_hint": Retired(True, "never", "2.9", "0.12.22", _AR),
    "align_ref.gap_noref": Retired(True, "never", "2.9", "0.12.22", _AR),
    "align_ref.lib_gate": Retired(True, "always", "2.9", "0.12.22", _AR),
    "block_detect.bg_win": Retired(51, "always", "1.10", "0.12.20", _BD),
    "block_detect.ink_ratio": Retired(0.72, "always", "1.10", "0.12.20", _BD),
    "block_detect.n_strips": Retired(8, "always", "1.10", "0.12.20", _BD),
    "block_detect.fill": Retired(0.8, "always", "1.10", "0.12.20", _BD),
    "block_detect.run": Retired(0.65, "always", "1.10", "0.12.20", _BD),
    "block_detect.min_votes": Retired(3, "always", "1.10", "0.12.20", _BD),
    "block_detect.frame_votes": Retired(4, "always", "1.10", "0.12.20", _BD),
    "block_detect.div_reach": Retired(0.95, "always", "1.10", "0.12.20", _BD),
    "block_detect.div_cov": Retired(0.4, "always", "1.10", "0.12.20", _BD),
    "block_detect.div_gap": Retired(150, "always", "1.10", "0.12.20", _BD),
    "block_detect.auto_vsplit": Retired(False, "always", "1.10", "0.12.20", _BD),
    "block_detect.split_depth": Retired(3, "always", "1.10", "0.12.20", _BD),
    "block_detect.banxin_min": Retired(20, "always", "1.10", "0.12.20", _BD),
    "block_detect.banxin_line": Retired(0.04, "always", "1.10", "0.12.20", _BD),
    "block_detect.banxin_pad": Retired(1, "always", "1.10", "0.12.20", _BD),
    "block_detect.banxin_gap": Retired(0.35, "always", "1.10", "0.12.20", _BD),
    "block_detect.banxin_gap_max": Retired(100, "always", "1.10", "0.12.20", _BD),
    "block_detect.rectify": Retired(True, "always", "1.10", "0.12.20", _BD),
    "block_detect.rectify_splits": Retired(True, "always", "1.10", "0.12.20", _BD),
    "block_detect.frame_snap": Retired(True, "always", "1.10", "0.12.20", _BD),
    "block_detect.frame_pad": Retired(2, "always", "1.10", "0.12.20", _BD),
    "block_detect.split_pad": Retired(0, "always", "1.10", "0.12.20", _BD),
    "block_detect.split_snap": Retired(80, "always", "1.10", "0.12.20", _BD),
    "decide_gate.shift_run_min": Retired(3, "always", "1.0", "0.12.20", _DG),
    "decide_gate.unanchored_min": Retired(3, "always", "1.0", "0.12.20", _DG),
    "decide_gate.rare_freq_max": Retired(5, "always", "1.0", "0.12.20", _DG),
    "decide_gate.partner_freq_min": Retired(20, "always", "1.0", "0.12.20", _DG),
    "decide_gate.check_group": Retired(False, "always", "1.0", "0.12.20", _DG),
    "decide_gate.check_invariants": Retired(True, "never", "1.0", "0.12.20", _DG),
    "context_decide.agree_as_unsure": Retired(True, "never", "1.0", "0.12.20", _CD),
    "context_decide.open_set_ref": Retired(True, "never", "1.0", "0.12.20", _CD),
    # 0.12.12 删开关时漏登、被静默丢掉的两个（GM 来信 #173，CV0 12-29 补登；各工作区写的都是 true）
    "align_ref.coord_consensus_not_same": Retired(True, "never", "2.9", "0.12.12", _LATE),
    "context_decide.consensus_as_unsure": Retired(True, "never", "1.0", "0.12.12", _LATE),
    # --- border_detect（CV1 12-23 开关清理第一批：缺省时不进 dump、全库 1340 册生效值＝缺省）---
    "border_detect.grid_lattice_fallback": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.grid_text_fit": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.grid_pitch_auto": Retired(False, "never", "1.22", "0.12.20", _BDET),
    "border_detect.edge_text_wide": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.edge_half_col": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.top_snap_bar": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.head_raise_clip": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.vline_override_robust_slope": Retired(True, "never", "1.22", "0.12.20", _BDET),
    "border_detect.bottom_open_edge": Retired(True, "never", "1.22", "0.12.20", _BDET),
    # --- seal_detect（CV1 12-23 开关清理第一批：缺省时不进 dump、全库 1340 册生效值＝缺省）---
    "seal_detect.halftone": Retired(True, "never", "1.5", "0.12.20", _SDET),
    "seal_detect.big_seal_min_score": Retired(0.28, "never", "1.5", "0.12.20", _SDET),
    "seal_detect.big_seal_min_cover": Retired(0.5, "never", "1.5", "0.12.20", _SDET),
    "seal_detect.big_seal_width": Retired([0.28, 0.44], "never", "1.5", "0.12.20", _SDET),
    "seal_detect.big_seal_top": Retired(0.075, "never", "1.5", "0.12.20", _SDET),
    # --- 缺省值进指纹的退役（CV1 12-23：全库生效值＝缺省、无人改过；always＝指纹里补回原值，params_hash 逐位不变）---
    "page_survey.ratio_high": Retired(1.3, "always", "1.0", "0.12.20", _ALW),
    "page_survey.ratio_low": Retired(0.7, "always", "1.0", "0.12.20", _ALW),
    "invert_detect.min_flipped": Retired(2, "always", "1.2", "0.12.20", _ALW),
    "border_detect.expected_cols": Retired(None, "always", "1.22", "0.12.20", _ALW),
    "border_detect.pitch_rescue": Retired(True, "always", "1.22", "0.12.20", _ALW),
    "border_detect.head_raise_fit": Retired(True, "always", "1.22", "0.12.20", _ALW),
    "border_detect.inner_pull": Retired(True, "always", "1.22", "0.12.20", _ALW),
    "seal_detect.min_peak": Retired(20.0, "always", "1.5", "0.12.20", _ALW),
    "seal_detect.min_cover": Retired(0.5, "always", "1.5", "0.12.20", _ALW),
    "seal_detect.min_score": Retired(0.25, "always", "1.5", "0.12.20", _ALW),
    "border_detect_gate.bend_w80_max_gate": Retired(24.0, "always", "1.4", "0.12.20", _ALW),
    "border_detect_gate.grid_overrides_skip": Retired(True, "always", "1.4", "0.12.20", _ALW),
    "border_detect_gate.grid_line_cover": Retired(0.5, "always", "1.4", "0.12.20", _ALW),
    "border_detect_gate.no_frame_skip": Retired(True, "always", "1.4", "0.12.20", _ALW),
}

# ---- CV3 识字（开关清理 12-23，盘点：ai-team domain/CV/CV3/开关清理-1223/盘点.tsv）-----------------------------
_CT = "开关清理 12-23（CV3）：cell_traits 全库 1,365 册生效值都是缺省，固定为现值（ai-team domain/CV/CV3/开关清理-1223/盘点.tsv）"
RETIRED.update({
    "cell_traits.enabled": Retired(True, "always", "0.1", "0.12.20", _CT),
    "cell_traits.same_min_ref": Retired(3, "always", "0.1", "0.12.20", _CT),
    "cell_traits.same_margin": Retired(2, "always", "0.1", "0.12.20", _CT),
    "cell_traits.alt_columns": Retired(True, "never", "0.1", "0.12.20", _CT),
    "cell_traits.cellq": Retired(True, "always", "0.1", "0.12.20", _CT),
    "cell_traits.p_map": Retired(True, "always", "0.1", "0.12.20", _CT),
})

# ---- CV3 识字·收尾与 3b／3c（开关清理 12-23，盘点：ai-team domain/CV/CV3/开关清理-1223/盘点.tsv）----------------
_GA = "开关清理 12-23（CV3）：全库 1,365 册生效值都是缺省，固定为现值（ai-team domain/CV/CV3/开关清理-1223/盘点.tsv）"
RETIRED.update({
    "glyph_analyzer.topk": Retired(5, "always", "0.3", "0.12.20", _GA),
    "glyph_analyzer.oog_norm": Retired(True, "never", "0.3", "0.12.20", _GA),
    "glyph_analyzer.alt_columns": Retired(True, "never", "0.3", "0.12.20", _GA),
    "glyph_analyzer.cand_src": Retired(True, "never", "0.3", "0.12.20", _GA),
    "glyph_analyzer.carve": Retired("", "never", "0.3", "0.12.20", _GA),
    "glyph_near.alt_columns": Retired(True, "never", "0.2", "0.12.20", _GA),
    "glyph_candidate.alt_columns": Retired(True, "never", "0.1", "0.12.20", _GA),
})


#: 早删、没有固定值的键（各书写的值不一，进不了上面的表）：写了只提示、不停跑（`core/unknown_params.py`）。
#: 删掉时起就不再生效，这里只为旧配置不被「不认键」拦下。`"步.字段"` → 出处。
DROPPED: dict[str, str] = {
    "char_decide.group_flow_ref_alias": "0.10.0 删（#2158 清理形近字组旧代码）。注意：全唐文册配置还写着 {間:閒}，自那版起不生效",
    "char_decide.ji_yi_si_review": "并进 group_flow（group_flow-S6）后删；库里只见 true",
    "char_decide.ji_yi_si_ctx_rule": "并进 group_flow（group_flow-S6）后删；库里只见 true",
}


class RetiredParamError(ValueError):
    """配置里写了退役参数的非登记值。消息直接给人看。"""


def _same(a, b) -> bool:
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return list(a) == list(b)
    return a == b


def check_layer(params: dict | None, where: str, mismatched: list | None = None) -> dict | None:
    """一层 `{步: {字段: 值}}`：退役键写了登记值就去掉，写了别的值报错。没有退役项、或这层没写退役键 → 原样返回。

    给了 `mismatched`（列表）：值不同的不报错，也去掉，记成 `(步.字段, 写的值, 固定值, 起始版本)` 交调用方提示
    （只有页级开关表这么用：旧行要留给旧版 cv 重放，删了会改旧 pin 的结果）。"""
    if not RETIRED or not isinstance(params, dict):
        return params
    out = None
    for sid, kv in params.items():
        if not isinstance(kv, dict):
            continue
        for k in list(kv):
            r = RETIRED.get(f"{sid}.{k}")
            if r is None:
                continue
            v = kv[k]
            if v is not None and not _same(v, r.value):
                if mismatched is not None:
                    mismatched.append((f"{sid}.{k}", v, r.value, r.since))
                else:
                    raise RetiredParamError(
                    f"{where}：{sid}.{k} 从 cv {r.since} 起已退役，行为固定为 {r.value!r}（{r.why}）；"
                    f"这层写的是 {v!r}，不再生效。这个键已退役，删掉这一行即可；确实要这个值的书请找 CV0（改归「按书属性」）。")
            if out is None:
                out = {s: dict(x) if isinstance(x, dict) else x for s, x in params.items()}
            out[sid].pop(k, None)
    return params if out is None else out


def hash_extra(step_id: str) -> dict:
    """该步要补回参数 dump 的退役键 `{字段: 值}`（只在算指纹时补）。"""
    if not RETIRED:
        return {}
    pre = f"{step_id}."
    return {k[len(pre):]: r.value for k, r in RETIRED.items() if k.startswith(pre) and r.in_dump == "always"}


_TYPE_TO_STEP: dict[type, str] | None = None


def step_of_params(params) -> str | None:
    """参数对象 → 步 id（按参数类型；同一类型被多步共用时取不到，返回 None，不补键）。"""
    global _TYPE_TO_STEP
    if not RETIRED:
        return None
    if _TYPE_TO_STEP is None:
        from .step import STEPS
        seen: dict[type, list[str]] = {}
        for sid, s in STEPS.items():
            seen.setdefault(s.spec.params, []).append(sid)
        _TYPE_TO_STEP = {t: ids[0] for t, ids in seen.items() if len(ids) == 1}
    return _TYPE_TO_STEP.get(type(params))


def problems() -> list[str]:
    """表自查（测试用）：步要存在、字段不许复活、版本要对得上、in_dump 只收两种。"""
    from .step import STEPS
    out = []
    for key, r in RETIRED.items():
        sid, _, k = key.partition(".")
        if sid not in STEPS:
            out.append(f"{key}：没有步骤 {sid}")
            continue
        spec = STEPS[sid].spec
        if k in spec.params.model_fields:
            out.append(f"{key}：字段还在参数模型里（退役键不许复活／没删干净）")
        if r.in_dump not in ("always", "never"):
            out.append(f"{key}：in_dump 只能是 always／never，是 {r.in_dump!r}")
        if str(r.step_version) != str(spec.version):
            out.append(f"{key}：登记时 {sid} 是 {r.step_version}，现在 {spec.version}——该步已整体过期，删掉这一项")
        if r.in_dump == "always":
            owners = [x for x, st in STEPS.items() if st.spec.params is spec.params]
            if len(owners) != 1:
                out.append(f"{key}：参数类型被 {owners} 共用，算指纹时分不出是哪一步，不能登 always")
    return out

_CWB = "开关清理 12-23（CV2）：全库没有一册改过，收成 steps/{}.py 里的代码常量（ai-team domain/CV/A22/开关清理-1223/）"
RETIRED.update({
    "column_warp.body_pad": Retired(0.0, "always", "2.0", "0.12.20", _CWB.format("column_warp")),
    "column_warp.bottom_pad": Retired(40.0, "always", "2.0", "0.12.20", _CWB.format("column_warp")),
    "column_warp.head_pad": Retired(30.0, "always", "2.0", "0.12.20", _CWB.format("column_warp")),
    "column_warp.ink_threshold": Retired(128, "always", "2.0", "0.12.20", _CWB.format("column_warp")),
    "column_warp.min_blob_area": Retired(6, "always", "2.0", "0.12.20", _CWB.format("column_warp")),
    "column_warp.side_floor_look": Retired(0.25, "always", "2.0", "0.12.20", _CWB.format("column_warp")),
    "column_band.ink_threshold": Retired(128, "always", "1.1", "0.12.20", _CWB.format("column_band")),
})
_CG = "开关清理 12-23（CV2）：全库没有一册改过，收成 gates/cut_gate.py 里的代码常量（ai-team domain/CV/A22/开关清理-1223/）"
RETIRED.update({
    "cut_gate.aspect_hi": Retired(1.6, "never", "1.0", "0.12.20", _CG),
    "cut_gate.aspect_lo": Retired(0.42, "never", "1.0", "0.12.20", _CG),
    "cut_gate.aspect_ring_min": Retired(0.15, "never", "1.0", "0.12.20", _CG),
    "cut_gate.aspect_ring_pct": Retired(0.09, "never", "1.0", "0.12.20", _CG),
    "cut_gate.cut_probe_margin": Retired(60, "always", "1.0", "0.12.20", _CG),
    "cut_gate.edge_ink_pct": Retired(0.07, "never", "1.0", "0.12.20", _CG),
    "cut_gate.foreign_nb_min": Retired(0.1, "always", "1.0", "0.12.20", _CG),
    "cut_gate.foreign_out_min": Retired(0.03, "always", "1.0", "0.12.20", _CG),
    "cut_gate.frame_line_rows": Retired(3, "always", "1.0", "0.12.20", _CG),
    "cut_gate.frame_residue_min_run": Retired(3, "always", "1.0", "0.12.20", _CG),
    "cut_gate.height_dev_min_n": Retired(5, "never", "1.0", "0.12.20", _CG),
    "cut_gate.narrow_ratio": Retired(0.75, "always", "1.0", "0.12.20", _CG),
    "cut_gate.seam_band_pad": Retired(1, "never", "1.0", "0.12.20", _CG),
    "cut_gate.side_floor_max": Retired(0.045, "always", "1.0", "0.12.20", _CG),
    "cut_gate.stamp_noise_max": Retired(0.007, "always", "1.0", "0.12.20", _CG),
    "cut_gate.wide_pair_aspect": Retired(1.5, "never", "1.0", "0.12.20", _CG),
    "cut_gate.wide_pair_h": Retired(0.6, "never", "1.0", "0.12.20", _CG),
    "cut_gate.width_tol": Retired(0.15, "always", "1.0", "0.12.20", _CG),
    "cut_gate.cut_inward_inner_rule": Retired(True, "never", "1.0", "0.12.20", _CG),
})

# ── CV2 自由版式三步（分支 cv2/retire-free-layout，开关清理 12-23）──
_FL = "开关清理 12-23（CV2）：全库 25 册自由版式没有一册改过，收成 steps/{}.py 里的代码常量（ai-team domain/CV/A22/开关清理-1223/）"
RETIRED.update({
    "column_trace.bg_win": Retired(51, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.break_frac": Retired(0.5, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.break_inset": Retired(8, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_bridge": Retired(41, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_center": Retired(0.5, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_cover": Retired(1.0, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_cross": Retired(2.0, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_dash": Retired(11, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_line_bonus": Retired(3.0, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_reg": Retired(4.0, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_rule_min": Retired(0.65, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_seam_band": Retired(0.15, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_snap": Retired(0.3, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.ink_ratio": Retired(0.72, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.min_speck": Retired(15, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.pitch_max": Retired(300, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.pitch_min": Retired(80, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.ruled_cover": Retired(3.0, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.ruled_reg": Retired(4.0, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.sample_step": Retired(4, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.seam_band": Retired(0.18, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.spine_margin": Retired(150, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid": Retired(True, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.grid_fixed_ends": Retired(True, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.pitch_prior": Retired(None, "always", "1.8", "0.12.20", _FL.format("column_trace")),
    "column_trace.ruled_width": Retired([0.5, 1.2], "always", "1.8", "0.12.20", _FL.format("column_trace")),
})
RETIRED.update({
    "cell_cut.bg_win": Retired(51, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.big_ratio": Retired(1.45, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.break_pad": Retired(6, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.edge_band": Retired(25, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.edge_line": Retired(150, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.ink_ratio": Retired(0.72, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.min_speck": Retired(15, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.mixed_below": Retired(0.5, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
    "cell_cut.use_ocr": Retired(True, "always", "1.5", "0.12.20", _FL.format("cell_cut")),
})
RETIRED.update({
    "free_to_cells.bg_win": Retired(51, "always", "1.0", "0.12.20", _FL.format("free_to_cells")),
    "free_to_cells.break_pad": Retired(6, "always", "1.0", "0.12.20", _FL.format("free_to_cells")),
    "free_to_cells.edge_band": Retired(25, "always", "1.0", "0.12.20", _FL.format("free_to_cells")),
    "free_to_cells.edge_line": Retired(150, "always", "1.0", "0.12.20", _FL.format("free_to_cells")),
    "free_to_cells.ink_ratio": Retired(0.72, "always", "1.0", "0.12.20", _FL.format("free_to_cells")),
    "free_to_cells.pad": Retired(2, "always", "1.0", "0.12.20", _FL.format("free_to_cells")),
})

_CS = "开关清理 12-23（CV2）：全库没有一册改过，收成 {}（ai-team domain/CV/A22/开关清理-1223/）"
RETIRED.update({
    "cell_shrink.min_ink_ratio": Retired(0.01, "always", "1.26", "0.12.20", _CS.format("steps/cell_shrink.py 里的代码常量")),
    "cell_shrink.tail_one_abs": Retired(True, "always", "1.26", "0.12.20", _CS.format("steps/cell_shrink.py 里的代码常量")),
    "cell_shrink.jiazhu_from_step3": Retired(True, "always", "1.26", "0.12.20", _CS.format("steps/cell_shrink.py 里的代码常量")),
    "cell_shrink.long_rule_outer_only": Retired(True, "always", "1.26", "0.12.20", _CS.format("steps/cell_shrink.py 里的代码常量")),
    "cell_shrink.own_ink_trim": Retired(True, "always", "1.26", "0.12.20", _CS.format("steps/cell_shrink.py 里的代码常量")),
})

_CE = "开关清理 12-23（CV2）：全库没有一册改过，收成 steps/{}.py 里的代码常量（ai-team domain/CV/A22/开关清理-1223/）"
RETIRED.update({
    "column_end.ink_threshold": Retired(128, "always", "1.0", "0.12.20", _CE.format("column_end")),
    "column_end.b_margin": Retired(True, "always", "1.0", "0.12.20", _CE.format("column_end")),
    "column_end.e_fringe_max": Retired(4, "always", "1.0", "0.12.20", _CE.format("column_end")),
    "column_end.inset_char_veto": Retired(True, "never", "1.0", "0.12.20", _CE.format("column_end")),
})
RETIRED.update({
    "column_geometry.bottom_slack": Retired(16.0, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.hint_dash_gap_min_frac": Retired(1.2, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.hint_dash_merge_frac": Retired(0.25, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.hint_dash_run_max_frac": Retired(0.3, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.ink_threshold": Retired(128, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.period_prior_tol": Retired(0.1, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.span_ink": Retired(0.05, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.span_margin": Retired(0.5, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.top_flush_min_frac": Retired(0.25, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.width_tol": Retired(0.15, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.col_kind_guess": Retired(True, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
    "column_geometry.col_kind_route": Retired(True, "always", "1.0", "0.12.20", _CE.format("column_geometry")),
})

# ---- CV1 合并① 门上重复的 expected_cols（12-24，CV0 定顺序；ai-team domain/CV/CV1/开关清理-1223/合并方案-①expected_cols.md）----
_EC = "合并①（CV1 12-24）：border_detect_gate.expected_cols 全库 1,340 册都没设（None＝取书级 expected_cols），去掉字段；指纹里补回原值 None"
RETIRED.update({
    "border_detect_gate.expected_cols": Retired(None, "always", "1.4", "0.12.21", _EC),
})

_JL = "开关清理 12-24（CV2）：全库各册显式写的都是 true（与缺省同值）、近 7000 单交单没有带它的，固定为开；写 false 会报错（这个键已退役，删掉即可）（ai-team domain/CV/A22/开关清理-1223/jiazhu_lone系与height_dev-处理清单-1224.md）"
RETIRED.update({
    "cut_gate.jiazhu_lone": Retired(True, "never", "1.0", "0.12.22", _JL),
    "cut_gate.jiazhu_lone_roster": Retired(True, "never", "1.0", "0.12.22", _JL),
})
_HE = "开关清理 12-24（CV2）：全库没有一册写过 360 以外的值（WYG 核过册／组／书层与页级，CV2 查过页级表），收成 steps/column_warp.py 里的代码常量 HEAD_EXTEND（ai-team domain/CV/A22/开关清理-1223/）"
RETIRED.update({
    "column_warp.head_extend": Retired(360.0, "never", "2.0", "0.12.22", _HE),
})

_RS_LAT = "开关清理 12-26（CV2 批 1）：CV0 已定禁用的 row_segment.lattice 组 7 项，全库 1340 册皆取缺省、零配置／页开关／交单启用，固定关"
_RS_ON = "开关清理 12-26（CV2 批 1）：12-21 改缺省开的 row_segment 开关，全库 1340 册生效值全为 true、零册写 false、零页开关表引用，固定开"
RETIRED.update({
    "row_segment.lattice": Retired(False, "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.lattice_win": Retired(0.6, "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.lattice_per_win": Retired(4, "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.lattice_max_mult": Retired(4.0, "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.lattice_keep": Retired(0.0, "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.lattice_judge": Retired("", "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.lattice_n_alt": Retired(False, "never", "1.59", "0.12.45", _RS_LAT),
    "row_segment.boundary_net_mixed": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.dp_fail_ink_cut": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.thin_strip_fix": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.end_ink_absorb": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.jiazhu_wide_guard": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.slots_frame_period": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.header_ref_flag": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.roster_title_dp_guard": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.forced_jz_net_veto": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
    "row_segment.straight_seam_ink": Retired(True, "never", "1.59", "0.12.45", _RS_ON),
})

_RS_B2_OFF = "开关清理 12-26（CV2 批 2）：全仓配置／页开关表／bench 零启用的 row_segment 死开关（alt_k 4 项），固定关"
_RS_B2_ON = "开关清理 12-26（CV2 批 2）：缺省开的 row_segment 开关（roster_frag_fix、roster_dense_refit、layout_raise_box、frame_edge_rules、end_band_clamp），全库零册写 false、零页开关表引用，固定开"
_CB_B2_ON = "开关清理 12-26（CV2 批 2）：缺省开的 column_band.rule_keep_blobs，全库零册写 false，固定开"
_CG_B2_OFF = "开关清理 12-26（CV2 批 2）：全库零启用的 cut_gate 死开关（end_frame_hold_rows、wide_pair_hold），固定关"
RETIRED.update({
    "row_segment.alt_k": Retired(0, "never", "1.59", "0.12.45", _RS_B2_OFF),
    "row_segment.alt_origins": Retired(["col_slots"], "never", "1.59", "0.12.45", _RS_B2_OFF),
    "row_segment.alt_trigger": Retired("suspect", "never", "1.59", "0.12.45", _RS_B2_OFF),
    "row_segment.alt_judge": Retired("", "never", "1.59", "0.12.45", _RS_B2_OFF),
    "row_segment.roster_frag_fix": Retired(True, "never", "1.59", "0.12.45", _RS_B2_ON),
    "row_segment.roster_dense_refit": Retired(True, "never", "1.59", "0.12.45", _RS_B2_ON),
    "row_segment.layout_raise_box": Retired(True, "never", "1.59", "0.12.45", _RS_B2_ON),
    "row_segment.frame_edge_rules": Retired(True, "never", "1.59", "0.12.45", _RS_B2_ON),
    "row_segment.end_band_clamp": Retired(True, "never", "1.59", "0.12.45", _RS_B2_ON),
    "column_band.rule_keep_blobs": Retired(True, "never", "1.1", "0.12.45", _CB_B2_ON),
    "cut_gate.end_frame_hold_rows": Retired(0, "never", "1.0", "0.12.45", _CG_B2_OFF),
    "cut_gate.wide_pair_hold": Retired(False, "never", "1.0", "0.12.45", _CG_B2_OFF),
})

_CG_B5_OFF = "开关清理 12-26（CV2 批 5）：全库 1365 册零覆写／零页开关表／零外部调用的 cut_gate 死开关，固定关"
_CG_B5_CONST = "开关清理 12-26（CV2 批 5）：全库 1365 册零覆写／零页开关表／零外部调用的 cut_gate 阈值，收成 gates/cut_gate.py 常量"
RETIRED.update({
    "cut_gate.jiazhu_frac_min": Retired(0.25, "always", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.double_width_ratio": Retired(0.0, "always", "1.0", "0.12.46", _CG_B5_OFF),
    "cut_gate.narrow_reject": Retired(False, "always", "1.0", "0.12.46", _CG_B5_OFF),
    "cut_gate.touching_min": Retired(1, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.improvable_min": Retired(1, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.short_cell_ratio": Retired(0.0, "never", "1.0", "0.12.46", _CG_B5_OFF),
    "cut_gate.jiazhu_seam_off": Retired(0.0, "never", "1.0", "0.12.46", _CG_B5_OFF),
    "cut_gate.seam_band_frac": Retired(0.7, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.nonchar_thick_max": Retired(0.005, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.nonchar_stroke_pct": Retired(0.12, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.edge_ink_min": Retired(0.0, "never", "1.0", "0.12.46", _CG_B5_OFF),
    "cut_gate.overlap_ratio": Retired(0.1, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.end_frame_rows": Retired(1, "never", "1.0", "0.12.46", _CG_B5_CONST),
    "cut_gate.ring_flag_min": Retired(0.0, "never", "1.0", "0.12.46", _CG_B5_OFF),
})

_CS_B3_ON = "开关清理 12-26（CV2 批 3）：全库 1365 册生效值全为 true、零册写 false、零套书缺省覆写的 cell_shrink 开关（blank_frame_keep、frame_band_dense、frame_line_tail_all、manual_ink_fit_foreign），固定开"
_CS_B3_OFF = "开关清理 12-26（CV2 批 3）：全库 1365 册生效值全为 false、零启用的 cell_shrink 死开关（rebinarize、manual_fit_clamp），固定关"
RETIRED.update({
    "cell_shrink.blank_frame_keep": Retired(True, "always", "1.26", "0.12.46", _CS_B3_ON),
    "cell_shrink.frame_band_dense": Retired(True, "always", "1.26", "0.12.46", _CS_B3_ON),
    "cell_shrink.frame_line_tail_all": Retired(True, "always", "1.26", "0.12.46", _CS_B3_ON),
    "cell_shrink.manual_ink_fit_foreign": Retired(True, "always", "1.26", "0.12.46", _CS_B3_ON),
    "cell_shrink.rebinarize": Retired(False, "never", "1.26", "0.12.46", _CS_B3_OFF),
    "cell_shrink.manual_fit_clamp": Retired(False, "never", "1.26", "0.12.46", _CS_B3_OFF),
})

_RS_B4_DEAD = "开关清理 12-26（CV2 批 4）：全库 1340 册生效值均等于缺省、零页开关表、零交单覆写、缺省不进指纹的 row_segment 开关"
RETIRED.update({
    "row_segment.adopt_rel_min": Retired(0.0, "never", "1.59", "0.12.46", _RS_B4_DEAD),
    "row_segment.jiazhu_cc_min": Retired(500, "never", "1.59", "0.12.46", _RS_B4_DEAD),
    "row_segment.jiazhu_seam_snap": Retired(0.1, "never", "1.59", "0.12.46", _RS_B4_DEAD),
    "row_segment.jiazhu_left_solo": Retired(False, "never", "1.59", "0.12.46", _RS_B4_DEAD),
})

_RS_B6A_CONST = "开关清理 12-26（CV2 批 6A）：全库 1340 册零覆写、零交单、零页开关表的 row_segment 内部阈值，收成模块常量"
_RS_B6A_ALWAYS = "开关清理 12-26（CV2 批 6A）：全库 1340 册零覆写、零交单、零页开关表的 row_segment 恒值字段（always＝指纹里补回原值，params_hash 逐位不变）"
_RS_B6A_DEAD = "开关清理 12-26（CV2 批 6A）：全库 1340 册生效值均等于缺省、零交单、零页开关表的 row_segment 开关"
RETIRED.update({
    # 10 cover_tpl_* 阈值 + cover_tpl_always（收成 _COVER_TPL_DEFAULTS / 固定 False）
    "row_segment.cover_tpl_cols": Retired(5, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_head": Retired("欽定四庫全書", "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_clean_pitch": Retired(1.45, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_max_cost": Retired(0.85, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_max_cell_cost": Retired(0.95, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_head_cap": Retired(1.4, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_max_out": Retired(0.25, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_max_bar": Retired(8.0, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_shift_margin": Retired(0.03, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_gain": Retired(0.05, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.cover_tpl_always": Retired(False, "never", "1.59", "0.12.46", _RS_B6A_DEAD),
    # 2 big_head_* 阈值（收成 BIG_HEAD_MAX_ROWS / BIG_HEAD_MIN_W）
    "row_segment.big_head_max_rows": Retired(2.2, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.big_head_min_w": Retired(0.55, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    # 2 boundary_net_* 阈值（沿用 impl/keben/boundary_net.py 里的 P_NEW_MIN / SWAP_P_ADD）
    "row_segment.boundary_net_pmin": Retired(0.0, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    "row_segment.boundary_net_swap_padd": Retired(0.3, "never", "1.59", "0.12.46", _RS_B6A_CONST),
    # 4 in_dump=always 恒值字段
    "row_segment.dash_blank": Retired(False, "always", "1.59", "0.12.46", _RS_B6A_ALWAYS),
    "row_segment.dash_h_frac": Retired(0.3, "always", "1.59", "0.12.46", _RS_B6A_ALWAYS),
    "row_segment.dash_w_frac": Retired(0.25, "always", "1.59", "0.12.46", _RS_B6A_ALWAYS),
    "row_segment.only_admitted": Retired(True, "always", "1.59", "0.12.46", _RS_B6A_ALWAYS),
    # 5 零覆写死开关 / 恒开开关
    "row_segment.manual_follow_window": Retired(False, "never", "1.59", "0.12.46", _RS_B6A_DEAD),
    "row_segment.blank_column_bars": Retired(False, "never", "1.59", "0.12.46", _RS_B6A_DEAD),
    "row_segment.slots_scale": Retired({}, "never", "1.59", "0.12.46", _RS_B6A_DEAD),
    "row_segment.short_cell_retry": Retired(True, "never", "1.59", "0.12.46", _RS_B6A_DEAD),
    "row_segment.jiazhu_rows": Retired(True, "never", "1.59", "0.12.46", _RS_B6A_DEAD),
})

_CG_B6B = "开关清理 12-26（CV2 批 6B）：全库 1365 册零覆写、零页开关表、零交单覆写、无外部调用且无条件不进指纹的 cut_gate 开关"
_CS_B6B = "开关清理 12-26（CV2 批 6B）：全库 1365 册零覆写、零页开关表、零交单覆写、无外部调用的 cell_shrink 开关"
_GEO_B6B = "开关清理 12-26（CV2 批 6B）：全库 1340 册零覆写、零页开关表、零交单覆写、无外部调用的 column_geometry 开关"
RETIRED.update({
    # cut_gate (35 -> 27)
    "cut_gate.judge_net": Retired("", "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.judge_min": Retired(0.02, "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.foreign_hold_min_own_h": Retired(0.45, "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.foreign_blob": Retired(False, "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.quality_hold_heads": Retired("foreign,merge,trunc", "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.quality_keep": Retired(0.05, "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.hold_col_flags": Retired("", "never", "1.0", "0.12.46", _CG_B6B),
    "cut_gate.quality_hold_alt": Retired(True, "never", "1.0", "0.12.46", _CG_B6B),
    # cell_shrink (36 -> 33)
    "cell_shrink.strategy": Retired("component_owner", "always", "1.26", "0.12.46", _CS_B6B),
    "cell_shrink.padding_ratio": Retired(0.08, "always", "1.26", "0.12.46", _CS_B6B),
    "cell_shrink.end_frame_refit": Retired(False, "never", "1.26", "0.12.46", _CS_B6B),
    # column_geometry (17 -> 13)
    "column_geometry.hint_ignore_dash": Retired(False, "always", "1.0", "0.12.46", _GEO_B6B),
    "column_geometry.col_kind_relax_narrow": Retired(False, "never", "1.0", "0.12.46", _GEO_B6B),
    "column_geometry.col_kind_strip": Retired(False, "never", "1.0", "0.12.46", _GEO_B6B),
    "column_geometry.period_frame_check": Retired(0.12, "never", "1.0", "0.12.46", _GEO_B6B),
})

_RS_B7_ALWAYS = "开关清理 12-26（CV2 批 7）：全库 1340 册零覆写、零交单、零页开关表的 row_segment 恒值字段（always＝指纹里补回原值，params_hash 逐位不变）"
_RS_B7_DEAD = "开关清理 12-26（CV2 批 7）：全库 1340 册零覆写、零交单、零页开关表的 row_segment 缺省关开关，收成模块常量"
RETIRED.update({
    # 6 in_dump=always 恒值字段
    "row_segment.ink_threshold": Retired(128, "always", "1.59", "0.12.47", _RS_B7_ALWAYS),
    "row_segment.min_ink_ratio": Retired(0.01, "always", "1.59", "0.12.47", _RS_B7_ALWAYS),
    "row_segment.raise_tol": Retired(2.0, "always", "1.59", "0.12.47", _RS_B7_ALWAYS),
    "row_segment.detect_jiazhu": Retired(True, "always", "1.59", "0.12.47", _RS_B7_ALWAYS),
    "row_segment.seam_band": Retired(20, "always", "1.59", "0.12.47", _RS_B7_ALWAYS),
    "row_segment.detect_bottom_bar": Retired(True, "always", "1.59", "0.12.47", _RS_B7_ALWAYS),
    # 2 in_dump=never 缺省关开关
    "row_segment.jiazhu_seam_prior": Retired(0.0, "never", "1.59", "0.12.47", _RS_B7_DEAD),
    "row_segment.jiazhu_tail_widen": Retired(0.0, "never", "1.59", "0.12.47", _RS_B7_DEAD),
})

_GV_B8 = "开关清理 12-27（CV3 批 5）：全库零覆写的 A/B 开关；旧 vis1 答案看过前后文、不是只看图，混进来让证据口径不纯，Step 不再认（缓存里 legacy 记录仍在，只是不读）"
RETIRED.update({
    "glyph_vis.accept_legacy": Retired(False, "never", "0.1", "0.12.50", _GV_B8),
})

_CV3_B6_DEAD = "开关清理 12-27（CV3 批 6）：全库 D1＋guji-jobs 22,168 条任务零覆写、缺省关/空的开关，收成模块常量"
_CV3_B6_CONST = "开关清理 12-27（CV3 批 6）：全库 D1＋guji-jobs 22,168 条任务零覆写的恒值参数，收成模块常量（always＝指纹补回原值逐位不变）"
RETIRED.update({
    # glyph_match (3 never + 1 always)
    "glyph_match.same_cov": Retired(None, "never", "1.1", "0.12.50", _CV3_B6_DEAD),
    "glyph_match.same_wmax": Retired(None, "never", "1.1", "0.12.50", _CV3_B6_DEAD),
    "glyph_match.cell_budget_s": Retired(0.0, "never", "1.1", "0.12.50", _CV3_B6_DEAD),
    "glyph_match.max_candidates": Retired(5, "always", "1.1", "0.12.50", _CV3_B6_CONST),
    # cell_traits (1 always)
    "cell_traits.cellq_keep": Retired(0.3, "always", "0.1", "0.12.50", _CV3_B6_CONST),
    # glyph_ocr (1 always)
    "glyph_ocr.topk": Retired(50, "always", "0.1", "0.12.50", _CV3_B6_CONST),
    # rare_candidates (3 always)
    "rare_candidates.k": Retired(10, "always", "1.0", "0.12.50", _CV3_B6_CONST),
    "rare_candidates.struct_rerank": Retired(False, "always", "1.0", "0.12.50", _CV3_B6_CONST),
    "rare_candidates.struct_probe": Retired("", "always", "1.0", "0.12.50", _CV3_B6_CONST),
})

_CV3_B7_FT = "开关清理 12-27（CV3 批 7）：全库 D1＋guji-jobs 22,168 条任务零覆写、缺省恒开的分级查库开关，固定为开（库无 font: 条目时自动走单档；always＝指纹补回原 family_fp 逐位不变）"
RETIRED.update({
    "glyph_match.font_tier": Retired({"family_fp": "69d105d241c6"}, "always", "1.1", "0.12.50", _CV3_B7_FT),
})

_RS_S2C = "开关清理 12-28（CV2 Stage 2-C，#3021）：全库 1365 册零非缺省覆写、零交单覆写、零页开关表的 row_segment 缺省常开开关，收成模块常量"
_CG_S2C_ALWAYS = "开关清理 12-28（CV2 Stage 2-C，#3021）：全库 1365 册零非缺省覆写、零交单覆写、零页开关表的 cut_gate 恒值字段（always＝指纹补回原值逐位不变）"
_CG_S2C_NEVER = "开关清理 12-28（CV2 Stage 2-C，#3021）：全库 1365 册零非缺省覆写、零交单覆写、零页开关表的 cut_gate 缺省常开开关，收成固定逻辑"
RETIRED.update({
    # row_segment (89 -> 86)
    "row_segment.tall_cell_veto": Retired(1.55, "never", "1.59", "0.12.50", _RS_S2C),
    "row_segment.short_cell_veto": Retired(0.55, "never", "1.59", "0.12.50", _RS_S2C),
    "row_segment.period_frame_check": Retired(0.12, "never", "1.59", "0.12.50", _RS_S2C),
    # cut_gate (29 -> 26)
    "cut_gate.cut_inward_max_px": Retired(10.0, "always", "1.0", "0.12.50", _CG_S2C_ALWAYS),
    "cut_gate.foreign_ink": Retired(True, "always", "1.0", "0.12.50", _CG_S2C_ALWAYS),
    "cut_gate.seam_mask": Retired(True, "never", "1.0", "0.12.50", _CG_S2C_NEVER),
})

_RS_0102 = "开关清理 2027-01-02（CV2，用户「不要搞一堆开关」）：四部刻本逐列比过没有副作用，并进主流程、恒开"
RETIRED.update({
    "row_segment.tail_frame_regrid": Retired(True, "never", "1.59", "0.12.70", _RS_0102),
    "row_segment.ruled_blank": Retired(True, "never", "1.59", "0.12.70", _RS_0102),
    "row_segment.layout_col_check": Retired(True, "never", "1.59", "0.12.70", _RS_0102),
    "row_segment.jiazhu_forced_settle": Retired(True, "never", "1.59", "0.12.70", _RS_0102),
    "align_ref.coord_col_shift": Retired(True, "never", "2.9", "0.12.70", "开关清理 2027-01-02（CV2）：殿本總目两册 428 页新旧对位逐页相同，并进主流程、恒开"),
    "row_segment.jiazhu_seam_median": Retired(0.0, "never", "1.59", "0.12.70",
                                              "开关清理 2027-01-02（CV2）：没有书开；同一种错由夹注中缝再核（`settle_forced_center`）管，连同函数一起删"),
})
