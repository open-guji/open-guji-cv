"""表格格「放行前筛」逐格证据 `table_pre`（CV4 2026-12-22，汉书表格页试点）。

**只出证据，不放行**：表格格在第四步仍一律退回待审（`seed_admit_cell_state.table_hold_pass`）。这里对每个表格格给：
候选字（收尾首位）、分、领先差、来源通道、「是否过 v3 全部条件」（仅供参考）与**全部**弃权原因码（不是只报第一个）。
条件与阈值逐位对应 ai-team `domain/CV/CV4/汉书表通道条件-v1-冻结-2026-12-22.md`（v2 冻结 d3073cf0183f1a50＋C10，脚本 sha 前缀 5c3757f41626602b），
冻结的数字一个不改：

| 码 | 意思 |
|---|---|
| C1 | 收尾 sim<0.97 或领先<0.03（或没有收尾候选） |
| C2 | 3a 首位≠3c 首位（c3 没有也算不一致） |
| C3 | 一两笔字（收尾字或 3a 首位在 ONE 里） |
| C4 | 形近／文意字组（收尾字在组里，或前三候选与收尾字里两两同组） |
| C5 | 线残嫌疑（touch／cross、traits border／residue／cut≥0.3、框高宽比、宽高比） |
| C6 | 规律不过（干支二连阴阳不符、数字串语法不通） |
| C7 | 框外墨（连通溢出>0.05、左右 8px>0.03、左右 16px>0.04） |
| C8 | 邻框（a 左右间距≤8，b 上下重叠≥2，c 半字叠整字，d 部件字叠整字） |
| C10 | 合并识别：本格与紧邻格合成一图，用本册字形库读成别字（既非本格字也非邻格字）、分≥0.97 且不低于单格−0.01 |
| C11 | 半字门（v4 候选，**不在 pass_v3 里**，pass_v4＝pass_v3 且无 C11）：框高÷同行／同列中位高 min<0.7，或候选在 口日白田月目曰一十巳己已 且 <0.85；`sig` 缺记 no_sig（pass_v4 不给过） |

C10 要字形库匹配器（`match` 回调）；没给就不判并记 `no_matcher`（不悄悄当通过）。C7 要整页灰度图；没给记 `no_image`。
离线脚本 `table_channel_v3.py` 在 ai-team 里，本模块对同一批格应得同一通道（`tests/decide/test_table_pre.py` 冻结小例）。
"""
from __future__ import annotations

import json
import re
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

T = dict(
    sim_min=0.97, lead_min=0.03,
    line_border=0.3, line_residue=0.3, line_cut=0.3,
    h_ratio_min=0.35, w_ratio_min=0.3, aspect_w_over_h_max=2.0, aspect_h_over_w_max=4.0,
    out_ratio_max=0.05, ring8_max=0.03, ring16_max=0.04,
    nb_h_gap=8, nb_v_overlap=2, nb_v_gap=4, nb_tall=1.6, part_v_gap=6, part_tall=1.3, nb_overlap_frac=0.4,
    line_thin=7, line_long=40,
)
MERGE = dict(cov_min=0.97, cov_slack=0.01, v_gap=16, h_gap=8, knn_k=15)
PART = set("口日土工王立士二人入大小木水火田白心言金車女子貝見門刀力又月曰目示糸衣")
ONE = set("一乙二三十丁七八九人入又力刀乃卜了丿丶乂厂亅")
NUM = set("〇零一二三四五六七八九十百千萬万廿卅")
GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
CN = {"〇": 0, "零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CODES = ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C10", "C11")
#: C11 半字门（CV2 12-23 01:20Z 提供，阈值**看过新唐書24册分布才定，24册不能再当验证**，换新册验过再升 v4）：
#: 框高÷同行／同列各框中位高 min(hr_row, hr_col) < 0.7，或候选字在 HALF_SET 且 < 0.85。信号 `sig` 缺（没开 signals）＝不判并记 no_sig。
HALF = dict(min_ratio=0.7, small_ratio=0.85)
HALF_SET = set("口日白田月目曰一十巳己已")


