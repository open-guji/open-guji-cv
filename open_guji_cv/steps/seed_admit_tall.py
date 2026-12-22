"""并格闸（只降级，`SeedAdmitParams.tall_cell_veto`，缺省开，CV4 2026-12-22）。

一格里其实是两个字（切分把相邻两字并进一个框：格高≈2 倍列中位，整理本对位只给其中一个字，放行就是错字加漏字）。
SGW 001 实测、CV2 高格候选 349 格（真并 142）里仍在放行的真并格 16 格（全上古文 3、三国志 8、后汉书 4、汉书 1）。

判据（`tall_cell_defects`，纯函数）：已放行、非人裁的正文格，字框高 ≥ `TALL_H`×本列中位、宽在 `TALL_W` 范围、本列 ≥1.38×中位的格 ≤3、
无 rule_bar／seal_region／wide_gap／off_center 旗、墨比 ≥0.12，并且「**这个字确实是一个字**」的证据拿不出——
即 格高比 ÷ 该字的惯常格高比 ≥ `TALL_OVER`。该字的惯常格高比取 `TALL_PRIOR`（律、準、萬、頁、第、年…本来就高的字，
由 6 书 107 册放行格的同字格高比中位数统计，样本 ≥8 才进表），不在表里按 1.0（宁可送审）。
退回待审：doubt `seg_defect`＋`tall_cell`，`evidence.tall_cell` 记判据，`evidence.seg_kind=merged`（manager 已认）。"""
from __future__ import annotations

from .seed_admit_common import _demote, is_human_ruling

TALL_H = 1.6          # 格高 ≥ 本列正文格高中位数的倍数（CV2 高格候选判据）
TALL_W = (0.85, 1.12)  # 字宽 / 本列字宽中位数
TALL_NCOL = 3         # 本列 ≥1.38× 中位的格不多于这个数（整列都高多半是大字列）
TALL_INK = 0.12
TALL_OVER = 1.4       # 格高比 ÷ 惯常格高比 ≥ 此值才拦（CV2 349 格上调：真并 16/16 拦、误报放行 129 格误退 84；1.5 则漏 2 格、误退 29）
TALL_OVER_MATCH_REF = 1.75  # 通道 match_ref（整理本对位、字与对位字相同）的格要更高才拦：349 格标签里 over≥1.4 的 match_ref 放行格 误报 13／真并 2（焉 1.81、大 1.76），
#                           误报多是「本来就高的字」（凖律萬第…）惯常高比表没覆盖；其余通道 witness3／replace／coord／rare_ref 真并占多数，仍按 TALL_OVER（CV4 12-22 PST）
TALL_SKIP_FLAGS = ("rule_bar", "seal_region", "wide_gap", "off_center")
from .seed_admit_tall_prior import TALL_PRIOR  # noqa: E402


def _g(x, k, d=None):
    return x.get(k, d) if isinstance(x, dict) else getattr(x, k, d)


def tall_cell_defects(char_cols, admitted: dict[str, str], prior: dict[str, float] | None = None,
                      channels: dict[str, str] | None = None) -> dict[str, dict]:
    """放行格 `admitted`{格号: 字} 里疑似「两字并一格」的 → {格 id: {ratio, prior, over}}。纯函数，`char_index.columns`（或其 dict）。"""
    out: dict[str, dict] = {}
    if not admitted:
        return out
    pr = TALL_PRIOR if prior is None else prior
    for c in char_cols or []:
        main = [x for x in (_g(c, "chars") or []) if _g(x, "cell_type") == "char" and not _g(x, "sub")]
        if len(main) < 5 or not any(str(_g(x, "id")) in admitted for x in main):
            continue
        hs = sorted(float(_g(x, "height") or 0.0) for x in main)
        ws = sorted(float(_g(x, "width") or 0.0) for x in main)
        mh, mw = hs[len(hs) // 2], ws[len(ws) // 2]
        if mh <= 0 or mw <= 0:
            continue
        if sum(1 for h in hs if h >= 1.38 * mh) > TALL_NCOL:
            continue
        for x in main:
            cid = str(_g(x, "id"))
            if cid not in admitted:
                continue
            r = float(_g(x, "height") or 0.0) / mh
            w = float(_g(x, "width") or 0.0) / mw
            if r < TALL_H or not (TALL_W[0] <= w <= TALL_W[1]):
                continue
            if any(f in (_g(x, "flags") or []) for f in TALL_SKIP_FLAGS) or float(_g(x, "ink_ratio") or 0.0) < TALL_INK:
                continue
            p = float(pr.get(admitted[cid], 1.0))
            over = r / max(p, 1.0)
            need = TALL_OVER_MATCH_REF if (channels or {}).get(cid) == "match_ref" else TALL_OVER
            if over >= need:
                out[cid] = {"ratio": round(r, 2), "prior": round(p, 2), "over": round(over, 2)}
    return out


def _tall_cell_pass(ctx, page: int, out: list) -> int:
    """并格闸（只降级）。→ 降级格数。已放行、非人裁（AI 钉受管）；读不到 char_index 当没有、不挡收尾。"""
    cand = {rec.id: rec.char for col in out for rec in (col.chars or [])
            if rec.admit and rec.char and not is_human_ruling(rec, cut=True, tall=True)}
    if not cand:
        return 0
    try:
        ci = ctx.product("char_index", page)
    except Exception:                     # noqa: BLE001
        return 0
    chan = {rec.id: rec.channel for col in out for rec in (col.chars or []) if rec.id in cand}
    bad = tall_cell_defects(_g(ci, "columns"), cand, None, chan)
    if not bad:
        return 0
    n = 0
    hits: list[str] = []
    for col in out:
        for rec in col.chars or []:
            ev = bad.get(rec.id)
            if not ev or rec.id not in cand:
                continue
            rec.evidence = {**(rec.evidence or {}), "tall_cell": ev, "seg_kind": "merged"}
            rec.doubts = list(dict.fromkeys(list(rec.doubts or []) + ["seg_defect", "tall_cell"]))
            _demote(rec, "tall_cell")
            hits.append(f"{rec.id}「{rec.char}」×{ev['ratio']}")
            rec.admit, rec.channel, rec.provenance = False, None, ""
            n += 1
    if hits:
        ctx.log(f"seed_admit p{page}: 并格闸 {len(hits)} 格退回待审（doubt seg_defect／tall_cell，疑一格两字）：{'；'.join(hits)}")
    return n
