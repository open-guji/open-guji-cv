"""每步一份 `_manifest.jsonl`：一行一个单位键的最新执行记录，追加写、后写覆盖。

字段：key, fingerprint, sha256（数值产物文件）, params_hash, upstream{kind: sha},
code_rev（git HEAD）, ts, elapsed, status（ok | failed | skipped）, error
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class ManifestEntry:
    key: str
    fingerprint: str
    sha256: str | None = None
    params_hash: str | None = None
    upstream: dict[str, str] = field(default_factory=dict)
    code_rev: str | None = None
    ts: float = field(default_factory=time.time)
    elapsed: float = 0.0
    status: str = "ok"
    error: str | None = None
    self_hash: str | None = None
    """本步自身的指纹（版本 + 参数 + 代码 + 册配置，**不含上游**；2026-09-20，
    `engine.self_hash`）。格级复用（`core/reuse.py`）拿它判「这一步自己没变、只是
    上游变了」——只有这种情况才允许把旧记录搬过来。老条目没有这个字段 → 不复用。"""
    invalidated: str | None = None
    """显式失效理由（2026-09-13）。指纹只认「代码 / 参数 / 上游产物」三样，人裁
    不在里面——一条切线裁决落定后该页 Step3 该重跑，却没有任何指纹会变。这里给
    消费者一个入口：置了理由，引擎就把这一页当 stale（`engine.page_status`），
    重跑写回新条目时自然清空。只标不自动跑，与指纹过期同一纪律。"""
    recheck: list[str] | None = None
    """格级失效（2026-09-25）：与 `invalidated` 同时出现时，只有这些格 id 要重算，
    其余格走格级复用（`core/reuse.py`）照搬旧记录。None = 整页失效（老语义）。
    `guji recheck` 写它；整页失效与格级失效相遇时整页优先（见 `Manifest.invalidate`）。"""
    soft: dict[str, str] | None = None
    """跑这一页时软参数的值（`StepSpec.soft_params`，2026-09-25）。不进指纹，
    `status` 拿它与现值比，报「漂移」而不是「过期」。"""
    book: dict | None = None
    """跑这一页时 `StepSpec.book_deps` 各字段的取值（2026-09-28，#174）。指纹里早就
    含这些值，但只存了哈希——`calibrate` 后改了 yaml 的 `period_prior`，`status` 只能
    报「过期」、说不出为什么。记下原值，`status` 就能报「册配置 period_prior 180→204」。
    没有 book_deps 的步、以及此前的老条目都是 None。"""
    cv_version: str | None = None
    """生成这条产物的 cv 版本：最近正式 tag 去掉 `v`；不在 tag 上写 `0.3.1.dev2+g<sha12>`
    （2026-10-23 前是 `0.3.0+N`；`doc/版本号规矩.md` 第五节，GUJI-577）。不进指纹；老条目是 None。"""
    cv_commit: str | None = None
    """生成这条产物时 cv 的完整 commit sha（`code_rev` 只是短 sha）。不进指纹。"""
    cv_override: str | None = None
    """册钉了版本而装的不是它、护栏放行时的理由（`--allow-cv-mismatch --why …`，或 `exp-branch:<分支>`）。
    不进指纹；没过护栏或没钉版本的是 None。"""
    config_overrides: str | None = None
    """本次运行覆盖原文（`guji … --override`，环境变量 `GUJI_BOOK_OVERRIDE`），没覆盖是 None。不进指纹：
    覆盖改了参与指纹的值时，指纹自己会变；这里只为事后说得清这条产物不是按册 yaml 原样跑的。"""
    param_parts: dict[str, str] | None = None
    """跑这一页时参数逐字段的短哈希（`core.engine.param_parts`，2026-10-24）。不进指纹（指纹只认 `params_hash`），
    只给 `stale_reason` 说清「参数变了」是哪几个字段，close-check 1a 据此把共享输入（语料、证人、格位表、字组……）
    被别处更新和本册自己的变动分开报。老条目是 None。"""
    db_rev: str | None = None
    """跑这一页时本机数据目录对应的中心库版本 `<工作区>@<分支>:<rev>`（`core.workspace.central_rev`）。
    不进指纹；字形库、人裁的内容版本靠它追（`glyph_pin` 只钉指纹）。老条目是 None。"""

    contract_version: int | None = None
    """生成这条产物时 pipeline 讲的契约版本（`core/contract.py`，2026-10-27 拆分 M1）。不进指纹；老条目是 None（按 0 算）。"""
    corpus_pin: int | None = None
    """跑这一页时册钉的语料总号（读语料的步才记，`core/corpus_pin.CORPUS_STEPS`；没钉记 0）。不进指纹；
    只给 `stale_reason` 把「语料钉变了」和「代码或版本变了」分开报（SJ v0.1 预检 11-16）。老条目是 None。"""
    corpus: str | None = None
    """跑这一页时进指纹的语料内容串（`corpus_pin.step_pin_token`；没钉记空串）。不进指纹（指纹里已有它本身）；老条目是 None。"""
    manager_version: str | None = None
    page_params: str | None = None
    """跑这一页时本步按页参数的本页值（`core/page_params.page_token`，2026-12-22；本页没命中记空串，本步没登记按页参数记 None）。
    不进指纹（指纹里另有按页键 `pages`）；`stale_reason` 据此分清「改的是别的页」还是「本页的值变了」——产物是旧版 cv 跑的、
    按 `code_ok` 看新鲜的册也能只让点名页过期。老条目是 None（`guji-cv fp-migrate` 在配置没改时补记）。"""
    page_switch: str | None = None
    """跑这一页时页级开关表叠的参数（`core/page_switch.token`，2026-12-17）。不进指纹（指纹里另有按页 token），
    只给 `stale_reason` 报「页级开关变了」、格级复用判 token 变没变。没列的页、老条目是 None。"""
    """调用方 pipeline manager 的版本（环境变量 `GUJI_MANAGER_VERSION`，manager 设）。只供审计：不进指纹、不参与过期判定。"""

    images: dict[str, str] | None = None
    """本步这一页产出的图像类产物的内容摘要 `{种类: 摘要}`（`core/image_sha.py`，2026-12-23）。不进指纹。"""
    upstream_images: dict[str, str] | None = None
    """跑这一页时读到的上游图像摘要 `{种类: 摘要}`。和上游现在记的 `images` 都有值且不同 → 过期；任一边没记按未知、不过期。"""

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


class Manifest:
    def __init__(self, path: Path):
        self.path = path
        self._entries: dict[str, ManifestEntry] | None = None
        self._torn_tail = False       # 文件末尾没有换行（上次写到一半被杀），下一次追加先补一个

    def _load(self) -> dict[str, ManifestEntry]:
        if self._entries is None:
            self._entries = {}
            if self.path.exists():
                with open(self.path, encoding="utf-8") as f:
                    for raw in f:
                        self._torn_tail = not raw.endswith("\n")
                        line = raw.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                        except ValueError:
                            # 追加写时进程被杀（SIGKILL、VM 回收）可能留下半行：丢掉这一条，
                            # 该页当作没记过，重跑时补；不让一行坏数据拦住整册续跑。
                            continue
                        d.setdefault("upstream", {})
                        self._entries[d["key"]] = ManifestEntry(**{
                            k: v for k, v in d.items() if k in ManifestEntry.__dataclass_fields__})
        return self._entries

    def get(self, key: str) -> ManifestEntry | None:
        return self._load().get(key)

    def all(self) -> dict[str, ManifestEntry]:
        return dict(self._load())

    def put(self, entry: ManifestEntry) -> None:
        self._load()[entry.key] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(("\n" if self._torn_tail else "") + entry.to_json() + "\n")
        self._torn_tail = False

    def invalidate(self, key: str, reason: str, cells: list[str] | None = None) -> bool:
        """把 `key` 的最新条目标成显式失效（追加一条带 `invalidated` 的副本）。
        没有条目（从没跑过）返回 False——没产物就没什么可失效的。

        `cells` 给了 = 只失效这些格（`recheck`），重跑时其余格复用；已有格级失效时并集。
        整页失效（`cells=None`）压过格级失效；已经整页失效了再来格级，不降级。"""
        cur = self.get(key)
        if cur is None:
            return False
        if cur.invalidated:
            if cur.recheck is None:
                return True                       # 已整页失效
            if cells is not None and set(cells) <= set(cur.recheck):
                return True
        prev = set(cur.recheck or []) if cur.invalidated else set()
        recheck = None if cells is None else sorted(set(cells) | prev)
        why = reason if not cur.invalidated else f"{cur.invalidated}; {reason}"
        new = ManifestEntry(**{**asdict(cur), "invalidated": why, "recheck": recheck,
                               "ts": time.time()})
        self.put(new)
        return True

    def compact(self) -> None:
        """重写文件，只留每个 key 的最后一条。"""
        entries = self._load()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".jsonl.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for e in entries.values():
                f.write(e.to_json() + "\n")
        tmp.replace(self.path)
        self._torn_tail = False
