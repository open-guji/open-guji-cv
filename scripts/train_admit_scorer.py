#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline trainer & leave-one-group-out CV for CV4 monotonic CalibratedScorecard.

Fits exact box-constrained L2-regularized logistic regression (enforcing every feature's
declared monotonicity sign from `open_guji_cv.eval.policy_features.FEATURE_SPECS`) followed
by Pool Adjacent Violators (PAV) isotonic calibration mapping raw logits -> `P(correct)`.

Uses `numpy` + `scipy.optimize.minimize(method="L-BFGS-B")` when available, with a
zero-dependency pure-Python projected gradient descent + pure-Python PAV fallback.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from open_guji_cv.eval.gold_book_bench import wilson_ci
from open_guji_cv.eval.policy_features import (
    FEATURE_SCHEMA_VERSION,
    FEATURE_SPECS,
    SUPPORTED_SCHEMA_VERSIONS,
    feature_signs,
    feature_signs_for,
    schema_specs,
)
from open_guji_cv.steps.admit_scorer import CalibratedScorecard, score_features

try:
    import numpy as _np
    from scipy.optimize import minimize as _scipy_minimize

    _HAS_SCIPY = True
except ImportError:  # pragma: no cover - exercised via _force_pure_python in tests
    _np = None  # type: ignore[assignment]
    _scipy_minimize = None  # type: ignore[assignment]
    _HAS_SCIPY = False

_SORTED_FEATURE_NAMES: tuple[str, ...] = tuple(sorted(spec.name for spec in FEATURE_SPECS))
_DEFAULT_PR_THRESHOLDS: tuple[float, ...] = (
    0.0005,
    0.001,
    0.002,
    0.005,
    0.01,
    0.02,
    0.05,
    0.10,
    0.20,
    0.50,
    1.0,
)


def _sigmoid(z: float) -> float:
    zc = max(-40.0, min(40.0, z))
    return 1.0 / (1.0 + math.exp(-zc))


def _softplus_neg(z: float) -> float:
    """Numerically stable log(1 + exp(-z))."""
    if z >= 0.0:
        return math.log1p(math.exp(-z))
    return -z + math.log1p(math.exp(z))


def _row_features(row: Mapping[str, Any]) -> Mapping[str, float]:
    nested = row.get("features")
    if isinstance(nested, Mapping):
        return nested
    return row


def _row_label(row: Mapping[str, Any]) -> float:
    for key in ("y_correct", "correct", "label"):
        if key in row and row[key] is not None:
            return 1.0 if bool(row[key]) else 0.0
    raise ValueError("Row is missing label key ('y_correct', 'correct', or 'label')")


def _prepare_matrix(
    X_rows: Sequence[Mapping[str, float]],
    y_correct: Sequence[int | bool | float],
    sample_weights: Optional[Sequence[float]],
    feature_names_sorted: Sequence[str] = _SORTED_FEATURE_NAMES,
) -> tuple[list[list[float]], list[float], list[float]]:
    n = len(X_rows)
    if n == 0:
        raise ValueError("Cannot fit scorecard on empty dataset")
    if len(y_correct) != n:
        raise ValueError(f"X_rows ({n}) and y_correct ({len(y_correct)}) length mismatch")
    if sample_weights is not None and len(sample_weights) != n:
        raise ValueError(f"sample_weights ({len(sample_weights)}) length mismatch with X_rows ({n})")

    X: list[list[float]] = []
    y: list[float] = []
    sw: list[float] = []
    for i, row in enumerate(X_rows):
        vec: list[float] = []
        for fname in feature_names_sorted:
            raw = row.get(fname, 0.0)
            val = float(raw) if (raw is not None and not isinstance(raw, bool) and math.isfinite(float(raw))) else 0.0
            vec.append(val)
        X.append(vec)
        yi = float(y_correct[i])
        if not (0.0 <= yi <= 1.0) or not math.isfinite(yi):
            raise ValueError(f"y_correct[{i}] must be in [0, 1], got {y_correct[i]!r}")
        y.append(yi)
        wi = 1.0 if sample_weights is None else float(sample_weights[i])
        if wi < 0.0 or not math.isfinite(wi):
            raise ValueError(f"sample_weights[{i}] must be finite and >= 0, got {wi!r}")
        sw.append(wi)

    if sum(sw) <= 0.0:
        raise ValueError("Sum of sample_weights must be strictly positive")
    return X, y, sw


