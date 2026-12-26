"""4b 的填空模型：SikuRoBERTa（不微调，钉 revision）对「前文 [MASK] 后文」的字表 log 概率，与图像分融合。

候选字线测试集 `char-candidates` 上量过的口径（2026-11-27，CV3）：
- 语义分＝字及其异体族成员在词表里的最大 logp（`HanziDB.family`），不在词表的字取池里的中位数、下限 −12；
- 融合分＝图像分 ＋ w·语义分，w＝0.005（`DEFAULT_W`）。w 大了会把图像对的字挤下去，伤害率（图像首位已对却被换掉）随 w 涨。

重依赖（torch、transformers）只在第一次 `shared()` 时 import；缺件返回 None，调用方当「没排」。
"""
from __future__ import annotations

import logging
from functools import lru_cache

LM_NAME = "SIKU-BERT/sikuroberta"
LM_REV = "bb25260d5c321924fe4fb353c09191c0aaf5c5c6"
FLOOR = -12.0
DEFAULT_W = 0.005
WINDOW = 24            # 左右各取几字
MISSING = "□"          # 邻格没有字（没认出、切坏）：换成 [UNK]
_log = logging.getLogger(__name__)


def model_version(w: float = DEFAULT_W) -> str:
    return f"siku@{LM_REV[:8]}/w{w:g}"


