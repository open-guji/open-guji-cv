"""出 cv 流程图的 A4 打印版：总览一页＋四大步各一页（横版，打出来字号不小于 8 磅）。

    python wiki/tools/make_flow_a4.py

出 wiki/images/flow-a4-0-总览.png … flow-a4-4-定字.png（Wiki 用）和 wiki/images/cv-flow-a4.pdf（五页 A4 横版，打印用）。
画布 1485×1050 单位 = A4 横版 297×210 mm（1 单位 0.2 mm），正文 16 单位 ≈ 9 磅，最小 14 单位 ≈ 8 磅。
步骤、产物以骨架 `pipelines/_skeleton.yaml`、默认链 `pipelines/guji_default.yaml`、各大步 README 和
「步骤与产物.md」为准；加减小步、改产物名时改下面各页的 box(...) 重出。大图（一张看全）见 make_flow.py。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_flow import FONT, MONO, RES, _wrap, esc  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "images"
PW, PH = 1485, 1050
LINE = 22
STAGE_COLOR = {1: "#3f51b5", 2: "#00796b", 3: "#f57f17", 4: "#c62828", 0: "#37474f"}
KIND = {
    "step": ("#ffffff", "#37474f", ""),
    "final": ("#fff8e1", "#f9a825", ""),
    "gate": ("#fce4ec", "#ad1457", ""),
    "old": ("#fafafa", "#9e9e9e", "6,5"),
    "src": ("#efebe9", "#5d4037", ""),
    "mgr": ("#eceff1", "#455a64", "7,5"),
}


class Box:
    def __init__(self, x, y, w, title, ids="", ins=(), outs=(), res=(), tag="", kind="step", h=None, note=()):
        self.x, self.y, self.w = x, y, w
        self.title, self.ids, self.ins, self.outs, self.res = title, ids, list(ins), list(outs), list(res)
        self.tag, self.kind, self.note = tag, kind, list(note)
        n = len(self.ins) + len(self.outs) + len(self.note)
        self.h = h or (14 + 22 + (LINE if ids else 0) + LINE * n + (34 if res else 8) + 6)

    def r(self, f=0.5):
        return self.x + self.w, self.y + self.h * f

    def l(self, f=0.5):
        return self.x, self.y + self.h * f

    def t(self, f=0.5):
        return self.x + self.w * f, self.y

    def b(self, f=0.5):
        return self.x + self.w * f, self.y + self.h

    def svg(self):
        fill, stroke, dash = KIND[self.kind]
        sw = 3 if self.kind == "final" else 1.8
        o = [f'<rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h}" rx="10" fill="{fill}" stroke="{stroke}" '
             f'stroke-width="{sw}"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>"]
        y = self.y + 14 + 19
        o.append(f'<text x="{self.x + 14}" y="{y}" font-size="20" font-weight="bold" fill="#212121">{esc(self.title)}</text>')
        if self.tag:
            tw = 15 * len(self.tag) + 14
            o.append(f'<rect x="{self.x + self.w - tw - 10}" y="{self.y + 11}" width="{tw}" height="24" rx="12" fill="#e0e0e0"/>'
                     f'<text x="{self.x + self.w - tw / 2 - 10}" y="{self.y + 28}" font-size="14.5" fill="#424242" '
                     f'text-anchor="middle">{esc(self.tag)}</text>')
        y += 5
        if self.ids:
            y += LINE - 2
            o.append(f'<text x="{self.x + 14}" y="{y}" font-size="15.5" font-family="{MONO}" fill="#455a64">{esc(self.ids)}</text>')
            y += 2
        for pre, items, col in (("入", self.ins, "#455a64"), ("出", self.outs, "#1b5e20")):
            for i, s in enumerate(items):
                y += LINE
                if i == 0:
                    o.append(f'<text x="{self.x + 14}" y="{y}" font-size="15" font-weight="bold" fill="{col}">{pre}</text>')
                o.append(f'<text x="{self.x + 36}" y="{y}" font-size="16" fill="#263238">{esc(s)}</text>')
        for s in self.note:
            y += LINE
            o.append(f'<text x="{self.x + 14}" y="{y}" font-size="15" fill="#616161">{esc(s)}</text>')
        if self.res:
            bx, by = self.x + 12, self.y + self.h - 32
            for k in self.res:
                o.append(badge(bx, by, k))
                bx += badge_w(k) + 7
        return "\n".join(o)


def badge_w(k):
    return 15 * len(RES[k][0]) + 16


def badge(x, y, k, fs=14.5):
    name, color = RES[k][0], RES[k][1]
    w = badge_w(k)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="23" rx="11.5" fill="{color}"/>'
            f'<text x="{x + w / 2}" y="{y + 17}" font-size="{fs}" fill="#fff" text-anchor="middle">{esc(name)}</text>')


COLORS = set()


def arrow(p, q, *, via=(), color="#546e7a", dash="", label="", lx=None, ly=None, width=2.2, head=True, anchor="middle"):
    COLORS.add(color)
    pts = [p, *via, q]
    d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    s = (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"'
         + (f' marker-end="url(#ah-{color[1:]})"' if head else "") + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")
    if label:
        if lx is None:
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 7
        s += (f'<text x="{lx}" y="{ly}" font-size="15" fill="{color}" text-anchor="{anchor}" font-weight="bold" '
              f'paint-order="stroke" stroke="#fff" stroke-width="5">{esc(label)}</text>')
    return s


def text(x, y, s, fs=16, color="#263238", bold=False, anchor="start", mono=False):
    return (f'<text x="{x}" y="{y}" font-size="{fs}" fill="{color}" text-anchor="{anchor}"'
            + (' font-weight="bold"' if bold else "") + (f' font-family="{MONO}"' if mono else "") + f">{esc(s)}</text>")


def lane(x, y, w, h, label, color="#78909c"):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#ffffff" fill-opacity="0.6" stroke="{color}" '
            f'stroke-dasharray="5,5" stroke-width="1.5"/>' + text(x + 12, y + 23, label, 16, color, True))


def notes(x, y, w, title, items, color="#37474f", fs=15.5, lh=23):
    """要点框：items 每条自动折行。"""
    n = int((w - 40) / fs)
    lines = []
    for it in items:
        parts = _wrap(it, n)
        lines.append(("• " + parts[0], True))
        lines += [("  " + p, False) for p in parts[1:]]
    h = 46 + lh * len(lines) + 10
    o = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#fafafa" stroke="#b0bec5"/>',
         text(x + 16, y + 30, title, 17.5, color, True)]
    yy = y + 46
    for s, _ in lines:
        yy += lh
        o.append(text(x + 16, yy - 4, s, fs, "#37474f"))
    return "\n".join(o), h


def page(stage, title, sub, body, legend_keys=()):
    c = STAGE_COLOR[stage]
    head = (f'<rect x="0" y="0" width="{PW}" height="74" fill="{c}"/>'
            + text(30, 47, title, 30, "#ffffff", True)
            + text(PW - 30, 47, sub, 17, "#ffffff", anchor="end"))
    foot = text(PW - 30, PH - 10, "open-guji-cv · 默认链 guji_default · 以 cv dev 上骨架 _skeleton.yaml、guji_default.yaml、"
                "各大步 README 为准 · 出图 wiki/tools/make_flow_a4.py", 12.5, "#757575", anchor="end")
    leg = ""
    if legend_keys:
        x = 30
        leg = text(x, PH - 46, "外部资源：", 15, "#455a64", True)
        x += 84
        for k in legend_keys:
            leg += badge(x, PH - 63, k)
            x += badge_w(k) + 8
    defs = "".join(
        f'<marker id="ah-{col[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" '
        f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{col}"/></marker>' for col in sorted(COLORS))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{PW}" height="{PH}" viewBox="0 0 {PW} {PH}" '
            f'font-family="{FONT}"><defs>{defs}</defs><rect width="{PW}" height="{PH}" fill="#ffffff"/>'
            f"{head}\n{body}\n{leg}\n{foot}</svg>")


def render(bx: list[Box], extra: list[str]) -> str:
    return "\n".join(extra + [b.svg() for b in bx])


# ── 第 0 页：总览 ──────────────────────────────────────────────────
def p_overview() -> str:
    COLORS.clear()
    o, bx = [], []
    cw, gap, x0, y0 = 336, 28, 30, 96
    stages = [
        (1, "1 版面", "layout", "认位置、判类型", [
            ("1a 页面预检", "page_survey · invert_detect", [], ""),
            ("1b 版框界行", "border｜line｜block_detect", ["cfg"], "按版式"),
            ("闸 border_detect_gate", "判页型、列数、缺框", [], "gate"),
            ("1c 印章", "seal_detect", [], "grid"),
        ], ("交给 2", "borders · seals · 闸清单")),
        (2, "2 切字", "cut", "拉直、去线、切格、收紧框", [
            ("2a 拉直", "column_warp｜crop｜trace", ["cfg"], "按版式"),
            ("2b 字带左右边", "column_band", [], "grid"),
            ("2c 列端字", "column_end", [], "grid"),
            ("列几何", "column_geometry", [], "grid"),
            ("2d 字间切分", "row_segment｜_runs｜cell_cut", ["model", "cfg"], "按版式"),
            ("2e 字框压缩", "cell_shrink", [], "共用"),
            ("闸 cut_gate", "只出裁决", [], "gate"),
        ], ("交给 3", "char_index · char_patch 字块图")),
        (3, "3 识字", "read", "只从字块图取证，不定字", [
            ("3a 字形库匹配", "glyph_match", ["glyph"], ""),
            ("3b 形近字组", "glyph_near", ["model", "groups"], "缺省开"),
            ("3f 外部单字 OCR", "glyph_ocr", ["model"], "缺省关"),
            ("3c 按图候选", "glyph_candidate", ["model"], "缺省关"),
            ("3d 其他特征", "cell_traits", [], "缺省开"),
            ("3e 看图大模型", "glyph_vis", ["llm"], "缺省关"),
            ("识字收尾", "glyph_analyzer", [], "final"),
        ], ("交给 4", "glyph_analyzer 每格候选＋p＋证据")),
        (4, "4 定字", "decide", "对参校本、合证据、判放行", [
            ("4a 参照对位", "align_ref", ["ref", "corpus"], ""),
            ("4b 上下文", "context_decide · context_rank", ["corpus", "model"], ""),
            ("4c 格况", "cell_state", [], "必需"),
            ("4d 字组", "group_decision", ["groups"], "必需"),
            ("定字收尾", "char_decide", ["human", "ref"], "final"),
            ("gate decide_gate", "只检测 fail/flag", [], "gate"),
        ], ("交出", "自动放行 ／ 落人审（带原因）")),
    ]
    col_h = 760
    for i, (sn, name, cmd, what, steps, hand) in enumerate(stages):
        x = x0 + i * (cw + gap)
        c = STAGE_COLOR[sn]
        o.append(f'<rect x="{x}" y="{y0}" width="{cw}" height="{col_h}" rx="14" fill="{c}" fill-opacity="0.06" '
                 f'stroke="{c}" stroke-opacity="0.5" stroke-width="1.6"/>'
                 f'<rect x="{x}" y="{y0}" width="{cw}" height="66" rx="14" fill="{c}"/>'
                 f'<rect x="{x}" y="{y0 + 46}" width="{cw}" height="20" fill="{c}"/>')
        o.append(text(x + 16, y0 + 31, name, 25, "#fff", True) + text(x + 128, y0 + 31, cmd, 18, "#fff", mono=True)
                 + text(x + 16, y0 + 56, what, 16, "#fff"))
        n = len(steps)
        bh = 80
        top, bottom = y0 + 78, y0 + col_h - 74
        step_gap = min(60, (bottom - top - n * bh) / max(n - 1, 1))
        y = top
        prev = None
        for t, ids, res, tag in steps:
            kind = {"gate": "gate", "final": "final"}.get(tag, "step")
            tg = "" if tag in ("gate", "final") else tag
            b = Box(x + 14, y, cw - 28, t, ids, res=res, tag=tg, kind=kind, h=bh)
            bx.append(_ov_box(b))
            if prev is not None and step_gap >= 14:
                o.append(arrow((x + cw / 2, prev), (x + cw / 2, y), color="#78909c", width=1.8))
            prev = y + bh
            y += bh + step_gap
        # 交接
        hy = y0 + col_h - 64
        o.append(f'<rect x="{x + 14}" y="{hy}" width="{cw - 28}" height="52" rx="9" fill="{c}" fill-opacity="0.14" stroke="{c}"/>'
                 + text(x + 26, hy + 21, hand[0], 15, c, True) + text(x + 26, hy + 42, hand[1], 15.5, "#263238"))
        if i < 3:
            o.append(arrow((x + cw - 2, hy + 25), (x + cw + gap + 6, y0 + 35), color=c, width=3,
                           via=[(x + cw + gap / 2, hy + 25), (x + cw + gap / 2, y0 + 35)]))
    # 版式说明
    vy = y0 + col_h + 10
    o.append(f'<rect x="{x0}" y="{vy}" width="{2 * cw + gap}" height="100" rx="10" fill="#fafafa" stroke="#b0bec5"/>')
    o.append(text(x0 + 16, vy + 27, "版式 layout（只换 1b、2a–2d；2e 起各版式同一份代码）", 17.5, "#37474f", True))
    for j, s in enumerate(["grid 有格网的刻本写本（殿本、史記、全唐文…）：2a→2b→2c→列几何→2d",
                           "print 现代排印：line_detect → column_crop → row_segment_runs（无 2b、2c）",
                           "free 自由版式（幼學…）：block_detect → column_trace → cell_cut → free_to_cells"]):
        o.append(text(x0 + 16, vy + 50 + j * 22, s, 15))
    # manager
    mx = x0 + 2 * (cw + gap)
    o.append(f'<rect x="{mx}" y="{vy}" width="{2 * cw + gap}" height="100" rx="10" fill="#eceff1" stroke="#455a64" stroke-dasharray="7,5"/>')
    o.append(text(mx + 16, vy + 27, "guji-manager（cv 之外）", 17.5, "#37474f", True))
    for j, s in enumerate(["自动放行的格直接进库；落人审的格在 manager 人审（第 2 步 2b–2d、第 4 步）",
                           "人审 → 裁定事件 → 中心库（人裁按 u 绑格、字形库长出新字）",
                           "→ 下一轮重跑时回流到 3a 字形库、定字收尾；排版输出归 manager 第 5 步"]):
        o.append(text(mx + 16, vy + 50 + j * 22, s, 15))
    keys = list(RES)
    return page(0, "cv 完整流程 · 总览", "原图 → 1 版面 → 2 切字 → 3 识字 → 4 定字 → 每格放行或送审",
                render([], o + bx), keys)


def _ov_box(b: Box) -> str:
    fill, stroke, dash = KIND[b.kind]
    sw = 2.6 if b.kind == "final" else 1.6
    s = [f'<rect x="{b.x}" y="{b.y}" width="{b.w}" height="{b.h}" rx="9" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"'
         + (f' stroke-dasharray="{dash}"' if dash else "") + "/>",
         text(b.x + 12, b.y + 26, b.title, 19, "#212121", True),
         text(b.x + 12, b.y + 47, b.ids, 14.5, "#455a64", mono=True)]
    if b.tag:
        tw = 15 * len(b.tag) + 14
        s.append(f'<rect x="{b.x + b.w - tw - 8}" y="{b.y + 9}" width="{tw}" height="23" rx="11.5" fill="#e0e0e0"/>'
                 + text(b.x + b.w - tw / 2 - 8, b.y + 26, b.tag, 14, "#424242", anchor="middle"))
    if b.res:
        bx = b.x + 12
        for k in b.res:
            s.append(badge(bx, b.y + b.h - 28, k, 14))
            bx += badge_w(k) + 6
    return "\n".join(s)


# ── 第 1 页：版面 ──────────────────────────────────────────────────
def p_layout() -> str:
    COLORS.clear()
    o, B = [], {}
    B["raw"] = Box(30, 210, 180, "原图", "raw_page", note=["影印页图"], res=["raw"], kind="src")
    B["1a"] = Box(250, 110, 330, "1a 页面预检", "page_survey · invert_detect",
                  ins=["raw_page"], outs=["page_survey 异常页名单", "inverted 反色带候选（只送审）"])
    B["cfg"] = Box(250, 330, 330, "1b 还读这些", "", note=["册配置的实测先验", "（frame_height、outer_shift 等）", "页型表；书仓 code/ 可覆盖实现"],
                   res=["cfg"], kind="src")
    lx = 620
    B["g"] = Box(lx + 16, 140, 400, "grid  刻本、写本", "border_detect", outs=["borders：版框、界行（含折线）、", "外框、抬头框"])
    B["p"] = Box(lx + 16, 300, 400, "print  现代排印", "line_detect", outs=["borders＋line_index", "（按墨柱找列，横排先转 90°）"])
    B["f"] = Box(lx + 16, 460, 400, "free  自由版式", "block_detect", outs=["layout_blocks：分块", "（人标 layout_hints 可圈块）"])
    o.append(lane(lx, 100, 432, 520, "1b 版框界行（按版式三选一）", STAGE_COLOR[1]))
    B["gate"] = Box(1092, 110, 365, "闸 border_detect_gate", "print 为 line_detect_gate", ins=["borders"],
                    outs=["*_gate_manifest"], note=["判页型、列数、界行跑飞、缺框；", "封面、书签、表格页跳过；不改产物"], kind="gate")
    B["1c"] = Box(1092, 380, 365, "1c 印章", "seal_detect", ins=["raw_page · borders"],
                  outs=["seals：每方印的类别（大印／小印）", "与外框；后面各步认印只读它"], tag="grid")
    a = []
    rx, ry = B["raw"].r(0.4)
    a.append(arrow((rx, ry), B["1a"].l(0.55), via=[(228, ry), (228, B["1a"].l(0.55)[1])]))
    for k in ("g", "p", "f"):
        a.append(arrow((rx, ry), B[k].l(0.5), via=[(228, ry), (228, 640 if False else ry), (600, ry), (600, B[k].l()[1])]))
    a.append(arrow(B["cfg"].r(0.5), (lx + 16, B["cfg"].r(0.5)[1]), color="#546e7a", dash="6,4"))
    a.append(arrow(B["g"].r(0.4), B["gate"].l(0.35)))
    a.append(arrow(B["p"].r(0.4), B["gate"].l(0.75), via=[(1070, B["p"].r(0.4)[1]), (1070, B["gate"].l(0.75)[1])]))
    a.append(arrow(B["g"].r(0.75), B["1c"].l(0.4), via=[(1056, B["g"].r(0.75)[1]), (1056, B["1c"].l(0.4)[1])],
                   ))
    # 交出
    hy = 652
    o.append(f'<rect x="30" y="{hy}" width="1427" height="60" rx="10" fill="{STAGE_COLOR[1]}" fill-opacity="0.12" stroke="{STAGE_COLOR[1]}"/>'
             + text(48, hy + 38, "交给 2 切字：", 18, STAGE_COLOR[1], True)
             + text(180, hy + 38, "borders（print 另带 line_index，free 为 layout_blocks）· 版面闸清单 *_gate_manifest · seals（grid）", 17))
    n1, h1 = notes(30, 728, 700, "要点", [
        "只认位置、判类型：版框、界行、抬头框、页型、印章。不拉直、不抹线、不切字（2026-11-22 起归 2 切字）。",
        "1a 只送审不自动修：异常页名单和反色带要人点头后才进 preclean。",
        "版面开关五个缺省开（outer_bar、vline_track、inner_pull、head_raise_fit、no_frame_skip），个别书关的见已知问题。",
    ])
    n2, h2 = notes(757, 728, 700, "版式怎么定、bench", [
        "版式按册配置 layout ＞ 旧 pipeline ＞ 套书 seg_set ＞ 书仓 base ＞ edition: modern→print ＞ grid 推出。",
        "1b 的实现：impl/keben|modern|free，书仓 code/ 可覆盖同名模块（k<N>）。",
        "bench：layout_bench（线／边框／列数行数／页型），1a survey_bench，1c seal_bench。",
    ])
    o += [n1, n2]
    return page(1, "1 版面  layout", "一页原图 → 版框、界行、页型、印章的位置和类型", render(list(B.values()), o + a),
                ["raw", "cfg"])


# ── 第 2 页：切字 ──────────────────────────────────────────────────
def p_cut() -> str:
    COLORS.clear()
    o, B = [], {}
    xs = [44, 330, 616, 902, 1188]
    w = 264
    yg, yp, yf = 128, 380, 576
    B["2a_g"] = Box(xs[0], yg, w, "2a 拉直", "column_warp", ins=["raw_page · borders", "版面闸清单"], outs=["column_windows", "column_raw 列图"])
    B["2b_g"] = Box(xs[1], yg, w, "2b 字带左右边", "column_band", ins=["column_raw"], outs=["column_bands", "column_banded 抹界行"])
    B["2c_g"] = Box(xs[2], yg, w, "2c 列端字", "column_end", ins=["column_banded", "column_bands"], outs=["column_ends", "column_image 抹上下框"])
    B["2g_g"] = Box(xs[3], yg, w, "列几何", "column_geometry", ins=["2a–2c 产物"], outs=["文字带、字距、", "结构性不切的列"])
    B["2d_g"] = Box(xs[4], yg, w, "2d 字间切分", "row_segment", ins=["column_image", "geometry · seals"], outs=["cells 字格＋类型", "＋读序"], res=["model", "cfg"])
    B["2a_p"] = Box(xs[0], yp, w, "2a 裁列", "column_crop", ins=["borders · line_index"], outs=["column_windows", "column_image"])
    B["2d_p"] = Box(xs[4], yp, w, "2d 墨段切字", "row_segment_runs", ins=["column_image", "line_index"], outs=["cells"])
    B["2a_f"] = Box(xs[0], yf, w, "2a 块内找列", "column_trace", ins=["layout_blocks"], outs=["free_columns 弯缝列"])
    B["2o_f"] = Box(xs[1], yf, w, "列内识别行", "line_ocr", ins=["free_columns"], outs=["free_ocr_lines"], res=["model"], tag="可选")
    B["2d_f"] = Box(xs[3], yf, w, "2d 列内切字", "cell_cut", ins=["free_columns", "free_ocr_lines"], outs=["free_cells 大字／小注"])
    B["2t_f"] = Box(xs[4], yf, w, "2d′ 转标准字格", "free_to_cells", ins=["free_cells"], outs=["cells · column_windows", "column_image（列图坐标）"])
    o.append(lane(30, yg - 34, 1427, 236, "grid  刻本、写本（殿本、史記、全唐文、脉经…）", STAGE_COLOR[2]))
    o.append(lane(30, yp - 34, 1427, 184, "print  现代排印", STAGE_COLOR[2]))
    o.append(lane(30, yf - 34, 1427, 196, "free  自由版式（幼學…）", STAGE_COLOR[2]))
    a = []
    for p, q in (("2a_g", "2b_g"), ("2b_g", "2c_g"), ("2c_g", "2g_g"), ("2g_g", "2d_g"), ("2a_f", "2o_f")):
        a.append(arrow(B[p].r(0.3), B[q].l(0.3)))
    a.append(arrow(B["2a_p"].r(0.45), B["2d_p"].l(0.45), dash="7,5", label="无 2b、2c、列几何"))
    a.append(arrow(B["2o_f"].r(0.3), B["2d_f"].l(0.3)))
    a.append(arrow(B["2d_f"].r(0.3), B["2t_f"].l(0.3)))
    # 汇入 2e
    B["2e"] = Box(560, 786, 380, "2e 字框压缩（各版式共用）", "cell_shrink", ins=["cells · column_image", "column_bands／ends · seals"],
                  outs=["char_index 紧框＋flags", "char_patch 字块图"])
    B["gate"] = Box(1000, 786, 457, "闸 cut_gate", "挂 2e 出口，永远最后", ins=["2a–2e 全部产物"],
                    outs=["gate_manifest、row_segment_gate_manifest"], note=["只出裁决，不改产物、不挡中间步", "（print 另有 column_gate）"], kind="gate")
    bus_x = 1466
    for k in ("2d_g", "2d_p", "2t_f"):
        p = B[k].r(0.85)
        a.append(f'<path d="M {p[0]} {p[1]} H {bus_x}" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    a.append(f'<path d="M {bus_x} {B["2d_g"].r(0.85)[1]} V 760" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    a.append(arrow((bus_x, 760), B["2e"].t(0.5), via=[(B["2e"].t()[0], 760)], label="cells", lx=1200, ly=754))
    a.append(arrow(B["2e"].r(0.4), B["gate"].l(0.4)))
    n1, _ = notes(30, 786, 500, "要点", [
        "每一小步是独立 Step，可单跑、单量、按书按册开关。",
        "人定切分（15 种，某页某列按人说的切）、书仓 code/ 的切法都从配置接入 2a–2d。",
        "2d 字间判官（小 CNN）只重排低分切线，格数不变。",
        "bench：cut_bench（列全对、字数全对、格 F1）、cut_ink、cut_frame。",
    ], fs=15, lh=22)
    o.append(n1)
    hy = 1000
    o.append(text(560, hy, "交给 3 识字：char_index（每格紧框＋flags）· char_patch（字块图）", 18, STAGE_COLOR[2], True))
    return page(2, "2 切字  cut", "一列 → 拉直、去线、切成字格、每格收成紧框", render(list(B.values()), o + a), [])


# ── 第 3 页：识字 ──────────────────────────────────────────────────
def p_read() -> str:
    COLORS.clear()
    o, B = [], {}
    w = 350
    B["in"] = Box(30, 290, 200, "第 2 步交来", "", outs=["char_index", "char_patch"], kind="src")
    B["3a"] = Box(290, 120, w, "3a 字形库匹配", "glyph_match", ins=["char_index · char_patch"],
                  outs=["same／unsure／diff 三档判决", "＋逐实例证据"], res=["glyph"])
    B["3b"] = Box(690, 120, w, "3b 形近字组", "glyph_near", ins=["glyph_match · 字块"],
                  outs=["触发字组的格：组内各字分"], note=["79 个通用组缺省挂上，书里可加"], res=["model", "groups"], tag="缺省开")
    B["3e"] = Box(1090, 120, 365, "3e 看图大模型", "glyph_vis", ins=["glyph_match · glyph_near"],
                  outs=["3a／3b 不够好的少数格", "问「刻形像哪个候选」"], res=["llm"], tag="缺省关")
    w2 = 275
    B["3f"] = Box(290, 400, w2, "3f 外部单字 OCR", "glyph_ocr", ins=["char_patch"],
                  outs=["Unicode OCR 每格前 50", "（分未校准，只当证据）"], res=["model"], tag="缺省关")
    B["3c"] = Box(585, 400, w2, "3c 按图候选", "glyph_candidate", ins=["char_patch · glyph_ocr"],
                  outs=["r5 向量全字表前 50", "＋异体族展开"], res=["model"], tag="缺省关")
    B["3d"] = Box(880, 400, w2, "3d 其他特征", "cell_traits", ins=["字块 · cells · cellq"],
                  outs=["切坏／框线／残线／污点／", "粘连／空白 原始分"], tag="缺省开")
    B["3r"] = Box(1175, 400, 280, "（旧）生僻字候选", "rare_candidates", ins=["char_index · char_patch"],
                  outs=["字体模板＋CNN 融合候选"], note=["读口改读 3c"], res=["model"], kind="old", tag="退役中")
    B["z"] = Box(470, 690, 560, "识字收尾（本大步唯一出口）", "glyph_analyzer", ins=["3a–3f 各自的产物"],
                 outs=["每格一条 FinalRec：候选（字＋p＋证据）、", "p_map、near、vis、traits"], note=["第 4 步只读它（v0.10.34 起缺省开）"], kind="final")
    a = []
    a.append(arrow(B["in"].r(0.3), B["3a"].l(0.5), via=[(260, B["in"].r(0.3)[1]), (260, B["3a"].l(0.5)[1])]))
    a.append(arrow(B["in"].r(0.7), B["3f"].l(0.5), via=[(260, B["in"].r(0.7)[1]), (260, B["3f"].l(0.5)[1])]))
    a.append(arrow((260, B["3f"].l(0.5)[1]), B["3c"].t(0.5), via=[(260, 376), (B["3c"].t()[0], 376)], head=True))
    a.append(arrow((B["3c"].t()[0], 376), B["3d"].t(0.5), via=[(B["3d"].t()[0], 376)], head=True))
    a.append(arrow(B["3f"].r(0.5), B["3c"].l(0.5)))
    a.append(arrow(B["3a"].r(0.35), B["3b"].l(0.35)))
    a.append(arrow(B["3b"].r(0.35), B["3e"].l(0.35)))
    a.append(arrow(B["3a"].t(0.75), B["3e"].t(0.25), via=[(B["3a"].t(0.75)[0], 100), (B["3e"].t(0.25)[0], 100)], dash="6,4"))
    by = 655
    for k in ("3a", "3b", "3e"):
        p = B[k].b(0.5)
        a.append(f'<path d="M {p[0]} {p[1]} V {B["3c"].y - 8}" stroke="#90a4ae" stroke-width="1.6" stroke-dasharray="3,4" fill="none"/>')
    for k in ("3f", "3c", "3d", "3r"):
        p = B[k].b(0.5)
        a.append(f'<path d="M {p[0]} {p[1]} V {by}" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    a.append(f'<path d="M {B["3f"].b()[0]} {by} H {B["3r"].b()[0]}" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    a.append(arrow((B["z"].t()[0], by), B["z"].t(0.5)))
    o.append(text(1250, by - 10, "3a、3b、3e 也各自汇进收尾", 15, "#616161", anchor="end"))
    n1, _ = notes(30, 880, 700, "纪律", [
        "只从字块图取证，各路互不投票；不定字、不判放行、不改上游产物。",
        "3b、3d、收尾缺省开；3f、3c、3e 缺省关，书或册配置 params.<步>.enabled 打开才跑。",
        "跑的次序 3a→3b→旧候选→3f→3c→3d→3e→收尾（3c 读 3f）。",
    ], fs=15, lh=22)
    n2, _ = notes(757, 880, 700, "资源、bench", [
        "3e 答案缓存 feedback/vis_glyph（不是人裁、不算钉）；model 空只读缓存。",
        "3f 要装 extra onnx 并 guji model fetch 取 glyph_ocr_unicode_v1。",
        "bench：read-3a、read-3b-near、read-3c-cands 等，登记在 doc/bench登记表.md。",
    ], fs=15, lh=22)
    o += [n1, n2]
    return page(3, "3 识字  read", "每格只从字块图取证，交给第 4 步裁决", render(list(B.values()), o + a), [])


# ── 第 4 页：定字 ──────────────────────────────────────────────────
def p_decide() -> str:
    COLORS.clear()
    o, B = [], {}
    w = 350
    B["in"] = Box(30, 280, 200, "第 3 步交来", "", outs=["glyph_match", "glyph_analyzer", "glyph_near"], kind="src")
    B["4a"] = Box(290, 110, w, "4a 参照对位", "align_ref", ins=["glyph_match · cells"],
                  outs=["整理本与字格逐字对位：", "每格整理本说的字"], res=["ref", "corpus"])
    B["4b"] = Box(690, 110, w, "4b 上下文·门槛", "context_decide", ins=["glyph_match"],
                  outs=["context_decision", "门槛化给首选"], res=["corpus"])
    B["4b2"] = Box(1090, 110, 365, "4b 上下文·填空排序", "context_rank", ins=["glyph_match · glyph_analyzer"],
                   outs=["context_rank：只重排，不放行"], res=["model"], tag="缺省关")
    B["4c"] = Box(290, 390, w, "4c 格况", "cell_state", ins=["align_ref · char_index", "seals"],
                  outs=["有字／空白／遮挡／印章／", "切坏／非字"], tag="必需上游")
    B["4d"] = Box(690, 390, w, "4d 字组", "group_decision", ins=["align_ref · glyph_near"],
                  outs=["入口归属、3b 判法快照、", "字框宽高比（只出原料）"], res=["groups"], tag="必需上游")
    B["z"] = Box(290, 670, 560, "定字收尾（本大步唯一出口）", "char_decide（旧名 seed_admit）",
                 ins=["4a–4d · glyph_analyzer · seals"],
                 outs=["每格：自动放行（带通道）", "或落人审（带 pending_reason）"],
                 note=["人裁覆盖、定字、放行通道、否决、送审原因都在这里"], res=["human", "ref", "groups"], kind="final")
    B["gate"] = Box(910, 670, 545, "gate decide_gate", "挂收尾出口，永远最后", ins=["第 4 步全部产物"],
                    outs=["每页检测清单（fail／flag 两级）"], note=["只检测：不改格、不挡别的步、不进指纹"], kind="gate")
    a = []
    a.append(arrow(B["in"].r(0.3), B["4a"].l(0.5), via=[(260, B["in"].r(0.3)[1]), (260, B["4a"].l(0.5)[1])]))
    a.append(arrow(B["in"].r(0.7), B["4c"].l(0.5), via=[(260, B["in"].r(0.7)[1]), (260, B["4c"].l(0.5)[1])]))
    a.append(arrow(B["4a"].r(0.35), B["4b"].l(0.35)))
    a.append(arrow(B["4b"].r(0.35), B["4b2"].l(0.35)))
    a.append(arrow(B["4a"].b(0.4), B["4c"].t(0.4), label="align_ref", lx=B["4a"].b(0.4)[0] + 50, ly=372))
    a.append(arrow(B["4a"].b(0.85), B["4d"].t(0.3), via=[(B["4a"].b(0.85)[0], 360), (B["4d"].t(0.3)[0], 360)]))
    by = 640
    for k in ("4c", "4d"):
        p = B[k].b(0.5)
        a.append(f'<path d="M {p[0]} {p[1]} V {by}" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    p = B["4b2"].b(0.5)
    a.append(f'<path d="M {p[0]} {p[1]} V {by}" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    a.append(f'<path d="M {B["4c"].b()[0]} {by} H {B["4b2"].b()[0]}" stroke="#546e7a" stroke-width="2.2" fill="none"/>')
    a.append(arrow((B["z"].t()[0], by), B["z"].t(0.5)))
    o.append(text(1250, by - 10, "4a、4b 也各自汇进收尾", 15, "#616161", anchor="end"))
    a.append(arrow(B["z"].r(0.3), B["gate"].l(0.3)))
    # 人裁回流
    hy = 905
    o.append(f'<rect x="910" y="{hy - 30}" width="545" height="92" rx="10" fill="#eceff1" stroke="#455a64" stroke-dasharray="7,5"/>'
             + text(926, hy - 4, "guji-manager（cv 之外）", 16.5, "#37474f", True)
             + text(926, hy + 20, "落人审 → 人审 → 裁定事件 → 中心库（按 u 绑格）", 15.5)
             + text(926, hy + 44, "自动放行 → 直接进库；排版输出归 manager 第 5 步", 15.5))
    a.append(arrow(B["z"].b(0.8), (910, hy + 10), via=[(B["z"].b(0.8)[0], hy + 10)], color="#2e7d32", label="放行／落人审",
                   lx=B["z"].b(0.8)[0] + 112, ly=hy + 4))
    a.append(arrow((910, hy + 40), B["z"].b(0.55), via=[(B["z"].b(0.55)[0], hy + 40)], color="#c62828", dash="7,5",
                   label="人裁（下一轮读）", lx=B["z"].b(0.55)[0] - 10, ly=hy + 60, anchor="end"))
    n1, _ = notes(30, 870, 380, "要点", [
        "参校本四维（准确度等）是唯一入口：收尾的跟参校本参数由它派生，不从册配置读。",
        "4c、4d v0.10 起缺省开、是收尾的必需上游，缺产物报错。",
        "AI 裁定、文意通道放行前都过 AI 放行闸（第二证据，v0.10.32 起）。",
    ], fs=14.5, lh=21)
    o.append(n1)
    return page(4, "4 定字  decide", "对参校本、合起证据定字，判自动放行还是落人审", render(list(B.values()), o + a), [])


PAGES = [("0-总览", p_overview), ("1-版面", p_layout), ("2-切字", p_cut), ("3-识字", p_read), ("4-定字", p_decide)]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    svgs = []
    for name, fn in PAGES:
        svg = fn()
        p = OUT / f"flow-a4-{name}.svg"
        p.write_text(svg, encoding="utf-8")
        svgs.append((name, p))
    tmp = OUT / "_flow_a4.html"
    tmp.write_text("<html><head><meta charset='utf-8'><style>@page{size:A4 landscape;margin:0}"
                   "body{margin:0}div{width:297mm;height:210mm;page-break-after:always;overflow:hidden}"
                   "div:last-child{page-break-after:auto}svg{width:297mm;height:210mm;display:block}</style></head><body>"
                   + "".join(f"<div>{p.read_text(encoding='utf-8')}</div>" for _, p in svgs) + "</body></html>", encoding="utf-8")
    shots = ",".join(f"[{str(p)!r},{str(p.with_suffix('.png'))!r}]" for _, p in svgs)
    js = ("const {chromium}=require('playwright');const fs=require('fs');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage({deviceScaleFactor:2});"
          f"for (const [s,o] of [{shots}]){{await p.setContent('<html><body style=\"margin:0\">'+fs.readFileSync(s,'utf8')+'</body></html>');"
          "await p.locator('svg').screenshot({path:o});}"
          f"await p.goto('file://{tmp}');await p.pdf({{path:{str(OUT / 'cv-flow-a4.pdf')!r},format:'A4',landscape:true,printBackground:true}});"
          "await b.close();})();")
    subprocess.run(["node", "-e", js], check=True)
    tmp.unlink()
    for _, p in svgs:
        p.unlink()          # 只留 PNG 与 PDF；SVG 随时可重出
    print("wrote", OUT / "cv-flow-a4.pdf", "和", len(svgs), "张 PNG")
    return 0


if __name__ == "__main__":
    sys.exit(main())
