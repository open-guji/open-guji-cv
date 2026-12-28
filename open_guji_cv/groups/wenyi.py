"""按文意判的字组（Sheldon 2026-11-30）：读 `config/near_groups/wenyi.json`。

这些组刻形分不开、人看图也判不了，不进人工看图页，改由大模型按文意判（CV3 统一负责），拿不准的才交人。
manager 出人工页（`review_pages/layering.py`）等下游读这里，不再各写一份字表。

    from open_guji_cv.groups import wenyi
    wenyi.groups()        # {"jys": ("己","已","巳"), "ry": ("日","曰"), "wm": ("未","末")}
    wenyi.chars()         # frozenset("己已巳日曰未末")
    wenyi.is_wenyi("曰")  # True
    wenyi.uncertain("jys")   # "llm_majority"：拿不准也不出人工页，多数票定、低置信
    wenyi.no_human_groups()  # frozenset({"jys"})

2026-12-04 起本表也是「混用字组登记表」（sheldon 定混用字组规则 v2）：每组带 `wenyi_kind`（mixed／partial，只有 mixed 进放行 A 档；不叫 kind，免得和 registry.json 的 kind 混）、
`layer`（global／series／book／vol）、`human_page`（是否出人工看图页，与 wenyi_kind 独立），顶层 `overrides` 低层盖高层。
本表与 `handling.json` 互不覆盖：层级与覆盖只盖本表的键，不改 handling（methods／context／aspect／action）。
上面这几个旧读口**只出 layer=global 的组**；书级、系列级组（如文渊阁戍戌 wushu）要按书取。

    wenyi.entries()          # 全部组条目（含书级、未套覆盖）
    wenyi.overrides()        # 覆盖条目

本模块与 `wenyi.json` 不在任何 Step 的 `code_deps` 里，改动不让产物过期。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..cv_root import cv_root


def _path() -> Path:
    return cv_root() / "config" / "near_groups" / "wenyi.json"


KINDS = ("mixed", "partial")
LAYERS = ("global", "series", "book", "vol")
UNCERTAIN = ("human", "llm_majority")
#: 每个层级除 `chars`/`wenyi_kind`/`layer`/`human_page` 外必须写的定位键
_LAYER_KEYS = {"global": (), "series": ("series",), "book": ("book",), "vol": ("book", "vol")}
_GROUP_KEYS = {"chars", "wenyi_kind", "layer", "human_page", "uncertain", "why", "series", "book", "vol", "parent"}
_OVERRIDE_KEYS = {"group", "series", "book", "vol", "wenyi_kind", "human_page", "uncertain", "drop", "note"}


def _check(d: dict, path: str) -> dict:
    """校验 wenyi/2（12-04）；旧 wenyi/1（只有 chars/why/uncertain）按 global mixed、human_page false 读。"""
    groups = d.get("groups") or {}
    v1 = d.get("format", "wenyi/1") == "wenyi/1"
    out = {}
    for g, v in groups.items():
        v = dict(v)
        if v1:
            v.setdefault("wenyi_kind", "mixed"), v.setdefault("layer", "global"), v.setdefault("human_page", False)
        bad = set(v) - _GROUP_KEYS
        if bad:
            raise ValueError(f"{path} 组 {g} 多了不认识的键 {sorted(bad)}")
        if v.get("wenyi_kind") not in KINDS:
            raise ValueError(f"{path} 组 {g} 的 wenyi_kind={v.get('wenyi_kind')!r}，只认 {KINDS}")
        if v.get("layer") not in LAYERS:
            raise ValueError(f"{path} 组 {g} 的 layer={v.get('layer')!r}，只认 {LAYERS}")
        for k in _LAYER_KEYS[v["layer"]]:
            if not v.get(k):
                raise ValueError(f"{path} 组 {g} 的 layer={v['layer']} 要写 {k}")
        if not isinstance(v.get("human_page"), bool):
            raise ValueError(f"{path} 组 {g} 要写 human_page（true／false）")
        v.setdefault("uncertain", "human")
        if v["uncertain"] not in UNCERTAIN:
            raise ValueError(f"wenyi.json 组 {g} 的 uncertain={v['uncertain']!r}，只认 {UNCERTAIN}")
        if len(v.get("chars") or ()) < 2:
            raise ValueError(f"{path} 组 {g} 至少两个字")
        out[g] = v
    ovs = list(d.get("overrides") or ())
    for i, o in enumerate(ovs):
        bad = set(o) - _OVERRIDE_KEYS
        if bad or o.get("group") not in out:
            raise ValueError(f"{path} overrides[{i}] 不对：多 {sorted(bad)} 或组 {o.get('group')!r} 没登记")
        if not any(o.get(k) for k in ("series", "book")):
            raise ValueError(f"{path} overrides[{i}] 要写 series 或 book（global 层直接改组本身）")
        if "wenyi_kind" in o and o["wenyi_kind"] not in KINDS:
            raise ValueError(f"{path} overrides[{i}] 的 wenyi_kind={o['wenyi_kind']!r}，只认 {KINDS}")
        if "uncertain" in o and o["uncertain"] not in UNCERTAIN:
            raise ValueError(f"{path} overrides[{i}] 的 uncertain={o['uncertain']!r}，只认 {UNCERTAIN}")
        if "human_page" in o and not isinstance(o["human_page"], bool):
            raise ValueError(f"{path} overrides[{i}] 的 human_page 要是 true／false")
    return {"groups": out, "overrides": ovs}


@lru_cache(maxsize=4)
def _doc(path: str) -> dict:
    return _check(json.loads(Path(path).read_text(encoding="utf-8")), path)


def entries(path: str | Path | None = None) -> dict[str, dict]:
    """登记表全部组（含书级、系列级；未套覆盖），组 id → 条目副本。按书取用见 `wenyi_groups_for`（第 3 步）。"""
    return {g: dict(v) for g, v in _doc(str(path or _path()))["groups"].items()}


def overrides(path: str | Path | None = None) -> list[dict]:
    """登记表的覆盖条目（低层盖高层），原样副本。"""
    return [dict(o) for o in _doc(str(path or _path()))["overrides"]]


def _global(path) -> dict[str, dict]:
    return {g: v for g, v in _doc(str(path or _path()))["groups"].items() if v["layer"] == "global"}


def groups(path: str | Path | None = None) -> dict[str, tuple[str, ...]]:
    """组 id → 成员字。**只出 layer=global 的组**（12-04 起；书级、系列级组要按书取，免得旧调用方当全书生效）。"""
    return {g: tuple(v["chars"]) for g, v in _global(path).items()}


def chars(path: str | Path | None = None) -> frozenset[str]:
    """所有按文意判的字（只算 layer=global 的组）。"""
    return frozenset(c for cs in groups(path).values() for c in cs)


def is_wenyi(ch: str, path: str | Path | None = None) -> bool:
    return ch in chars(path)


def uncertain(group: str, path: str | Path | None = None) -> str:
    """LLM 拿不准的格去哪：human＝出人工页；llm_majority＝不出人工页，多数票定、低置信、不进金标评测。（组本身的值，未套覆盖）"""
    return _doc(str(path or _path()))["groups"][group]["uncertain"]


def no_human_groups(path: str | Path | None = None) -> frozenset[str]:
    """拿不准也一律不出人工页的组（Sheldon 11-30：己已巳；只算 layer=global）。"""
    return frozenset(g for g, v in _global(path).items() if v["uncertain"] == "llm_majority")


_LAYER_RANK = {"global": 0, "series": 1, "book": 2, "vol": 3}


def _hit(e: dict, book: str | None, series: str | None, vol) -> bool:
    """条目（组或覆盖）的定位键是否都对上这本书／这个系列／这一册；没写的键不限。"""
    if e.get("series") and e["series"] != series:
        return False
    if e.get("book") and e["book"] != book:
        return False
    if e.get("vol") is not None and (vol is None or str(e["vol"]) != str(vol)):
        return False
    return True


def wenyi_groups_for(book: str | None = None, series: str | None = None, vol=None,
                     path: str | Path | None = None) -> dict[str, dict]:
    """按书取用的混用字组登记（12-04，混用字组 v2 第 3 步）：组 id → 套完覆盖后的条目副本
    （键：chars、wenyi_kind、human_page、uncertain、layer 等）。

    - 组本身按层级取：global 都要；series 要 `series` 对上；book 要 `book` 对上；vol 要 `book`、`vol` 都对上。
    - 再按 series → book → vol 的次序套 `overrides`（低层盖高层，同层按表里先后），`drop: true` 整条撤销。
    - `series` 由调用方从书配置读（`series: wenyuange`），本模块不认书名到系列的对应。
    - 只管本表的键，不改 `handling.json`（methods／context／aspect／action），也不改字组流程（FLOW_GROUPS）。

    书名、系列都不给＝只有 global 组（与旧读口 `groups()` 同一批）。"""
    d = _doc(str(path or _path()))
    out = {g: dict(v) for g, v in d["groups"].items() if _hit(v, book, series, vol)}
    ovs = [o for o in d["overrides"] if _hit(o, book, series, vol)]
    rank = lambda o: 3 if o.get("vol") is not None else 2 if o.get("book") else 1   # noqa: E731
    for o in sorted(ovs, key=rank):                      # sorted 稳定：同层保持表里先后
        g = o["group"]
        if g not in out:
            continue
        if o.get("drop"):
            del out[g]
            continue
        for k in ("wenyi_kind", "human_page", "uncertain"):
            if k in o:
                out[g][k] = o[k]
    return out


def mixed_pairs_for(book: str | None = None, series: str | None = None, vol=None,
                    path: str | Path | None = None) -> frozenset[tuple[str, str]]:
    """这本书的放行 A 档字对：`wenyi_groups_for` 里 wenyi_kind=mixed 的组，组内两两成对（无序对，两端按码位排好）。"""
    out = set()
    for v in wenyi_groups_for(book, series, vol, path).values():
        if v["wenyi_kind"] != "mixed":
            continue
        cs = sorted(set(v["chars"]))
        out |= {(a, b) for i, a in enumerate(cs) for b in cs[i + 1:]}
    return frozenset(out)


def active_mixed_groups(book: str | None = None, series: str | None = None, vol=None,
                        path: str | Path | None = None, *,
                        include_partial: bool = False) -> dict[str, frozenset[str]]:
    """Return active mixed-group character sets for a book/series/vol after overrides.

    Reads `wenyi_groups_for(book, series, vol, path)`. By default only includes groups whose
    effective `wenyi_kind == "mixed"` (e.g. jys, ry, qg, wushu, p:天夭, plus any book/series
    mixed groups once active in `wenyi.json`); pass `include_partial=True` to also include
    `partial` groups (e.g. wm 未/末, or ry 日/曰 under 全唐文 override).
    """
    return {
        g: frozenset(v["chars"])
        for g, v in wenyi_groups_for(book, series, vol, path).items()
        if include_partial or v["wenyi_kind"] == "mixed"
    }


def no_page_chars_for(book: str | None = None, series: str | None = None, vol=None,
                      path: str | Path | None = None) -> frozenset[str]:
    """这本书不出人工看图页的字（`human_page` 为 false 的组的成员）。"""
    return frozenset(c for v in wenyi_groups_for(book, series, vol, path).values() if not v["human_page"] for c in v["chars"])
