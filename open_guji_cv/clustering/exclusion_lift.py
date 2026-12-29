# -*- coding: utf-8 -*-
"""排除失效名单（2026-12-28 GM3，CV0 2049 六条定）：名单里的格，书文／裁定另有依据时，Step7 不按名单排除。

**为什么要有**：用户答「认不出」（写成 `figure`、进排除名单 `reason=figure`）而书文现字是真字、或这一格更晚有字人裁、或非字票不是本人，
这一格不能被换成 □。manager 的导出路径（`feedback/figures.py:figure_cells`）已护住，但重放（本模块接的 Step7
`_exclusion_off`）与换包（读 Step7 产物的 `report/slots`）读名单不经 manager，没护——真字会被抹成 □。

**怎么接**（cv 不连库、不引用 manager 代码，只读一份文件）：

- manager 开跑前用 `figure_cells` 现算，写进本次工作区 `config/exclusion_lift.json`（与 `crop_exclusions.jsonl` 同目录，不是每晚文件）：

      {"schema": 1, "made_at": "2026-12-28T15:40:00Z", "exclusions_sha256": "<crop_exclusions.jsonl 字节的 sha256>",
       "cells": [{"id": "vol05:148:2:14", "u": 123456, "why": "text_char"}, …]}

- **按册＋u 对**：cv 用字格身份账查本页现行切分的 {格号: u}，`u` 对上才放开；账里没有这一遍的切分状态（备选切法试算、定字后换过列）时，
  从同一次切分的别的状态按格的位置对过来（`steps/seed_admit_lift.py`）。对不上（没有 u、账里没这页、u 不在本页）**不猜格号**：
  名单这个格号在现行切分里还有格 → 本页停下（照旧排除会把真字抹成 □）；现行切分里没有这个格号 → 排除行挡不到任何格，记日志跳过。
  u 找到了但现在在别的格号上、而名单那个格号仍有格（拆格、并格，三国志07:163:1:3）→ 同样算对不上，本页停下。
- **读不到、坏了、过旧就停**（`ExclusionLiftError`）：本页有人裁排除行时，文件缺、读不了、`exclusions_sha256` 与现名单不符（名单后来变了）、
  `made_at` 比 `MAX_AGE_H` 小时更早，都报错停下——不放开会抹字，放开又会让插图、印章落成字，所以不猜。
  本页没有人裁排除行时不读也不要文件（其余页、其余书不受影响）。
- **只有含失效格的页指纹变**（`page_token`，只写 char_decide 一步、只写有失效格的页的键；没有就不写，指纹逐位不变）。
- 放开的格照常走放行闸，不直接落字；更晚有字人裁的按人裁（那是 Step7 自己的人裁通道，本模块不碰）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

LIFT_SCHEMA = 1
LIFT_REL = "exclusion_lift.json"        # 与排除名单同目录
MAX_AGE_H = 12.0                        # 比这更早算过旧；manager 每次重放／换包开跑时现算，不是每晚文件


class ExclusionLiftError(RuntimeError):
    """排除失效名单缺、坏或过旧：停下，不放开也不猜。"""


#: 现算入口：manager 插件加载时注册（`register_provider`），cv 不引用 manager 代码。名单缺、过旧、名单已变时调它重算一次再读；
#: 没注册（没装 manager）或重算后仍读不了，照旧报错停下。参数是排除名单路径，要把新名单写到 `lift_path(excl_path)`。
PROVIDER = None


def register_provider(fn) -> None:
    global PROVIDER
    PROVIDER = fn


def lift_path(excl_path: str | Path) -> Path:
    return Path(excl_path).with_name(LIFT_REL)


def file_sha(path: str | Path) -> str:
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def _page_of_id(iid: str) -> int | None:
    parts = str(iid).removeprefix("v2:").split(":")
    try:
        return int(parts[1]) if len(parts) >= 3 else None
    except ValueError:
        return None


def _col_of_id(iid: str) -> int | None:
    parts = str(iid).removeprefix("v2:").split(":")
    try:
        return int(parts[2]) if len(parts) >= 4 else None
    except ValueError:
        return None


def read_lift(excl_path: str | Path, now: datetime | None = None) -> dict | None:
    """读排除失效名单并核新旧。文件不存在 → None；坏了、过旧、名单已变 → `ExclusionLiftError`。"""
    p = lift_path(excl_path)
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        assert isinstance(d, dict) and d.get("schema") == LIFT_SCHEMA and isinstance(d.get("cells"), list)
        made = datetime.fromisoformat(str(d["made_at"]).replace("Z", "+00:00"))
        for c in d["cells"]:
            assert isinstance(c, dict) and isinstance(c.get("id"), str)
    except Exception as e:  # noqa: BLE001
        raise ExclusionLiftError(f"排除失效名单 {p} 读不了或格式不对：{e!r}。请先用 manager 重新生成") from e
    if made.tzinfo is None:
        made = made.replace(tzinfo=timezone.utc)
    age_h = ((now or datetime.now(timezone.utc)) - made).total_seconds() / 3600
    if age_h > MAX_AGE_H or age_h < -1:
        raise ExclusionLiftError(f"排除失效名单 {p} 是 {d['made_at']} 生成的（{age_h:.1f} 小时前），超过 {MAX_AGE_H:g} 小时。请先用 manager 重新生成")
    if str(d.get("exclusions_sha256") or "") != file_sha(excl_path):
        raise ExclusionLiftError(f"排除失效名单 {p} 生成之后排除名单变过（摘要对不上）。请先用 manager 重新生成")
    return d


#: 重放真按这些来源的行排除（seed_admit `exclusion_origins` 缺省 human,gate,pipeline，加规则行）：失效名单不按来源挑，全覆盖（总管 12-28，三国志 pipeline 365 格版心）。
LIFT_ORIGINS = ("human", "rule", "gate", "pipeline")


def page_needs_lift(records: dict[str, dict], page: int) -> bool:
    """本页有人裁／规则／gate／pipeline 来源的排除行（`LIFT_ORIGINS`，重放真按这些排除）：这样的页才要求有新鲜的失效名单。"""
    from .exclusions import _page_of
    return any(str(v.get("origin") or "") in LIFT_ORIGINS and _page_of(k) == page for k, v in records.items())


def lifted_on_page(book_id: str, page: int, excl_path: str | Path, records: dict[str, dict],
                   umap: dict[str, int] | None, cur_ids: set[str] | None = None,
                   unknown: list | None = None, alt_cols: frozenset[int] = frozenset(),
                   unadoptable: set[int] | None = None) -> tuple[frozenset[str], list[str]]:
    """本页要放开的格号 → (放开的 id, 跳过的 id)。

    `umap`＝本页现行切分的 {格号: u}（字格身份账）；按 u 对：名单项的 u 在本页现行格里找到才放开，且那格得是名单里真有排除行的格
    （或名单行的格号本身）。本页没有人裁排除行 → 空，不读文件。
    册号按数值认（`core.exclusion_lift_token.own_id`）；册号认不出（不是数字、又不是本册）而页号对得上的项追加进 ``unknown``，由调用方记日志。
    ``alt_cols``＝本遍换成备选切法的列：那些列的格号整体平移过，名单行的格号（主切法编号）指的不是原来那格。
    放开的字 u 落在同列别的号上时，原号也一并放开（这行说的是那个字，不该挡到平移来的别的格）；主切法列照旧停页。
    ``unadoptable``＝本遍是备选切法的试算（`seed_admit._run_page_alt`）：备选列里对不上 u 的格不停页，列号记进这个集合，
    调用方那一列不得换用备选（换不换都由主切法那遍把关；主切法列、没给这个集合时照旧停页）。
    `cur_ids`＝现行切分里的全部格号：对不上 u 而格号不在其中的项跳过（列进第二个返回值），不停本页；不给就一律停。"""
    if not page_needs_lift(records, page):
        return frozenset(), []
    try:
        d = read_lift(excl_path)
        if d is None:
            raise ExclusionLiftError("missing")
    except ExclusionLiftError:
        if PROVIDER is None:
            d = read_lift(excl_path)
        else:
            PROVIDER(excl_path)                 # 开跑时现算（缺、过旧、名单变了都重算一次）
            d = read_lift(excl_path)
    if d is None:
        raise ExclusionLiftError(f"{book_id} 第 {page} 页有人裁排除行，但 {lift_path(excl_path)} 不存在。请先用 manager 现算排除失效名单再跑")
    from ..core.exclusion_lift_token import own_id, vol_key
    inv: dict[int, list[str]] = {}
    for k, u in (umap or {}).items():
        if isinstance(u, int) and not isinstance(u, bool):
            inv.setdefault(u, []).append(k)
    ok: set[str] = set()
    bad: list[str] = []
    gone: list[str] = []
    moved: list[tuple[str, str]] = []
    for c in d["cells"]:
        if _page_of_id(c["id"]) != page:
            continue
        iid = own_id(c["id"], book_id)
        if iid is None:
            vol = str(c["id"]).removeprefix("v2:").split(":")[0]
            if unknown is not None and not vol_key(vol).isdigit():
                unknown.append(c["id"])
            continue
        u = c.get("u")
        keys = inv.get(u) if isinstance(u, int) and not isinstance(u, bool) else None
        if keys and len(keys) == 1:
            ok.add(keys[0])
            if keys[0] != iid and (cur_ids is None or iid in cur_ids):
                moved.append((iid, keys[0]))
        elif cur_ids is not None and iid not in cur_ids:
            gone.append(iid)             # 现行切分没有这个格号（三国志07:20:1:2，该列无格）：排除行挡不到任何格，不停本页
        else:
            if unadoptable is not None and _col_of_id(iid) in alt_cols:
                unadoptable.add(_col_of_id(iid))
            else:
                bad.append(iid)          # 没 u、账里没这页、u 不在本页或对到多格：不猜格号
    for iid, key in moved:               # u 挪到了别的格号，原格号还有格：排除行仍挡着原格，而它自己没被放开 → 不静默抹掉
        if iid in ok:
            continue
        col = _col_of_id(iid)
        if col is not None and col in alt_cols and _col_of_id(key) == col:   # 备选切法同列平移（后汉书18 p119 版心列，CV0 12-29）
            ok.add(iid)
            continue
        if unadoptable is not None and col in alt_cols:
            unadoptable.add(col)
            continue
        bad.append(f"{iid}→u 现在在 {key}")
    if bad:                              # 书文是真字的排除格对不上 u：照旧排除就会抹成 □，所以本页停下，不静默（总管 12-28，全唐文 012／001）
        raise ExclusionLiftError(f"{book_id} 第 {page} 页排除失效名单里 {len(bad)} 格对不上 u（没 u、u 不在本页账里或对到多格）：{bad[:6]}。"
                                 "这些格书文现为真字，照旧排除会被抹成 □；请书线核格号／补 u 后再跑")
    return frozenset(ok), gone


def page_token(step_id: str, book_id: str, page: int, excl_path: str | Path | None) -> str | None:
    """进指纹的键（实现在 `core/exclusion_lift_token.py`，引擎在低层不能 import 本模块）。"""
    from ..core.exclusion_lift_token import page_token as _pt
    return _pt(step_id, book_id, page, excl_path, LIFT_REL)
