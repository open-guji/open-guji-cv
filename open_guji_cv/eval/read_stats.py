"""3 识字：每册生产遥测（`doc/3-识字/数据定义.md` 的 P 层）。

纯函数：读一册已有的产物（`<产物根>/<册>/<步>/pNNNN.json`），算每个小步的运行量与分布，返回
`{(section, key): Stat}`。**不写库、不重跑任何步、不读金标**；manager 收轮时拿结果写 `progress_metric`
（section＝`read_3a`…`read_final`，writer＝`cv3`）。cv 不碰数据库（上游解耦契约）。

口径：
- 比率一律 0–1 的小数（unit `rate`），不是百分数（bench 结果里的 `same 率` 是百分数，换算别搞混）。
- 取定字步采用的那份切法：`char_decide`／`seed_admit`／`align_ref` 的 `alt_cols` 里的列读 `alt_columns` 同列，其余列读 `columns`（12-22 起；原来只读主切法）。
- 步的产物不在就不出该 section 的键（不写 0，免得「没跑」被读成「全是 0」）。
- 键名登记在数据定义；键一经登记不改，要改加别名。
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median

#: 3d 判「亮」的原始分门槛（同 `eval/benches/read_vol.py::THR`，是量法不是书参数）
BRIGHT = 0.5


#: 库首位分数到这个数才算数（再低多半是库里没有这个字，怪不到刻例头上）
VOTE_COV = 0.93
#: 「库很有把握却与定字不符」：首位分 ≥0.97、比定的字高出 ≥0.03（2027-01-01 查错字用的就是这一条）
STRONG_COV, STRONG_LEAD = 0.97, 0.03
#: 刻例投票：不符的那几次中位分 ≥ 这个数才算疑似标错。再低的多半是库里缺真字、近形字顶上来（2027-01-01：
#: 五部书看图认定标错的 33 个刻例，中位分 ≥0.975 的占 32；全上古文 001 看图 88 个刻例，标错的 3 个都 ≥0.975）
VOTE_SUSPECT_COV = 0.975
#: 字形本来就分不开、靠上下文定的组：库首位在组内换来换去不怪刻例，也不算强冲突（归形近字专线）
SAME_SHAPE = (frozenset("己已巳"), frozenset("日曰"))
#: 明细最多带几条（看板一格放不下更多，全量跑 `read_stats` 的人自己去产物里翻）
DETAIL_N = 20
STRONG_N = 500                # 强冲突要列全：manager 拿它与登记过的格对，差出来的才是新错字嫌疑


@dataclass(frozen=True)
class Stat:
    value: float | None
    unit: str = "rate"          # rate／count／text
    text: str = ""              # unit=text 时的值
    detail: dict | None = None


def _pages(vol_dir: Path, step: str) -> list[Path]:
    return sorted((vol_dir / step).glob("p[0-9][0-9][0-9][0-9].json"))


def _alt_use(f: Path) -> dict[int, str]:
    """这一页定字步换用备选切法的列 `{列: alt_id}`：读 char_decide／seed_admit 的 `alt_cols`，没有再读 align_ref 的
    （同 `products.alt_view.alt_cols_of` 的次序）。形状新旧都认（`[列]` 读作 a1）。"""
    from ..products.alt_id import alt_cols_map
    for step in ("char_decide", "seed_admit", "align_ref"):
        g = f.parent.parent / step / f.name
        if g.is_file():
            d = json.loads(g.read_text(encoding="utf-8"))
            d = d.get(step, d)
            if d.get("alt_cols"):
                return alt_cols_map(d["alt_cols"])
    return {}


def _col_of(cell_id) -> int | None:
    try:
        return int(str(cell_id).split(":")[2])
    except (IndexError, ValueError):
        return None


def _doc_cells(d: dict, use: dict[int, str]) -> list[dict]:
    cols = [col for col in d.get("columns", []) if col.get("col") not in use]
    for col in d.get("alt_columns", []) or []:
        if use.get(col.get("col")) == (col.get("alt_id") or "a1"):
            cols.append(col)
    return [c for col in cols for c in col.get("chars", [])]


def _cells(f: Path, step: str) -> list[dict]:
    """一页的格记录，**取定字步采用的那份切法**：换用备选的列读 `alt_columns` 同列（按 alt_id，缺省 a1），其余列读 `columns`。
    （脉经 4 有 3.6% 的列换了备选，格编号在备选格网里重编，不能按主切法同号 id 混读。）"""
    d = json.loads(f.read_text(encoding="utf-8"))
    d = d.get(step, d)
    return _doc_cells(d, _alt_use(f))


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 6) if b else None


def _lib_vs_final(vol: Path, files, out: dict) -> None:
    """库首位对定字（只看放行格，异体不算不符；备选切法列取选定那份）：
    - `read_3a.top1_disagree_rate`、`read_3a.strong_conflict`：后者是书文可能定错的格，detail 里列出；人点过的格不算；
    - `read_lib.vote_suspect`：**刻例投票**——一个刻例当过几次库首位、其中几次与定字不符；不符 ≥2 次、过半、且不符那几次中位分 ≥0.975＝疑似标错。
      只是疑似：也可能是定字错了，撤之前要看图。"""
    fd = [f for f in files("char_decide") if (vol / "glyph_match" / f.name).is_file()]
    if not fd:
        return
    from ..variants import are_variants
    use_n: Counter = Counter()
    bad_n: Counter = Counter()
    pairs: dict[str, Counter] = {}
    covs: dict[str, list] = {}
    tops = dis = 0
    strong = []
    for f in fd:
        gm = {c.get("id"): c for c in _cells(vol / "glyph_match" / f.name, "glyph_match")}
        for q in _cells(f, "char_decide"):
            x, ch = gm.get(q.get("id")), q.get("char")
            cands = (x or {}).get("candidates") or ([[x["char"], x.get("cov") or 1.0]] if x and x.get("char") else [])
            if not q.get("admit") or not ch or not cands or cands[0][1] < VOTE_COV:
                continue
            top, cov = cands[0][0], cands[0][1]
            bad = top != ch and not are_variants(top, ch) and not any(top in g and ch in g for g in SAME_SHAPE)
            tops += 1
            dis += bad
            own = next((v for c, v in cands if c == ch), 0.0)
            if bad and q.get("channel") != "human" and cov >= STRONG_COV and cov - own >= STRONG_LEAD:
                strong.append([q["id"], ch, top, round(cov, 3)])
            k = x.get("cand_id")
            if k:
                use_n[k] += 1
                if bad:
                    bad_n[k] += 1
                    covs.setdefault(k, []).append(cov)
                    pairs.setdefault(k, Counter())[top + "→" + ch] += 1
    out[("read_3a", "top1_disagree_rate")] = Stat(_rate(dis, tops), detail={"n": tops})
    strong.sort(key=lambda r: -r[3])
    out[("read_3a", "strong_conflict")] = Stat(len(strong), "count", detail={"cells": strong[:STRONG_N]} if strong else None)
    if use_n:                        # 旧包没有 cand_id（cv 0.11 以前）就不出
        sus = sorted((k for k, b in bad_n.items() if b >= 2 and b * 2 >= use_n[k]
                      and median(covs[k]) >= VOTE_SUSPECT_COV), key=lambda k: (-bad_n[k], k))
        out[("read_lib", "vote_exemplars")] = Stat(len(use_n), "count")
        out[("read_lib", "vote_suspect")] = Stat(len(sus), "count", detail={"rows": [
            [k, use_n[k], bad_n[k], dict(pairs[k].most_common(3))] for k in sus[:DETAIL_N]]} if sus else None)


def read_stats(vol_dir: str | Path, pages: list[int] | None = None) -> dict[tuple[str, str], Stat]:
    """一册的识字遥测。`vol_dir`＝`<产物根>/<册>`；`pages` 给了只算这些页。"""
    vol = Path(vol_dir)
    want = {f"p{p:04d}.json" for p in pages} if pages else None

    def files(step: str) -> list[Path]:
        return [f for f in _pages(vol, step) if want is None or f.name in want]

    out: dict[tuple[str, str], Stat] = {}

    _lib_vs_final(vol, files, out)

    # ---- 3a
    fa = files("glyph_match")
    if fa:
        verd, ref_n, ref_bad = Counter(), 0, 0
        agree_n = agree_miss = 0
        for f in fa:
            ref = {}
            fr = vol / "align_ref" / f.name
            if fr.is_file():
                dr = json.loads(fr.read_text(encoding="utf-8"))
                dr = dr.get("align_ref", dr)
                ref = {x["id"]: x["ref_char"] for x in dr.get("coord") or [] if x.get("ref_char")}
            use = _alt_use(f)
            for c in _cells(f, "glyph_match"):
                v = c.get("verdict") or "none"
                verd[v] += 1
                r = None if _col_of(c.get("id")) in use else ref.get(c.get("id"))   # 换列的格编号在备选格网里重编，不拿主切法的参校字对它
                if v == "same" and r:
                    ref_n += 1
                    ref_bad += c.get("char") != r
                ag = c.get("agree")
                if isinstance(ag, dict) and isinstance(ag.get("cands"), dict):
                    cands = c.get("candidates") or []
                    top_ch = c.get("char") or (cands[0][0] if cands else None)
                    if top_ch and top_ch in ag["cands"]:
                        agree_n += 1
                        if int((ag["cands"][top_ch] or {}).get("n") or 0) == 0:
                            agree_miss += 1
        n = sum(verd.values())
        out[("read_3a", "cells")] = Stat(n, "count")
        for k in ("same", "unsure", "diff"):
            out[("read_3a", f"{k}_rate")] = Stat(_rate(verd.get(k, 0), n))
        out[("read_3a", "abstain_rate")] = Stat(_rate(verd.get("none", 0) + verd.get("abstain", 0), n))
        out[("read_3a", "ref_disagree_rate")] = Stat(_rate(ref_bad, ref_n), detail={"same_with_ref": ref_n})
        if agree_n:
            out[("read_3a", "lib_miss_rate")] = Stat(_rate(agree_miss, agree_n), detail={"with_agree": agree_n})
    else:
        n = 0

    # ---- 3b（分母＝3a 的格数；一格多组按格去重算触发率，按组各算各的；方法弃权率与两两一致率按方法输出算）
    fb = files("glyph_near")
    if fb and n:
        trig_cells, by_group = set(), Counter()
        m_tot, m_abs = Counter(), Counter()
        agree_pairs = tot_pairs = 0
        methods_sha = ""
        for f in fb:
            raw = json.loads(f.read_text(encoding="utf-8"))
            page_d = raw.get("glyph_near", raw)
            if not methods_sha and page_d.get("methods_sha"):
                methods_sha = str(page_d["methods_sha"])
            for c in _doc_cells(page_d, _alt_use(f)):
                trig_cells.add(c.get("id"))
                by_group[c.get("group") or "?"] += 1
                picks: list[str] = []
                for mo in c.get("methods") or []:
                    mname = str(mo.get("method") or "?")
                    m_tot[mname] += 1
                    ev = mo.get("evidence") or {}
                    sims = mo.get("sims") or {}
                    if ev.get("error"):
                        abstained = True
                        pick = None
                    elif "char" in ev:
                        pick = ev.get("char")
                        abstained = pick is None
                    elif sims:
                        pick = max(sims.items(), key=lambda kv: kv[1])[0]
                        abstained = False
                    else:
                        pick = None
                        abstained = True
                    if abstained:
                        m_abs[mname] += 1
                    elif pick is not None:
                        picks.append(str(pick))
                if len(picks) >= 2:
                    for i in range(len(picks)):
                        for j in range(i + 1, len(picks)):
                            tot_pairs += 1
                            if picks[i] == picks[j]:
                                agree_pairs += 1
        out[("read_3b", "trigger_rate")] = Stat(_rate(len(trig_cells), n))
        for g, k in sorted(by_group.items()):
            out[("read_3b", f"trigger_rate.{g}")] = Stat(_rate(k, n))
        for mname, tot in sorted(m_tot.items()):
            out[("read_3b", f"abstain_rate.{mname}")] = Stat(_rate(m_abs[mname], tot), detail={"n": tot})
        if tot_pairs:
            out[("read_3b", "agree_rate")] = Stat(_rate(agree_pairs, tot_pairs), detail={"pairs": tot_pairs})
        if methods_sha:
            out[("read_3b", "methods_sha")] = Stat(None, "text", text=methods_sha)

    # ---- 3c（稀疏产物：页顶层 `trigger{rule, ids, alt_ids, n_cells}`，没有就是全格；读口约定见 3c 按需触发规则第十节。
    #      只有触发集合里的格应有记录，没触发的不算缺也不算空；分母＝应有记录的格）
    fc = files("glyph_candidate")
    if fc:
        expect = ran = empty = missing = trig_n = cells_n = 0
        sparse = False
        for f in fc:
            d = json.loads(f.read_text(encoding="utf-8"))
            d = d.get("glyph_candidate", d)
            recs = {c.get("id"): c for c in _doc_cells(d, _alt_use(f))}
            tg = d.get("trigger")
            if tg is None:
                expect += len(recs)
                cells_n += len(recs)
                for c in recs.values():
                    if c.get("ran", True):
                        ran += 1
                        empty += not c.get("cands")
            else:
                sparse = True
                ids = set(tg.get("ids") or [])
                trig_n += len(ids)
                cells_n += int(tg.get("n_cells") or 0)
                expect += len(ids)
                missing += len(ids - set(recs))
                for i in ids & set(recs):
                    c = recs[i]
                    if c.get("ran", True):
                        ran += 1
                        empty += not c.get("cands")
        out[("read_3c", "ran_rate")] = Stat(_rate(ran, expect))
        out[("read_3c", "empty_rate")] = Stat(_rate(empty, ran))
        if sparse:
            out[("read_3c", "triggered_rate")] = Stat(_rate(trig_n, cells_n))
            out[("read_3c", "missing_rate")] = Stat(_rate(missing, trig_n))

    # ---- 3d（放行格另报，优先读 char_decide，回落 seed_admit）
    fd = files("cell_traits")
    if fd:
        rows, keys = [], set()
        for f in fd:
            adm = {}
            for _step in ("char_decide", "seed_admit"):
                fs = vol / _step / f.name
                if fs.is_file():
                    adm = {c["id"]: bool(c.get("admit")) for c in _cells(fs, _step)}
                    break
            for c in _cells(f, "cell_traits"):
                s = {k: float(v) for k, v in (c.get("scores") or {}).items() if v is not None}
                keys |= set(s)
                rows.append((s, adm.get(c.get("id"))))
        n3d = len(rows)
        for k in sorted(keys):
            out[("read_3d", f"bright.{k}")] = Stat(_rate(sum(s.get(k, 0) >= BRIGHT for s, _ in rows), n3d))
            a = [s for s, ad in rows if ad is True]
            if a:
                out[("read_3d", f"bright_admitted.{k}")] = Stat(_rate(sum(s.get(k, 0) >= BRIGHT for s in a), len(a)))

    # ---- 3e（看图大模型，无产物不出键；cost_usd 不在 PageVis 里暂不出）
    fe = files("glyph_vis")
    if fe:
        trig_n = hits = calls = 0
        marks = Counter()
        for f in fe:
            d = json.loads(f.read_text(encoding="utf-8"))
            d = d.get("glyph_vis", d)
            u = d.get("usage") or {}
            calls += int(u.get("calls") or 0)
            for col in d.get("columns") or []:
                for r in col.get("chars") or []:
                    trig_n += 1
                    if r.get("cache_hit"):
                        hits += 1
                    for mk in r.get("trigger") or []:
                        marks[mk] += 1
        out[("read_3e", "trigger_rate")] = Stat(_rate(trig_n, n)) if n else Stat(None)
        for mk, k in sorted(marks.items()):
            out[("read_3e", f"trigger.{mk}")] = Stat(_rate(k, n)) if n else Stat(None)
        out[("read_3e", "cache_hit_rate")] = Stat(_rate(hits, trig_n))
        out[("read_3e", "calls")] = Stat(calls, "count")

    ff = files("glyph_analyzer")
    if ff:
        tot = nc = has_p = 0
        src = Counter()
        for f in ff:
            for c in _cells(f, "glyph_analyzer"):
                tot += 1
                nc += len(c.get("cands") or [])
                if any(x.get("p") is not None for x in c.get("cands") or []):
                    has_p += 1
                    src[(c.get("p_src") or "?").split("@")[0]] += 1
        out[("read_final", "cands_n_mean")] = Stat(round(nc / tot, 3) if tot else None, "count")
        out[("read_final", "has_p_rate")] = Stat(_rate(has_p, tot))
        for s, k in sorted(src.items()):
            out[("read_final", f"p_src.{s}")] = Stat(_rate(k, tot))
    return out


def to_rows(stats: dict[tuple[str, str], Stat]) -> list[dict]:
    """转成 `progress_metric` 行（manager 补 book_id、vol、writer、label）。"""
    return [{"section": s, "key": k, "value": v.value, "unit": v.unit, "value_text": v.text or None,
             "detail": json.dumps(v.detail, ensure_ascii=False) if v.detail else None}
            for (s, k), v in sorted(stats.items())]
