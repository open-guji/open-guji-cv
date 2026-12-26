"""decide-bench 的异体判定（严格码位口径，score_rev 加 1 起）。

- ``strict_var``：只认生产异体图（``open_guji_cv.variants.variant_edge``，进 variant_graph_fingerprint 的那份），
  排除仅含 ``NEVER_SOURCES``（``unihan:kSpoofingVariant`` / ``hydzd-borrowed``）的风险边。
  「放成异体」只记这一类；其余异码一律算「放错字」（Sheldon：严格码位）。
- ``loose_only``：不在生产图、但在 ``config/hanzi/core/edges.tsv`` 里 type=variant 的对（含 charcomp:rt 部件檢索展示用异体、
  zi:link 等，来源宽松，如 胄/胃、大/太）。这类格仍记「放错字」，计入 wrong_admit，另报子集计数 ``wrong_admit_loose_variant``。
只改评测，不碰 Step、不进指纹。
"""
from __future__ import annotations

from pathlib import Path


def strict_var(a: str, b: str) -> bool:
    if not (a and b):
        return False
    try:
        from open_guji_cv.variants import variant_edge
    except Exception:  # noqa: BLE001
        return False
    ve = variant_edge(a, b)
    return ve.has_edge and not ve.never_only


def load_loose_edges(cv_root: Path) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    ef = Path(cv_root) / "config/hanzi/core/edges.tsv"
    if ef.exists():
        for l in ef.read_text(encoding="utf-8").splitlines():
            t = l.split("\t")
            if len(t) > 2 and t[2] == "variant":
                edges |= {(t[0], t[1]), (t[1], t[0])}
    return edges


def make_loose_only(cv_root: Path):
    edges = load_loose_edges(cv_root)
    return lambda a, b: bool(a and b) and (a, b) in edges and not strict_var(a, b)