def _project_weights(w: list[float], signs: Sequence[int]) -> list[float]:
    out: list[float] = []
    for val, s in zip(w, signs):
        if s == 1:
            out.append(val if val > 0.0 else 0.0)
        elif s == -1:
            out.append(val if val < 0.0 else 0.0)
        else:
            out.append(val)
    return out


def _fit_logistic_scipy(
    X: list[list[float]],
    y: list[float],
    sw: list[float],
    signs: Sequence[int],
    l2: float,
) -> tuple[float, list[float]]:
    X_arr = _np.asarray(X, dtype=_np.float64)
    y_arr = _np.asarray(y, dtype=_np.float64)
    sw_arr = _np.asarray(sw, dtype=_np.float64)
    w_sum = float(sw_arr.sum())
    sw_norm = sw_arr / w_sum

    d = X_arr.shape[1]
    p0 = float(_np.clip(_np.dot(sw_norm, y_arr), 1e-6, 1.0 - 1e-6))
    init = _np.zeros(d + 1, dtype=_np.float64)
    init[0] = math.log(p0 / (1.0 - p0))

    bounds: list[tuple[Optional[float], Optional[float]]] = [(None, None)]
    for s in signs:
        if s == 1:
            bounds.append((0.0, None))
        elif s == -1:
            bounds.append((None, 0.0))
        else:
            bounds.append((None, None))

    def loss_and_grad(params: Any) -> tuple[float, Any]:
        b = float(params[0])
        w = params[1:]
        z = X_arr @ w + b
        z_clip = _np.clip(z, -40.0, 40.0)
        # log(1 + exp(z)) - y * z = logaddexp(0, z) - y * z
        nll = _np.logaddexp(0.0, z_clip) - y_arr * z_clip
        loss = float(_np.dot(sw_norm, nll)) + 0.5 * l2 * float(_np.dot(w, w))
        p = 1.0 / (1.0 + _np.exp(-z_clip))
        diff = sw_norm * (p - y_arr)
        grad = _np.empty(d + 1, dtype=_np.float64)
        grad[0] = float(diff.sum())
        grad[1:] = X_arr.T @ diff + l2 * w
        return loss, grad

    res = _scipy_minimize(
        loss_and_grad,
        init,
        method="L-BFGS-B",
        jac=True,
        bounds=bounds,
        options={"ftol": 1e-12, "gtol": 1e-8, "maxiter": 500},
    )
    bias = float(res.x[0])
    w_list = _project_weights([float(v) for v in res.x[1:]], signs)
    return bias, w_list


def _fit_logistic_pgd_pure_python(
    X: list[list[float]],
    y: list[float],
    sw: list[float],
    signs: Sequence[int],
    l2: float,
    max_iter: int = 400,
) -> tuple[float, list[float]]:
    """Zero-dependency projected gradient descent with Armijo backtracking line search."""
    n = len(X)
    d = len(signs)
    w_sum = sum(sw)
    sw_norm = [v / w_sum for v in sw]

    p0 = max(1e-6, min(1.0 - 1e-6, sum(s * yi for s, yi in zip(sw_norm, y))))
    b = math.log(p0 / (1.0 - p0))
    w = [0.0] * d

    def eval_obj(b_cur: float, w_cur: list[float]) -> tuple[float, float, list[float]]:
        loss = 0.5 * l2 * sum(wj * wj for wj in w_cur)
        gb = 0.0
        gw = [l2 * wj for wj in w_cur]
        for i in range(n):
            xi = X[i]
            yi = y[i]
            si = sw_norm[i]
            z = b_cur + sum(w_cur[j] * xi[j] for j in range(d))
            # log(1 + exp(z)) - y*z
            if z >= 0.0:
                loss += si * (z + math.log1p(math.exp(-z)) - yi * z)
            else:
                loss += si * (math.log1p(math.exp(z)) - yi * z)
            p = _sigmoid(z)
            diff = si * (p - yi)
            gb += diff
            for j in range(d):
                if xi[j] != 0.0:
                    gw[j] += diff * xi[j]
        return loss, gb, gw

    loss, gb, gw = eval_obj(b, w)
    step = 1.0
    for _ in range(max_iter):
        accepted = False
        cur_step = step
        for _bt in range(30):
            b_new = b - cur_step * gb
            w_new = _project_weights([w[j] - cur_step * gw[j] for j in range(d)], signs)
            db = b_new - b
            dw = [w_new[j] - w[j] for j in range(d)]
            dir_deriv = gb * db + sum(gw[j] * dw[j] for j in range(d))
            step_sq = db * db + sum(dj * dj for dj in dw)
            if step_sq < 1e-20:
                return b, w
            loss_new, gb_new, gw_new = eval_obj(b_new, w_new)
            if loss_new <= loss + 1e-4 * dir_deriv + 1e-12:
                b, w = b_new, w_new
                loss, gb, gw = loss_new, gb_new, gw_new
                step = min(10.0, cur_step * 1.25)
                accepted = True
                break
            cur_step *= 0.5
        if not accepted:
            break
        if step_sq < 1e-14:
            break

    return b, _project_weights(w, signs)


