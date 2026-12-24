"""文意判字的答案缓存（2026-11-30，CV3；规矩见 `doc/参考/跨板块接口.md` 第八节，格式见 `doc/3-识字/文意缓存.md`）。

己已巳、日曰、未末这类靠上下文才分得开的字（登记表 `config/near_groups/wenyi.json`），大模型按文意判过的结果存这里。

**是证据缓存，不是裁定**：`kind="wenyi_glyph"`、`actor="model"`、`payload.source="llm"`；`events.event_level` 给 None
（不算钉、不当 pin、不进「人裁＞AI＞pipeline」排序）。真源是 dataset `char-groups/gold`，这里是运行时派生，丢了可重建。
本模块只管写和读，不放行：放行归第四步（`char_decide` 读口，缺省关）或管线外 GM4 的 `level=ai` confirm 事件，两条路按格分。

## 目录

`<feedback>/wenyi/<批次>.jsonl`（单开目录，不进 `events/`、`rulings/`；同 `EventLog` 的事件格式与追加纪律）。
目录名只在 `SUBDIR` 一处定义。

## 事件

- `target`：`{step: "wenyi", unit: "cell_u", key: "<册>:u<u>"}`——按字格永久编号寻址，不按页:列:格号
  （键里没有页号，换图源 rev 闸 `core.event_files.RevGate` 本来就放行，不用另列豁免；cv 侧不动 `event_files.py`，它在 `decide_gate` 的 `code_deps` 里）。
- `payload`：见 `doc/3-识字/文意缓存.md`。要点：`schema`、键四样（`ctx.sha`、`model`、`prompt_sha` 加上 target 的册＋u）、
  `samples`（**每次采样**都存，不只存多数票）、`state`、`char`、`conf`、`low_conf`、`ai_notes` 原文。

## 键与读法

`(册, u, ctx_sha, model, prompt_sha)` 五样全对才命中，不做回退；后到覆盖（`replay_key`）。
`lookup_cell(册, u)` 不比上下文与模型，给这一格全部记录（新的在前），供审核页、对账用，放行别用它。

## 提示版本名

`wenyi_ver` 只能用登记过的名字：`<feedback>/rulings/ver_equiv.yaml` 里出现过的版本名（`equiv` 的 from／to、`void`、
可选的 `wenyi_prompts` 列表）。`put` 时不在表里就抛错；测试、离线试跑可传 `registered=None` 跳过。
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

from ..clustering.col_order import sort_cols
from .events import EventLog, EventTarget, make_event, replay_key

KIND = "wenyi_glyph"
#: 缓存目录（相对 feedback 根）。**只在这里定义**；manager 同步口径从这里取
SUBDIR = "wenyi"
SOURCE = "llm"
TARGET_UNIT = "cell_u"
#: payload 的格式版本。/2（2026-12-01）：键的上下文改用上游稳定字（`CTX_SRC`），/1 的记录不再读（要按新口径重导）。
#: 加字段不升；改字段含义、改键的算法才升，升了旧记录读不中（要重导）
SCHEMA = "wenyi-cache/2"
#: `state` 取值。settled＝两次独立判断一致且都高置信；llm_lowconf＝多数票定、低置信（不进金标评测）；
#: pending＝没定、要人看；misread／variant／blank＝不是文意问题（机器认错、异体写法、空格）
STATES = ("settled", "llm_lowconf", "pending", "misread", "variant", "blank")
#: `ai_notes.line` 的长度上限（一句话）
NOTE_LINE_MAX = 40


def ctx_sha(left: str, right: str) -> str:
    """上下文键：送给模型的前文、后文原样（不截、不归一）。上下文取多长由调用方定，长度变了就是另一个键。"""
    return hashlib.sha256(f"{left}\x00{right}".encode("utf-8")).hexdigest()[:16]


def prompt_sha(text: str) -> str:
    """提示全文的键（模板原文，不含逐格填进去的上下文）。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def cell_key(vol, u) -> str:
    return f"{vol}:u{int(u)}"


def registered_vers(feedback_root: str | Path) -> frozenset[str]:
    """`<feedback>/rulings/ver_equiv.yaml` 里登记过的提示版本名（去掉 `#模型` 后缀）。文件不在 → 空集。"""
    import yaml
    from .rulings import EQUIV_FILE, base_ver
    p = Path(feedback_root) / "rulings" / EQUIV_FILE
    if not p.exists():
        return frozenset()
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    out: set[str] = set()
    for e in d.get("equiv") or []:
        out.update(base_ver(e.get(k)) for k in ("from", "to") if e.get(k))
    for v in d.get("void") or []:
        out.add(base_ver(v if isinstance(v, str) else v.get("ver")))
    out.update(base_ver(v) for v in d.get("wenyi_prompts") or [])
    out.discard("")
    return frozenset(out)


