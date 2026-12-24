# -*- coding: utf-8 -*-
"""网站投票人口径（只放常量与纯函数，core 层：`core.decision_rows` 读口与 `feedback.events` 共用）。"""
from __future__ import annotations

import json
import os

#: 按 u 绑格（`bindings.compute_page` 的 `umap`／`u_prefer`，seed_admit `human_by_u`／`human_u_prefer`）只认的人裁里，
#: `payload.by` 以 `anon:` 开头的一律不认（CV0 12-02：`SJ-cmp-1201` 这类批量落定写成 actor=user＋level=human＋by=anon:…，
#: 是不是真人投票待核）。这里放**白名单**：`by` 或批次名（`~` 前部分）以表中任一前缀开头的 anon 事件照认。
#: 12-02 定（CV0 最终定案；SJ-unrec-1130 经用户 06:17Z 本人确认）：史記 SJ-3a-1130（9 格）、SJ-unrec-1130（40 格）算人裁。
#: 其余仍不认：SJ-cmp-1201、SJ-wiki-1130（GM2 核实为 SJ 自判）、SJ-ref2-1130、SJ-ref2b-1130、SJ-tail-1201、SJ-lac-1129、SJ-pua-1129，
#: 殿本 H-newchar-1201-f8 的 by=anon:sheldon（6 条）是用户本人票，照认（CV0 12-02 定：白名单三项，不是缺省空）。要加由 CV0 定。
#: 12-05 加网站匿名投票号（见元组末项；号码不在注释里写；用户 12-05 经 CV0 确认是本人；中心库 12-05 实查 by=该号 17 条：
#: 史記 7、殿本 6、全唐文 3、脉经 1，17 格各一条，账里 u 现格都与事件格号相同，加入不改任何格的字）。
U_BIND_ANON_ALLOW: tuple[str, ...] = ("anon:sheldon", "anon:SJ-3a-1130", "anon:SJ-unrec-1130")
class OwnerIdsMissing(RuntimeError):
    """本人名单读不到或格式不对：要判「这票是不是本人的」时必须停下，不能当空名单继续（那会悄悄丢人裁）。"""


def owner_anon_ids() -> frozenset[str]:
    """本人的网站匿名号（小写）。名单在仓外：环境变量 `GUJI_OWNER_IDS`（JSON：`{"member": [...], "anon": [...]}`），
    其次 `GUJI_OWNER_IDS_FILE` 指的同格式文件；格式与 manager `owner_ids` 相同，随密钥导出下发。读不到、格式坏、两张单都空：
    抛 `OwnerIdsMissing`。报错文字不带名单内容。"""
    raw = os.environ.get("GUJI_OWNER_IDS", "").strip()
    where = "环境变量 GUJI_OWNER_IDS"
    if not raw:
        path = os.environ.get("GUJI_OWNER_IDS_FILE", "").strip()
        if not path:
            raise OwnerIdsMissing("本人名单读不到：请设 GUJI_OWNER_IDS（JSON）或 GUJI_OWNER_IDS_FILE（先 eval 密钥导出再跑）")
        where = "文件 GUJI_OWNER_IDS_FILE"
        try:
            with open(path, encoding="utf-8") as f:
                raw = f.read()
        except OSError as e:
            raise OwnerIdsMissing(f"本人名单文件读不到：{type(e).__name__}") from None
    try:
        d = json.loads(raw)
        member = [str(x).strip() for x in d.get("member", []) if str(x).strip()]
        anon = frozenset(str(x).strip().lower() for x in d.get("anon", []) if str(x).strip())
    except Exception as e:  # noqa: BLE001
        raise OwnerIdsMissing(f"本人名单格式不对（{where}）：{type(e).__name__}") from None
    if not member and not anon:
        raise OwnerIdsMissing(f"本人名单是空的（{where}）：拒绝当空名单用")
    return anon


def is_owner_anon(by) -> bool:
    """`by`（`anon:` ＋16 位起的匿名号）是不是用户本人的。要读仓外名单，读不到抛 `OwnerIdsMissing`；
    不是这种写法的直接 False、不读名单。manager 等外部读者用这个，不要再抄号码。"""
    b = str(by or "")
    if not (len(b) >= 21 and b.startswith("anon:")):
        return False
    head = b[5:21].lower()
    return any(x.split(":")[-1][:16] == head for x in owner_anon_ids())


def anon_allowed(by, batch="") -> bool:
    """`by=anon:…` 的票算不算用户本人的：`by`／批次名（`~` 前部分）以白名单 `U_BIND_ANON_ALLOW` 任一前缀开头（不读名单），或本人匿名号（`is_owner_anon`）。"""
    b = str(by or "")
    base = str(batch or "").split("~", 1)[0]
    return any(b.startswith(x) or base.startswith(x) for x in U_BIND_ANON_ALLOW) or is_owner_anon(b)


#: 网站「切坏」一类的档（字框切分错误／小注或其他格式／正文被当小注）。这类票主要报切分，带的字是附带的。
SEG_CHOICES: tuple[str, ...] = ("cut", "jiazhu", "main")


