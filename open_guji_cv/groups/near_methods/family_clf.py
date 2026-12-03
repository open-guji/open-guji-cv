"""## family_clf（字族 K 类＋「他」类分类器，3b 方法，CV3 2026-12-03，QTW 寇／𡨥／冠 字族分类器接入）

QTW 在全唐文做的 `shape_family/1`：把 pair_clf 的「一对一」扩成「K 个字＋他」的多分类（softmax），吃**相似度 CNN 的嵌入**
（同 pair_clf：`char_patch` → `normalize_patch` → `sim_cnn.embed`），按册（册号 % 5）留出训练，模型文件是一份 JSON：

    {"schema": "shape_family/1", "family": "寇𡨥冠", "classes": ["冠","寇","𡨥","他"], "sim_model": "<sha 前 12 位>",
     "p_min": 0.98, "merge": {"宼": "𡨥"}, "w": [[128 个数]×类数], "b": [类数个], "held": {…}, "n_train": {…},
     "norm_stroke": null}                          # 可选：训练时 normalize_patch 用的笔画宽（缺省不传，同训练脚本）

书配置写法（`{path, group, sim}`；`group` 只是标签，写组 id，不核对）：

    kgc: {ref: kgc, trigger: cands, methods: {family_clf: {path: config/groups/kou_family_model.json, group: kgc,
                                                           sim: models/glyph_sim_qtw_v2/model.pt}}}

- `sims`：各类的 softmax 概率，**不含「他」类**，键是类字（冠寇𡨥）；`calibrate` 恒 None（`p` 是留出验过门槛的概率，未做 near-calib）。
- `evidence`：`{method: "family_clf", family, cls, p, p_other, give, char?}`。`cls`＝概率最大的类（可能是「他」）；`p_other`＝「他」类概率；
  `give`＝最大类概率 ≥ 模型 `p_min`；`char` 只在 `give` 且 `cls` 不是「他」时有。**只出证据，不定字、不放行**（放不放归第四步，要 Sheldon 定、
  decide-bench 放错 0 才许）。他类训练标签来自库 same＋整理本一致，不是人裁，所以「他」的把握只是旁证。
- 嵌入模型：模型文件记的 `sim_model`（sha 前 12 位）必须与书配置 `sim` 对得上，且 `sim` 与 `glyph_match.sim_model` 是同一个模型，对不上拒跑（同 pair_clf）。
- 指纹：模型文件＋`group` 标签＋`sim_cnn.sim_fingerprint(sim)`；`model_sha`＝模型文件 sha256 前 16 位。代码 `sim_cnn`、`normalize` 本来就在 glyph_near `code_deps`。
- 缺省关：登记表 handling.methods 不挂它，书配置不写就不跑，**不动任何现有产物指纹**。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np


class FamilyClf:
    patch = "char_patch"

    def __init__(self, path: Path, group=None, sim=None):
        if sim is None:
            raise ValueError("family_clf：要写 {path: 字族模型文件, group: 组 id, sim: 相似度模型（＝glyph_match.sim_model 的 path）}")
        p = Path(path)
        self.src = p
        self.path = p / "model.json" if p.is_dir() else p
        self.model = json.loads(self.path.read_text(encoding="utf-8"))
        if self.model.get("schema") != "shape_family/1":
            raise ValueError(f"family_clf：{self.path} 不是 shape_family/1 模型文件")
        self.classes = list(self.model["classes"])
        self.W = np.asarray(self.model["w"], dtype=np.float32)
        self.b = np.asarray(self.model["b"], dtype=np.float32)
        if self.W.shape[0] != len(self.classes) or self.b.shape[0] != len(self.classes):
            raise ValueError(f"family_clf：{self.path} 的 w／b 行数与 classes 对不上")
        self.p_min = float(self.model.get("p_min", 0.98))
        self.group = None if group is None else str(group)
        self.sim = str(sim)
        from .. import pair_clf
        pair_clf.check_sim_model(self.model, self.sim)

    def _check_ctx(self, ctx) -> None:
        if ctx is None:
            return
        from ...clustering.sim_cnn import SimModelConfig, resolve_model
        from ...core.step import STEPS
        gm = ctx.params_for(STEPS["glyph_match"])
        if gm.sim_model and resolve_model(SimModelConfig.from_any(gm.sim_model).path) != resolve_model(self.sim):
            raise ValueError(f"family_clf：方法的 sim {self.sim} 与 glyph_match.sim_model 不是同一个模型，嵌入对不上")

    def _probs(self, E: np.ndarray) -> np.ndarray:
        z = np.asarray(E, dtype=np.float32) @ self.W.T + self.b
        z = z - z.max(axis=1, keepdims=True)
        p = np.exp(z)
        return p / p.sum(axis=1, keepdims=True)

    def score(self, patches: list[np.ndarray], book_id: str, ctx=None, cells: list | None = None) -> list[dict]:
        from ...clustering.normalize import normalize_patch
        from ...clustering.sim_cnn import embed, load_net
        self._check_ctx(ctx)
        cells = cells or [{} for _ in patches]
        ns = self.model.get("norm_stroke")
        norm = [normalize_patch(g, stroke_width=(int(ns) if ns else None), isotropic=bool(c.get("punct"))) for g, c in zip(patches, cells)]
        if not norm:
            return []
        P = self._probs(embed(load_net(self.sim), norm))
        out = []
        for row in P:
            k = int(row.argmax())
            cls = self.classes[k]
            give = bool(row[k] >= self.p_min)
            ev = {"method": "family_clf", "family": self.model.get("family", ""), "cls": cls, "p": round(float(row[k]), 4),
                  "p_other": round(float(row[self.classes.index("他")]), 4) if "他" in self.classes else None, "give": give}
            if give and cls != "他":
                ev["char"] = cls
            sims = {c: round(float(row[i]), 4) for i, c in enumerate(self.classes) if c != "他"}
            out.append({"sims": sims, "evidence": ev})
        return out

    def calibrate(self, sims: dict[str, float]) -> dict[str, float] | None:
        return None

    @staticmethod
    def spec_fingerprint(d: Path, kw: dict) -> str:
        from ...clustering.sim_cnn import sim_fingerprint
        f = d / "model.json" if d.is_dir() else d
        h = hashlib.sha256()
        h.update(hashlib.sha256(f.read_bytes()).hexdigest()[:16].encode() if f.exists() else b"none")
        h.update(("|group:" + str(kw.get("group") or "")).encode())
        h.update(("|sim:" + (sim_fingerprint(str(kw["sim"])) if kw.get("sim") else "")).encode())
        return h.hexdigest()[:16]

    def fingerprint(self) -> str:
        return self.spec_fingerprint(self.src, {"group": self.group, "sim": self.sim})

    @property
    def model_sha(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()[:16]
