# -*- coding: utf-8 -*-
"""4b 上下文为空不许当上下文证据放行（2026-12-22，GM3 报空上下文照样放行）：列首／没用上上下文 → 弃权并留 abstain=ctx_empty。自造数据。"""
from __future__ import annotations

import open_guji_cv.steps  # noqa: F401
from open_guji_cv.clustering.context_step import GatedNgram, OracleLLM, PriorTop1
from open_guji_cv.products.kinds.recog import DecisionRec
from open_guji_cv.steps.context_decide import ABSTAIN_EMPTY_CONTEXT, MIN_CONTEXT, empty_context_abstain


class _LM:
    def logp(self, ch, ctx):
        return -1.0 if ch == "山" else -9.0


_PRIORS = {"山": 0.5, "出": 0.5}


def _decide(strategy, ctx):
    return strategy.decide(_PRIORS, context=ctx)


def test_empty_context_abstains_even_if_margin_high():
    dec = GatedNgram(_LM(), lambda c: c)
    res = _decide(dec, ())
    assert res.decision.used_context is False
    assert empty_context_abstain(res, (), "gated_ngram") == ABSTAIN_EMPTY_CONTEXT


def test_with_context_not_abstain():
    dec = GatedNgram(_LM(), lambda c: c)
    ctx = ("之",) * MIN_CONTEXT
    res = _decide(dec, ctx)
    assert res.decision.used_context is True
    assert empty_context_abstain(res, ctx, "gated_ngram") is None
    assert res.margin > 0.7 and res.surface == "山"


def test_other_strategies_untouched():
    assert empty_context_abstain(_decide(PriorTop1(), ()), (), "prior") is None
    assert empty_context_abstain(OracleLLM({}), (), "oracle_llm") is None


def test_abstain_field_not_dumped_when_none():
    r = DecisionRec(id="b:1:1:1", slot=1, char="山", source="context")
    assert "abstain" not in r.model_dump()
    r2 = DecisionRec(id="b:1:1:1", slot=1, source="prior", abstain=ABSTAIN_EMPTY_CONTEXT)
    assert r2.model_dump()["abstain"] == "ctx_empty"
