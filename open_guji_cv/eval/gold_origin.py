"""金标记录的「写入者」判定：模型批次写的 / 真人 / 来源不明（CV4，12-22，CV0 10:45Z 定）。

背景：有些模型（AI 看图、脚本）写的裁定在中心库里标成了 level=human，dataset 金标沿用了这个标。bench 里要把这类格单列，
**原数据不改**，只在读口上分开。所有 bench（decide 的 small／large／dyn、decide-groups、bench3b、CV3 的 read 类）共用本函数，不各写各的。

名单只读一处：open-guji-dataset 的 `human-review/model-batches/v1/batches.tsv`（GM2 写）。
列名认 `批次`／`batch`；档列认 `来源档`／`档`：值含「模型」或等于 model＝**模型**；值含「待查」（提交人像模型、书线还没确认）＝**待查**，**不能当真人**，
单独成 `pending`（GM2 把「待查」改成「模型」后自动归入模型，不用改代码）；值含「payload 明写 human」或「未证实」（载荷自称人裁、confirmed_by=auto，没有模型证据也没有
真人证据，GM2 12-22 11:19Z）＝**自称人裁、未证实**；值含「无 payload 证据」。这两档都**并进 `unknown`（不明）**（协调者 11:24Z：与 CV0、CV3 的四档一致，不另立第五档），
**不并进真人**；明细里用 `classify_ex` 的 sub 再分开数（claimed／no_payload／no_field）。没有档列时全部当模型；其它值忽略。
`ws`／`书` 列当前不用（批次名全局唯一）。
例外不进名单（即使名单里写了也不当模型）：anon:sheldon、H-vol01-user-1020、SJ-3a-1130、SJ-unrec-1130。

判定看记录里四个字段（顶层、`input`、`expected`、`provenance` 里找）：`batch`、`source_events`、`event`、`central_event`。
事件号形如 `evt_<批次>_<序号>`，按批次名比；其它形式的事件号只当「有来源字段」。
返回五类之一：
- `model`：任一字段指向名单里「模型」档的批次（例外除外）；
- `pending`：不是 model，但有字段指向「待查」档批次；
- `human`：有来源字段，且都不指向名单批次；
- `unknown`：四个字段都没有（老记录，来源不明），或命中「自称人裁、未证实」「无 payload 证据」档批次（sub 分别记 no_field／claimed／no_payload）——**单独计数，不能并进 human**；
- `unresolved`：名单没读到（文件缺／读不出）——整个函数「未区分」，必须在报告里写明，**不能悄悄当成 0 个模型写的**。

报告口径（CV0 12-22 11:08Z）出三个数：「全部」、「去掉模型」（去掉 model）、「去掉模型＋待查」（去掉 model 和 pending）；unknown（含自称人裁未证实）不去掉也不并进真人，单列个数；
unknown 和 unresolved 仍在内、另列个数。只认「模型」会少算（待查含 claude-newchar-review 约 2,978 条），结论里要写明用的是哪个数。
"""
from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path

BATCHES_REL = "human-review/model-batches/v1/batches.tsv"
#: 例外：按规矩算人裁（CV0 12-22）。即使批次名单里有也不当模型。
EXEMPT = frozenset({"anon:sheldon", "H-vol01-user-1020", "SJ-3a-1130", "SJ-unrec-1130"})
FIELDS = ("batch", "source_events", "event", "central_event")
_SCOPES = ("", "input", "expected", "provenance")
_EVT = re.compile(r"^evt_(.+)_\d+$")
MODEL, PENDING, HUMAN, UNKNOWN, UNRESOLVED = "model", "pending", "human", "unknown", "unresolved"
LABELS = (MODEL, PENDING, HUMAN, UNKNOWN, UNRESOLVED)          # 四档＋未区分
SUBS = ("claimed", "no_payload", "no_field")                  # unknown 的明细


