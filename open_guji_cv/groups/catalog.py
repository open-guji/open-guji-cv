"""字组总表与组卡的登记表块（2026-10-24 起；2026-11-28 改读新真源）：生成 `doc/4-定字/字组/字组总表.md`，
并同步每张组卡（`doc/4-定字/字组/<组 id>.md`）标题下的「登记表块」。人不手改这两处生成内容。

真源（Sheldon 2026-11-28 定形近字组方案）：
- 成员、类型、归哪张表、共用成员、配置目录、说明 ← `config/near_groups/registry.json`（人维护的组数据）；
- 处理方式 handling（3b 允许用的看图方法 methods、文意 context、宽高比 aspect、action、门槛 threshold、note）
  与第四步方法数组、combine ← `config/near_groups/v2.json`（形近字组登记表，`scripts/build_near_groups_v2.py` 生成，
  经 `groups/near_registry.py` 读；handling 的人定值在 `config/near_groups/handling.json`）。
本模块不读 `groups/registry.py`（判法 FlowSpec 是代码，不进总表；要看复核、补放等门去那里的 `_*_FLOWS`）。

    python -m open_guji_cv.groups.catalog            # 重写字组总表，并刷新各组卡的登记表块
    python -m open_guji_cv.groups.catalog --check    # 只比对，不一致退出码 1

`tests/scripts/test_groups_catalog.py` 守住「真源改了总表和卡块就得重生成」。只读上面两个 json 与 `config/groups/<组>/`
下的文件名、模板库的 `source`，不被任何 Step 引用，不影响产物指纹。总表前三列（组、名＝成员串、类型）的格式给
`scripts/codepoints_audit.py` 解析，别动。
"""
from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import json
import re
import sys
from pathlib import Path

from . import near_registry as NR

ROOT = cv_root()
DOC_DIR = ROOT / "doc" / "4-定字" / "字组"
OUT = DOC_DIR / "字组总表.md"
REGISTRY_JSON = ROOT / "config" / "near_groups" / "registry.json"
#: 类型只分两类（Sheldon 2026-11-28）：同义＝variant（看刻形），不同义＝near（看文意）；registry.json 的 kind 仍是旧名
KIND = {"variant": "同义", "near_form": "不同义", "near": "不同义"}
BLOCK_BEGIN = "<!-- 登记表块：由 python -m open_guji_cv.groups.catalog 生成，勿手改 -->"
BLOCK_END = "<!-- /登记表块 -->"
_BLOCK_RE = re.compile(re.escape(BLOCK_BEGIN) + r".*?" + re.escape(BLOCK_END) + r"\n?", re.S)


def _registry_groups() -> list[dict]:
    d = json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    return sorted(d["groups"], key=lambda g: g["order"])


def _bank(gid: str) -> str:
    p = ROOT / "config" / "groups" / gid / "ids_bank.json"
    if not p.exists():
        return ""
    d = json.loads(p.read_text(encoding="utf-8"))
    n = "／".join(f"{k}{len(v)}" for k, v in sorted(d.get("templates", {}).items()))
    lab = str((d.get("source") or {}).get("labels", "")).split("；")[0]
    return f"{n}（{lab}）"


def _files(gid: str) -> str:
    d = ROOT / "config" / "groups" / gid
    return " ".join(sorted(p.name for p in d.iterdir())) if d.is_dir() else ""


def _onoff(b) -> str:
    return "开" if b else "关"


def _methods3b(h: dict) -> str:
    return " ".join(h["methods"]) if h["methods"] else "—（不做字形区分）"


def _pair_notes(ng) -> str:
    """组内按对的说明：定性与组类型不同的对、混用字小组、拆出的小组。"""
    out = []
    if (pt := ng.raw.get("pair_types")):
        out.append("组内按对定性不同的：" + "、".join(f"{k} {KIND[t]}" for k, t in pt.items()))
    if (mx := ["".join(x["chars"]) for x in ng.subgroups if x.get("wenyi")]):
        out.append(f"混用字小组 {'、'.join(mx)}：只按文意分，看图方法给的字不算数")
    if ng.raw.get("split"):
        out.append("拆成小组（不同小组的字不算一对）：" + "、".join("".join(x["chars"]) for x in ng.subgroups))
    return "；".join(out)


def rows(reg: NR.NearRegistry | None = None) -> list[dict]:
    reg = reg or NR.load()
    out = []
    for g in _registry_groups():
        gid = g["id"]
        ng = reg.get(gid)
        h = ng.handling
        out.append({
            "id": gid, "name": g["name"], "members": "".join(sorted(g["members"])), "kind": KIND[g["kind"]],
            "table": g["table"], "type": ng.type,
            "m3b": _methods3b(h), "context": _onoff(h["context"]), "aspect": _onoff(h["aspect"]), "action": h["action"],
            "threshold": "—" if h["threshold"] is None else f"{h['threshold']:g}", "hnote": h.get("note", ""),
            "flow": "→".join(ng.methods), "combine": ng.raw.get("combine") or "",
            "files": _files(gid), "bank": _bank(gid), "overlaps": " ".join(g.get("overlaps") or []),
            "note": g.get("note") or "", "pairs": _pair_notes(ng), "card": (DOC_DIR / f"{gid}.md").exists(),
        })
    return out


