"""大模型的文意裁定（sheldon 2026-10-28）：L3 在线问过的格，答案存成裁定事件，下次直接用，不再问。

和人裁、看图结论（`vision.py`）同一个事件库、同一套格式与追加纪律，只是**来源是模型**：`kind="ctx_ruling"`、
`actor="model"`、`payload.source="llm"`，落 `<feedback>/rulings/<批次>.jsonl`（不进 `events/`——读人裁的地方几十处直接扫
`events/`，分目录是缺省安全；`events.counts_as_human` 也不认它）。同步走 `datastore.scope`（stream=rulings）。
人判的裁定（快审页点选、人看图核）走同一个写口，`put(human_by=<人名>)` 记 `actor="user"`、`payload.level="human"`（2026-12-01）。

**管线怎么用**（`groups/ctx_llm.judge`）：先 `RulingStore.get(组, 提示词版本, 前文, 后文)` 查，有就按它的结果走，
没有才调用大模型，问完 `put` 回来。人裁的字另走 `human_chars`，同一格有人裁就不会走到 L3。

**键是窗口内容，不是格号**：`(组, sha256(前文[-20:] | 后文[:20]))`，格号只记在 `payload.cell` 和 `target.key` 里给人看、
给审核页预填用。换图源重切后格号变了，同一上下文照样命中；同一上下文在别的册、别的页出现也共用一条（省钱）。
所以读口用 `raw=True`、不过换图源的页表 rev 判据——那条判据管的是“按格号取”的事件，这里不按格号取。
提示词换了版本（`prompt_ver`）才作废：同一窗口取版本相符的最新一条（`replay_key` 后到覆盖）；模型换了不作废，
要重问请换提示词版本或删事件。

**版本等价登记表**（GM4／CV4 2026-11-24，`<feedback>/rulings/ver_equiv.yaml`，随中心库同步；缺文件＝空表）：提示词换版后，旧版本写下的
裁定可登记为对新版本仍算数。只有 seed_admit 消费裁定的读口（`get_equiv`：`_vis_ruling_pass` 放行、fold 遍）用它；
`get`／`RulingCache.lookup`（在线问之前查缓存）仍按精确键——二审小组按「版本#模型:effort」分键存，通配会把不同成员的答案串起来。
格式见 `load_ver_equiv`。命中非精确键时，返回的 payload 是副本，多带 `ruling_key="ver_equiv"`、`ruling_ver`（实际命中的版本）。

**格锚点后备键**（GM4／CV4 2026-11-24，裁定键长期方案③）：窗口键（含版本等价）都没中时，用「格号＋写裁定时这一页的 `cells_sha`
（`page_cells_sha`，Step3 切分 sha＋字块 sha，同 `bindings.page_state`）＋整理本对位字 `ref`」三样全对的裁定（`get_anchor`）。
只认 payload 里自带 `cells_sha` 的裁定：新裁定由写入方当场写；存量由 manager 回填，且只回填能证明是写裁定那一刻产物的。
命中返回副本，带 `ruling_key="anchor"`、`ruling_ver`。调用方还要核「裁定字在候选或＝ref」，其余护栏照旧。

**按字格永久编号 u 查**（CV0 T3 2026-11-24，书级 `ruling_by_u`，缺省关）：裁定 payload 带整数 `u`（册内唯一、发了不改，见 guji-format
guji-char v0.6、manager `doc/参考/字格身份账.md`）时另建 (组, 册, u) 索引（`get_by_u`）。现格的 u 从本册「字格身份账」
`<feedback>/uid/<册>.jsonl` 按本页当前 `page_cells_sha` 查（`UidLedger`，只读；账的数据不进指纹）。放行口径同格锚点宽松档：
validate 认的版本减 void、多条取最新、字不一致记冲突、只收 high、前后 2 字至少一侧相同；调用方再核字在候选或＝ref。

事件 payload：`source="llm"`、`group`、`char`（组内字，或 None）、`other`（大模型认为组内字都不是）、`conf`(high/mid/low)、`why`（≤60 字）、
`model`、`prompt_ver`、`ctx{left,right,hash}`、`cell`、`tok{in,out,cache_read}`、`pending_reason`（问时这格的待审原因，缺省 unknown）。弃权（低把握、其他）也记，免得反复问。
"""
from __future__ import annotations

import hashlib
import sys
from contextvars import ContextVar
import time
from pathlib import Path

import yaml

from .events import EventLog, EventTarget, make_event, replay_key

KIND = "ctx_ruling"
SOURCE = "llm"
OTHER = "其他"
WIDTH = 20
CELL_CODE_VER = "src-2"      # 格→私用码记录（按格号取，不是窗口键）
EQUIV_FILE = "ver_equiv.yaml"
_CONF_RANK = {"high": 3, "mid": 2, "low": 1}
#: 本页 {格号: u}（seed_admit 在 `ruling_by_u` 开着时、跑字组流程前设，跑完复原；缺省 None＝不按 u 查）。
#: `RulingCache.lookup` 窗口键没中时按它查同版本的裁定（字组文意在线问前查缓存，CV0 T3 11-25）
UMAP_SCOPE: "ContextVar[dict | None]" = ContextVar("rulings_umap_scope", default=None)


ANCHOR_MAX_WIN_DIFF = 3   # 格锚点命中时，裁定窗口与现窗口的编辑距离上限（GM4 审 #1832）
#: 格锚点宽松档比的窗口长度（前后各 2 字，至少一侧相同；GM4 合并方案 11-24）
ANCHOR_WIN = 2