class ModelBatches:
    """模型批次名单。`error` 非空＝没读到（所有判定返回 unresolved）。"""

    def __init__(self, names=(), path: str | None = None, error: str | None = None, sha: str | None = None, pending=(), claimed=(), nopayload=()):
        self.names = frozenset(n for n in names if n and n not in EXEMPT)
        self.pending = frozenset(n for n in pending if n and n not in EXEMPT and n not in self.names)
        _seen = self.names | self.pending
        self.claimed = frozenset(n for n in claimed if n and n not in EXEMPT and n not in _seen)
        self.nopayload = frozenset(n for n in nopayload if n and n not in EXEMPT and n not in (_seen | self.claimed))
        self.path, self.error, self.sha = path, error, sha

    @property
    def ok(self) -> bool:
        return self.error is None

    def info(self) -> dict:
        """写进结果 env／extra 的一小块：名单文件、sha、批次数、错误。"""
        return {"path": self.path, "sha": self.sha, "batches": len(self.names), "pending_batches": len(self.pending), "claimed_batches": len(self.claimed), "nopayload_batches": len(self.nopayload), "error": self.error}

    @classmethod
    def load(cls, path: str | Path | None = None, dataset_root: str | Path | None = None) -> "ModelBatches":
        """`path`＝batches.tsv 文件；缺省取 `<dataset_root>/human-review/model-batches/v1/batches.tsv`。读不到不抛，记 error。"""
        p = Path(path) if path else (Path(dataset_root) / BATCHES_REL if dataset_root else None)
        if p is None:
            return cls(error="没给名单路径也没给 dataset 根")
        try:
            raw = p.read_bytes()
        except OSError as e:
            return cls(path=str(p), error=f"名单读不到：{e.__class__.__name__}：{p}")
        try:
            rows = list(csv.DictReader(raw.decode("utf-8").splitlines(), delimiter="\t"))
        except Exception as e:  # noqa: BLE001
            return cls(path=str(p), error=f"名单读不出：{e}")
        if not rows or not any(k in rows[0] for k in ("批次", "batch")):
            return cls(path=str(p), error="名单没有 批次／batch 列（或是空的）")
        names, pend, claim, nopay = [], [], [], []
        for r in rows:
            b = (r.get("批次") or r.get("batch") or "").strip()
            tier = r.get("来源档") if "来源档" in r else r.get("档")
            if not b:
                continue
            if tier is None or "模型" in tier or tier.strip().lower() == "model":
                names.append(b)
            elif "待查" in tier:
                pend.append(b)
            elif "payload 明写 human" in tier or "未证实" in tier:
                claim.append(b)
            elif "无 payload 证据" in tier:
                nopay.append(b)
        return cls(names, path=str(p), sha=hashlib.sha256(raw).hexdigest()[:12], pending=pend, claimed=claim, nopayload=nopay)

    @classmethod
    def from_gold_path(cls, items_path: str | Path) -> "ModelBatches":
        """从金标文件往上找含 `human-review/` 的 dataset 根。找不到 → error（未区分）。"""
        p = Path(items_path).resolve()
        for d in [p, *p.parents]:
            if (d / BATCHES_REL).is_file():
                return cls.load(dataset_root=d)
            if (d / "human-review").is_dir():
                return cls.load(dataset_root=d)
        # 执行机的测试集缓存是稀疏克隆，只检出了金标分片（bench 取的 rels）：名单目录没在里面。
        # 找到 git 根就把名单目录补检出（只加一个小目录；12-22 #30589 脉经1 全部「未区分」的根因）
        for d in [p, *p.parents]:
            if (d / ".git").exists() and (d / "decide-bench").is_dir():
                import subprocess
                try:
                    subprocess.run(["git", "-C", str(d), "sparse-checkout", "add", BATCHES_REL.rsplit("/", 2)[0]],
                                   check=True, capture_output=True, timeout=300)
                except Exception:                                          # noqa: BLE001 —— 补不了就照旧报「找不到」
                    break
                if (d / BATCHES_REL).is_file():
                    return cls.load(dataset_root=d)
                break
        return cls(error=f"从 {items_path} 往上没找到 dataset 根（含 human-review/）")


def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from _strings(x)
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        yield str(v)


def source_values(rec: dict) -> list[str]:
    """记录里四个来源字段的全部字符串值（顶层、input、expected、provenance 各找一遍）。"""
    out: list[str] = []
    for sc in _SCOPES:
        d = rec if not sc else rec.get(sc)
        if not isinstance(d, dict):
            continue
        for f in FIELDS:
            if f in d and d[f] not in (None, "", [], {}):
                out.extend(s for s in _strings(d[f]) if s)
    return out


def classify_ex(rec: dict, mb: ModelBatches) -> tuple[str, str | None]:
    """金标记录 → (标签 model／pending／human／unknown／unresolved, 明细)。明细只有 unknown 有：claimed＝自称人裁未证实、no_payload＝无 payload 证据、no_field＝四字段都没有。"""
    if not mb.ok:
        return UNRESOLVED, None
    vals = source_values(rec)
    if not vals:
        return UNKNOWN, "no_field"
    pend = claim = nopay = False
    for v in vals:
        m = _EVT.match(v)
        for name in ((m.group(1),) if m else ()) + (v,):
            if name in mb.names:
                return MODEL, None
            pend |= name in mb.pending
            claim |= name in mb.claimed
            nopay |= name in mb.nopayload
    if pend:
        return PENDING, None
    if claim:
        return UNKNOWN, "claimed"
    if nopay:
        return UNKNOWN, "no_payload"
    return HUMAN, None


def classify(rec: dict, mb: ModelBatches) -> str:
    """金标记录 → model／pending／human／unknown／unresolved（四档＋未区分）。"""
    return classify_ex(rec, mb)[0]


def tally(labels) -> dict:
    """标签序列 → {"all":n, "model":…, "pending":…, "human":…, "unknown":…, "unresolved":…, "without_model": all-model, "without_model_pending": all-model-pending}。数值键，可进 metrics。"""
    c = {k: 0 for k in LABELS}
    n = 0
    for x in labels:
        c[x] = c.get(x, 0) + 1
        n += 1
    return {"all": n, **c, "without_model": n - c[MODEL], "without_model_pending": n - c[MODEL] - c[PENDING]}
