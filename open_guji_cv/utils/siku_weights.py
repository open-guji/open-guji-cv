"""SikuRoBERTa（`SIKU-BERT/sikuroberta`@bb25260d）的 safetensors 转存：本地分片目录。

官方仓那一版只有旧格式 `pytorch_model.bin`（非 zip），torch 2.16 起 `weights_only=True` 读不了
（UnpicklingError: Cannot use weights_only=True with a checkpoint that is not in the zipfile format；
cc-C-1／cc-C-19 12-22 实测，本机 torch 2.15 能读、2.16.0+cpu 复现同错）。`models/ctx_siku_v1/` 是同一份权重转的
safetensors（R2 单文件限 72 MB，按 36 MB 切成 `model.safetensors.partNNN`，模型表 kind `ctx_siku`），
12-22 CV0 核：204 个张量与官方 bb25260d 逐位相同，4 句填空 logits／末层向量 torch 2.15、2.16 都逐位相同。

4b 填空（`clustering.ctx_fill`）和文意 L2（`groups.ctx_l2`）共用这一份；这里只拼文件，不 import torch。
"""
from __future__ import annotations

from pathlib import Path

NAME = "SIKU-BERT/sikuroberta"
REVISION = "bb25260d5c321924fe4fb353c09191c0aaf5c5c6"


def local_dir() -> Path | None:
    """拼好的本地目录 `models/.cache/ctx_siku_v1/`（config、分词表、`model.safetensors`）；本机没有分片返回 None。"""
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


def for_encoder(name: str, revision: str | None) -> Path | None:
    """编码器是这一份（名字、revision 都对上）且本机有分片 → 本地目录；否则 None（照旧按名字＋revision 取）。"""
    if name != NAME or (revision or "") != REVISION:
        return None
    return local_dir()
