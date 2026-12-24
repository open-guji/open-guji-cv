# -*- coding: utf-8 -*-
"""网站投票人口径（只放常量与纯函数，core 层：`core.decision_rows` 读口与 `feedback.events` 共用）。"""
from __future__ import annotations

#: 按 u 绑格（`bindings.compute_page` 的 `umap`／`u_prefer`，seed_admit `human_by_u`／`human_u_prefer`）只认的人裁里，
#: `payload.by` 以 `anon:` 开头的一律不认（CV0 12-02：`SJ-cmp-1201` 这类批量落定写成 actor=user＋level=human＋by=anon:…，
#: 是不是真人投票待核）。这里放**白名单**：`by` 或批次名（`~` 前部分）以表中任一前缀开头的 anon 事件照认。
#: 12-02 定（CV0 最终定案；SJ-unrec-1130 经用户 06:17Z 本人确认）：史記 SJ-3a-1130（9 格）、SJ-unrec-1130（40 格）算人裁。
#: 其余仍不认：SJ-cmp-1201、SJ-wiki-1130（GM2 核实为 SJ 自判）、SJ-ref2-1130、SJ-ref2b-1130、SJ-tail-1201、SJ-lac-1129、SJ-pua-1129，
#: 殿本 H-newchar-1201-f8 的 by=anon:sheldon（6 条）是用户本人票，照认（CV0 12-02 定：白名单三项，不是缺省空）。要加由 CV0 定。
#: 12-05 加网站匿名投票号（见元组末项；号码不在注释里写；用户 12-05 经 CV0 确认是本人；中心库 12-05 实查 by=该号 17 条：
#: 史記 7、殿本 6、全唐文 3、脉经 1，17 格各一条，账里 u 现格都与事件格号相同，加入不改任何格的字）。
U_BIND_ANON_ALLOW: tuple[str, ...] = ("anon:sheldon", "anon:SJ-3a-1130", "anon:SJ-unrec-1130")
#: 用户本人的网站匿名号只存带前缀的 sha256（公开仓不写号；Book／CV0 12-22 定）：`sha256("guji-owner-voter:" + by[:21])`，`by` 是 `anon:` ＋16 位十六进制。
#: 判法同上面的前缀表（`by` 以该号开头），见 `is_owner_anon`。要加号：算 `python -c "import hashlib;print(hashlib.sha256(b'guji-owner-voter:anon:<16位>').hexdigest())"` 加进来。
OWNER_ANON_SHA256: tuple[str, ...] = ("b50fbb3f1760e0d1b5680e8fd07ce6f4bcbfc4f19670a0b102245afed0a84a01",)


def is_owner_anon(by) -> bool:
    """`by` 是不是用户本人的网站匿名号（哈希比对，不出现号码）。manager 等外部读者用这个，不要再抄号码。"""
    import hashlib
    b = str(by or "")
    return len(b) >= 21 and b.startswith("anon:") and hashlib.sha256(("guji-owner-voter:" + b[:21]).encode()).hexdigest() in OWNER_ANON_SHA256


def anon_allowed(by, batch="") -> bool:
    """`by=anon:…` 的票算不算用户本人的：本人匿名号（`is_owner_anon`），或 `by`／批次名（`~` 前部分）以白名单 `U_BIND_ANON_ALLOW` 任一前缀开头。"""
    b = str(by or "")
    base = str(batch or "").split("~", 1)[0]
    return is_owner_anon(b) or any(b.startswith(x) or base.startswith(x) for x in U_BIND_ANON_ALLOW)


#: 网站「切坏」一类的档（字框切分错误／小注或其他格式／正文被当小注）。这类票主要报切分，带的字是附带的。
SEG_CHOICES: tuple[str, ...] = ("cut", "jiazhu", "main")


def seg_vote_char(vote) -> str:
    """网站票（`_vote`）上**算数的字**。cv 读口（`core.decision_rows`）与 manager land-web（`guji_manager.feedback.web_votes.vote_char`）
    用同一口径，两边的测试都跑 `VOTE_CHAR_CASES`：
    - 切分档带 `pick_src=machine`：字是页面自己显示的机器字，不算（CV0 12-22）；
    - 切分档带的字与提交时页面现字 `shown` 不同：按页面默认带出的候选算，不落字、留待审（用户 12-23 01:10 PST 答，脉经 1:48:8:13 疾→㗋；
      manager 757962d0）。字与现字相同的照算（落了也是原字）；
    - 没有 `shown` 的老票、`char` 档：照旧。放宽（例如 `pick_src` 为 custom／alt 的另算）等用户定，改时两边一起改。"""
    v = vote if isinstance(vote, dict) else {}
    ch = str(v.get("char") or "")
    if v.get("choice") in SEG_CHOICES:
        if v.get("pick_src") == "machine":
            return ""
        shown = v.get("shown")
        if ch and shown and ch != shown:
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
)