def parse_cn(s: str):
    if not s:
        return None
    s = s.replace("萬", "万").replace("廿", "二十").replace("卅", "三十")
    if all(c in CN for c in s):
        return int("".join(str(CN[c]) for c in s))
    unit = {"十": 10, "百": 100, "千": 1000}
    total = sec = 0
    cur = None
    for c in s:
        if c in CN:
            if cur is not None:
                return None
            cur = CN[c]
        elif c in unit:
            sec += (cur if cur is not None else 1) * unit[c]
            cur = None
        elif c == "万":
            sec += (cur or 0)
            total += (sec or 1) * 10000
            sec = 0
            cur = None
        else:
            return None
    return total + sec + (cur or 0)


def load_groups(path: str | Path | None = None) -> dict[str, set[str]]:
    """字 → 所在字组 id 集（`config/near_groups/registry.json`）。"""
    if path is None:
        from ...cv_root import cv_root
        path = Path(cv_root()) / "config" / "near_groups" / "registry.json"
    grp: dict[str, set[str]] = defaultdict(set)
    for g in json.loads(Path(path).read_text(encoding="utf-8"))["groups"]:
        for m in g["members"]:
            grp[m].add(g["id"])
    return grp


def _ch(r: dict) -> str:
    return (r.get("fin") or {}).get("ch") or ""


def _neighbours(r: dict, cells: list[dict], gap_max: int) -> list[tuple[str, float, float, dict]]:
    """同页邻格：('V'|'H', 间距, 邻格高, 邻格)，间距≤gap_max（含重叠为负）。"""
    x0, y0, x1, y1 = r["bbox_page"]
    w, h = x1 - x0, y1 - y0
    out = []
    for o in cells:
        if o is r:
            continue
        a0, b0, a1, b1 = o["bbox_page"]
        ow = min(x1, a1) - max(x0, a0)
        oh = min(y1, b1) - max(y0, b0)
        nw, nh = a1 - a0, b1 - b0
        if ow >= T["nb_overlap_frac"] * min(w, nw):
            gap = (b0 - y1) if (b0 + b1) > (y0 + y1) else (y0 - b1)
            if gap <= gap_max:
                out.append(("V", gap, nh, o))
        if oh >= T["nb_overlap_frac"] * min(h, nh):
            gap = (a0 - x1) if (a0 + a1) > (x0 + x1) else (x0 - a1)
            if gap <= gap_max:
                out.append(("H", gap, nh, o))
    return out


def c8_hit(r: dict, cells: list[dict]) -> str | None:
    h = r["bbox_page"][3] - r["bbox_page"][1]
    part = _ch(r) in PART
    for d, gap, nh, _ in _neighbours(r, cells, 12):
        if d == "H" and gap <= T["nb_h_gap"]:
            return "C8a"
        if d == "V" and gap <= -T["nb_v_overlap"]:
            return "C8b"
        if d == "V" and gap <= T["nb_v_gap"] and nh >= T["nb_tall"] * h:
            return "C8c"
        if part and d == "V" and gap <= T["part_v_gap"] and nh >= T["part_tall"] * h:
            return "C8d"
    return None