def edit_distance(a: str, b: str) -> int:
    """Levenshtein 距离（窗口 ≤20 字，直接 DP）。"""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def base_ver(ver: str | None) -> str:
    """去掉 `#模型:effort` 后缀的提示词版本（`ctx-m1#claude-x:high` → `ctx-m1`）。"""
    return (ver or "").split("#", 1)[0]


def load_ver_equiv(path: str | Path) -> dict:
    """读版本等价表 → {"pairs": {(组|"*", 新版本): [旧版本, …]}, "model_suffix": bool}。文件不在 → 空表。

    ```yaml
    model_suffix: true          # 只差 `#模型` 后缀即等价（同一窗口各后缀的裁定须同字，conf 取最低）
    equiv:                      # 有向：查 to 没中时，用 from 写下的裁定；group 省略＝所有组
      - {group: O, from: ctx-m1-old, to: ctx-m1}
      - {from: ry-l2-2, to: rm-l2-1}
    void:                       # 作废的版本（反向登记，GM4 11-24）：格锚点宽松档（`ruling_anchor_loose`）不认它们写的裁定
      - ctx-wenyi-1             # 写字符串＝所有组；也可写 {group: ry, ver: ry-l2-1}
    ```
    多步登记（a→b、b→c）按传递闭包算。格式不对直接抛错，不静默当空表。`void` 在返回里是 {(组|"*", 版本)}（版本去掉 `#模型` 后缀比）。"""
    p = Path(path)
    if not p.exists():
        return {"pairs": {}, "model_suffix": False, "void": set()}
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(d, dict):
        raise ValueError(f"{p}: 顶层须是映射")
    pairs: dict = {}
    for i, e in enumerate(d.get("equiv") or []):
        if not isinstance(e, dict) or not e.get("from") or not e.get("to"):
            raise ValueError(f"{p}: equiv[{i}] 须有 from、to")
        pairs.setdefault((str(e.get("group") or "*"), str(e["to"])), []).append(str(e["from"]))
    void: set = set()
    for i, e in enumerate(d.get("void") or []):
        if isinstance(e, str) and e:
            void.add(("*", base_ver(e)))
        elif isinstance(e, dict) and e.get("ver"):
            void.add((str(e.get("group") or "*"), base_ver(str(e["ver"]))))
        else:
            raise ValueError(f"{p}: void[{i}] 须是版本名或 {{group, ver}}")
    return {"pairs": pairs, "model_suffix": bool(d.get("model_suffix", False)), "void": void}


def merge_suffix_rows(rows: list[dict]) -> dict | None:
    """只差 `#模型` 后缀的几条裁定合成一条（最保守）：字（或「其他」）、子类、ref 各条须一致，不一致 → None；
    conf 取最低，`admit_ok` 取各条的「且」（GM4 审 #1830）。其余字段取最后一条。"""
    if not rows or len({(x.get("char"), bool(x.get("other")), x.get("subclass"), x.get("ref") or "") for x in rows}) != 1:
        return None
    lo = min(rows, key=lambda x: _CONF_RANK.get(x.get("conf"), 0))
    out = {**rows[-1], "conf": lo.get("conf")}
    if any("admit_ok" in x for x in rows):
        out["admit_ok"] = all(bool(x.get("admit_ok")) for x in rows)
    return out


#: seed_admit 消费的看图判／终审裁定（group=O）：提示词版本 → 收的子类（`_vis_ruling_pass` 从这里取；ctx-m1 的子类各书可在册配置
#: `vis_ruling_ctx_subclasses` 加，所以写入校验对 ctx-m1 不查子类）
VIS_RULING_GROUP = "O"
VIS_RULING_SPECS = (("vis-o1", frozenset({"A68", "B99", "D130", "L04"})), ("src-1", frozenset({"PUA", "GB"})), ("ctx-m1", frozenset({"Z", "N"})))
#: group=O 下另外认的版本：src-2＝格→私用码记录（`put_cell_code`）
_O_OTHER_VERS = frozenset({CELL_CODE_VER})


def group_prompt_vers() -> dict[str, str]:
    """各字组 L3 提示词的版本（仓内 `config/groups/<组>/prompt.md` 的 `ver`），fold 遍与在线 L3 按它查裁定。"""
    global _GROUP_VERS
    if _GROUP_VERS is None:
        from ..groups.ctx_l3 import load_prompt
        from ..groups.flow import rules_path
        from ..groups.registry import FLOW_GROUPS
        d = {}
        for g in FLOW_GROUPS:
            try:
                p = rules_path(g).with_name("prompt.md")
            except Exception:                      # noqa: BLE001 —— 没有 config_dir 的组
                continue
            if p.exists():
                v = load_prompt(p)[0].get("ver")
                if v:
                    d[g] = v
        _GROUP_VERS = d
    return _GROUP_VERS


_GROUP_VERS: dict | None = None