def fit_isotonic_pav(
    logits: Sequence[float],
    y_correct: Sequence[float],
    sample_weights: Optional[Sequence[float]] = None,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Exact pure-Python Pool Adjacent Violators (PAV) non-decreasing isotonic regression.

    Returns `(calib_x, calib_y)` with strictly increasing `calib_x`, non-decreasing `calib_y`
    in `[0.0, 1.0]`, and at least 2 knots.
    """
    n = len(logits)
    if n == 0 or len(y_correct) != n:
        raise ValueError("logits and y_correct must be non-empty and equal length")
    sw = [1.0] * n if sample_weights is None else [float(v) for v in sample_weights]
    if len(sw) != n:
        raise ValueError("sample_weights length mismatch")

    # Sort by logit and merge identical x values into initial atomic blocks.
    order = sorted(range(n), key=lambda idx: float(logits[idx]))
    # Each block: [weighted_x_sum, weighted_y_sum, total_weight]
    blocks: list[list[float]] = []
    for idx in order:
        w_i = sw[idx]
        if w_i <= 0.0:
            continue
        x_i = float(logits[idx])
        y_i = max(0.0, min(1.0, float(y_correct[idx])))
        if blocks and abs(x_i - (blocks[-1][0] / blocks[-1][2])) <= 1e-12:
            blocks[-1][0] += w_i * x_i
            blocks[-1][1] += w_i * y_i
            blocks[-1][2] += w_i
        else:
            blocks.append([w_i * x_i, w_i * y_i, w_i])

    if not blocks:
        raise ValueError("No positive-weight samples for isotonic calibration")

    # PAV merge pass: enforce non-decreasing block y-means.
    merged: list[list[float]] = []
    for blk in blocks:
        merged.append(blk)
        while len(merged) >= 2:
            prev = merged[-2]
            curr = merged[-1]
            if (prev[1] / prev[2]) > (curr[1] / curr[2]):
                prev[0] += curr[0]
                prev[1] += curr[1]
                prev[2] += curr[2]
                merged.pop()
            else:
                break

    xs = [blk[0] / blk[2] for blk in merged]
    ys = [max(0.0, min(1.0, blk[1] / blk[2])) for blk in merged]

    if len(xs) == 1:
        x0 = xs[0]
        y0 = ys[0]
        return (x0 - 1.0, x0 + 1.0), (y0, y0)

    # Guarantee strict floating-point non-decreasing invariants.
    for i in range(1, len(xs)):
        if xs[i] < xs[i - 1]:
            xs[i] = xs[i - 1]
        if ys[i] < ys[i - 1]:
            ys[i] = ys[i - 1]

    # Collapse redundant interior knots along constant-y plateaus (identical linear interpolation).
    c_xs: list[float] = [xs[0]]
    c_ys: list[float] = [ys[0]]
    for i in range(1, len(xs) - 1):
        if abs(ys[i] - c_ys[-1]) <= 1e-12 and abs(ys[i + 1] - ys[i]) <= 1e-12:
            continue
        c_xs.append(xs[i])
        c_ys.append(ys[i])
    c_xs.append(xs[-1])
    c_ys.append(ys[-1])

    return tuple(c_xs), tuple(c_ys)


def fit_monotonic_scorecard(
    X_rows: Sequence[Mapping[str, float]],
    y_correct: Sequence[int | bool | float],
    *,
    schema_version: str = FEATURE_SCHEMA_VERSION,
    l2: float = 0.001,
    sample_weights: Optional[Sequence[float]] = None,
    target_max_error: float = 0.002,
    metadata: Optional[Mapping[str, str]] = None,
    _force_pure_python: bool = False,
) -> CalibratedScorecard:
    """Fit a box-constrained monotonic logistic scorecard + PAV isotonic calibration."""
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise ValueError(
            f"Unsupported schema_version {schema_version!r}; expected one of {sorted(SUPPORTED_SCHEMA_VERSIONS)}"
        )
    if l2 < 0.0 or not math.isfinite(float(l2)):
        raise ValueError(f"l2 must be finite and >= 0, got {l2!r}")
    feat_names = tuple(sorted(spec.name for spec in schema_specs(schema_version)))
    X, y, sw = _prepare_matrix(X_rows, y_correct, sample_weights, feature_names_sorted=feat_names)
    sign_map = feature_signs_for(schema_version)
    signs = [sign_map[name] for name in feat_names]

    if _HAS_SCIPY and not _force_pure_python:
        bias, w_list = _fit_logistic_scipy(X, y, sw, signs, float(l2))
        solver = "scipy_lbfgsb"
    else:
        bias, w_list = _fit_logistic_pgd_pure_python(X, y, sw, signs, float(l2))
        solver = "pure_python_pgd"

    logits = [bias + sum(wj * xij for wj, xij in zip(w_list, xi)) for xi in X]
    calib_x, calib_y = fit_isotonic_pav(logits, y, sample_weights=sw)

    meta_dict = {
        "n_samples": str(len(X)),
        "l2": str(l2),
        "solver": solver,
    }
    if metadata:
        for k, v in metadata.items():
            meta_dict[str(k)] = str(v)

    return CalibratedScorecard(
        schema_version=schema_version,
        bias=bias,
        weights=tuple(zip(feat_names, w_list)),
        calib_x=calib_x,
        calib_y=calib_y,
        threshold_p_error=float(target_max_error),
        metadata=tuple(sorted(meta_dict.items())),
    )


def _evaluate_predictions(
    preds: Sequence[tuple[float, float, Optional[str]]],
    *,
    target_max_error: float,
    thresholds: Sequence[float] = _DEFAULT_PR_THRESHOLDS,
) -> dict[str, Any]:
    """Compute admit/error metrics, Wilson 95% CI, and PR curve from `(p_error, y_correct, rail_block)`."""
    n_total = len(preds)
    n_correct_total = sum(1 for _pe, yc, _rb in preds if yc >= 0.5)
    n_errors_total = n_total - n_correct_total

    def _at_threshold(thr: float) -> dict[str, Any]:
        n_admitted = 0
        n_right = 0
        n_wrong = 0
        for pe, yc, rb in preds:
            if rb:
                continue
            if pe <= thr:
                n_admitted += 1
                if yc >= 0.5:
                    n_right += 1
                else:
                    n_wrong += 1
        lo, hi = wilson_ci(n_wrong, n_admitted)
        return {
            "threshold": thr,
            "n_admitted": n_admitted,
            "n_right_admit": n_right,
            "n_wrong_admit": n_wrong,
            "admit_rate": round(n_admitted / n_total, 6) if n_total else None,
            "precision": round(n_right / n_admitted, 6) if n_admitted else None,
            "recall": round(n_right / n_correct_total, 6) if n_correct_total else None,
            "wrong_admit_rate": round(n_wrong / n_admitted, 6) if n_admitted else None,
            "wilson95_lo": round(lo, 6) if lo is not None else None,
            "wilson95_hi": round(hi, 6) if hi is not None else None,
        }

    op = _at_threshold(target_max_error)
    curve_thresholds = sorted(set(float(t) for t in thresholds) | {float(target_max_error)})
    pr_curve = [_at_threshold(t) for t in curve_thresholds]

    return {
        "n_total": n_total,
        "n_correct": n_correct_total,
        "n_errors": n_errors_total,
        "threshold_p_error": target_max_error,
        "n_admitted": op["n_admitted"],
        "n_right_admit": op["n_right_admit"],
        "n_wrong_admit": op["n_wrong_admit"],
        "admit_rate": op["admit_rate"],
        "wrong_admit_rate": op["wrong_admit_rate"],
        "wrong_admit_wilson95_lo": op["wilson95_lo"],
        "wrong_admit_wilson95_hi": op["wilson95_hi"],
        "pr_curve": pr_curve,
    }


def leave_one_group_out_cv(
    rows: Sequence[Mapping[str, Any]],
    group_key: str = "book",
    *,
    schema_version: str = FEATURE_SCHEMA_VERSION,
    l2: float = 0.001,
    target_max_error: float = 0.002,
    _force_pure_python: bool = False,
) -> dict[str, Any]:
    """Leave-one-group-out cross-validation (e.g. hold out one book at a time)."""
    if not rows:
        raise ValueError("Cannot run leave-one-group-out CV on empty rows")

    groups = sorted({str(r[group_key]) for r in rows if group_key in r and r[group_key] is not None})
    if len(groups) < 2:
        raise ValueError(f"Need at least 2 distinct {group_key!r} groups for LOGO CV, got {groups!r}")

    folds: dict[str, dict[str, Any]] = {}
    all_oof_preds: list[tuple[float, float, Optional[str]]] = []

    for held_group in groups:
        train_X: list[Mapping[str, float]] = []
        train_y: list[float] = []
        train_sw: list[float] = []
        test_rows: list[Mapping[str, Any]] = []

        for r in rows:
            g = str(r.get(group_key))
            if g == held_group:
                test_rows.append(r)
            else:
                train_X.append(_row_features(r))
                train_y.append(_row_label(r))
                train_sw.append(float(r.get("sample_weight", 1.0)))

        card = fit_monotonic_scorecard(
            train_X,
            train_y,
            schema_version=schema_version,
            l2=l2,
            sample_weights=train_sw,
            target_max_error=target_max_error,
            metadata={"cv_held_out": held_group},
            _force_pure_python=_force_pure_python,
        )

        fold_preds: list[tuple[float, float, Optional[str]]] = []
        for r in test_rows:
            rb_raw = r.get("rail_block")
            rb = str(rb_raw) if rb_raw else None
            trace = score_features(_row_features(r), card, rail_block=rb)
            yc = _row_label(r)
            fold_preds.append((trace.p_error, yc, rb))
            all_oof_preds.append((trace.p_error, yc, rb))

        fold_metrics = _evaluate_predictions(fold_preds, target_max_error=target_max_error)
        fold_metrics["model_fingerprint"] = card.fingerprint()
        folds[held_group] = fold_metrics

    overall = _evaluate_predictions(all_oof_preds, target_max_error=target_max_error)
    return {
        "schema_version": schema_version,
        "group_key": group_key,
        "l2": l2,
        "target_max_error": target_max_error,
        "groups": groups,
        "folds": folds,
        "overall": overall,
    }


def load_dataset_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            text = line.strip()
            if not text:
                continue
            obj = json.loads(text)
            if not isinstance(obj, dict):
                raise ValueError(f"{path}:{lineno}: expected JSON object")
            rows.append(obj)
    return rows


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Train monotonic calibrated CV4 decision scorecard and run LOGO CV."
    )
    parser.add_argument("--dataset-jsonl", required=True, help="Input JSONL dataset path")
    parser.add_argument("--out-model-json", required=True, help="Output CalibratedScorecard JSON path")
    parser.add_argument("--out-cv-json", default=None, help="Optional output LOGO CV report JSON path")
    parser.add_argument("--group-key", default="book", help="Grouping field for LOGO CV (default: book)")
    parser.add_argument(
        "--schema",
        choices=sorted(SUPPORTED_SCHEMA_VERSIONS),
        default=FEATURE_SCHEMA_VERSION,
        help="Feature schema version (default: v1; v2 adds dual-dimension identity-vs-variant-form features)",
    )
    parser.add_argument("--l2", type=float, default=0.001, help="L2 regularization strength (default: 0.001)")
    parser.add_argument(
        "--target-error",
        type=float,
        default=0.002,
        help="Target maximum error threshold for admission (default: 0.002)",
    )
    args = parser.parse_args(argv)

    rows = load_dataset_jsonl(args.dataset_jsonl)
    X_rows = [_row_features(r) for r in rows]
    y_rows = [_row_label(r) for r in rows]
    sw_rows = [float(r.get("sample_weight", 1.0)) for r in rows]

    card = fit_monotonic_scorecard(
        X_rows,
        y_rows,
        schema_version=args.schema,
        l2=args.l2,
        sample_weights=sw_rows,
        target_max_error=args.target_error,
        metadata={"dataset": Path(args.dataset_jsonl).name},
    )
    model_path = card.save_json(args.out_model_json)
    print(
        f"saved model={model_path} schema={args.schema} fp={card.fingerprint()[:16]} "
        f"n={len(rows)} l2={args.l2} thr={args.target_error}"
    )

    if args.out_cv_json:
        cv_report = leave_one_group_out_cv(
            rows,
            group_key=args.group_key,
            schema_version=args.schema,
            l2=args.l2,
            target_max_error=args.target_error,
        )
        cv_path = Path(args.out_cv_json)
        cv_path.parent.mkdir(parents=True, exist_ok=True)
        cv_path.write_text(
            json.dumps(cv_report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        ov = cv_report["overall"]
        print(
            f"saved cv={cv_path} groups={len(cv_report['groups'])} "
            f"admit_rate={ov['admit_rate']} wrong_admit_rate={ov['wrong_admit_rate']} "
            f"wilson95_hi={ov['wrong_admit_wilson95_hi']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