def frame_ink(g: np.ndarray, cx0: int, cx1: int, cy0: int, cy1: int, M: int = 40) -> dict:
    """框外墨三个量（同冻结脚本 frame_ink）：out_ratio、ring8、ring16。"""
    import cv2
    from scipy import ndimage as ndi
    H, W = g.shape
    X0, X1, Y0, Y1 = max(0, cx0 - M), min(W, cx1 + M + 1), max(0, cy0 - M), min(H, cy1 + M + 1)
    reg = g[Y0:Y1, X0:X1]
    _, ink = cv2.threshold(reg, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink = ink > 0
    lab, _ = ndi.label(ink, structure=np.ones((3, 3)))
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        h = sl[0].stop - sl[0].start
        w = sl[1].stop - sl[1].start
        if min(h, w) <= T["line_thin"] and max(h, w) >= T["line_long"]:
            ink[lab == i] = False
    lab, _ = ndi.label(ink, structure=np.ones((3, 3)))
    ys, ye, xs, xe = cy0 - Y0, cy1 - Y0, cx0 - X0, cx1 - X0
    ins = np.zeros_like(ink)
    ins[ys:ye + 1, xs:xe + 1] = True
    inside = int((ink & ins).sum())
    own = np.unique(lab[ins & ink])
    own = own[own > 0]
    om = np.isin(lab, own)
    tot = int(om.sum())
    out = int((om & ~ins).sum())

    def side(B: int) -> float:
        L = ink[ys:ye + 1, max(0, xs - B):xs].sum()
        R = ink[ys:ye + 1, xe + 1:xe + 1 + B].sum()
        return (int(L) + int(R)) / max(1, inside)

    return dict(out_ratio=out / max(1, tot), ring8=side(8), ring16=side(16))


def _page_box(r: dict, W: int) -> tuple[int, int, int, int]:
    """bbox_page（右上原点）→ 左上原点图像的 (x0, x1, y0, y1)。"""
    x0, y0, x1, y1 = r["bbox_page"]
    return int(round(W - 1 - x1)), int(round(W - 1 - x0)), int(round(y0)), int(round(y1))


def c10_hit(r: dict, cells: list[dict], gray: np.ndarray, match: Callable[[np.ndarray], tuple[str | None, float]]):
    """None 或 {邻格字, 合并字, 合并分}。`match(灰度裁块)→(首位候选字, 分)`。"""
    H, W = gray.shape[:2]
    ch = _ch(r)
    x0, y0, x1, y1 = r["bbox_page"]
    w, h = x1 - x0, y1 - y0

    def crop(boxes):
        xs, ys = [], []
        for bx0, by0, bx1, by1 in boxes:
            xs += [W - 1 - bx1, W - 1 - bx0]
            ys += [by0, by1]
        xa, xb, ya, yb = int(round(min(xs))), int(round(max(xs))), int(round(min(ys))), int(round(max(ys)))
        return gray[max(0, ya):yb, max(0, xa):xb]

    own = None
    for o in cells:
        if o is r:
            continue
        a0, b0, a1, b1 = o["bbox_page"]
        nw, nh = a1 - a0, b1 - b0
        ovx = min(x1, a1) - max(x0, a0)
        ovy = min(y1, b1) - max(y0, b0)
        if ovx >= T["nb_overlap_frac"] * min(w, nw):
            gap = (b0 - y1) if (b0 + b1) > (y0 + y1) else (y0 - b1)
            ok = gap <= MERGE["v_gap"]
        elif ovy >= T["nb_overlap_frac"] * min(h, nh):
            gap = (a0 - x1) if (a0 + a1) > (x0 + x1) else (x0 - a1)
            ok = gap <= MERGE["h_gap"]
        else:
            continue
        if not ok:
            continue
        if own is None:
            own = match(crop([r["bbox_page"]]))
        mc, mcov = match(crop([r["bbox_page"], o["bbox_page"]]))
        nc = _ch(o)
        if mc and mc not in (ch, nc) and mcov >= MERGE["cov_min"] and mcov >= own[1] - MERGE["cov_slack"]:
            return {"nb": nc, "char": mc, "cov": round(float(mcov), 3)}
    return None


def c11_hit(r: dict, ch: str):
    """C11 半字门。None＝没有 sig 信号（不判）；False＝不触发；触发返回 {min_hr, why}。"""
    sg = r.get("sig")
    if not sg:
        return None
    vs = [v for v in (sg.get("hr_row"), sg.get("hr_col")) if v is not None]
    if not vs:
        return None
    m = min(vs)
    if m < HALF["min_ratio"]:
        return {"min_hr": m, "why": "low"}
    if ch in HALF_SET and m < HALF["small_ratio"]:
        return {"min_hr": m, "why": "small_char"}
    return False


def evaluate_page(cells: list[dict], gray: np.ndarray | None, groups: dict[str, set[str]],
                  match: Callable[[np.ndarray], tuple[str | None, float]] | None = None) -> dict[str, dict]:
    """一页表格格 → {格 id: {cand, sim, lead, src, pass_v3, abstain[…], merge?}}。

    `cells`：每格 dict，字段同 `scripts/table_acc_export.py`（id、strip／row／incol／slot、bbox_page 右上原点、a3、c3、fin、traits、touch、cross）。
    只含这一页的表格格；`gray` 整页灰度（左上原点）。"""
    if not cells:
        return {}
    hmed = statistics.median(c["bbox_page"][3] - c["bbox_page"][1] for c in cells)
    wmed = statistics.median(c["bbox_page"][2] - c["bbox_page"][0] for c in cells)
    # C6：按「带、行、格内列」排好读序的串
    bad: set[str] = set()
    runs: dict[tuple, list[dict]] = {}
    for r in sorted(cells, key=lambda r: (r["strip"], r["row"], r["incol"], r["slot"])):
        runs.setdefault((r["strip"], r["row"], r["incol"]), []).append(r)
    for v in runs.values():
        s = "".join(_ch(x) for x in v)
        for m in re.finditer(f"[{GAN}][{ZHI}]", s):
            a, b = s[m.start()], s[m.start() + 1]
            if (GAN.index(a) - ZHI.index(b)) % 2 != 0:
                bad |= {x["id"] for x in v[m.start():m.start() + 2]}
        i = 0
        while i < len(v):
            if _ch(v[i]) in NUM:
                j = i
                while j < len(v) and _ch(v[j]) in NUM:
                    j += 1
                if parse_cn("".join(_ch(x) for x in v[i:j])) is None:
                    bad |= {x["id"] for x in v[i:j]}
                i = j
            else:
                i += 1

    out: dict[str, dict] = {}
    for r in cells:
        f = r.get("fin") or {}
        tr = r.get("traits") or {}
        ch = _ch(r)
        x0, y0, x1, y1 = r["bbox_page"]
        w, h = x1 - x0, y1 - y0
        why: list[str] = []
        extra: dict = {}
        if not (f.get("sim", 0) >= T["sim_min"] and (f.get("lead") or 0) >= T["lead_min"]):
            why.append("C1")
        c3 = r.get("c3") or {}
        if c3.get("not_triggered"):
            extra["c3_not_triggered"] = True      # 按需 3c 没给这格算候选：没有这一路证据，不打 C2，但不算通过
        elif c3.get("ch") != ch:
            why.append("C2")
        a3 = r.get("a3") or []
        if ch in ONE or (a3 and a3[0][0] in ONE):
            why.append("C3")
        cand = [c for c, _ in a3[:3]] + [ch]
        gs = [groups.get(c, set()) for c in cand if c]
        if groups.get(ch) or any(len(a & b) > 0 for i, a in enumerate(gs) for b in gs[i + 1:] if a and b):
            why.append("C4")
        if (r.get("touch") or r.get("cross") or tr.get("border", 0) >= T["line_border"] or tr.get("residue", 0) >= T["line_residue"]
                or tr.get("cut", 0) >= T["line_cut"] or h < T["h_ratio_min"] * hmed or w < T["w_ratio_min"] * wmed
                or w / max(h, 1) > T["aspect_w_over_h_max"] or h / max(w, 1) > T["aspect_h_over_w_max"]):
            why.append("C5")
        if r["id"] in bad:
            why.append("C6")
        c8 = c8_hit(r, cells)
        if c8:
            why.append("C8")
            extra["c8"] = c8
        if gray is None:
            extra["no_image"] = True
        else:
            H, W = gray.shape[:2]
            cx0, cx1, cy0, cy1 = _page_box(r, W)
            m = frame_ink(gray, cx0, cx1, cy0, cy1)
            extra["frame_ink"] = {k: round(float(v), 4) for k, v in m.items()}
            if m["out_ratio"] > T["out_ratio_max"] or m["ring8"] > T["ring8_max"] or m["ring16"] > T["ring16_max"]:
                why.append("C7")
            if match is None:
                extra["no_matcher"] = True
            else:
                mg = c10_hit(r, cells, gray, match)
                if mg:
                    why.append("C10")
                    extra["merge"] = mg
        pass_v3 = (not why and "no_image" not in extra and "no_matcher" not in extra
                   and "c3_not_triggered" not in extra)   # 只看 C1…C10，不含 C11；没有 3c 证据的格不算过
        hit11 = c11_hit(r, ch)
        if hit11 is None:
            extra["no_sig"] = True
        elif hit11:
            why.append("C11")
            extra["c11"] = hit11
        out[r["id"]] = {"cand": ch or None, "sim": f.get("sim"), "lead": f.get("lead"), "src": "glyph_analyzer",
                        "pass_v3": pass_v3, "pass_v4": pass_v3 and hit11 is False, "abstain": why, **extra}
    return out


def sort_codes(codes: Iterable[str]) -> list[str]:
    return sorted(codes, key=lambda c: CODES.index(c) if c in CODES else 99)