def validate_payload(payload: dict, equiv: dict | None = None) -> tuple[list[str], list[str]]:
    """写裁定前的校验（GM4／CV4 2026-11-24，裁定键长期方案①）→ (错误, 提醒)。有错误就不该写：seed_admit 永远查不到它（白写）。

    认的版本（去掉 `#模型:effort` 后缀再比）：
    - group=O：`VIS_RULING_SPECS` 的三种（vis-o1、src-1、ctx-m1）与 src-2；
    - 其他字组：本组 `prompt.md` 的 `ver`（fold 遍、在线 L3 用它查）；
    - 任何组：看图 L4 缓存 `vis1:<字块哈希>`；
    - 版本等价表（`ver_equiv.yaml`）里登记给本组（或全组）的版本。
    提醒（不拦）：vis-o1／src-1 写了 `admit_ok` 却不是 seed_admit 收的子类——这条只当记录，不会放行。"""
    from ..groups.vis_llm import VER as L4_VER
    errs: list[str] = []
    warns: list[str] = []
    g, ver = payload.get("group"), payload.get("prompt_ver")
    if not g or not ver:
        return ["缺 group 或 prompt_ver"], warns
    b = base_ver(ver)
    ok = {v for v, _ in VIS_RULING_SPECS} | _O_OTHER_VERS if g == VIS_RULING_GROUP else set()
    gv = group_prompt_vers().get(g)
    if gv:
        ok.add(gv)
    for (eg, to), frs in ((equiv or {}).get("pairs") or {}).items():
        if eg in (g, "*"):
            ok.update([to, *frs])
    if b not in ok and not b.startswith(L4_VER + ":"):
        errs.append(f"组 {g} 的版本 {ver!r} seed_admit 不认（可用：{sorted(ok)}、{L4_VER}:<哈希>；"
                    f"换了提示词版本要写进 rulings/{EQUIV_FILE}）")
    elif g == VIS_RULING_GROUP and payload.get("admit_ok"):
        subs = dict(VIS_RULING_SPECS).get(b)
        if b != "ctx-m1" and subs is not None and payload.get("subclass") not in subs:
            warns.append(f"{b} 的子类 {payload.get('subclass')!r} 不在 seed_admit 收的 {sorted(subs)} 里，只当记录、不会放行")
    return errs, warns


validate = validate_payload          # 公共名（GM4 方案里叫 rulings.validate）


def _admit_hold(char: str | None, machine: str | None, ref: str | None, ver: str, ev) -> str | None:
    """`RulingStore.put(admit_ok=True)` 的放行校验（模型判的）→ 不放的原因，None＝放。规则见 put 的文档。"""
    from ..groups.release_gate import release_tier, second_evidence
    if not char:
        return "other"
    sec = second_evidence({"prompt_ver": ver, "ev": ev})
    if machine is None and ref is None:
        return None if sec else "no_second_evidence"
    tier = release_tier(char, machine or "", ref or "")
    if tier in ("A", "B"):
        return None
    if tier == "G":
        return None if sec == "vision" else "tier_G_no_vision"
    return "tier_C"


class RulingLog(EventLog):
    """裁定日志：同 `EventLog` 的格式与追加纪律，落 `<feedback>/rulings/`。

    `append` 先对 `ctx_ruling` 事件跑 `validate`：版本 seed_admit 不认的整批拒写（`BadRequest`），子类提醒打到 stderr。
    manager 终审、看图审、书仓脚本都直接 `RulingLog.append`，在这里挡住就都覆盖到（GM4／CV4 11-24）。
    管线自己写的（`RulingStore.put`／`put_cell_code`：在线 L3／L4 缓存，版本取自当前提示词，按构造就认）传 `validate=False`，
    免得校验口径与运行时差一点就让整页失败。"""

    def append(self, events, validate: bool = True) -> int:
        events = list(events)
        if not validate:
            return super().append(events)
        eq = load_ver_equiv(self.events_dir / EQUIV_FILE)
        bad = []
        for e in events:
            if e.kind != KIND:
                continue
            errs, warns = validate_payload(e.payload or {}, eq)
            bad += [f"{e.id}: {m}" for m in errs]
            for m in warns:
                print(f"⚠️  裁定 {e.id}: {m}", file=sys.stderr)
        if bad:
            from ..errors import BadRequest
            raise BadRequest("裁定拒写（seed_admit 查不到，写了也白写）：\n" + "\n".join(bad[:20])
                             + (f"\n……共 {len(bad)} 条" if len(bad) > 20 else ""))
        return super().append(events)

    @property
    def events_dir(self) -> Path:
        return self.root / "rulings"

    @property
    def consumed_dir(self) -> Path:
        return self.root / "rulings_consumed"


def ctx_hash(left: str, right: str) -> str:
    s = (left or "")[-WIDTH:] + "|" + (right or "")[:WIDTH]
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:24]


def page_cells_sha(book: str, page: int, store) -> str | None:
    """格锚点用的本页产物戳：`bindings.page_state` 的两份 sha（Step3 切分＋字块）用「+」连起来；切分 sha 取不到 → None。
    写裁定的一方（manager 终审、看图审、书仓脚本）写 `payload.cells_sha` 时须用同一个函数，读写口径才一致。"""
    from .bindings import page_state
    cells, patch = page_state(book, page, store)
    return f"{cells}+{patch or ''}" if cells else None


def u_miss(book: str, page: int, store, cell_ids, ledger: "UidLedger") -> dict | None:
    """这页缺 u 的情况：`{book, page, n（缺 u 的格数）, total, reason, cells_sha}`；每格都有 u → None。
    `seed_admit` 的 `ruling_by_u`／`wenyi_read` 打日志、decide-guards 报表计数共用（只进日志与报表，不进产物与指纹）。"""
    sha = page_cells_sha(book, page, store)
    m = ledger.lookup(book, page, sha)
    ids = [c for c in cell_ids if c]
    lack = [c for c in ids if c not in m]
    if not lack:
        return None
    return {"book": book, "page": int(page), "n": len(lack), "total": len(ids), "cells_sha": sha,
            "reason": ledger.miss_reason(book, page, sha) or "账里这页缺这些格"}


def _book(cell: str | None) -> str | None:
    return cell.split(":", 1)[0] if cell and ":" in cell else None


def payload_level(p) -> str:
    """裁定 payload 的来源级别：`human`／`ai`（含 `machine`）／`unknown`（无 level、或写了 unknown 或别的值）。"""
    lv = (p or {}).get("level")
    return "human" if lv == "human" else "ai" if lv in ("ai", "machine") else "unknown"


