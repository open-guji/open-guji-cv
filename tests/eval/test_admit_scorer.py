# -*- coding: utf-8 -*-
"""Unit tests for policy_features, admit_scorer, train_admit_scorer, and gold_books registry."""
from __future__ import annotations

import ast
import importlib.util
import json
import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from open_guji_cv.eval.gold_book_bench import load_gold_books, wilson_ci
from open_guji_cv.eval.policy_features import (
    FEATURE_SCHEMA_VERSION,
    FEATURE_SPECS,
    FeatureSpec,
    extract_feature_vector,
    extract_labeled_row,
    feature_groups,
    feature_names,
    feature_signs,
    validate_feature_vector,
)
from open_guji_cv.steps.admit_scorer import (
    SCORECARD_FORMAT,
    CalibratedScorecard,
    ScoreContribution,
    ScoreTrace,
    score_cell,
    score_features,
)
from open_guji_cv.steps.cell_signals import (
    CandidateCtx,
    CandidateGroup,
    CandidatePairClf,
    CandidateRef,
    CandidateSnapshot,
    CellSignals,
    GeomFlags,
    SourceInfo,
    extract_cell_signals,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_FEATURES_PATH = REPO_ROOT / "open_guji_cv" / "eval" / "policy_features.py"
ADMIT_SCORER_PATH = REPO_ROOT / "open_guji_cv" / "steps" / "admit_scorer.py"
TRAIN_SCRIPT_PATH = REPO_ROOT / "scripts" / "train_admit_scorer.py"

FORBIDDEN_RUNTIME_IMPORTS = frozenset({
    "numpy",
    "scipy",
    "sklearn",
    "pandas",
    "torch",
    "cv2",
    "PIL",
    "yaml",
})


def _load_train_module() -> Any:
    spec = importlib.util.spec_from_file_location("train_admit_scorer_mod", TRAIN_SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ast_top_level_imports(path: Path) -> set[tuple[str, int]]:
    """Return `(module_root, level)` for every import/import-from node in `path`."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[tuple[str, int]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add((alias.name.split(".")[0], 0))
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            found.add((mod, node.level))
    return found


def _make_base_signal(
    *,
    cell_id: str = "96mid1ogzk:1:1:1",
    target: str = "天",
    source: SourceInfo | None = None,
    geom: GeomFlags | None = None,
    candidates: CandidateSnapshot | None = None,
    supports: frozenset[str] = frozenset(),
    risks: frozenset[str] = frozenset(),
    legacy_doubts: tuple[str, ...] = (),
    legacy_trail: tuple[tuple[str, str, str | None, str | None], ...] = (),
) -> CellSignals:
    return CellSignals(
        cell_id=cell_id,
        page=1,
        col=1,
        slot=1,
        sub=None,
        source=source or SourceInfo(ruling_class="machine", pin_level="none", pos_status="main"),
        geom=geom or GeomFlags(),
        candidates=candidates
        or CandidateSnapshot(
            lib_top=target,
            lib_top_cov=0.92,
            lib_top2="夫",
            lib_top2_cov=0.84,
            lib_gap=0.08,
            lib_verdict="same",
            lib_origin="human",
            lib_cand_count_self=40,
            ref=CandidateRef(char=target, src="ref", conv=False),
            coord=target,
        ),
        supports=supports,
        risks=risks,
        legacy_doubts=legacy_doubts,
        legacy_trail_base=(True, target, "match_ref"),
        legacy_trail=legacy_trail,
    )


def _sample_scorecard(*, threshold: float = 0.002) -> CalibratedScorecard:
    weights = tuple(
        sorted(
            (spec.name, 0.8 if spec.sign == 1 else (-0.9 if spec.sign == -1 else 0.05))
            for spec in FEATURE_SPECS
        )
    )
    return CalibratedScorecard(
        schema_version=FEATURE_SCHEMA_VERSION,
        bias=0.5,
        weights=weights,
        calib_x=(-6.0, -2.0, 0.0, 2.0, 6.0, 12.0),
        calib_y=(0.05, 0.35, 0.70, 0.94, 0.995, 0.9995),
        threshold_p_error=threshold,
        metadata=(("build", "unit_test"),),
    )


def test_runtime_modules_are_pure_stdlib_only():
    stdlib_names = set(sys.stdlib_module_names) | {"__future__"}

    for path in (POLICY_FEATURES_PATH, ADMIT_SCORER_PATH):
        imports = _ast_top_level_imports(path)
        for root, level in imports:
            assert root not in FORBIDDEN_RUNTIME_IMPORTS, f"{path.name} imports forbidden runtime dep {root!r}"
            if level == 0:
                assert root in stdlib_names or root == "open_guji_cv", (
                    f"{path.name} imports non-stdlib module {root!r}"
                )

    # Confirm Layer-3 admit_scorer does not upward-import Layer-4 eval.
    scorer_tree = ast.parse(ADMIT_SCORER_PATH.read_text(encoding="utf-8"))
    for node in ast.walk(scorer_tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "eval" not in node.module.split("."), f"admit_scorer.py must not import eval: {node.module}"
            if node.level > 0:
                assert node.module == "cell_signals", f"Unexpected relative import in admit_scorer.py: {node.module}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("open_guji_cv.eval")


def test_feature_vector_schema_and_finite_values():
    assert FEATURE_SCHEMA_VERSION == "v1"
    signs = feature_signs()
    assert len(signs) == len(FEATURE_SPECS)
    assert set(signs.values()) <= {-1, 0, 1}
    assert set(feature_names()) == set(signs)
    assert sum(len(v) for v in feature_groups().values()) == len(FEATURE_SPECS)

    # Ensure NaN/Inf upstream values are safely sanitized to finite floats.
    sig = _make_base_signal(
        candidates=CandidateSnapshot(
            lib_top="天",
            lib_top_cov=float("nan"),
            lib_gap=float("inf"),
            lib_verdict="same",
            lib_origin="human",
            lib_cand_count_self=10,
            ref=CandidateRef(char="天"),
            ctx=CandidateCtx(layered_char="天", layered_p=float("nan")),
            pair_clf=(CandidatePairClf(pair="天夫", lean="天", char="天", tier=3, p=float("inf")),),
        )
    )
    vec = extract_feature_vector(sig)
    validate_feature_vector(vec)
    assert list(vec.keys()) == list(feature_names())
    assert all(isinstance(v, float) and math.isfinite(v) for v in vec.values())
    assert vec["lib_top_cov"] == 0.0
    assert vec["lib_gap_clamped"] == 0.0
    assert vec["ctx_layered_p"] == 0.0
    assert vec["pair_clf_agree_t3"] == 1.0
    assert vec["has_pair_clf"] == 1.0
    assert vec["ind_count"] >= 3.0

    # Also test end-to-end extraction from extract_cell_signals.
    rec = {
        "id": "96mid1ogzk:1:2:3",
        "char": "天",
        "admit": True,
        "channel": "iron",
        "evidence": {
            "lib_origin": "human",
            "ledger": {"ref": ["天", "eq"], "lib": ["天", 0.95, "human"]},
        },
        "doubts": ["near_form"],
    }
    sig2 = extract_cell_signals(rec)
    vec2 = extract_feature_vector(sig2)
    validate_feature_vector(vec2)
    assert vec2["iron_match"] == 1.0
    assert vec2["has_near_form"] == 1.0
    assert vec2["n_soft_risks"] >= 1.0


def test_scorecard_validation_rejects_monotonicity_and_format_violations():
    # Positive feature with negative weight -> ValueError
    with pytest.raises(ValueError, match="Monotonicity violation"):
        CalibratedScorecard(weights=(("ind_count", -0.1),))

    # Negative feature with positive weight -> ValueError
    with pytest.raises(ValueError, match="Monotonicity violation"):
        CalibratedScorecard(weights=(("ref_oppose", 0.1),))

    # Neutral feature (sign=0) accepts both positive and negative weights
    c_pos = CalibratedScorecard(weights=(("book_has_glyph_lib", 0.2),))
    c_neg = CalibratedScorecard(weights=(("book_has_glyph_lib", -0.2),))
    assert c_pos.fingerprint() != c_neg.fingerprint()

    # Unknown feature -> ValueError
    with pytest.raises(ValueError, match="Unknown feature"):
        CalibratedScorecard(weights=(("no_such_feature", 0.5),))

    # Unsorted weights -> ValueError
    with pytest.raises(ValueError, match="strictly sorted"):
        CalibratedScorecard(weights=(("ref_exact", 0.5), ("ind_count", 0.5)))

    # Non-monotone calibration y -> ValueError
    with pytest.raises(ValueError, match="calib_y must be non-decreasing"):
        CalibratedScorecard(calib_x=(-1.0, 0.0, 1.0), calib_y=(0.2, 0.8, 0.7))

    # Non-monotone calibration x -> ValueError
    with pytest.raises(ValueError, match="calib_x must be non-decreasing"):
        CalibratedScorecard(calib_x=(1.0, 0.0), calib_y=(0.2, 0.8))

    # Invalid threshold -> ValueError
    with pytest.raises(ValueError, match="threshold_p_error"):
        CalibratedScorecard(threshold_p_error=1.5)

    # FeatureSpec sign guard
    with pytest.raises(ValueError):
        FeatureSpec("bad", 2, "g", "d")


def test_monotonicity_under_evidence_and_risk_perturbations():
    card = _sample_scorecard()

    # Start from a minimal ambiguous cell with moderate logit inside the active slope of calib.
    base = CellSignals(
        cell_id="96mid1ogzk:1:1:1",
        page=1,
        col=1,
        slot=1,
        sub=None,
        source=SourceInfo(ruling_class="machine", pin_level="none", pos_status="main"),
        geom=GeomFlags(),
        candidates=CandidateSnapshot(
            lib_top="天",
            lib_top_cov=0.60,
            lib_top2="夫",
            lib_top2_cov=0.58,
            lib_gap=0.02,
            lib_verdict="same",
            lib_origin="human",
            lib_cand_count_self=5,
            ref=CandidateRef(char=None),
        ),
        legacy_trail_base=(True, "天", "match"),
    )
    base_trace = score_cell(base, card, char="天")

    # Positive perturbations MUST NEVER increase p_error (and never decrease logit).
    positive_variants = [
        replace(base, supports=base.supports | {"sup:user_pin"}),
        replace(base, supports=base.supports | {"sup:member_pin"}),
        replace(base, candidates=replace(base.candidates, ref=CandidateRef(char="天", src="ref", conv=False))),
        replace(base, candidates=replace(base.candidates, ref=CandidateRef(char="天"), coord="天")),
        replace(base, candidates=replace(base.candidates, lib_top_cov=0.98)),
        replace(base, candidates=replace(base.candidates, lib_gap=0.15)),
        replace(base, candidates=replace(base.candidates, lib_cand_count_self=500)),
        replace(
            base,
            candidates=replace(
                base.candidates,
                pair_clf=(CandidatePairClf(pair="天夫", lean="天", tier=3, p=0.01),),
            ),
        ),
        replace(
            base,
            candidates=replace(
                base.candidates,
                ctx=CandidateCtx(layered_char="天", layered_p=0.96),
            ),
        ),
        replace(base, source=replace(base.source, channel="iron")),
    ]
    for sig_pos in positive_variants:
        tr = score_cell(sig_pos, card, char="天")
        assert tr.logit >= base_trace.logit - 1e-12
        assert tr.p_error <= base_trace.p_error + 1e-12

    # Negative/risk perturbations MUST NEVER decrease p_error (and never increase logit).
    negative_variants = [
        replace(base, candidates=replace(base.candidates, ref=CandidateRef(char="夫"))),
        replace(base, candidates=replace(base.candidates, coord="夫")),
        replace(base, candidates=replace(base.candidates, lib_verdict="unsure")),
        replace(base, candidates=replace(base.candidates, lib_verdict="diff")),
        replace(base, candidates=replace(base.candidates, lib_gap=0.004)),
        replace(
            base,
            candidates=replace(
                base.candidates,
                pair_clf=(CandidatePairClf(pair="天夫", lean="夫", tier=3, p=0.99),),
            ),
        ),
        replace(base, risks=base.risks | {"risk:near_form"}),
        replace(base, risks=base.risks | {"risk:iron_vs_coord"}),
        replace(base, risks=base.risks | {"risk:ref_only_form"}),
        replace(base, risks=base.risks | {"risk:group_flow"}),
        replace(base, source=replace(base.source, pos_status="jiazhu_a")),
        replace(base, source=replace(base.source, is_page_last=True)),
        replace(base, source=replace(base.source, pos_status="alt_cut")),
        replace(base, geom=replace(base.geom, quality_hold_only=True)),
        replace(base, legacy_trail=(("near_guard", "-", None, None),)),
    ]
    for sig_neg in negative_variants:
        tr = score_cell(sig_neg, card, char="天")
        assert tr.logit <= base_trace.logit + 1e-12
        assert tr.p_error >= base_trace.p_error - 1e-12


def test_hard_rail_always_blocks_even_when_p_error_is_zero():
    perfect_card = CalibratedScorecard(
        bias=10.0,
        weights=(("ind_count", 2.0),),
        calib_x=(-10.0, 0.0, 10.0),
        calib_y=(0.0, 0.5, 1.0),
        threshold_p_error=0.002,
    )
    sig = _make_base_signal(supports=frozenset({"sup:user_pin"}))

    open_trace = score_cell(sig, perfect_card)
    assert open_trace.p_error == 0.0
    assert open_trace.admit is True
    assert open_trace.blocked_by_rail is None

    blocked_trace = score_cell(sig, perfect_card, rail_block="hold:tall_box")
    assert blocked_trace.p_error == 0.0
    assert blocked_trace.admit is False
    assert blocked_trace.blocked_by_rail == "hold:tall_box"
    compact = blocked_trace.to_compact_dict()
    assert compact["rail"] == "hold:tall_box"
    assert compact["p_err"] == 0.0


def test_top_contributors_compact_dict_and_json_roundtrip(tmp_path: Path):
    card = _sample_scorecard()
    sig = _make_base_signal(
        risks=frozenset({"risk:near_form", "risk:iron_vs_coord", "risk:ref_only_form"}),
        legacy_trail=(("near_guard", "-", None, None),),
    )
    trace = score_cell(sig, card)
    assert isinstance(trace, ScoreTrace)
    assert len(trace.top_positive) == 3
    assert len(trace.top_negative) == 3
    assert all(isinstance(c, ScoreContribution) for c in trace.top_positive + trace.top_negative)
    assert [c.delta for c in trace.top_positive] == sorted((c.delta for c in trace.top_positive), reverse=True)
    assert [c.delta for c in trace.top_negative] == sorted(c.delta for c in trace.top_negative)
    assert all(c.delta > 0 for c in trace.top_positive)
    assert all(c.delta < 0 for c in trace.top_negative)

    compact = trace.to_compact_dict()
    assert set(compact.keys()) == {"p_err", "thr", "logit", "top_pos", "top_neg", "rail"}
    assert len(compact["top_pos"]) == 3
    assert len(compact["top_neg"]) == 3
    assert compact["rail"] is None

    # JSON serialization round-trip & deterministic SHA-256 fingerprint
    fp1 = card.fingerprint()
    assert len(fp1) == 64
    d = card.to_dict()
    assert d["format"] == SCORECARD_FORMAT
    card2 = CalibratedScorecard.from_dict(d)
    assert card2 == card
    assert card2.fingerprint() == fp1

    out_path = tmp_path / "scorecard.json"
    card.save_json(out_path)
    loaded = CalibratedScorecard.load_json(out_path)
    assert loaded == card
    assert loaded.fingerprint() == fp1

    modified = replace(card, bias=card.bias + 0.1)
    assert modified.fingerprint() != fp1


def _synthetic_multibook_dataset() -> list[dict[str, Any]]:
    books = ("96mid1ogzk", "995ejelvk0", "988g3f0wsu")
    rows: list[dict[str, Any]] = []
    for b_idx, book in enumerate(books):
        for i in range(100):
            # 75 clean high-confidence cells (all correct), 25 risky/conflicting cells (mostly wrong)
            if i < 75:
                sig = _make_base_signal(
                    cell_id=f"{book}:1:1:{i + 1}",
                    target="天",
                    candidates=CandidateSnapshot(
                        lib_top="天",
                        lib_top_cov=0.90 + 0.001 * (i % 10),
                        lib_top2="夫",
                        lib_top2_cov=0.78,
                        lib_gap=0.10 + 0.005 * (i % 5),
                        lib_verdict="same",
                        lib_origin="human",
                        lib_cand_count_self=50 + i,
                        ref=CandidateRef(char="天", src="ref", conv=False),
                        coord="天",
                        ctx=CandidateCtx(layered_char="天", layered_p=0.97),
                    ),
                )
                y_correct = 1
            else:
                oppose = (i % 2 == 0)
                sig = _make_base_signal(
                    cell_id=f"{book}:1:2:{i + 1}",
                    target="天",
                    source=SourceInfo(
                        ruling_class="machine",
                        pos_status="jiazhu_a" if (i % 3 == 0) else "main",
                        is_page_last=(i % 4 == 0),
                    ),
                    candidates=CandidateSnapshot(
                        lib_top="夫" if oppose else "天",
                        lib_top_cov=0.55,
                        lib_top2="天" if oppose else "夫",
                        lib_top2_cov=0.545,
                        lib_gap=0.005,
                        lib_verdict="unsure",
                        lib_origin="auto",
                        ref=CandidateRef(char="夫" if (i % 3 == 0) else "天", conv=True),
                    ),
                    risks=frozenset({"risk:near_form", "risk:ref_only_form"}),
                    legacy_trail=(("near_guard", "-", None, None),),
                )
                # Keep a small mix of correct & wrong among risky cells
                y_correct = 1 if (i + b_idx) % 5 == 0 else 0

            rows.append(extract_labeled_row(sig, y_correct=y_correct, book=book))
    return rows


def test_offline_trainer_pav_logo_cv_and_cli_smoke(tmp_path: Path):
    train_mod = _load_train_module()

    # 1. PAV isotonic regression unit check (including non-monotone input and duplicate x)
    cx, cy = train_mod.fit_isotonic_pav(
        logits=[-2.0, -1.0, -1.0, 0.0, 1.0, 2.0],
        y_correct=[0.2, 0.9, 0.7, 0.4, 0.85, 0.95],
    )
    assert len(cx) == len(cy) >= 2
    assert all(a <= b for a, b in zip(cx, cx[1:]))
    assert all(0.0 <= a <= b <= 1.0 for a, b in zip(cy, cy[1:]))

    # 2. Fit scorecard on synthetic multi-book data (both scipy L-BFGS-B and pure-Python PGD)
    rows = _synthetic_multibook_dataset()
    X_rows = [r["features"] for r in rows]
    y_rows = [r["y_correct"] for r in rows]

    card_scipy = train_mod.fit_monotonic_scorecard(X_rows, y_rows, l2=1.0, target_max_error=0.002)
    card_pgd = train_mod.fit_monotonic_scorecard(
        X_rows, y_rows, l2=1.0, target_max_error=0.002, _force_pure_python=True
    )

    for card in (card_scipy, card_pgd):
        assert len(card.calib_x) >= 2
        clean_trace = score_features(rows[0]["features"], card)
        risky_trace = score_features(rows[80]["features"], card)
        assert clean_trace.logit > risky_trace.logit
        assert clean_trace.p_error < risky_trace.p_error

    # 3. Leave-one-group-out CV across the 3 synthetic books
    cv = train_mod.leave_one_group_out_cv(rows, group_key="book", l2=1.0, target_max_error=0.002)
    assert cv["groups"] == ["96mid1ogzk", "988g3f0wsu", "995ejelvk0"]
    assert set(cv["folds"].keys()) == set(cv["groups"])

    ov = cv["overall"]
    assert ov["n_total"] == len(rows)
    assert ov["n_admitted"] > 0
    assert ov["wrong_admit_rate"] == 0.0
    exp_lo, exp_hi = wilson_ci(ov["n_wrong_admit"], ov["n_admitted"])
    assert ov["wrong_admit_wilson95_lo"] == pytest.approx(exp_lo, abs=1e-6)
    assert ov["wrong_admit_wilson95_hi"] == pytest.approx(exp_hi, abs=1e-6)
    assert len(ov["pr_curve"]) >= 5

    # 4. CLI smoke test
    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )
    out_model = tmp_path / "model.json"
    out_cv = tmp_path / "cv.json"

    proc = subprocess.run(
        [
            sys.executable,
            str(TRAIN_SCRIPT_PATH),
            "--dataset-jsonl",
            str(dataset_path),
            "--out-model-json",
            str(out_model),
            "--out-cv-json",
            str(out_cv),
            "--l2",
            "1.0",
            "--target-error",
            "0.002",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "saved model=" in proc.stdout
    assert "saved cv=" in proc.stdout

    reloaded = CalibratedScorecard.load_json(out_model)
    assert reloaded.threshold_p_error == 0.002
    assert len(reloaded.fingerprint()) == 64

    cv_disk = json.loads(out_cv.read_text(encoding="utf-8"))
    assert cv_disk["overall"]["n_total"] == len(rows)
    assert cv_disk["overall"]["wrong_admit_rate"] == 0.0


def test_gold_books_registry_has_three_registered_books():
    books = load_gold_books()
    by_ws = {b["ws"]: b for b in books}
    assert "96mid1ogzk" in by_ws
    assert "995ejelvk0" in by_ws
    assert "988g3f0wsu" in by_ws

    assert by_ws["96mid1ogzk"]["name"] == "四库总目武英殿"
    assert by_ws["96mid1ogzk"]["tier"] == "silver_gold"

    assert by_ws["995ejelvk0"]["name"] == "全唐文"
    assert by_ws["995ejelvk0"]["tier"] == "candidate_gold"
    assert by_ws["995ejelvk0"]["book_type"] == "keben"

    assert by_ws["988g3f0wsu"]["name"] == "史记文渊阁"
    assert by_ws["988g3f0wsu"]["tier"] == "candidate_gold"
    assert by_ws["988g3f0wsu"]["book_type"] == "xieben"


def test_shadow_scorecard_end_to_end_with_apply_policy_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """End-to-end: CalibratedScorecard saved to JSON, loaded via env in apply_policy_page, strictly read-only."""
    from open_guji_cv.products.kinds.recog import AdmitRec, ColumnAdmit, PageAdmit
    from open_guji_cv.steps import admit_policy as AP

    card = _sample_scorecard(threshold=0.002)
    card_path = tmp_path / "e2e_scorecard.json"
    card.save_json(card_path)
    monkeypatch.setenv("GUJI_ADMIT_SCORER_PATH", str(card_path))

    rec_ok = AdmitRec(
        id="96mid1ogzk:1:1:1",
        slot=1,
        admit=True,
        char="天",
        channel="match_ref",
        provenance="align",
        evidence={"ledger": {"v": 2, "lib": ["天", 0.96, "human"], "ref": ["天", "equal"]}},
    )
    rec_risky = AdmitRec(
        id="96mid1ogzk:1:1:2",
        slot=2,
        admit=True,
        char="夫",
        channel="match_solo",
        provenance="match",
        doubts=["near_form"],
        evidence={"lib_origin": "ai"},
    )
    rec_locked = AdmitRec(
        id="96mid1ogzk:1:1:3",
        slot=3,
        admit=False,
        char="天",
        channel=None,
        provenance="human",
        evidence={
            "pin_level": "human",
            "trail_base": [True, "天", "human"],
            "trail": [["vis_ruling", "-", "天", None]],
            "ledger": {"v": 2, "lib": ["天", 0.99, "human"], "ref": ["天", "equal"]},
        },
    )
    page = PageAdmit(page=1, columns=[ColumnAdmit(col=1, chars=[rec_ok, rec_risky, rec_locked])])
    snap = [(r.admit, r.char, r.channel) for r in page.columns[0].chars]

    cnt = AP.apply_policy_page(page, mode="compat")
    assert [(r.admit, r.char, r.channel) for r in page.columns[0].chars] == snap
    assert cnt["scorer_agree"] + cnt["scorer_disagree"] == 3
    assert cnt["scorer_high_risk_admit"] >= 1

    # Risky admitted cell has compact scorer payload with exact schema
    sc_risky = rec_risky.evidence["decision_trace"]["scorer"]
    assert set(sc_risky.keys()) == {"p_err", "thr", "logit", "top_pos", "top_neg", "rail"}
    assert sc_risky["p_err"] > sc_risky["thr"]
    assert sc_risky["rail"] is None

    # Layer-1 LOCKED_HOLD rail blocks scorer unconditionally
    sc_locked = rec_locked.evidence["decision_trace"]["scorer"]
    assert sc_locked["rail"] == "hold:vis_ruling"


def test_bundled_v2_char_scorecard_valid_and_monotonic():
    """Bundled config/admit_scorer_v2_char.json loads cleanly with strict monotonicity and W15 spec."""
    from open_guji_cv.steps.admit_policy import bundled_shadow_scorecard_path

    bundled_path = REPO_ROOT / "config" / "admit_scorer_v2_char.json"
    assert bundled_shadow_scorecard_path().resolve() == bundled_path.resolve()
    assert bundled_path.is_file()

    card = CalibratedScorecard.load_json(bundled_path)
    assert card.schema_version == FEATURE_SCHEMA_VERSION
    assert card.threshold_p_error == 0.005
    assert len(card.weights) == len(FEATURE_SPECS)
    assert 2 <= len(card.calib_x) <= 64
    assert len(card.calib_x) == len(card.calib_y)
    assert all(a <= b for a, b in zip(card.calib_x, card.calib_x[1:]))
    assert all(0.0 <= a <= b <= 1.0 for a, b in zip(card.calib_y, card.calib_y[1:]))

    meta = dict(card.metadata)
    assert meta.get("threshold_basis") == "w15_10book_logo_shadow_0.005"
    assert len(card.fingerprint()) == 64

    signs = feature_signs()
    for name, w in card.weights:
        if signs[name] == 1:
            assert w >= 0.0, f"{name} sign=+1 violated: {w}"
        elif signs[name] == -1:
            assert w <= 0.0, f"{name} sign=-1 violated: {w}"

    # Behavioral sanity & monotonicity on the bundled scorecard
    clean_sig = _make_base_signal()
    risky_sig = _make_base_signal(
        candidates=CandidateSnapshot(
            lib_top="天",
            lib_top_cov=0.55,
            lib_top2="夫",
            lib_top2_cov=0.546,
            lib_gap=0.004,
            lib_verdict="unsure",
            lib_origin="missing",
            ref=CandidateRef(char="夫"),
        ),
        risks=frozenset({"risk:near_form", "risk:iron_vs_coord"}),
    )
    tr_clean = score_cell(clean_sig, card, char="天")
    tr_risky = score_cell(risky_sig, card, char="天")
    assert tr_clean.p_error < tr_risky.p_error
    assert tr_clean.admit is True
    assert tr_risky.admit is False
    assert len(tr_risky.top_negative) >= 1


def test_v2_dual_dimension_schema_separates_variant_v_from_identity_c(tmp_path: Path):
    """v2 schema splits identity errors (C / non-variant) from V variant form choices while keeping v1 intact."""
    from open_guji_cv.eval.policy_features import (
        FEATURE_SCHEMA_VERSION_V2,
        FEATURE_SPECS_V2,
        extract_feature_vector_v2,
        extract_labeled_row,
        feature_names_for,
        validate_feature_vector,
    )

    assert FEATURE_SCHEMA_VERSION_V2 == "v2"
    assert len(FEATURE_SPECS_V2) > len(FEATURE_SPECS)
    assert set(feature_names()).issubset(set(feature_names_for("v2")))

    # 微/㣲: V variant pair, tiny gap=0.0023, backed by follow_ref_variants
    sig_v = _make_base_signal(
        target="㣲",
        candidates=CandidateSnapshot(
            lib_top="微",
            lib_top_cov=0.962,
            lib_top2="㣲",
            lib_top2_cov=0.9597,
            lib_gap=0.0023,
            lib_verdict="same",
            lib_origin="human",
            lib_top_pair_kind="V",
            lib_top_same_variant=True,
            ref_lib_pair_kind="V",
            form_policy="follow_ref_variants",
            ref=CandidateRef(char="㣲", src="ref", conv=False),
            lib_cand_count_opp_min=1,
        ),
        risks=frozenset({"risk:variant_tie"}),
    )
    fv_v = extract_feature_vector_v2(sig_v, char="㣲")
    validate_feature_vector(fv_v, schema_version="v2")
    assert fv_v["target_lib_same_variant_v"] == 1.0
    assert fv_v["variant_lib_top_cov"] == pytest.approx(0.962)
    assert fv_v["variant_lib_human_same"] == 1.0
    assert fv_v["variant_form_policy_backed"] == 1.0
    assert fv_v["identity_lib_oppose"] == 0.0
    assert fv_v["identity_lib_gap_tiny"] == 0.0
    assert fv_v["pair_kind_is_c"] == 0.0
    assert fv_v["has_variant_tie_soft"] == 1.0
    assert fv_v["lib_cand_count_opp_thin"] == 1.0

    # 𥙷/補: C pair (non-synonymous), tiny gap=0.0023, ref conv + JP conflict
    sig_c = _make_base_signal(
        target="補",
        candidates=CandidateSnapshot(
            lib_top="𥙷",
            lib_top_cov=0.962,
            lib_top2="補",
            lib_top2_cov=0.9597,
            lib_gap=0.0023,
            lib_verdict="unsure",
            lib_origin="human",
            lib_top_pair_kind="C",
            lib_top_same_variant=False,
            ref_lib_pair_kind="C",
            jp_new_form_conflict=True,
            ref=CandidateRef(char="補", src="ref2", conv=True),
        ),
    )
    fv_c = extract_feature_vector_v2(sig_c, char="補")
    validate_feature_vector(fv_c, schema_version="v2")
    assert fv_c["target_lib_same_variant_v"] == 0.0
    assert fv_c["variant_lib_top_cov"] == 0.0
    assert fv_c["variant_lib_human_same"] == 0.0
    assert fv_c["variant_form_policy_backed"] == 0.0
    assert fv_c["identity_lib_oppose"] == 1.0
    assert fv_c["identity_lib_gap_tiny"] == 1.0
    assert fv_c["pair_kind_is_c"] == 1.0
    assert fv_c["is_jp_new_form_conflict"] == 1.0
    assert fv_c["ref_is_conv_or_ref2"] == 1.0

    # Train & round-trip a v2 monotonic scorecard via pure-Python PGD + LOGO CV
    train_mod = _load_train_module()
    rows = [
        extract_labeled_row(sig_v, y_correct=1, book="b1", char="㣲", schema_version="v2"),
        extract_labeled_row(sig_v, y_correct=1, book="b2", char="㣲", schema_version="v2"),
        extract_labeled_row(sig_c, y_correct=0, book="b1", char="補", schema_version="v2"),
        extract_labeled_row(sig_c, y_correct=0, book="b2", char="補", schema_version="v2"),
    ]
    card_v2 = train_mod.fit_monotonic_scorecard(
        [r["features"] for r in rows],
        [r["y_correct"] for r in rows],
        schema_version="v2",
        l2=0.01,
        target_max_error=0.05,
        _force_pure_python=True,
    )
    assert card_v2.schema_version == "v2"
    assert len(card_v2.weights) == len(FEATURE_SPECS_V2)

    out_path = tmp_path / "scorecard_v2.json"
    card_v2.save_json(out_path)
    loaded = CalibratedScorecard.load_json(out_path)
    assert loaded.schema_version == "v2"
    assert loaded.fingerprint() == card_v2.fingerprint()

    tr_v = score_cell(sig_v, loaded, char="㣲")
    tr_c = score_cell(sig_c, loaded, char="補")
    assert tr_v.p_error < tr_c.p_error

    cv = train_mod.leave_one_group_out_cv(
        rows,
        group_key="book",
        schema_version="v2",
        l2=0.01,
        target_max_error=0.05,
        _force_pure_python=True,
    )
    assert cv["schema_version"] == "v2"


def test_schema_v3_adds_ctx_oppose_feature():
    """v3＝v2＋文意对别的字的把握：目标字不是文意字时 `ctx_layered_p_oppose`＝文意字的 p，是文意字时为 0。"""
    from open_guji_cv.products.kinds.recog import AdmitRec
    from open_guji_cv.steps import cell_signals as CS
    from open_guji_cv.steps.admit_scorer import (
        FEATURE_SCHEMA_VERSION_V3, FEATURE_SPECS_V2, FEATURE_SPECS_V3, extract_feature_vector_for)
    assert FEATURE_SCHEMA_VERSION_V3 == "v3"
    assert [s.name for s in FEATURE_SPECS_V3[:len(FEATURE_SPECS_V2)]] == [s.name for s in FEATURE_SPECS_V2]
    spec = {s.name: s for s in FEATURE_SPECS_V3}["ctx_layered_p_oppose"]
    assert spec.sign == -1
    rec = AdmitRec(id="01:112:7:11", slot=11, sub="b", admit=False, char="日", channel=None)
    sig = CS.extract_cell_signals(rec, layered_rec={"char": "曰", "p": 0.97, "group": "日曰"})
    v_for_L = extract_feature_vector_for(sig, "v3", char="曰")
    v_for_other = extract_feature_vector_for(sig, "v3", char="日")
    assert v_for_L["ctx_layered_p_oppose"] == 0.0 and v_for_L["ctx_layered_p"] == 0.97
    assert abs(v_for_other["ctx_layered_p_oppose"] - 0.97) < 1e-9 and v_for_other["ctx_layered_p"] == 0.0
    assert set(v_for_L) == {s.name for s in FEATURE_SPECS_V3}