def render(rs: list[dict] | None = None) -> str:
    rs = rs if rs is not None else rows()
    n = {k: sum(1 for r in rs if r["kind"] == k) for k in ("同义", "不同义")}
    head = [
        "# 字组总表",
        "",
        "> **由 `python -m open_guji_cv.groups.catalog` 从 `config/near_groups/registry.json`（成员、类型）和 "
        "`config/near_groups/v2.json`（处理方式 handling）生成，不要手改。** 规范见 [README.md](README.md)；"
        "各组的来龙去脉、负结果、人工数据见同目录 `<组 id>.md`（卡标题下的「登记表块」也是生成的）；各组成绩见 dataset 仓 `char-groups/status/`。",
        "",
        f"共 {len(rs)} 组（只列注册组；另有 {len(NR.load()) - len(rs)} 个单立字对组在 v2.json，`p:<两字>`）：同义（异体）{n['同义']} 组，不同义（形近）{n['不同义']} 组。",
        "类型只分两类：同义（`variant`，看刻形）、不同义（`near`，看文意），日曰、己已巳也是不同义组，只做文意区分。",
        "列的读法：**3b 看图方法**是 handling.methods（这组允许用的第三步 3b 方法，名字见 `near_methods.METHODS`；"
        "`—`＝不做字形区分）；**文意**／**宽高**是 handling.context／aspect（收尾文意、4d 宽高比一路开不开）；"
        "**action**＝admit（看图结论可放行／改字）或 evidence（只出证据）；**门槛**是 handling.threshold（—＝尚未定）；"
        "**第四步数组**是 group_flow 的方法数组（`→` 依次试；combine=agree 时各路给字须一致，first 时第一个给字的说了算）。",
        "",
        "| 组 | 名 | 类型 | 3b 看图方法 | 文意 | 宽高 | action | 门槛 | 第四步数组 | combine | 配置文件 | 模板库（各字条数，标签来源） | 共用成员 | 卡 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    body = [f"| {r['id']} | {r['name']} | {r['kind']} | {r['m3b']} | {r['context']} | {r['aspect']} | {r['action']} | {r['threshold']} "
            f"| `{r['flow']}` | {r['combine']} | {r['files']} | {r['bank']} | {r['overlaps']} | "
            f"{'[卡](' + r['id'] + '.md)' if r['card'] else '—'} |" for r in rs]
    notes = ["", "## 登记表里的说明（registry.json 的 `note`）", ""] + [f"- **{r['id']}** {r['name']}：{r['note']}" for r in rs if r["note"]]
    pn = ["", "## 按对的定性与小组（v2.json 的 `pair_types`／`subgroups`）", ""] + [f"- **{r['id']}** {r['name']}：{r['pairs']}" for r in rs if r["pairs"]]
    hn = ["", "## 处理方式的说明（handling.json 的 `note`）", ""] + [f"- **{r['id']}** {r['name']}：{r['hnote']}" for r in rs if r["hnote"]]
    return "\n".join(head + body + notes + pn + hn) + "\n"


def card_block(r: dict) -> str:
    lines = [
        BLOCK_BEGIN,
        f"> 登记表（`config/near_groups/registry.json`＋`v2.json`）：成员 {r['members']}；类型 **{r['kind']}**（`{r['type']}`）；归 `{r['table']}`"
        + (f"；共用成员 {r['overlaps']}" if r["overlaps"] else "") + "。",
        f"> 3b 看图方法 `handling.methods`：**{r['m3b']}**；文意 {r['context']}、宽高 {r['aspect']}、action `{r['action']}`、门槛 {r['threshold']}。",
        f"> 第四步 group_flow 方法数组：`{r['flow']}`（combine={r['combine']}）。",
    ]
    if r["pairs"]:
        lines.append(f"> 按对：{r['pairs']}。")
    if r["hnote"]:
        lines.append(f"> 处理方式备注：{r['hnote']}")
    lines.append(BLOCK_END)
    return "\n".join(lines) + "\n"


def with_block(text: str, r: dict) -> str:
    blk = card_block(r)
    if _BLOCK_RE.search(text):
        return _BLOCK_RE.sub(lambda m: blk, text, count=1)
    first, sep, rest = text.partition("\n")
    return first + sep + "\n" + blk + rest if sep else text + "\n\n" + blk


def card_texts(rs: list[dict]) -> dict[Path, str]:
    out = {}
    for r in rs:
        p = DOC_DIR / f"{r['id']}.md"
        if p.exists():
            out[p] = with_block(p.read_text(encoding="utf-8"), r)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    rs = rows()
    text = render(rs)
    cards = card_texts(rs)
    stale = [] if OUT.exists() and OUT.read_text(encoding="utf-8") == text else [OUT]
    stale += [p for p, t in cards.items() if p.read_text(encoding="utf-8") != t]
    if "--check" in argv:
        print("字组总表与组卡登记表块和真源一致" if not stale
              else f"过期 {len(stale)} 处：跑 python -m open_guji_cv.groups.catalog 重生成（{', '.join(p.name for p in stale[:5])}…）")
        return 1 if stale else 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    for p in stale:
        if p != OUT:
            p.write_text(cards[p], encoding="utf-8")
    print("写", OUT, len(rs), "组；刷新组卡", len([p for p in stale if p != OUT]), "张")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
