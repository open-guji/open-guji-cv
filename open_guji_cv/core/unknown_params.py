"""配置里写了 cv 不认的参数键 → 停跑并列出（GM，来信 #173／#211，2026-12-29）。

以前 `STEPS[sid].spec.params(**kv)` 把模型里没有的键静默丢掉：改了名、删了没登记、手误的开关都悄悄失效
（@26 组配置在 cv55 下 13 个键没人认）。现在 `resolve_params` 逐层查，有一个不认的就抛 `UnknownParamError`。

认得的键＝参数模型字段 ∪ 退役表（`retired_params.RETIRED`、各步自己的 `_RETIRED`、别名）∪ 旧写法会搬过去的字段。
退役键的取值校验仍由各自原处做（值不同报错、值同丢掉），这里只管“认不认得”。写 `null` 的不算。
应急放行：环境变量 `GUJI_UNKNOWN_PARAMS=warn` 只打提示不停。"""
from __future__ import annotations

import logging
import os
import sys

_log = logging.getLogger(__name__)

#: 各步自己吞掉的旧键（`model_validator(mode="before")` 里处理、没登进公共退役表的）
_ALIASES: dict[str, tuple[str, ...]] = {
    "seal_detect": ("big_seal", "big_seal_min_score", "big_seal_min_cover", "big_seal_top", "big_seal_width"),
    "glyph_match": ("shape_pair_rerank",),
}

#: 别处读的书配置键（cv 不读、照原样放过）：guji-manager `book_pairs.KEYS`
_EXTERNAL: dict[str, tuple[str, ...]] = {
    "char_decide": ("pure_meaning_pairs", "ref_carved_pairs", "in_name_ok_words"),
}

#: 早删掉的键，各书写的值不一、登不进公共退役表（那张表要一个固定值）：只提示、不停。
#: 全唐文册 yaml 还写着这三个，`group_flow_ref_alias` 交单 params 也常带。
_DEAD: dict[str, tuple[str, ...]] = {
    "char_decide": ("group_flow_ref_alias", "ji_yi_si_review", "ji_yi_si_ctx_rule"),
}

_WARNED: set[str] = set()


def _warn_once(msg: str) -> None:
    if msg not in _WARNED:
        _WARNED.add(msg)
        _log.warning(msg)


class UnknownParamError(ValueError):
    """配置里有 cv 不认的参数键。消息直接给人看。"""


def accepted(sid: str) -> set[str]:
    """这一步认得的键。"""
    from .pipeline import FIELD_COPIES, LEGACY_PARAM_COPIES
    from .retired_params import RETIRED
    from .step import STEPS

    def fields(s: str) -> set[str]:
        step = STEPS.get(s)
        return set(step.spec.params.model_fields) if step and step.spec.params else set()

    out = fields(sid) | set(_ALIASES.get(sid, ())) | set(_EXTERNAL.get(sid, ())) | set(_DEAD.get(sid, ()))
    out |= {k.split(".", 1)[1] for k in RETIRED if k.startswith(sid + ".")}
    step = STEPS.get(sid)
    if step and step.spec.params:        # 参数类所在模块自己的退役表（char_decide、row_segment）；不 import steps，免得 core 反向依赖
        out |= set(getattr(sys.modules.get(step.spec.params.__module__), "_RETIRED", ()))
    for new in LEGACY_PARAM_COPIES.get(sid, ()):        # 旧 `column_gate:` 的字段复制到新步
        out |= fields(new) | accepted(new)
    out |= {f for old, f in FIELD_COPIES if old == sid}
    return out


def unknown_keys(layers: list[tuple[str, dict]]) -> list[tuple[str, str, str]]:
    """`[(层名, {步: {字段: 值}})]` → `[(层名, 步, 键)]`。没注册的 Step 不管（原行为：不生效）。"""
    from .pipeline import rehome_params
    from .step import STEPS
    cache: dict[str, set[str]] = {}
    out: list[tuple[str, str, str]] = []
    for name, layer in layers:
        for sid, kv in rehome_params(layer or {}).items():
            if sid not in STEPS or not isinstance(kv, dict):
                continue
            ok = cache.get(sid)
            if ok is None:
                ok = cache[sid] = accepted(sid)
            out += [(name, sid, k) for k, v in kv.items() if v is not None and k not in ok]
    return out


def check(layers: list[tuple[str, dict]], book_id: str = "") -> None:
    """有不认的键就抛 `UnknownParamError`（`GUJI_UNKNOWN_PARAMS=warn` 时只提示一次）。死键只提示。"""
    from .pipeline import rehome_params
    for name, layer in layers:
        for sid, kv in rehome_params(layer or {}).items():
            for k in _DEAD.get(sid, ()):
                if isinstance(kv, dict) and kv.get(k) is not None:
                    _warn_once(f"册 {book_id}：{sid}.{k}（{name}）早已删掉、不生效，请从配置里去掉")
    bad = unknown_keys(layers)
    if not bad:
        return
    lines = "；".join(f"{sid}.{k}（{name}）" for name, sid, k in bad)
    msg = (f"册 {book_id} 的配置里有 cv 不认的参数键，停跑：{lines}。"
           f"手误或改了名的请改配置；是删掉的开关请找 CV0 登进 core/retired_params.py。"
           f"应急放行设 GUJI_UNKNOWN_PARAMS=warn。")
    if os.environ.get("GUJI_UNKNOWN_PARAMS") == "warn":
        _warn_once(msg)
        return
    raise UnknownParamError(msg)
