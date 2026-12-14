"""画 Wiki「管线全景」的 cv 完整流程图（四大步、各小步的主要输入输出、外部资源接入点）。

    python wiki/tools/make_flow.py            # 出 wiki/images/cv-flow.svg 和 cv-flow.png

只用标准库生成 SVG；PNG 用 Playwright 的 Chromium 截（没装就只出 SVG）。
图里的步骤、产物以骨架 `pipelines/_skeleton.yaml`、默认链 `pipelines/guji_default.yaml`
和各大步「步骤与产物.md」为准；加减小步、改产物名时改下面的 BOXES／EDGES 重出图。
"""
from __future__ import annotations

import html
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "images"
W = 2240
FONT = "'WenQuanYi Zen Hei','Noto Sans CJK SC','PingFang SC','Microsoft YaHei',sans-serif"
MONO = "'DejaVu Sans Mono',Menlo,Consolas,monospace"

# 外部资源：键 → (名称, 颜色, 从哪来, 接到哪几步)
RES = {
    "raw": ("原图", "#5d4037", "guji-workspace 书仓（git 只放原图）／R2", "1a 1b 1c 2a"),
    "cfg": ("配置与书仓代码", "#546e7a", "中心库 config：全局＜组＜书＜册＜运行；书仓 code/（k<N>）；人定切分",
            "1b、2a–2d 的实现与先验，各步开关"),
    "glyph": ("字形库", "#2e7d32", "中心库 glyph_store，册钉 g<N>", "3a；收尾铁证"),
    "corpus": ("语料", "#1565c0", "底库 c<N>（guji corpus build-base）", "4a 4b"),
    "ref": ("参校本", "#6a1b9a", "册配置 references[]（四维：准确度等），文本走语料", "4a 对位；收尾按四维派生放行参数"),
    "model": ("模型", "#e65100", "R2＋config/model-registry.json，钉 m<N>", "2d 字间判官、line_ocr、3b、3c、旧生僻字、4b 排序"),
    "llm": ("看图大模型", "#ad1457", "书配置 model；答案缓存 feedback/vis_glyph", "3e"),
    "groups": ("字组登记表", "#00838f", "cv config/near_groups/registry.json＋书级 handling", "3b 4d 收尾"),
    "human": ("人裁", "#c62828", "manager 人审 → 裁定事件 → 中心库 feedback/events（按 u 绑格）", "定字收尾 char_decide"),
}

LINE = 19      # 正文行高
TITLE = 24


def esc(s: str) -> str:
    return html.escape(s, quote=True)