def sample(*, char: str | None, conf: float | None, model: str, wenyi_ver: str, prompt_sha: str, mode: str = "text",
           why: str = "", read: str | None = None) -> dict:
    """一次采样。`mode`：text＝只看上下文文字；vis＝加看图；comb＝图文合看复核。`char=None`＝判不了。"""
    s = {"mode": mode, "char": char, "conf": None if conf is None else float(conf), "why": why or "",
         "model": model, "wenyi_ver": wenyi_ver, "prompt_sha": prompt_sha}
    if read:
        s["read"] = read
    return s


def ai_notes(line: str, detail: str = "", search: list | None = None) -> dict:
    """`ai_notes` 原文：一句话（≤40 字）＋详情＋检索记录。一句话超长直接抛错，不替人截。"""
    if len(line) > NOTE_LINE_MAX:
        raise ValueError(f"ai_notes.line 超过 {NOTE_LINE_MAX} 字：{line!r}")
    return {"line": line, "detail": detail or "", "search": list(search or [])}


class WenyiLog(EventLog):
    """`<feedback>/wenyi/` 的事件日志。"""

    @property
    def events_dir(self) -> Path:
        return self.root / SUBDIR

    @property
    def consumed_dir(self) -> Path:
        return self.root / f"{SUBDIR}_consumed"


class WenyiStore:
    """读写文意缓存。`root` 是 feedback 根（缺省 `default_feedback_root()`）；`persist=False` 只在内存里记。"""

    def __init__(self, root: str | Path | None = None, persist: bool = True):
        self.log = WenyiLog(Path(root) if root else None)
        self.persist = persist
        self._idx: dict | None = None
        self._by_cell: dict = {}
        self._pin: list[str] = []

    @property
    def dir(self) -> Path:
        return self.log.events_dir

    def _load(self) -> dict:
        if self._idx is None:
            idx: dict = {}
            by: dict = {}
            pin: list[str] = []
            if self.log.events_dir.exists():
                evs = [e for e in self.log.iter_all(raw=True) if e.kind == KIND]
                for e in sorted(evs, key=replay_key):            # 后到覆盖
                    p = e.payload or {}
                    if p.get("schema") != SCHEMA:
                        continue                                 # 别的格式版本不读（不猜）
                    pin.append(f"{e.id}|{e.ts}")
                    idx[_key(p)] = p
                    by.setdefault(cell_key(p["vol"], p["u"]), []).insert(0, p)
            self._idx, self._by_cell, self._pin = idx, by, pin
        return self._idx

    def lookup(self, vol, u, ctx_sha_: str, model: str, prompt_sha_: str) -> dict | None:
        """五样全对才命中。"""
        return self._load().get((str(vol), int(u), ctx_sha_, model, prompt_sha_))

    def lookup_cell(self, vol, u) -> list[dict]:
        """这一格的全部记录，新的在前。只供审核页、对账；放行要用 `lookup`（比上下文、模型、提示）。"""
        self._load()
        return list(self._by_cell.get(cell_key(vol, u), ()))

    def cache_pin(self) -> str:
        """本目录全部记录（id＋ts）的哈希，只记录、不进指纹。"""
        self._load()
        if not self._pin:
            return ""
        return hashlib.sha256("\n".join(sorted(self._pin)).encode("utf-8")).hexdigest()[:16]

    def put(self, *, vol, u: int, left: str, right: str, group: str | None, cands, samples: list[dict], state: str,
            char: str | None, model: str, wenyi_ver: str, prompt_sha: str, notes: dict, conf: float | None = None,
            low_conf: bool | None = None, cell: str | None = None, machine_char: str | None = None,
            ctx_seen: dict | None = None, migrated_from: str | None = None,
            registered: frozenset[str] | None | str = "check", batch: str | None = None, ts: str | None = None) -> dict:
        """写一格的一条记录，返回 payload。

        `model`／`wenyi_ver`／`prompt_sha` 是这条记录的键（定字那一轮用的）；各次采样自己的写在 `samples` 里，可以不同。
        `left`／`right` 是键用的上下文（`context([本页列], 格, n=CTX_N)` 口径，只取本页）；模型当时实际看到的若不是这一份
        （早期批次上下文跨页、长度不同），原样放 `ctx_seen`（`{left, right, …}`），不进键、读口不比它。
        `migrated_from`：从旧格式版本换键搬来的记录写旧版本名（如 `"wenyi-cache/1"`）；只有新旧口径下上下文串一字不差才许搬，变了的要重判。
        `registered`：缺省 `"check"` 读 `ver_equiv.yaml` 核 `wenyi_ver` 与各采样的版本名；传集合用它核；传 None 不核。"""
        if state not in STATES:
            raise ValueError(f"state={state!r}，只认 {STATES}")
        if not samples:
            raise ValueError("samples 不能空：每次采样都要存")
        if state in ("settled", "llm_lowconf") and not char:
            raise ValueError(f"state={state} 要有 char")
        if len((notes or {}).get("line", "")) > NOTE_LINE_MAX or "line" not in (notes or {}):
            raise ValueError("notes 用 ai_notes() 造：要有 line 且不超过 40 字")
        if registered == "check":
            registered = registered_vers(self.log.root)
        if registered is not None:
            from .rulings import base_ver
            bad = sorted({v for v in [wenyi_ver, *(s.get("wenyi_ver") for s in samples)] if base_ver(v) not in registered})
            if bad:
                raise ValueError(f"提示版本名没登记（rulings/ver_equiv.yaml）：{bad}")
        if low_conf is None:
            low_conf = state != "settled"
        payload = {"schema": SCHEMA, "source": SOURCE, "vol": str(vol), "u": int(u), "cell": cell, "group": group,
                   "cands": list(cands or ()), "machine_char": machine_char,
                   "ctx": {"left": left, "right": right, "sha": ctx_sha(left, right), "src": CTX_SRC},
                   "model": model, "wenyi_ver": wenyi_ver, "prompt_sha": prompt_sha,
                   "samples": samples, "state": state, "char": char, "conf": None if conf is None else float(conf),
                   "low_conf": bool(low_conf), "ai_notes": notes}
        if ctx_seen:
            payload["ctx_seen"] = dict(ctx_seen)
        if migrated_from:
            payload["migrated_from"] = migrated_from     # 旧格式版本的记录换键搬来（新旧口径下上下文一字不差才许搬）
        self._load()
        self._idx[_key(payload)] = payload
        self._by_cell.setdefault(cell_key(vol, u), []).insert(0, payload)
        if self.persist:
            b = batch or f"wenyi-{time.strftime('%Y%m%d', time.gmtime())}"
            seq = max((e.seq for e in self.log.read(b, raw=True)), default=0) + 1
            ev = make_event(b, seq, KIND, EventTarget(step="wenyi", unit=TARGET_UNIT, key=cell_key(vol, u)), payload,
                            actor="model", ts=ts)
            self.log.append([ev])
            self._pin.append(f"{ev.id}|{ev.ts}")
        return payload