def ruling_level(e) -> str:
    """裁定事件的来源级别：`actor="user"` 或 level=human → human；level 是 ai／machine → ai；其余（无 level、unknown）→ unknown。
    2026-12-01 之前的老裁定没写 level，认不出是人判还是模型判（GM2 回填 level 前的已知缺口），一律 unknown。"""
    if getattr(e, "actor", None) == "user":
        return "human"
    return payload_level(getattr(e, "payload", None))


def is_human_ruling(e) -> bool:
    """裁定事件是不是**确认**人判的：`actor="user"`，或 payload 记了 `level="human"`（`put(human_by=…)` 两样都写）。unknown 不算（见 `skip_in_eval`）。"""
    return ruling_level(e) == "human"


def skip_in_eval(e) -> bool:
    """评测口径要不要跳过这条裁定（CV0 2026-12-01 定）：人判（actor=user／level=human）、以及 level 缺失或 unknown（来源不明）的一律跳，
    只读明确记了 level=ai／machine 的。生产口径不调它。"""
    return ruling_level(e) != "ai"


class RulingStore:
    """读写裁定。`root` 缺省取 `default_feedback_root()`；没有 feedback 目录（没配工作区）时只在内存里记，不落盘。"""

    def __init__(self, root: str | Path | None = None, persist: bool = True, skip_human: bool = False):
        self.log = RulingLog(Path(root) if root else None)
        self.persist = persist
        self.skip_human = skip_human      # 评测口径（seed_admit `vis_ruling_skip_human`）：人判和来源不明（level 缺失／unknown）的裁定不进索引，只读 level=ai／machine；缺省 False＝与原来逐字节同
        self._idx: dict | None = None
        self._equiv: dict | None = None
        self._batch = f"llm-ctx-{time.strftime('%Y%m%d', time.gmtime())}"

    def _load(self) -> dict:
        if self._idx is None:
            idx: dict = {}
            anc: dict = {}
            uix: dict = {}
            if self.log.events_dir.exists():
                evs = [e for e in self.log.iter_all(raw=True) if e.kind == KIND and not (self.skip_human and skip_in_eval(e))]
                for e in sorted(evs, key=replay_key):             # 后到覆盖
                    p = e.payload
                    if p.get("group") == VIS_RULING_GROUP and base_ver(p.get("prompt_ver") or "") == "vis-o1":
                        p = {**p, "_batch": str(e.batch).split("~", 1)[0]}   # 放行例外按批次认（`vis_o1_release_batches`）
                    idx[(p.get("group"), (p.get("ctx") or {}).get("hash"), p.get("prompt_ver"))] = p
                    if p.get("cells_sha") and p.get("cell"):
                        k = (p.get("group"), p["cell"], p["cells_sha"])
                        rows = anc.setdefault(k, {})
                        rows.pop(p.get("prompt_ver"), None)       # 同版本后到覆盖，且排到最后
                        rows[p.get("prompt_ver")] = p
                    u = p.get("u")
                    if isinstance(u, int) and not isinstance(u, bool) and u > 0:
                        bk = _book(p.get("cell")) or p.get("book")
                        if bk:
                            rows = uix.setdefault((p.get("group"), bk, u), {})
                            rows.pop(p.get("prompt_ver"), None)
                            rows[p.get("prompt_ver")] = p
            self._idx = idx
            self._anc = anc
            self._uix = uix
        return self._idx

    def get(self, group: str, prompt_ver: str, left: str, right: str) -> dict | None:
        """→ 裁定 payload（含 char/conf/why/model/tok），没有 → None。"""
        return self._load().get((group, ctx_hash(left, right), prompt_ver))

    def ver_equiv(self) -> dict:
        """版本等价表（`<feedback>/rulings/ver_equiv.yaml`，见 `load_ver_equiv`）；只读一次。"""
        if self._equiv is None:
            self._equiv = load_ver_equiv(self.log.events_dir / EQUIV_FILE)
        return self._equiv

    def equiv_vers(self, group: str, ver: str) -> list[str]:
        """`ver` 的等价旧版本（不含自己），按登记先后、传递闭包，先本组后通配组。"""
        pairs = self.ver_equiv()["pairs"]
        out: list[str] = []
        todo = [ver]
        while todo:
            v = todo.pop(0)
            for g in (group, "*"):
                for x in pairs.get((g, v), ()):
                    if x != ver and x not in out:
                        out.append(x)
                        todo.append(x)
        return out

    def _by_base(self) -> dict:
        """(组, 窗口哈希, 去后缀版本) → [payload, …]（`model_suffix` 通配用）。"""
        if getattr(self, "_bidx", None) is None:
            b: dict = {}
            for (g, h, v), pl in self._load().items():
                b.setdefault((g, h, base_ver(v)), []).append(pl)
            self._bidx = b
        return self._bidx

    def _suffix_hit(self, group: str, ver: str, h: str) -> dict | None:
        """只差 `#模型` 后缀的裁定，按 `merge_suffix_rows` 合成一条。"""
        return merge_suffix_rows([x for x in self._by_base().get((group, h, base_ver(ver)), ()) if x.get("prompt_ver") != ver])

    def get_equiv(self, group: str, prompt_ver: str, left: str, right: str) -> dict | None:
        """同 `get`，精确键没中再按版本等价表查（登记的旧版本，再「只差模型后缀」）。非精确命中 → payload 副本，
        带 `ruling_key="ver_equiv"`、`ruling_ver`（实际命中的版本）。没有等价表时与 `get` 完全相同。"""
        h = ctx_hash(left, right)
        idx = self._load()
        v = idx.get((group, h, prompt_ver))
        if v is not None:
            return v
        eq = self.ver_equiv()
        if not eq["pairs"] and not eq["model_suffix"]:
            return None
        for ver in [prompt_ver, *self.equiv_vers(group, prompt_ver)]:
            x = idx.get((group, h, ver)) if ver != prompt_ver else None
            if x is None and eq["model_suffix"]:
                x = self._suffix_hit(group, ver, h)
            if x is not None:
                return {**x, "ruling_key": "ver_equiv", "ruling_ver": x.get("prompt_ver")}
        return None

    def has_anchors(self) -> bool:
        """裁定库里有没有带 `cells_sha` 的裁定（没有就不必算本页 cells_sha）。"""
        self._load()
        return bool(self._anc)

    def get_anchor(self, group: str, prompt_ver: str, cell: str, cells_sha: str | None, ref: str | None,
                   left: str | None = None, right: str | None = None, loose: bool = False) -> dict | None:
        """格锚点后备键：格号＋写裁定时的 `cells_sha`＋整理本对位字 `ref` 全对、版本是 `prompt_ver` 或其等价版本
        （登记表与「只差模型后缀」同 `get_equiv`；多条时取先命中的版本，同一版本后到覆盖；只差后缀的各条按 `merge_suffix_rows` 合并）。
        窗口护栏（GM4 审 #1832）：大模型当时按裁定里的窗口判文意，现窗口（`left`／`right`）与它的编辑距离（前后两段相加）
        须 ≤ `ANCHOR_MAX_WIN_DIFF`，超了或裁定没记窗口都弃权；`window_diff` 记进返回的副本。
        → payload 副本（`ruling_key="anchor"`、`ruling_ver`、`window_diff`）｜None。

        `loose=True`（书级 `ruling_anchor_loose`，GM4 合并方案 11-24）走 `_anchor_loose`。"""
        if not cell or not cells_sha:
            return None
        self._load()
        rows = self._anc.get((group, cell, cells_sha))
        if not rows:
            return None
        ref = ref or ""
        rows = {v: p for v, p in rows.items() if (p.get("ref") or "") == ref}
        if not rows:
            return None
        eq = self.ver_equiv()
        if loose:
            return self._anchor_loose(group, prompt_ver, rows, eq, left, right)
        for ver in [prompt_ver, *self.equiv_vers(group, prompt_ver)]:
            x = rows.get(ver)
            if x is None and eq["model_suffix"]:
                x = merge_suffix_rows([p for v, p in rows.items() if v != ver and base_ver(v) == base_ver(ver)])
            if x is not None:
                c = x.get("ctx") or {}
                if "left" not in c or "right" not in c:
                    return None
                d = edit_distance(c["left"][-WIDTH:], (left or "")[-WIDTH:]) + edit_distance(c["right"][:WIDTH], (right or "")[:WIDTH])
                if d > ANCHOR_MAX_WIN_DIFF:
                    return None
                return {**x, "ruling_key": "anchor", "ruling_ver": x.get("prompt_ver"), "window_diff": d}
        return None

    def has_u(self) -> bool:
        """裁定库里有没有带 `u` 的裁定（没有就不必读身份账、算本页 cells_sha）。"""
        self._load()
        return bool(self._uix)

    def get_by_u(self, group: str, prompt_ver: str, book: str | None, u: int | None,
                 left: str | None = None, right: str | None = None) -> dict | None:
        """按字格永久编号查（书级 `ruling_by_u`，CV0 T3 11-24）：同组同册同 u 的各版本裁定，按格锚点宽松档的口径取
        （`_anchor_loose`：版本、冲突、只收 high、前后 2 字一侧相同）。不核 ref——调用方核「字在候选或＝ref」。
        → payload 副本（`ruling_key="u"`、`ruling_ver`、`win_sides`）｜冲突 `{"ruling_conflict": True, …}`｜None。"""
        if not book or not u:
            return None
        self._load()
        rows = self._uix.get((group, book, u))
        if not rows:
            return None
        return self._anchor_loose(group, prompt_ver, rows, self.ver_equiv(), left, right, key="u")

    def get_by_u_ver(self, group: str, prompt_ver: str, book: str | None, u: int | None,
                     left: str | None = None, right: str | None = None) -> dict | None:
        """字组在线问前查缓存的 u 后备（`RulingCache.lookup`）：同组同册同 u、**版本完全相同**（含 `#模型:effort` 后缀，
        二审小组各成员分键存，不能串）的那一条；前后 2 字至少一侧与裁定记的窗口相同，没记窗口弃权。不看 conf（judge 自己按 conf 判）。
        → payload 副本（`ruling_key="u"`、`win_sides`）｜None。"""
        if not book or not u:
            return None
        self._load()
        x = (self._uix.get((group, book, u)) or {}).get(prompt_ver)
        if x is None:
            return None
        c = x.get("ctx") or {}
        if "left" not in c or "right" not in c:
            return None
        sides = [s for s, a, b in (("left", c["left"][-ANCHOR_WIN:], (left or "")[-ANCHOR_WIN:]),
                                   ("right", c["right"][:ANCHOR_WIN], (right or "")[:ANCHOR_WIN])) if a == b]
        if not sides:
            return None
        return {**x, "ruling_key": "u", "win_sides": sides}

    def uid_ledger(self) -> "UidLedger":
        """本裁定库同一 feedback 根下的字格身份账（只读）。"""
        if getattr(self, "_uled", None) is None:
            self._uled = UidLedger(self.log.root)
        return self._uled

    def _anchor_loose(self, group: str, prompt_ver: str, rows: dict, eq: dict, left: str | None, right: str | None,
                      key: str = "anchor") -> dict | None:
        """格锚点宽松档（GM4 合并方案，GM3／CV0 确认 11-24）。`rows`＝同组同格同 cells_sha、ref 已对上的各版本（旧→新）。
        - 版本：本组 `validate_payload` 认的任意版本（去后缀比），减去 `ver_equiv.yaml` 的 `void`；不收看图 L4 缓存（`vis1:`）；
          O 组各版本子类白名单不同，只收 `prompt_ver` 与其等价版本（含只差后缀的）；串组不认（行本就按组建）；
        - 多条取最新；字（或「其他」）不一致 → `{"ruling_conflict": True, …}`，调用方不放行、记证据；
        - 只收 conf=high；
        - 窗口：裁定记的前后 2 字与现窗口**至少一侧相同**（取代编辑距离），没记窗口弃权；`win_sides` 记哪侧相同。"""
        from ..groups.vis_llm import VER as L4_VER
        void = eq.get("void") or set()
        ok_base = ({base_ver(v) for v in [prompt_ver, *self.equiv_vers(group, prompt_ver)]}
                   if group == VIS_RULING_GROUP else None)
        cand = []
        for v, x in rows.items():
            b = base_ver(v or "")
            if (group, b) in void or ("*", b) in void or b.startswith(L4_VER + ":"):
                continue
            if ok_base is not None and b not in ok_base:
                continue
            if validate_payload(x, eq)[0]:
                continue
            cand.append(x)
        if not cand:
            return None
        if len({(x.get("char"), bool(x.get("other"))) for x in cand}) > 1:
            return {"ruling_conflict": True, "ruling_key": key,
                    "rows": [{"char": x.get("char"), "other": bool(x.get("other")), "prompt_ver": x.get("prompt_ver")} for x in cand]}
        x = cand[-1]
        if x.get("conf") != "high":
            return None
        c = x.get("ctx") or {}
        if "left" not in c or "right" not in c:
            return None
        sides = [s for s, a, b in (("left", c["left"][-ANCHOR_WIN:], (left or "")[-ANCHOR_WIN:]),
                                   ("right", c["right"][:ANCHOR_WIN], (right or "")[:ANCHOR_WIN])) if a == b]
        if not sides:
            return None
        return {**x, "ruling_key": key, "ruling_ver": x.get("prompt_ver"), "win_sides": sides}

    def cell_codes(self) -> dict[str, dict]:
        """格号 → 这一格在新图源文本层里的私用码记录（`prompt_ver="src-2"`，`put_cell_code` 写的）。

        和窗口键的裁定不同，这里**按格号取**：「码表字对不对」要按码判，而格→码的对应靠离线对页文本一次算好（管线里没有文本层），
        不能再绕窗口。格号换图源重切后会变，所以每条带 `ref`（当时这格的整理本对位字），用的时候要核对 `ref` 没变才算数。
        后到覆盖（`replay_key`）。"""
        if getattr(self, "_cc", None) is None:
            cc: dict[str, dict] = {}
            if self.log.events_dir.exists():
                evs = [e for e in self.log.iter_all(raw=True) if e.kind == KIND and (e.payload or {}).get("prompt_ver") == CELL_CODE_VER]
                for e in sorted(evs, key=replay_key):
                    p = e.payload
                    if p.get("cell") and p.get("code"):
                        cc[p["cell"]] = p
            self._cc = cc
        return self._cc

    def put_cell_code(self, cell: str, code: str, *, ref: str = "", anch: int = 0, page_match: float = 0.0, src: str = "") -> dict:
        """记一格的私用码（离线对页文本算出，见 research/a24/pua_src/build_cell_codes.py）。`code` 写 `F1001`（U+F1001 去掉前缀）。"""
        payload = {"source": "src_text", "group": "O", "prompt_ver": CELL_CODE_VER, "cell": cell, "code": code, "ref": ref or "",
                   "anch": int(anch), "page_match": round(float(page_match), 3), "src": src}
        self.cell_codes()[cell] = payload
        if self.persist:
            seq = max((e.seq for e in self.log.read(self._batch + "-cellcode", raw=True)), default=0) + 1
            ev = make_event(self._batch + "-cellcode", seq, KIND, EventTarget(step="seed_admit", unit="cell", key=cell, book=_book(cell)),
                            payload, actor="model")
            self.log.append([ev], validate=False)
        return payload

    def put(self, group: str, prompt_ver: str, left: str, right: str, *, char, conf, why: str, model: str,
            cell: str | None = None, tok: dict | None = None, pending_reason: str | None = None, u: int | None = None,
            ctx_src: str | None = None, human_by: str | None = None, admit_ok: bool | None = None,
            ev: list | str | None = None, machine: str | None = None, ref: str | None = None) -> dict:
        """写一条裁定。`human_by`（2026-12-01，CV0／GM2 定）：这条其实是**人**判的（快审页点选、人看图核）时给判的人名——
        事件记 `actor="user"`、`reviewer=<人名>`，payload 记 `level="human"`、`by=<人名>`；`model` 照旧填来路（页型或会话名），
        不再靠它认人。不给＝模型判的，事件与 payload 和加这个参数前逐字节同。

        `u`（字格永久编号，manager 有身份账时给）有值才写进 payload；None 时 payload 与加这个参数前逐字节同。
        `ctx_src`：窗口取字口径，按新口径（产物 `evidence.vis_ctx_stable` 的 left/right）写键时给 `ref_or_3a`，记进 `ctx.src`；
        不给＝旧口径（`evidence.vis_ctx`），payload 逐字节同。

        `admit_ok`（2026-12-04，用户「放行要有第二个独立证据」；12-04 改按档位，CV0 定）：写入方要把这条标成「可放行」时给 True。**模型判的**（没给 `human_by`）
        写 True 前按 `groups.release_gate.release_tier` 判档，不过的写 False 并记 `admit_hold`（不报错）：
        - 给了 `machine`（机器首选）／`ref`（整理本字，空串＝无字）任一：B（＝机器首选或整理本字）、A（纯文意组）放，不要第二证据；
          G（形近组内、与二者都不同）须有看图证据（提示词版本 vis-o1／src-1，或 `ev` 含 vision；检索出处不够）→ 否则 `admit_hold="tier_G_no_vision"`；
          C（组外）不放 → `admit_hold="tier_C"`；「其他」不放 → `admit_hold="other"`；记 `tier`、`machine`、`ref` 进 payload；
        - 两个都没给（老调用方）：沿用 12-04 早先口径，须有第二证据（看图路版本，或 `ev` 含 vision／search），缺则 `admit_hold="no_second_evidence"`。
        人判（`human_by`）不校验。`ev`＝这条的证据来源（"vision"／"search" 或其列表），有值才写进 payload。
        不给 `admit_ok`、`ev`、`machine`、`ref`＝payload 与加这几个参数前逐字节同（`machine`／`ref` 只在给了 `admit_ok` 时才写）。"""
        left, right = (left or "")[-WIDTH:], (right or "")[:WIDTH]
        other = char == OTHER                      # “组内字都不是”：char 留空、other=True（字形字段只收单字）
        payload = {"source": SOURCE, "group": group, "char": None if other else char, "other": other, "conf": conf, "why": (why or "")[:60],
                   "model": model, "prompt_ver": prompt_ver, "cell": cell, "tok": tok or {},
                   "ctx": {"left": left, "right": right, "hash": ctx_hash(left, right)},
                   "pending_reason": pending_reason or "unknown"}   # 问的时候这格的待审原因（doc/design/待审原因PendingReason.md），不知道记 unknown
        if ctx_src:
            payload["ctx"]["src"] = ctx_src
        if u is not None:
            payload["u"] = int(u)
        if ev:
            payload["ev"] = [ev] if isinstance(ev, str) else list(ev)
        if admit_ok is not None:
            if admit_ok and not human_by:
                hold = _admit_hold(None if other else char, machine, ref, base_ver(prompt_ver), payload.get("ev"))
                if hold:
                    admit_ok, payload["admit_hold"] = False, hold
            payload["admit_ok"] = bool(admit_ok)
            if machine is not None or ref is not None:
                payload["machine"], payload["ref"] = machine or "", ref or ""
                if char and not other:
                    from ..groups.release_gate import release_tier
                    payload["tier"] = release_tier(char, machine or "", ref or "")
        if human_by:
            payload["level"], payload["by"] = "human", str(human_by)
        else:
            payload["level"], payload["by"] = "ai", str(model)      # 模型判的明写 ai（评测口径只读 level=ai／machine，不写就被当来源不明跳过）
        if not (self.skip_human and human_by):      # 评测口径不读人判：内存索引不进（落盘照旧）
            self._load()[(group, payload["ctx"]["hash"], prompt_ver)] = payload
            if u is not None and _book(cell):
                rows = self._uix.setdefault((group, _book(cell), int(u)), {})
                rows.pop(prompt_ver, None)
                rows[prompt_ver] = payload
            self._bidx = None
        if self.persist:
            seq = max((e.seq for e in self.log.read(self._batch, raw=True)), default=0) + 1
            key = cell or f"ctx:{payload['ctx']['hash']}"
            ev = make_event(self._batch, seq, KIND, EventTarget(step="seed_admit", unit="cell", key=key,
                                                                book=_book(cell)), payload,
                            **({"actor": "user", "reviewer": str(human_by)} if human_by else {"actor": "model"}))
            self.log.append([ev], validate=False)
        return payload