class Box:
    def __init__(self, key, x, y, w, title, ids, ins=(), outs=(), res=(), tag="", kind="step", h=None, note=()):
        self.key, self.x, self.y, self.w = key, x, y, w
        self.title, self.ids, self.ins, self.outs, self.res = title, ids, list(ins), list(outs), list(res)
        self.tag, self.kind, self.note = tag, kind, list(note)
        n = len(self.ins) + len(self.outs) + len(self.note)
        auto = 12 + TITLE + (LINE if ids else 0) + LINE * n + (28 if res else 6) + 6
        self.h = h or auto

    # 连接点
    def r(self, dy=0.5):
        return self.x + self.w, self.y + self.h * dy

    def l(self, dy=0.5):
        return self.x, self.y + self.h * dy

    def t(self, dx=0.5):
        return self.x + self.w * dx, self.y

    def b(self, dx=0.5):
        return self.x + self.w * dx, self.y + self.h

    def svg(self):
        fill, stroke, dash = {
            "step": ("#ffffff", "#37474f", ""),
            "final": ("#fff8e1", "#f9a825", ""),
            "gate": ("#fce4ec", "#ad1457", ""),
            "old": ("#fafafa", "#9e9e9e", "5,4"),
            "src": ("#efebe9", "#5d4037", ""),
            "mgr": ("#eceff1", "#455a64", "6,4"),
        }[self.kind]
        sw = 2.4 if self.kind == "final" else 1.6
        o = [f'<rect x="{self.x}" y="{self.y}" width="{self.w}" height="{self.h}" rx="10" fill="{fill}" '
             f'stroke="{stroke}" stroke-width="{sw}"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>"]
        y = self.y + 12 + 17
        o.append(f'<text x="{self.x + 12}" y="{y}" font-size="17" font-weight="bold" fill="#212121">{esc(self.title)}</text>')
        if self.tag:
            tw = 13 * len(self.tag) + 12
            o.append(f'<rect x="{self.x + self.w - tw - 8}" y="{self.y + 10}" width="{tw}" height="20" rx="10" fill="#eeeeee"/>'
                     f'<text x="{self.x + self.w - tw / 2 - 8}" y="{self.y + 25}" font-size="12.5" fill="#616161" '
                     f'text-anchor="middle">{esc(self.tag)}</text>')
        y += 7
        if self.ids:
            y += LINE - 4
            o.append(f'<text x="{self.x + 12}" y="{y}" font-size="13.5" font-family="{MONO}" fill="#546e7a">{esc(self.ids)}</text>')
            y += 4
        for pre, items, col in (("入", self.ins, "#455a64"), ("出", self.outs, "#1b5e20")):
            for i, s in enumerate(items):
                y += LINE
                if i == 0:
                    o.append(f'<text x="{self.x + 12}" y="{y}" font-size="13" font-weight="bold" fill="{col}">{pre}</text>')
                o.append(f'<text x="{self.x + 32}" y="{y}" font-size="13.5" fill="#37474f">{esc(s)}</text>')
        for s in self.note:
            y += LINE
            o.append(f'<text x="{self.x + 12}" y="{y}" font-size="13" fill="#757575">{esc(s)}</text>')
        if self.res:
            bx, by = self.x + 10, self.y + self.h - 26
            for k in self.res:
                name, color = RES[k][0], RES[k][1]
                bw = 14 * len(name) + 14
                o.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="19" rx="9.5" fill="{color}"/>'
                         f'<text x="{bx + bw / 2}" y="{by + 14}" font-size="12.5" fill="#fff" text-anchor="middle">{esc(name)}</text>')
                bx += bw + 6
        return "\n".join(o)