def _key(p: dict) -> tuple:
    return (str(p["vol"]), int(p["u"]), (p.get("ctx") or {}).get("sha"), p.get("model") or "", p.get("prompt_sha"))


def votes(p: dict) -> dict[str, int]:
    """各采样的票数（判不了的不计）。"""
    out: dict[str, int] = {}
    for s in p.get("samples") or ():
        if s.get("char"):
            out[s["char"]] = out.get(s["char"], 0) + 1
    return out


_STORES: dict[str, tuple[tuple, WenyiStore]] = {}


def open_store(root: str | Path | None = None) -> WenyiStore:
    """按目录内文件（名、大小、mtime）记住解析结果；文件变了重读。管线每页调一次也不重复解析。"""
    st = WenyiStore(root)
    paths = [st.log.batch_path(b) for b in st.log.batches()]
    sig = tuple(sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in paths))
    k = str(st.dir)
    hit = _STORES.get(k)
    if hit is not None and hit[0] == sig:
        return hit[1]
    _STORES[k] = (sig, st)
    return st


# ── 上下文（写方与读方共用；改这里的算法＝改键，要升 SCHEMA）──────────────────────────────

#: 上下文前后各取多少字（2026-11-30 Opus 复判起用 70）
CTX_N = 70
#: 没认出字的格在上下文里的占位
CTX_BLANK = "□"


def _get(x, k):
    return x.get(k) if isinstance(x, dict) else getattr(x, k, None)


#: 键的上下文取字口径（记在 `ctx.src`）。`ref_or_3a`＝有整理本对位字（`align_ref` 该格 `align_char`）就用它，没有就用 3a 首位候选
#: （`glyph_match` 该格 `candidates[0][0]`），都没有记 `CTX_BLANK`。**不用第四步放行中途的字**：第四步重跑、邻格放行状态变了键不漂，
#: 只有切分、对位或 3a 真变了键才变（2026-12-01，CV0／CV3／CV4 定）。换口径要换这个名字并升 `SCHEMA`。
CTX_SRC = "ref_or_3a"