class RulingCache:
    """`groups.ctx_llm.judge` 的缓存接口（lookup／store）接到裁定库上。"""

    def __init__(self, store: RulingStore):
        self.store_ = store

    def lookup(self, group, prompt_ver, model, left, right, cell: str | None = None):
        """窗口精确键；没中且本页设了 `UMAP_SCOPE`（`ruling_by_u` 开）、`cell` 在里面 → 按 u 查同版本裁定（`get_by_u_ver`），
        命中的条目多带 `ruling_key="u"`、`u`。没设 `UMAP_SCOPE` 时与原来完全相同。"""
        p = self.store_.get(group, prompt_ver, left, right)
        extra = {}
        if p is None:
            um = UMAP_SCOPE.get()
            u = um.get(cell) if (um and cell) else None
            if not u:
                return None
            p = self.store_.get_by_u_ver(group, prompt_ver, _book(cell), u, left, right)
            if p is None:
                return None
            extra = {"ruling_key": "u", "u": u}
        return {"char": OTHER if p.get("other") else p.get("char"), "conf": p.get("conf"), "why": p.get("why"), "model": p.get("model"),
                "tok": p.get("tok") or {}, **extra}

    def store(self, group, prompt_ver, model, left, right, e: dict, cell=None) -> None:
        self.store_.put(group, prompt_ver, left, right, char=e.get("char"), conf=e.get("conf"), why=e.get("why") or "",
                        model=e.get("model") or model, cell=cell, tok=e.get("tok"), pending_reason=e.get("pending_reason"))