def arrow(p, q, *, via=(), color="#546e7a", dash="", label="", lx=None, ly=None, width=1.8):
    pts = [p, *via, q]
    d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    s = (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" marker-end="url(#ah-{color[1:]})"'
         + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")
    if label:
        if lx is None:
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 6
        s += (f'<text x="{lx}" y="{ly}" font-size="13" fill="{color}" text-anchor="middle" '
              f'paint-order="stroke" stroke="#fff" stroke-width="4">{esc(label)}</text>')
    return s


def band(y, h, title, sub, color):
    return (f'<rect x="16" y="{y}" width="{W - 352}" height="{h}" rx="14" fill="{color}" fill-opacity="0.07" '
            f'stroke="{color}" stroke-opacity="0.45" stroke-width="1.5"/>'
            f'<rect x="16" y="{y}" width="46" height="{h}" rx="14" fill="{color}" fill-opacity="0.85"/>'
            + "".join(f'<text x="39" y="{y + h / 2 - (len(title) - 1) * 13 + i * 26}" font-size="21" font-weight="bold" '
                      f'fill="#fff" text-anchor="middle" dominant-baseline="middle">{esc(c)}</text>'
                      for i, c in enumerate(title))
            + f'<text x="78" y="{y + 26}" font-size="14.5" fill="{color}" font-weight="bold">{esc(sub)}</text>')


def lane(x, y, w, h, label):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#ffffff" fill-opacity="0.55" '
            f'stroke="#90a4ae" stroke-dasharray="4,4"/>'
            f'<text x="{x + 10}" y="{y + 20}" font-size="14" font-weight="bold" fill="#607d8b">{esc(label)}</text>')


def build() -> str:
    o: list[str] = []
    B: dict[str, Box] = {}

    def box(*a, **k):
        b = Box(*a, **k)
        B[b.key] = b
        return b

    # ── 顶部：标题与版式说明 ────────────────────────────────────────
    o.append(f'<text x="20" y="44" font-size="30" font-weight="bold" fill="#212121">open-guji-cv 完整流程（默认链 guji_default）</text>')
    o.append(f'<text x="20" y="74" font-size="15.5" fill="#455a64">'
             f'一页原图 → 1 版面 → 2 切字 → 3 识字 → 4 定字 → 每格「自动放行」或「落人审」。'
             f'版式 layout 只换 1b、2a–2d 的实现（grid 刻本写本／print 现代排印／free 自由版式），2e 起各版式同一份代码。</text>')

    # ── 1 版面 ──────────────────────────────────────────────────────
    y1 = 100
    box("raw", 82, y1 + 70, 150, "原图", "raw_page", note=["影印页图"], res=["raw"], kind="src")
    box("1a", 262, y1 + 50, 250, "1a 页面预检", "page_survey · invert_detect",
        ins=["raw_page"], outs=["page_survey 异常页", "inverted 反色带（只送审）"])
    o_lane_x, o_lane_w = 546, 640
    box("1b_grid", 566, y1 + 64, 290, "grid", "border_detect", outs=["borders 版框·界行折线·抬头框"], h=82)
    box("1b_print", 566, y1 + 154, 290, "print", "line_detect", outs=["borders＋line_index（按墨柱找列）"], h=82)
    box("1b_free", 566, y1 + 244, 290, "free", "block_detect", outs=["layout_blocks 分块"], h=82)
    box("1bgate", 888, y1 + 64, 278, "闸 border_detect_gate", "print 为 line_detect_gate",
        outs=["*_gate_manifest", "页型、列数、界行跑飞、缺框"], kind="gate")
    box("1c", 1226, y1 + 50, 250, "1c 印章", "seal_detect", ins=["raw_page · borders"],
        outs=["seals 每方印的类别与外框"], tag="grid")
    h1 = 350
    o.insert(0, band(y1, h1, "版面", "1 版面 layout：认位置、判类型（不拉直、不切字）", "#5c6bc0"))
    o.append(lane(o_lane_x, y1 + 34, o_lane_w, 306, "1b 版框界行（按版式三选一）"))
    B["1b_res"] = Box("1b_res", 888, y1 + 236, 278, "", "", note=["1b 入：raw_page、页型表、", "册先验（frame_height 等）"],
                      res=["cfg"], kind="step")

    # ── 2 切字 ──────────────────────────────────────────────────────
    y2 = y1 + h1 + 24
    gx = [100, 345, 590, 835, 1080]
    bw = 225
    rows = {"grid": y2 + 64, "print": y2 + 262, "free": y2 + 412}
    box("2a_g", gx[0], rows["grid"], bw, "2a 拉直", "column_warp",
        ins=["raw_page · borders · 版面闸"], outs=["column_windows", "column_raw 列图"])
    box("2b_g", gx[1], rows["grid"], bw, "2b 字带左右边", "column_band",
        ins=["column_raw"], outs=["column_bands", "column_banded 抹界行"])
    box("2c_g", gx[2], rows["grid"], bw, "2c 列端字", "column_end",
        ins=["column_banded · bands"], outs=["column_ends", "column_image 抹上下框"])
    box("2g_g", gx[3], rows["grid"], bw, "列几何", "column_geometry",
        ins=["2a–2c 产物"], outs=["column_geometry", "文字带·字距·不切列"])
    box("2d_g", gx[4], rows["grid"], bw, "2d 字间切分", "row_segment",
        ins=["column_image · geometry · seals"], outs=["cells 字格＋类型＋读序"], res=["model", "cfg"])
    box("2a_p", gx[0], rows["print"], bw, "2a 裁列", "column_crop",
        ins=["raw_page · borders · line_index"], outs=["column_windows · column_image"], h=104)
    box("2d_p", gx[4], rows["print"], bw, "2d 墨段切字", "row_segment_runs",
        ins=["column_image · line_index"], outs=["cells"], h=104)
    box("2a_f", gx[0], rows["free"], bw, "2a 块内找列", "column_trace",
        ins=["raw_page · layout_blocks"], outs=["free_columns 弯缝列"], h=104)
    box("2o_f", gx[1], rows["free"], bw, "列内识别行（可选）", "line_ocr",
        ins=["free_columns"], outs=["free_ocr_lines"], res=["model"], h=126)
    box("2d_f", gx[3], rows["free"], bw, "2d 列内切字", "cell_cut",
        ins=["free_columns · ocr_lines"], outs=["free_cells 大字／小注"], h=104)
    box("2t_f", gx[4], rows["free"], bw, "2d′ 转标准字格", "free_to_cells",
        ins=["free_cells"], outs=["cells · column_windows", "column_image（列图坐标）"], h=126)
    box("2e", 1360, y2 + 200, 236, "2e 字框压缩", "cell_shrink",
        ins=["cells · column_image", "column_bands/ends · seals"], outs=["char_index 紧框＋flags", "char_patch 字块图"],
        note=["各版式共用"])
    box("cutgate", 1632, y2 + 216, 232, "闸 cut_gate", "挂 2e 出口，永远最后",
        ins=["2a–2e 全部产物"], outs=["gate_manifest 裁决"], note=["只出裁决，不改产物"], kind="gate")
    h2 = 560
    o.insert(0, band(y2, h2, "切字", "2 切字 cut：一列 → 拉直、去线、切格、收紧框", "#00897b"))
    o.append(lane(90, rows["grid"] - 30, 1230, 196, "grid 刻本、写本（殿本、史記、全唐文、脉经…）"))
    o.append(lane(90, rows["print"] - 30, 1230, 142, "print 现代排印"))
    o.append(lane(90, rows["free"] - 30, 1230, 168, "free 自由版式（幼學…）"))

    # ── 3 识字 ──────────────────────────────────────────────────────
    y3 = y2 + h2 + 24
    box("in3", 82, y3 + 120, 170, "第 2 步交来", "", outs=["char_index", "char_patch"], kind="src")
    box("3a", 300, y3 + 46, 250, "3a 字形库匹配", "glyph_match", ins=["char_index · char_patch"],
        outs=["glyph_match same/unsure/diff"], res=["glyph"])
    box("3b", 590, y3 + 46, 250, "3b 形近字组", "glyph_near", ins=["glyph_match · 字块"],
        outs=["glyph_near 组内各字分"], res=["model", "groups"], tag="缺省开")
    box("3e", 880, y3 + 46, 250, "3e 看图大模型", "glyph_vis", ins=["glyph_match · glyph_near"],
        outs=["glyph_vis 少数难格"], res=["llm"], tag="缺省关")
    box("3f", 300, y3 + 206, 200, "3f 单字 OCR", "glyph_ocr", ins=["char_patch"],
        outs=["glyph_ocr 前 50"], res=["model"], tag="缺省关")
    box("3c", 520, y3 + 206, 200, "3c 按图候选", "glyph_candidate", ins=["char_patch · glyph_ocr"],
        outs=["glyph_candidate 前 50"], res=["model"], tag="缺省关")
    box("3d", 740, y3 + 206, 200, "3d 其他特征", "cell_traits", ins=["字块 · cells"],
        outs=["cell_traits 切坏/残线…"], tag="缺省开", h=126)
    box("3r", 960, y3 + 206, 200, "（旧）生僻字", "rare_candidates", ins=["char_index · char_patch"],
        outs=["rare_candidates"], res=["model"], kind="old", tag="退役中")
    box("3z", 1200, y3 + 90, 280, "识字收尾", "glyph_analyzer", ins=["3a–3f"],
        outs=["glyph_analyzer", "每格 cands（字＋p＋证据）"], note=["第 4 步只读它；各路互不投票"], kind="final", h=190)
    h3 = 360
    o.insert(0, band(y3, h3, "识字", "3 识字 read：只从字块图取证，不定字", "#f9a825"))

    # ── 4 定字 ──────────────────────────────────────────────────────
    y4 = y3 + h3 + 24
    box("in4", 82, y4 + 120, 170, "第 3 步交来", "", outs=["glyph_match", "glyph_analyzer", "glyph_near"], kind="src")
    box("4a", 300, y4 + 46, 250, "4a 参照对位", "align_ref", ins=["glyph_match · cells"],
        outs=["align_ref 每格整理本字"], res=["ref", "corpus"])
    box("4b", 590, y4 + 46, 250, "4b 上下文·门槛", "context_decide", ins=["glyph_match"],
        outs=["context_decision 首选"], res=["corpus"])
    box("4b2", 880, y4 + 46, 250, "4b 上下文·填空排序", "context_rank", ins=["glyph_match · analyzer"],
        outs=["context_rank 重排"], res=["model"], tag="缺省关")
    box("4c", 300, y4 + 206, 250, "4c 格况", "cell_state", ins=["align_ref · char_index · seals"],
        outs=["cell_state 有字/空白/印章/切坏"], tag="必需上游", h=126)
    box("4d", 590, y4 + 206, 250, "4d 字组", "group_decision", ins=["align_ref · glyph_near"],
        outs=["group_decision 原料"], res=["groups"], tag="必需上游")
    box("4z", 1200, y4 + 60, 280, "定字收尾", "char_decide（旧 seed_admit）",
        ins=["4a–4d · glyph_analyzer"], outs=["char_decide", "自动放行（通道）", "落人审（pending_reason）"],
        res=["human", "ref", "groups"], kind="final", h=212)
    box("4gate", 1520, y4 + 60, 250, "gate decide_gate", "挂收尾出口，永远最后",
        ins=["第 4 步全部产物"], outs=["decide_gate fail/flag 清单"], note=["只检测，不改格、不挡步"], kind="gate")
    h4 = 360
    o.insert(0, band(y4, h4, "定字", "4 定字 decide：对参校本、合证据定字，判放行或送审", "#e53935"))

    # ── guji-manager（cv 之外）──────────────────────────────────────
    y5 = y4 + h4 + 24
    box("m_auto", 1180, y5 + 44, 170, "自动放行", "", note=["直接进库"], kind="mgr", h=74)
    box("m_rev", 1380, y5 + 44, 200, "人审", "manager 2b–2d／第 4 步", note=["落人审的格"], kind="mgr", h=92)
    box("m_ev", 820, y5 + 44, 320, "裁定事件入库 → 中心库", "", note=["feedback/events（人裁，按 u 绑格）",
                                                                  "glyph_store（字形库长出新字）"], kind="mgr", h=92)
    box("m_out", 300, y5 + 44, 300, "排版输出（manager 第 5 步）", "guji output export", note=["逐字文本、guji-format"],
        kind="mgr", h=92)
    h5 = 160
    o.insert(0, band(y5, h5, "管", "guji-manager（cv 之外）：入库、人审、输出", "#455a64"))

    H = y5 + h5 + 30

    # ── 资源图例（右栏）────────────────────────────────────────────
    lx, ly = W - 318, 100
    leg = [f'<rect x="{lx}" y="{ly}" width="302" height="{H - ly - 30}" rx="14" fill="#fafafa" stroke="#b0bec5"/>',
           f'<text x="{lx + 16}" y="{ly + 34}" font-size="20" font-weight="bold" fill="#263238">外部资源从哪接进来</text>']
    yy = ly + 64
    for k, (name, color, src, to) in RES.items():
        leg.append(f'<rect x="{lx + 16}" y="{yy}" width="{14 * len(name) + 16}" height="22" rx="11" fill="{color}"/>'
                   f'<text x="{lx + 24}" y="{yy + 16}" font-size="14" fill="#fff">{esc(name)}</text>')
        yy += 22
        for part in _wrap(src, 20):
            yy += 19
            leg.append(f'<text x="{lx + 18}" y="{yy}" font-size="13" fill="#455a64">{esc(part)}</text>')
        for i, part in enumerate(_wrap("→ " + to, 20)):
            yy += 19
            leg.append(f'<text x="{lx + 18}" y="{yy}" font-size="13" fill="{color}" font-weight="bold">{esc(part)}</text>')
        yy += 22
    yy += 6
    leg.append(f'<text x="{lx + 16}" y="{yy}" font-size="17" font-weight="bold" fill="#263238">图例</text>')
    for kind, label in (("step", "小步（独立 Step）"), ("final", "大步收尾（唯一出口）"), ("gate", "闸／gate（只检测）"),
                        ("old", "退役中"), ("mgr", "guji-manager 的步骤")):
        yy += 12
        b = Box("lg", lx + 18, yy, 40, "", "", kind=kind, h=24)
        leg.append(b.svg())
        leg.append(f'<text x="{lx + 68}" y="{yy + 17}" font-size="13.5" fill="#37474f">{esc(label)}</text>')
        yy += 24
    yy += 26
    leg.append(f'<text x="{lx + 18}" y="{yy}" font-size="13.5" fill="#37474f">「缺省关」：书／册配置</text>')
    leg.append(f'<text x="{lx + 18}" y="{yy + 19}" font-size="13.5" fill="#37474f">params.&lt;步&gt;.enabled 打开才跑，</text>')
    leg.append(f'<text x="{lx + 18}" y="{yy + 38}" font-size="13.5" fill="#37474f">关着时下游现算、产物不变</text>')
    leg.append(f'<path d="M {lx + 18} {yy + 64} h 44" stroke="#c62828" stroke-width="2" stroke-dasharray="7,5" marker-end="url(#ah-c62828)"/>'
               f'<text x="{lx + 70}" y="{yy + 69}" font-size="13.5" fill="#37474f">回流（下一轮重跑时读）</text>')

    # ── 箭头 ────────────────────────────────────────────────────────
    A = []
    g = "#546e7a"
    A.append(arrow(B["raw"].r(0.35), B["1a"].l(0.35)))
    A.append(arrow(B["raw"].r(0.6), B["1b_grid"].l(), via=[(242, B["raw"].r(0.6)[1]), (242, B["1b_grid"].l()[1])]))
    A.append(arrow((242, B["1b_grid"].l()[1]), B["1b_print"].l(), via=[(242, B["1b_print"].l()[1])]))
    A.append(arrow((242, B["1b_print"].l()[1]), B["1b_free"].l(), via=[(242, B["1b_free"].l()[1])]))
    A.append(arrow(B["1b_grid"].r(), B["1bgate"].l(0.35)))
    A.append(arrow(B["1bgate"].r(0.3), B["1c"].l(0.4), label="borders"))
    # 1 → 2
    A.append(arrow(B["1b_grid"].b(0.15), B["2a_g"].t(0.5), via=[(B["1b_grid"].b(0.15)[0], y2 - 12),
                                                               (B["2a_g"].t()[0], y2 - 12)], color="#5c6bc0",
                   label="", width=2))
    A.append(arrow(B["1c"].b(0.5), B["2d_g"].t(0.75), via=[(B["1c"].b()[0], y2 - 12), (B["2d_g"].t(0.75)[0], y2 - 12)],
                   color="#5c6bc0", label="seals", lx=B["1c"].b()[0] + 34, ly=y2 - 16, width=2))
    o.append(f'<text x="{B["1b_grid"].b(0.15)[0] - 160}" y="{y2 - 16}" font-size="13.5" fill="#5c6bc0" '
             f'font-weight="bold">borders · 闸清单 → 各版式 2a</text>')
    # 2 grid 链
    for a, b in (("2a_g", "2b_g"), ("2b_g", "2c_g"), ("2c_g", "2g_g"), ("2g_g", "2d_g")):
        A.append(arrow(B[a].r(0.3), B[b].l(0.3)))
    A.append(arrow(B["2a_p"].r(0.5), B["2d_p"].l(0.5), dash="6,5", label="无 2b、2c、列几何"))
    A.append(arrow(B["2a_f"].r(0.5), B["2o_f"].l(0.42)))
    A.append(arrow(B["2o_f"].r(0.42), B["2d_f"].l(0.5), label=""))
    A.append(arrow(B["2d_f"].r(0.5), B["2t_f"].l(0.42)))
    ex = 1336
    for k, dy in (("2d_g", 0.45), ("2d_p", 0.5), ("2t_f", 0.42)):
        p = B[k].r(dy)
        A.append(arrow(p, (ex, p[1]), color=g).replace('marker-end="url(#ah-546e7a)"', ""))
    A.append(f'<path d="M {ex} {B["2d_g"].r(0.45)[1]} V {B["2t_f"].r(0.42)[1]}" stroke="{g}" stroke-width="1.8" fill="none"/>')
    A.append(arrow((ex, B["2e"].l()[1]), B["2e"].l(), label=""))
    o.append(f'<text x="{ex - 4}" y="{B["2e"].l()[1] - 10}" font-size="13.5" fill="#37474f" text-anchor="end" '
             f'paint-order="stroke" stroke="#fff" stroke-width="4">cells</text>')
    A.append(arrow(B["2e"].r(0.4), B["cutgate"].l(0.35)))
    # 2 → 3
    A.append(arrow(B["2e"].b(0.5), B["in3"].t(0.5), via=[(B["2e"].b()[0], y3 - 12), (B["in3"].t()[0], y3 - 12)],
                   color="#00897b", width=2))
    o.append(f'<text x="{B["2e"].b()[0] - 12}" y="{y3 - 16}" font-size="13.5" fill="#00897b" text-anchor="end" '
             f'font-weight="bold">char_index · char_patch（字块图）</text>')
    # 3 内部
    A.append(arrow(B["in3"].r(0.3), B["3a"].l(0.6), via=[(276, B["in3"].r(0.3)[1]), (276, B["3a"].l(0.6)[1])]))
    A.append(arrow(B["in3"].r(0.7), B["3f"].l(0.4), via=[(276, B["in3"].r(0.7)[1]), (276, B["3f"].l(0.4)[1])]))
    A.append(arrow(B["3f"].r(0.4), B["3c"].l(0.4)))
    A.append(arrow(B["3a"].r(0.4), B["3b"].l(0.4)))
    A.append(arrow(B["3b"].r(0.4), B["3e"].l(0.4)))
    A.append(arrow(B["3a"].t(0.7), B["3e"].t(0.3), via=[(B["3a"].t(0.7)[0], y3 + 36), (B["3e"].t(0.3)[0], y3 + 36)],
                   dash="5,4"))
    zx = 1176
    for k, dy in (("3e", 0.5), ("3r", 0.5)):
        p = B[k].r(dy)
        A.append(f'<path d="M {p[0]} {p[1]} H {zx}" stroke="{g}" stroke-width="1.8" fill="none"/>')
    A.append(f'<path d="M {zx} {B["3e"].r()[1]} V {B["3r"].r()[1]}" stroke="{g}" stroke-width="1.8" fill="none"/>')
    A.append(arrow((zx, B["3z"].l()[1]), B["3z"].l()))
    o.append(f'<text x="{1050}" y="{y3 + 200}" font-size="13" fill="#757575" text-anchor="middle">3a–3f 也各自接到收尾</text>')
    # 3 → 4
    A.append(arrow(B["3z"].b(0.5), B["in4"].t(0.5), via=[(B["3z"].b()[0], y4 - 12), (B["in4"].t()[0], y4 - 12)],
                   color="#f9a825", width=2))
    o.append(f'<text x="{B["3z"].b()[0] - 12}" y="{y4 - 16}" font-size="13.5" fill="#f57f17" text-anchor="end" '
             f'font-weight="bold">第 3 步产物（收尾 glyph_analyzer＋各小步原样）</text>')
    # 4 内部
    A.append(arrow(B["in4"].r(0.3), B["4a"].l(0.6), via=[(276, B["in4"].r(0.3)[1]), (276, B["4a"].l(0.6)[1])]))
    A.append(arrow(B["in4"].r(0.7), B["4c"].l(0.4), via=[(276, B["in4"].r(0.7)[1]), (276, B["4c"].l(0.4)[1])]))
    A.append(arrow(B["4a"].r(0.4), B["4b"].l(0.4)))
    A.append(arrow(B["4b"].r(0.4), B["4b2"].l(0.4)))
    A.append(arrow(B["4a"].b(0.5), B["4c"].t(0.5), label="align_ref"))
    A.append(arrow(B["4a"].b(0.85), B["4d"].t(0.2), via=[(B["4a"].b(0.85)[0], y4 + 190), (B["4d"].t(0.2)[0], y4 + 190)]))
    for k, dy in (("4b2", 0.5), ("4d", 0.5)):
        p = B[k].r(dy)
        A.append(f'<path d="M {p[0]} {p[1]} H {zx}" stroke="{g}" stroke-width="1.8" fill="none"/>')
    A.append(f'<path d="M {zx} {B["4b2"].r()[1]} V {B["4d"].r()[1]}" stroke="{g}" stroke-width="1.8" fill="none"/>')
    A.append(arrow((zx, B["4z"].l()[1]), B["4z"].l()))
    o.append(f'<text x="{1050}" y="{y4 + 205}" font-size="13" fill="#757575" text-anchor="middle">4a、4b、4c 也各自接到收尾</text>')
    A.append(arrow(B["4z"].r(0.3), B["4gate"].l(0.3)))
    # 4 → manager
    A.append(arrow(B["4z"].b(0.25), B["m_auto"].t(0.6), color="#2e7d32", width=2, label="放行", lx=B["4z"].b(0.25)[0] - 22,
                   ly=y5 - 2))
    A.append(arrow(B["4z"].b(0.75), B["m_rev"].t(0.4), via=[(B["4z"].b(0.75)[0], y5 + 22), (B["m_rev"].t(0.4)[0], y5 + 22)],
                   color="#c62828", width=2, label="落人审", lx=B["m_rev"].t(0.4)[0] + 34, ly=y5 + 18))
    A.append(arrow(B["m_rev"].b(0.5), B["m_ev"].b(0.75), via=[(B["m_rev"].b()[0], y5 + h5 - 8),
                                                              (B["m_ev"].b(0.75)[0], y5 + h5 - 8)], color="#455a64",
                   label="裁定事件", lx=1280, ly=y5 + h5 - 13))
    A.append(arrow(B["m_auto"].l(0.5), B["m_ev"].r(0.3)))
    A.append(arrow(B["m_ev"].l(0.5), B["m_out"].r(0.5), label="定好的字"))
    # 回流（虚线）：人裁 → 收尾；字形库 → 3a
    rx = 1500
    A.append(arrow(B["m_ev"].t(0.8), B["4z"].b(0.5), via=[(B["m_ev"].t(0.8)[0], y5 + 14), (B["4z"].b(0.5)[0], y5 + 14)],
                   color="#c62828", dash="7,5", label="人裁", lx=B["m_ev"].t(0.8)[0] + 30, ly=y5 + 10))
    A.append(arrow(B["m_ev"].t(0.2), B["3a"].r(0.85), via=[(B["m_ev"].t(0.2)[0], y4 - 12), (570, y4 - 12),
                                                             (570, B["3a"].r(0.85)[1])],
                   color="#2e7d32", dash="7,5", label="字形库新字", lx=B["m_ev"].t(0.2)[0] - 70, ly=y4 - 16))

    defs = "".join(
        f'<marker id="ah-{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        for c in {"#546e7a", "#5c6bc0", "#00897b", "#f9a825", "#2e7d32", "#c62828", "#455a64"})
    bands = [s for s in o if s.startswith("<rect x=\"16\"")]
    rest = [s for s in o if not s.startswith("<rect x=\"16\"")]
    body = "\n".join(bands + rest + A + [b.svg() for k, b in B.items() if k != "1b_res"] + [B["1b_res"].svg()] + leg)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'font-family="{FONT}"><defs>{defs}</defs><rect width="{W}" height="{H}" fill="#ffffff"/>\n{body}\n</svg>')


def _wrap(s: str, n: int) -> list[str]:
    import re
    out, cur, width = [], "", 0.0
    for tok in re.findall(r"[A-Za-z0-9_./<>\[\]-]+|.", s):
        tw = sum(0.55 if ord(c) < 128 else 1.0 for c in tok)
        if width + tw > n and cur:
            out.append(cur)
            cur, width = "", 0.0
        cur += tok
        width += tw
    if cur:
        out.append(cur)
    return out


def _node_png(sp: Path) -> int:
    """Python 没装 playwright 时，用 Node 的 playwright 截（云端环境预装的是 Node 版）。"""
    js = ("const {chromium}=require('playwright');const fs=require('fs');(async()=>{"
          "const b=await chromium.launch();const p=await b.newPage();"
          f"await p.setContent('<html><body style=\\'margin:0\\'>'+fs.readFileSync({str(sp)!r},'utf8')+'</body></html>');"
          f"await p.locator('svg').screenshot({{path:{str(sp.with_suffix('.png'))!r}}});await b.close();}})();")
    try:
        subprocess.run(["node", "-e", js], check=True)
    except (OSError, subprocess.CalledProcessError) as e:
        print("没装 playwright，只出 SVG：", e)
        return 0
    print("wrote", sp.with_suffix(".png"))
    return 0


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    svg = build()
    sp = OUT / "cv-flow.svg"
    sp.write_text(svg, encoding="utf-8")
    print("wrote", sp)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return _node_png(sp)
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(device_scale_factor=1)
        pg.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
        pg.locator("svg").screenshot(path=str(OUT / "cv-flow.png"))
        br.close()
    print("wrote", OUT / "cv-flow.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
