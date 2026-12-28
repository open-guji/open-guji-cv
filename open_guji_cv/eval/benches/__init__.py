"""各 bench 的登记与实现（`eval/bench.py` 的 `register`）。新 bench 在这里加一个模块并在下面 import。

现有：`align_ref`（align-ref 4a 参照对位空参照与种子格，CV0）、`cut`（cut-2d，CV2 cut-bench）、`cut_parts`（cut-gate、cut-2e-frame、cut-2e-ink、cut-2b-band、cut-rulers，CV2）、
`cut_gate_cell`（cut-gate-cell 出口闸格级检测，CV2）、`cut_lr`（cut-lr-frame 字框左右边带框，CV2）、`cut_vol`（cut-vol 整册体检，CV2）、`cut_perturb`（cut-2a-perturb 线位扰动体检，CV2）、`cut_legacy`（切字旧集里 deprecated 的，CV2）、`decide`、`decide-gate`、`decide-groups`（CV4 decide-bench）、`near_form_admit`、
`cands`（read-3c-cands、decide-4b-ctx，CV3）、`read`（第三步 read-3a-*、read-3b-near、read-rare*，CV3）、`read_vol`（read-3a-vol、read-3d-vol 整册体检，CV3）、`read_page`（read-3a-page 实页端到端识字，CV3）、`table`（table-grid、table-cut 表格页线与格内切字）。各线接入见 ai-team `domain/CV/规范/bench统一接口-2026-11-28.md`。
"""
from . import align_ref, cands, cut, cut_denoise, cut_gate_cell, cut_legacy, cut_lr, cut_parts, cut_perturb, cut_vol, cut_warp, decide, decide_context, decide_gate, decide_rank, decide_groups, layout, layout_legacy, lib_selfcheck, near_form_admit, read, read_page, read_vol, table  # noqa: F401