#: 切分档票里字算数的点选来源（kaiyuanguji-web ProofingPanel：cand 候选按钮、alt 相似字、custom 自己写、symbol 旧版特殊符号行）；
#: machine（机器读字按钮）、preselect（「以前有人判为 X」的预勾确认按钮）是页面默认给的字，不算。与 manager `web_votes` 同名常量一致。
SEG_PICK_LAND: tuple[str, ...] = ("cand", "alt", "custom", "symbol")
SEG_PICK_NOLAND: tuple[str, ...] = ("machine", "preselect")


def seg_vote_char(vote, by="") -> str:
    """网站票（`_vote`，`by`＝决定表行的 `submitted_by`）上**算数的字**。cv 读口（`core.decision_rows`）与 manager land-web
    （`guji_manager.feedback.web_votes.vote_char`）用同一口径。切分档（cut／jiazhu／main）：

    - `pick_src` 是 machine／preselect（页面默认给的字）：不算，只当切坏（字与现字相同也不算）；
    - `pick_src` 是 cand／alt／custom／symbol 且投票人是用户本人：照落，与页面现字不同也落（用户 12-23 在 GM4 决定卡上选「照 12-05 落字」）；
      早于已有人裁的票由「同格取最新」让位；
    - 其余（非本人的票、没有 `pick_src` 的旧票）：字与提交时页面现字 `shown` 不同就按默认候选算、不落字（脉经 1:48:8:13 疾→㗋）。

    `char` 等其余档不受影响。本人判法：本人匿名号（`is_owner_anon`），或票上服务端记的会员角色 `role` 是 admin（cv 是公开仓，
    不存会员号；12-12 前没记 `role` 的本人会员票这里认不出，按旧规矩走，manager 落库后有 value 行照样生效）。"""
    v = vote if isinstance(vote, dict) else {}
    ch = str(v.get("char") or "")
    if v.get("choice") in SEG_CHOICES:
        src = v.get("pick_src")
        if src in SEG_PICK_NOLAND:
            return ""
        shown = v.get("shown")
        if ch and shown and ch != shown:          # 只有这时才要问「是不是本人」
            if not (src in SEG_PICK_LAND and (v.get("role") == "admin" or is_owner_anon(by))):
                return ""
    return ch


#: `seg_vote_char` 的共用用例：(票, 期望的字)。manager 的 `vote_char` 测试也逐条跑（`from open_guji_cv.core.voters import VOTE_CHAR_CASES`）。
VOTE_CHAR_CASES: tuple[tuple[dict, str], ...] = (
    ({"choice": "cut", "char": "㗋", "shown": "疾", "pick_src": "cand"}, ""),
    ({"choice": "cut", "char": "疾", "shown": "疾", "pick_src": "cand"}, "疾"),
    ({"choice": "jiazhu", "char": "乗", "shown": "乘", "pick_src": "cand", "pick_rank": 2}, ""),
    ({"choice": "main", "char": "以", "shown": "又", "pick_src": "custom"}, ""),
    ({"choice": "cut", "char": "黃", "shown": "黄", "pick_src": "alt"}, ""),
    ({"choice": "cut", "char": "疾", "shown": "疾", "pick_src": "machine"}, ""),
    ({"choice": "cut", "char": "㗋", "pick_src": "cand"}, "㗋"),          # 没有 shown 的老票保持旧口径
    ({"choice": "cut", "char": "", "shown": "疾"}, ""),
    ({"choice": "char", "char": "㗋", "shown": "疾", "pick_src": "cand"}, "㗋"),
    ({"choice": "char", "char": "疾", "shown": "疾", "pick_src": "machine"}, "疾"),
    # 本人（role=admin）点选的字照落；与 manager tests/test_seg_pick_src_land.py 同一组
    ({"choice": "cut", "char": "㕘", "shown": "昇", "pick_src": "cand", "role": "admin"}, "㕘"),
    ({"choice": "cut", "char": "㕘", "shown": "昇", "pick_src": "alt", "role": "admin"}, "㕘"),
    ({"choice": "jiazhu", "char": "㕘", "shown": "昇", "pick_src": "custom", "role": "admin"}, "㕘"),
    ({"choice": "main", "char": "㕘", "shown": "昇", "pick_src": "symbol", "role": "admin"}, "㕘"),
    ({"choice": "cut", "char": "㕘", "shown": "昇", "pick_src": "machine", "role": "admin"}, ""),
    ({"choice": "cut", "char": "㕘", "shown": "㕘", "pick_src": "machine", "role": "admin"}, ""),
    ({"choice": "cut", "char": "㕘", "shown": "昇", "pick_src": "preselect", "role": "admin"}, ""),
    ({"choice": "cut", "char": "㕘", "shown": "㕘", "pick_src": "preselect", "role": "admin"}, ""),
    ({"choice": "cut", "char": "㕘", "shown": "昇", "pick_src": "cand", "role": "reader"}, ""),
    ({"choice": "cut", "char": "㕘", "shown": "㕘", "pick_src": "cand", "role": "reader"}, "㕘"),
    ({"choice": "cut", "char": "㕘", "shown": "昇", "role": "admin"}, ""),                 # 没有 pick_src 的旧票
    ({"choice": "char", "char": "字", "shown": "x", "pick_src": "machine"}, "字"),
)
