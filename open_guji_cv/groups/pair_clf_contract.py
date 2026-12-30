# -*- coding: utf-8 -*-
"""Model-embedded nested-OOF admission contract for `pair_clf` (pure stdlib, no numpy).

Replaces the static 7-pair manual whitelist (`ALLOWED_PAIRS_RAW` + `pair_clf_passlist.tsv`)
with machine-verified per-pair acceptance metadata already written into `pair_clf.json` by
`groups/pair_thresholds.py` (`th.kind`, `th.nested`, `th.params`, `th.pinned`).

Asymmetric risk policy:
- `diff` (heterosemous / 不同字): `tier >= 3`, `nested.give >= 30`, `nested.give_err == 0`,
  `p_min < NO_GIVE`.
- `same` (synonymous variants / 同字异形): `tier >= 3`, `nested.give >= 30`,
  `err_rate <= stop_same` (capped at `DEFAULT_STOP_SAME = 0.03`) and
  `err_rate <= min(rate_same, DEFAULT_STOP_SAME)`. Always tagged `variant_policy=True`
  so callers audit variant errors separately from heterosemous errors.
- `context` (文意对, e.g. `日/曰`): NEVER eligible for standalone visual admission.

Every standalone admission through this contract MUST write `evidence.pair_form` (blocking
`lib_backfill.select` self-replication into `glyph.db`) and `evidence.pair_clf_admit`
(enabling batch rollback by `clf` fingerprint or `pair`).
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Literal, Mapping, Optional

MIN_GIVE_FINAL = 30          # matches pair_clf.FINAL_MIN_GIVE
DEFAULT_RATE_SAME = 0.015    # matches pair_thresholds.RATE_SAME
DEFAULT_STOP_SAME = 0.03     # matches pair_thresholds.STOP_SAME
NO_GIVE = 0.999999           # matches pair_thresholds.NO_GIVE

ContractKind = Literal["diff", "same", "context", "unknown"]


def pair_key(a: str, b: str) -> str:
    """Canonical order-independent pair key (matches `pair_clf.pair_key`)."""
    return "".join(sorted((a, b)))


@dataclass(frozen=True, slots=True)
class PairContract:
    """Verified per-pair standalone-admission contract derived from `pair_clf.json`."""

    pair: str
    clf: str
    tier: int | str
    kind: ContractKind
    p_min: float
    nested_n: int
    nested_give: int
    nested_give_err: int
    nested_err_rate: float
    pinned: bool
    eligible_standalone: bool
    reason: str

    def to_audit_dict(self) -> dict[str, Any]:
        return {
            "pair": self.pair,
            "clf": self.clf,
            "tier": self.tier,
            "kind": self.kind,
            "p_min": self.p_min,
            "nested": {
                "n": self.nested_n,
                "give": self.nested_give,
                "give_err": self.nested_give_err,
                "err_rate": round(self.nested_err_rate, 6),
            },
            "pinned": self.pinned,
            "eligible": self.eligible_standalone,
            "reason": self.reason,
        }


def _is_real_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def evaluate_pair_contract(
    pair: str,
    rec: Mapping[str, Any],
    clf: str = "",
    *,
    context_set: frozenset[str] = frozenset(),
) -> PairContract:
    """Evaluate one `pair_clf.json["pairs"][key]` entry against the asymmetric OOF contract."""
    pk = pair_key(pair[0], pair[1:]) if len(pair) >= 2 else str(pair or "")
    raw_tier = rec.get("tier")
    p_min_raw = rec.get("p_min", NO_GIVE)
    try:
        p_min = float(p_min_raw) if p_min_raw is not None else NO_GIVE
    except (TypeError, ValueError):
        p_min = NO_GIVE

    th = rec.get("th") if isinstance(rec.get("th"), Mapping) else None
    params = th.get("params") if (th and isinstance(th.get("params"), Mapping)) else {}
    nested = th.get("nested") if (th and isinstance(th.get("nested"), Mapping)) else None
    pinned = bool(th.get("pinned")) if th else False

    raw_kind = (th.get("kind") if th else None) or rec.get("kind")
    kind: ContractKind = (
        raw_kind if raw_kind in ("diff", "same", "context") else "unknown"
    )

    n_val = int(nested["n"]) if (nested and _is_real_int(nested.get("n"))) else 0
    give_val = int(nested["give"]) if (nested and _is_real_int(nested.get("give"))) else 0
    err_val = int(nested["give_err"]) if (nested and _is_real_int(nested.get("give_err"))) else 0
    err_rate = (err_val / give_val) if give_val > 0 else 1.0

    def _make(eligible: bool, reason: str, eff_kind: ContractKind = kind) -> PairContract:
        return PairContract(
            pair=pk,
            clf=str(clf or ""),
            tier=raw_tier if (_is_real_int(raw_tier) or isinstance(raw_kind, str) or isinstance(raw_tier, str)) else 0,
            kind=eff_kind,
            p_min=p_min,
            nested_n=n_val,
            nested_give=give_val,
            nested_give_err=err_val,
            nested_err_rate=err_rate,
            pinned=pinned,
            eligible_standalone=eligible,
            reason=reason,
        )

    if pk in context_set or raw_tier == "context" or kind == "context":
        return _make(False, "deny:context", "context")
    if not _is_real_int(raw_tier) or int(raw_tier) < 3:
        return _make(False, "deny:tier")
    if params.get("off"):
        return _make(False, "deny:off")
    if p_min >= NO_GIVE:
        return _make(False, "deny:no_give")
    if nested is None or not (
        _is_real_int(nested.get("n"))
        and _is_real_int(nested.get("give"))
        and _is_real_int(nested.get("give_err"))
        and err_val >= 0
        and give_val >= 0
    ):
        return _make(False, "deny:missing_th")
    if give_val < MIN_GIVE_FINAL:
        return _make(False, "deny:insufficient_give")

    if kind == "diff":
        if err_val != 0:
            return _make(False, "deny:diff_nonzero_err")
        return _make(True, "ok:diff_zero_err")

    if kind == "same":
        try:
            rate_cap = float(params.get("rate_same", DEFAULT_RATE_SAME))
        except (TypeError, ValueError):
            rate_cap = DEFAULT_RATE_SAME
        try:
            stop_cap = float(params.get("stop_same", DEFAULT_STOP_SAME))
        except (TypeError, ValueError):
            stop_cap = DEFAULT_STOP_SAME
        eff_stop = min(stop_cap, DEFAULT_STOP_SAME)
        if err_rate > eff_stop:
            return _make(False, "deny:same_stop")
        if err_rate > min(rate_cap, eff_stop):
            return _make(False, "deny:same_over_rate")
        return _make(True, "ok:same_variant_policy")

    return _make(False, "deny:unknown_kind")


def load_contract(model_path: str | Path) -> dict[str, PairContract]:
    """Load `pair_clf.json` (pure stdlib) and return `{pair_key: PairContract}`."""
    p = Path(model_path)
    raw_bytes = p.read_bytes()
    clf_fp = hashlib.sha256(raw_bytes).hexdigest()[:16]
    data = json.loads(raw_bytes.decode("utf-8"))
    ctx = frozenset(
        pair_key(s[0], s[1:])
        for s in (data.get("context") or ())
        if isinstance(s, str) and len(s) >= 2
    )
    out: dict[str, PairContract] = {}
    for key, rec in (data.get("pairs") or {}).items():
        if not isinstance(rec, Mapping):
            continue
        a, b = rec.get("a"), rec.get("b")
        pk = pair_key(str(a), str(b)) if (a and b) else (pair_key(key[0], key[1:]) if len(key) >= 2 else str(key))
        out[pk] = evaluate_pair_contract(pk, rec, clf_fp, context_set=ctx)
    for pk in ctx:
        if pk not in out:
            out[pk] = PairContract(
                pair=pk,
                clf=clf_fp,
                tier="context",
                kind="context",
                p_min=NO_GIVE,
                nested_n=0,
                nested_give=0,
                nested_give_err=0,
                nested_err_rate=1.0,
                pinned=False,
                eligible_standalone=False,
                reason="deny:context",
            )
    return out


def eligible_pairs(contracts: Mapping[str, PairContract]) -> dict[str, PairContract]:
    """Return subset of contracts approved for standalone visual admission."""
    return {pk: c for pk, c in contracts.items() if c.eligible_standalone}