def ledger_box(b) -> tuple[float, float, float, float] | None:
    """身份账 `boxes` 里的 `[x, y, w, h]` → `(x0, y0, x1, y1)`；不合规 → None。"""
    if not isinstance(b, (list, tuple)) or len(b) != 4 or b[2] <= 0 or b[3] <= 0:
        return None
    return (float(b[0]), float(b[1]), float(b[0] + b[2]), float(b[1] + b[3]))


#: 两份框有这么大比例 IoU≥`FRAME_IOU`，才算同一张图的坐标（换过页图的账框不能直接比）
FRAME_IOU = 0.5
FRAME_SHARE = 0.8


def same_frame(old: dict, new: dict) -> bool:
    """两份 `{u: (x0,y0,x1,y1)}` 是不是同一张图的坐标：看两边都有的 u，框大体重合的占比。没有共同的 u → False。"""
    from ..core.ruling_pos import _iou
    common = [u for u in old if u in new]
    if not common:
        return False
    return sum(1 for u in common if _iou(old[u], new[u]) >= FRAME_IOU) >= FRAME_SHARE * len(common)


_LEDGER_BOOK_CACHE: dict[str, tuple[int, int, dict, dict]] = {}


class UidLedger:
    """字格身份账只读读取器（CV0 T3 2026-11-24；写入、对照、发号都在 guji-manager `guji uid …`，格式见 manager
    `doc/参考/字格身份账.md`）。文件 `<feedback>/uid/<册>.jsonl`，只追加，一行一页一次切分：
    `{"v":1, "book", "page", "cells_sha", "map": {完整格号: u}, "boxes", "lineage", "src", "ts"}`；cv 只读 page、cells_sha、map。
    同一 (page, cells_sha) 多行取最后一行；`cells_sha` 为空的行（纯从 book-text 建账）不用；文件不在＝整册没有 u。
    账的内容不进产物指纹：开 `ruling_by_u` 的册账变了要显式 force 重放 seed_admit。"""

    def __init__(self, root: str | Path | None):
        self.root = Path(root) if root else None
        self._books: dict[str, dict] = {}
        self._last_boxes: dict[str, dict] = {}

    def path(self, book: str) -> Path | None:
        return self.root / "uid" / f"{book}.jsonl" if self.root else None

    def _book_rows(self, book: str) -> dict:
        if book not in self._books:
            import json
            p = self.path(book)
            if p is not None and p.exists():
                key = str(p.resolve())
                st = p.stat()
                sig = (st.st_mtime_ns, st.st_size)
                cached = _LEDGER_BOOK_CACHE.get(key)
                if cached is not None and cached[0] == sig[0] and cached[1] == sig[1]:
                    self._books[book] = cached[2]
                    self._last_boxes[book] = cached[3]
                    return self._books[book]
                d: dict = {}
                last: dict = {}
                for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError as e:
                        raise ValueError(f"{p}:{n}: 不是 JSON（{e}）") from None
                    sha, pg, mp = row.get("cells_sha"), row.get("page"), row.get("map")
                    if not sha or not isinstance(pg, int) or not isinstance(mp, dict):
                        continue
                    d[(pg, sha)] = {str(k): int(v) for k, v in mp.items()
                                    if isinstance(v, int) and not isinstance(v, bool) and v > 0}
                    boxes = row.get("boxes") or {}
                    got = [(u, b) for k, u in d[(pg, sha)].items() if (b := ledger_box(boxes.get(k))) is not None]
                    if got and not row.get("view"):        # 备选切法视图行不算现行格网
                        last[pg] = got
                _LEDGER_BOOK_CACHE[key] = (sig[0], sig[1], d, last)
                self._books[book] = d
                self._last_boxes[book] = last
            else:
                self._books[book] = {}
                self._last_boxes[book] = {}
        return self._books[book]

    def has_page(self, book: str, page: int) -> bool:
        return any(pg == int(page) for pg, _ in self._book_rows(book))

    def last_boxes(self, book: str, page: int) -> list:
        """这页账里最后一行带框记录的 `[(u, (x0, y0, x1, y1))]`（任何一版切分）；没有 → []。
        现行切分不在账里时用它按框反查现格的 u（`bindings.compute_page` 的编号核对）。"""
        self._book_rows(book)
        return self._last_boxes.get(book, {}).get(int(page), [])

    def miss_reason(self, book: str, page: int, cells_sha: str | None) -> str | None:
        """这页为什么查不到 u（给日志、报表用；查得到 → None）。身份账只收成了 main 的切分：dev 从切字步重切的页不在账里，
        要用得先 `guji uid advance` 进本机账。"""
        if not cells_sha:
            return "这页取不到 cells_sha（缺切分或字块产物）"
        p = self.path(book)
        if p is None or not p.exists():
            return "这册没有身份账"
        rows = self._book_rows(book)
        if (int(page), cells_sha) in rows:
            return None
        if any(pg == int(page) for pg, _ in rows):
            return "cells_sha 不在账里（这页现行切分没进账）"
        return "账里没有这页"

    def alt_sibling(self, book: str, page: int, cells_sha: str | None) -> str | None:
        """账里有没有这页「只差 `@alt…` 后缀」的另一份切分状态（`bindings.page_state` 在页上有备选列时给 Step3 sha 加 `@alt<列>`）：
        有 → 返回那份的 cells_sha，没有 → None。精确键没中、却有这样一份，说明查账口径与入账口径的 alt 状态不一致
        （步内读到的是上一轮磁盘产物的 alt，而账是跑完后按定字后的 alt 入的），只读诊断用，不改绑定。"""
        if not book or not cells_sha:
            return None
        import re

        def strip(x: str) -> str:
            return re.sub(r"@alt[\d,]*(?=\+|$)", "", x)

        base = strip(cells_sha)
        for pg, sha in self._book_rows(book):
            if pg == int(page) and sha != cells_sha and strip(sha) == base:
                return sha
        return None

    def lookup(self, book: str, page: int, cells_sha: str | None) -> dict[str, int]:
        """本页当前切分（`cells_sha`）的 {格号: u}；账里没有这一页这一切分 → {}。"""
        if not book or not cells_sha:
            return {}
        return self._book_rows(book).get((int(page), cells_sha), {})