def stable_maps(align_page, match_page) -> tuple[dict[str, str], dict[str, str]]:
    """一页的两张取字表 `(ref, top)`，**写方读方共用这一处**（2026-12-01 CV0 定，不要两边各写一份）。

    - `ref`＝`{格 id: 整理本对位字}`：取 `align_ref` 这页的 `chars[].align_char`（非空的）；页没锚定（`anchored` 为假）整页不用对位字；
    - `top`＝`{格 id: 3a 首位候选}`：取 `glyph_match` 这页 `columns[].chars[].candidates[0][0]`，只收 `ok` 为真的列。

    两个参数都收产物对象或读盘的 dict，没有传 None。"""
    ref: dict[str, str] = {}
    top: dict[str, str] = {}
    if align_page is not None and _get(align_page, "anchored"):
        for c in _get(align_page, "chars") or ():
            if _get(c, "align_char"):
                ref[_get(c, "id")] = _get(c, "align_char")
    for col in (_get(match_page, "columns") or ()) if match_page is not None else ():
        if not _get(col, "ok"):
            continue
        for c in _get(col, "chars") or ():
            cands = _get(c, "candidates")
            if cands:
                top[_get(c, "id")] = cands[0][0]
    return ref, top


def stable_char_of(ref: dict | None, top: dict | None):
    """`CTX_SRC` 口径的取字函数，给 `context(…, char_of=)` 用。`ref`：`{格 id: 整理本对位字}`；`top`：`{格 id: 3a 首位候选字}`。
    两张表用 `stable_maps` 出。写方（导入、增量刷新）和读方（`char_decide` 读口）都用它。"""
    ref, top = ref or {}, top or {}

    def char_of(cell_id):
        return ref.get(cell_id) or top.get(cell_id) or None
    return char_of


def reading_order(columns, char_of=None) -> list[tuple[str, str]]:
    """一页的读序 `[(格 id, 字)]`：列号升序；列内按格号，连续的 a／b 双行小注段先读完 a 行再读 b 行。

    `columns` 是定字产物（`seed_admit`／`char_decide`）一页的列，dict 或产物对象都行：列有 `col`、`chars`，
    格有 `id`、`slot`、`sub`、`char`。没字的格记 `CTX_BLANK`。
    `char_of`：`格 id → 字或 None`，给了就用它取字、不看格的 `char`（算键用 `stable_char_of`）；不给用格的 `char`（给模型看的上下文）。"""
    out: list[tuple[str, str]] = []
    for c in sort_cols(columns, key=lambda c: _get(c, "col")):
        cells = sorted(_get(c, "chars") or [], key=lambda x: (_get(x, "slot"), _get(x, "sub") or ""))
        if any(len(_get(x, "sub") or "") > 1 for x in cells):
            # 有嵌套小注（两字母子列，2026-12-11）：按 utils/jiazhu_order 逐层递归排；没有的列照旧走下面
            from ..utils.jiazhu_order import order_keys
            keys = order_keys((_get(x, "slot"), _get(x, "sub")) for x in cells)
            for x in sorted(cells, key=lambda x: keys[(_get(x, "slot"), _get(x, "sub") or "")]):
                out.append((_get(x, "id"), (char_of(_get(x, "id")) if char_of is not None else _get(x, "char")) or CTX_BLANK))
            continue
        run_a: list = []
        run_b: list = []
        for x in cells:
            item = (_get(x, "id"), (char_of(_get(x, "id")) if char_of is not None else _get(x, "char")) or CTX_BLANK)
            sub = _get(x, "sub")
            if sub == "a":
                run_a.append(item)
            elif sub == "b":
                run_b.append(item)
            else:
                out.extend(run_a); out.extend(run_b); run_a.clear(); run_b.clear()
                out.append(item)
        out.extend(run_a); out.extend(run_b)
    return out


def context(pages, cell_id: str, n: int = CTX_N, char_of=None) -> tuple[str, str] | None:
    """目标格的前文、后文（各至多 `n` 字，按读序，跨页）。找不到这一格返回 None。

    `pages`：按页序给的若干页的列（通常是 前一页、本页、后一页；缺页就不给），每页是 `reading_order` 收的那种列表。
    `cell_id`：格 id 全名（`册:页:列:格`）或去掉册的后半（`页:列:格`）。"""
    seq: list[tuple[str, str]] = []
    for cols in pages:
        seq += reading_order(cols, char_of)
    k = next((j for j, (i, _) in enumerate(seq) if i == cell_id or str(i).split(":", 1)[-1] == cell_id), None)
    if k is None:
        return None
    return "".join(c for _, c in seq[max(0, k - n):k]), "".join(c for _, c in seq[k + 1:k + 1 + n])