def fuse(pool: list[tuple[str, float]], sem: dict[str, float], w: float = DEFAULT_W) -> list[tuple[str, float, float | None]]:
    """pool＝[(字, 图像分)]，sem＝{字: logp}。→ [(字, 融合分, logp 或 None)]，按融合分降序（同分保原序）。"""
    vals = sorted(sem[c] for c, _ in pool if c in sem)
    neutral = vals[len(vals) // 2] if vals else 0.0
    out = [(c, s + w * max(sem.get(c, neutral), FLOOR), sem.get(c)) for c, s in pool]
    return sorted(out, key=lambda t: -t[1])


def _local_dir():
    """`models/ctx_siku_v1/` 里的 safetensors 转存（权重与官方 bb25260d 逐位同；官方仓只有旧 .bin，新 torch 读不了）。
    R2 单文件限 72 MB，模型按 36 MB 切成 `model.safetensors.partNNN`，这里拼到 `models/.cache/ctx_siku_v1/`；没有分片返回 None（走联网取官方仓）。"""
    from ..cv_root import cv_root
    src = cv_root() / "models" / "ctx_siku_v1"
    parts = sorted(src.glob("model.safetensors.part*"))
    if not parts or not (src / "config.json").exists():
        return None
    out = cv_root() / "models" / ".cache" / "ctx_siku_v1"
    out.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        if f.is_file() and ".part" not in f.name and not (out / f.name).exists():
            (out / f.name).write_bytes(f.read_bytes())
    tgt, size = out / "model.safetensors", sum(f.stat().st_size for f in parts)
    if not tgt.is_file() or tgt.stat().st_size != size:
        tmp = tgt.with_suffix(".tmp")
        with open(tmp, "wb") as w:
            for f in parts:
                w.write(f.read_bytes())
        tmp.replace(tgt)
    return out


class CtxLM:
    def __init__(self):
        import torch
        from transformers import AutoModelForMaskedLM, AutoTokenizer

        from ..hanzi.db import shared as hanzi
        self.torch = torch
        local = _local_dir()
        if local is not None:
            self.tok = AutoTokenizer.from_pretrained(str(local))
            self.model = AutoModelForMaskedLM.from_pretrained(str(local)).eval()
        else:
            self.tok = AutoTokenizer.from_pretrained(LM_NAME, revision=LM_REV)
            self.model = AutoModelForMaskedLM.from_pretrained(LM_NAME, revision=LM_REV).eval()
        self.vocab = self.tok.get_vocab()
        self.hz = hanzi()
        self._fam: dict[str, set] = {}
        self._cache: dict = {}

    def family(self, c: str) -> set:
        if c not in self._fam:
            try:
                self._fam[c] = {c} | set(self.hz.family(c).keys())
            except Exception:  # noqa: BLE001 —— 族查不到就只看本字
                self._fam[c] = {c}
        return self._fam[c]

    def _logp(self, left: str, right: str):
        key = (left, right)
        if key in self._cache:
            return self._cache[key]
        torch, tok = self.torch, self.tok
        a = left[-WINDOW:].replace(MISSING, "[UNK]")
        b = right[:WINDOW].replace(MISSING, "[UNK]")
        enc = tok(a + tok.mask_token + b, return_tensors="pt", truncation=True, max_length=128)
        mp = (enc.input_ids[0] == tok.mask_token_id).nonzero()
        val = None
        if len(mp):
            with torch.no_grad():
                val = self.model(**enc).logits[0, mp[0, 0]].log_softmax(-1)
        if len(self._cache) > 20000:
            self._cache.clear()
        self._cache[key] = val
        return val

    #: 一批最多几句（同长才拼批，不补齐）。CPU 1 线程实测 51 token 的句子 32 句一批每句 175→99 ms，与逐句前向逐位相同。
    BATCH = 32

    def prefetch(self, pairs) -> None:
        """把一页要问的 (左文, 右文) 先成批算好放进 `_logp` 的缓存（2026-12-08，CV0 性能复查）。

        只把**分词后长度相同**的句子拼成一批，不补齐、不改注意力掩码，每句的 logits 与逐句前向逐位相同
        （BERT 各层按行算，批大小只改矩阵行数；本机 1 线程 32 句一批实测 torch.equal 全真）。
        批量结果只当缓存用：之后 `sem()`／`_logp()` 照旧逐格取，取不到（缓存满被清）就逐句现算，结果一样。"""
        torch, tok = self.torch, self.tok
        groups: dict[int, list] = {}
        for left, right in pairs:
            key = (left, right)
            if key in self._cache:
                continue
            a = left[-WINDOW:].replace(MISSING, "[UNK]")
            b = right[:WINDOW].replace(MISSING, "[UNK]")
            enc = tok(a + tok.mask_token + b, return_tensors="pt", truncation=True, max_length=128)
            groups.setdefault(int(enc.input_ids.shape[1]), []).append((key, enc))
        for items in groups.values():
            for i in range(0, len(items), self.BATCH):
                chunk = items[i:i + self.BATCH]
                ids = torch.cat([e.input_ids for _, e in chunk])
                kw = {k: torch.cat([e[k] for _, e in chunk]) for k in chunk[0][1].keys() if k != "input_ids"}
                with torch.no_grad():
                    logits = self.model(input_ids=ids, **kw).logits
                for j, (key, e) in enumerate(chunk):
                    mp = (e.input_ids[0] == tok.mask_token_id).nonzero()
                    val = logits[j, mp[0, 0]].log_softmax(-1) if len(mp) else None
                    if len(self._cache) > 20000:
                        self._cache.clear()
                    self._cache[key] = val

    def sem(self, left: str, right: str, chars) -> dict[str, float] | None:
        lg = self._logp(left, right)
        if lg is None:
            return None
        out = {}
        for c in chars:
            vs = [float(lg[self.vocab[x]]) for x in self.family(c) if x in self.vocab]
            if vs:
                out[c] = max(vs)
        return out


@lru_cache(maxsize=1)
def shared() -> CtxLM | None:
    try:
        return CtxLM()
    except Exception:  # noqa: BLE001 —— 缺 torch／transformers／权重：4b 这一路没排，不拖垮整步
        _log.warning("4b 填空模型加载失败（%s）：context_rank 全部记 ran=False；查 torch／transformers／huggingface 缓存", LM_NAME)
        return None


def best_char(match_rec, dec_rec) -> str:
    """邻格的字：context_decide 定字 → 它的第一候选 → 3a 定字／第一候选 → □。"""
    if dec_rec is not None:
        if dec_rec.char:
            return dec_rec.char
        if dec_rec.ranked:
            return dec_rec.ranked[0][0]
    if match_rec.char:
        return match_rec.char
    if match_rec.candidates:
        return match_rec.candidates[0][0]
    return MISSING


def page_seq(match, dec_by: dict) -> list[tuple[int, object, str]]:
    """本页读序：[(列号, 3a 记录, 邻格字)]。列序 col 升序，列内 `sort_by_reading`。"""
    from ..utils.jiazhu_order import sort_by_reading
    seq: list = []
    for cm in sorted((c for c in match.columns if c.ok), key=lambda c: c.col):
        for r in sort_by_reading(cm.chars):
            seq.append((cm.col, r, best_char(r, dec_by.get(r.id))))
    return seq


def neighbor_texts(match, dec=None) -> dict[str, tuple[str, str]]:
    """本页每格的 {格 id: (左文, 右文)}，本格不在里面；窗口截取交给填空模型（`ctx_fill.WINDOW`）。
    manager 给已发册的待审卡现算候选时用（`guji audit cands`），与 4b 同一份读序和邻格取字规则。"""
    dec_by = {r.id: r for c in dec.columns for r in c.chars} if dec is not None else {}
    seq = page_seq(match, dec_by)
    text = [t for _, _, t in seq]
    return {r.id: ("".join(text[:i]), "".join(text[i + 1:])) for i, (_c, r, _t) in enumerate(seq)}

