"""## group_disc（通用组内分类器：pair_clf 的多成员版，Q4，2026-12-01）

一个组不管几个成员、不管是哪个组，都用同一个办法判：书级按对分类器文件（`groups.pair_clf`，本书刻例上按对训的逻辑回归，吃相似度 CNN 的嵌入）
里，**组内成员两两之间有分类器的对**各判一次，每个成员的分＝它在所有相关对里的概率的平均。两个成员的组与 `pair_clf` 的 p 同值。
换组、换书只换分类器文件（`scripts/build_pair_clf.py` 按书建），本方法没有按组写的代码。

    guan: {ref: guan, trigger: cands, methods: {group_disc: {path: config/groups/pair_clf.json, group: guan,
                                                             sim: models/glyph_sim_shiji/model.pt}}}

`group` 写登记表（`config/near_groups/v2.json`）的组 id，成员取登记表里该组的 `chars`；`sim` 同 `pair_clf`：必须与 `glyph_match.sim_model`
是同一个模型（载入时核分类器文件记的嵌入模型，跑的时候再核 3a 的 sim_model）。图、归一、嵌入与 `pair_clf` 同一条路。

- 用哪些对：组内两两、文件里有、档 2–3（两形都够 `MIN_PER_FORM` 例、逻辑回归）的对。档 0（本书一形没刻例）、档 1（有一形不到 4 例，
  只是类心搭的）、归文意（`context` 名单或 `tier: context`）的对不用：档 1 的对在影子评测里很不准（殿本 天夭 33 格全错、偁稱 30 错 22，
  史記多成员组 xjz 错 0 → 10），一形刻例不够就当这个成员没有分类器，记进 `missing`。
  一个可用的对都没有时载入不报错，`sims` 恒为 `{}`（书的分类器文件重建后自然有）。
- `sims`：`{成员: 平均概率}`，只含至少有一个可用对的成员；四位小数。成员两两都有分类器时各分之和＝成员数／2。
- `evidence`：`{method: "group_disc", group, top, margin, n_pairs, tier_min, vs: {对手: top 对它的概率}, missing?: [没有可用对的成员]}`。
  `top`＝分最高的成员，`margin`＝第一名减第二名，`tier_min`＝用到的对里最低的档（2 或 3）。
  不带 `char`：本方法不给字，放不放归第四步。
- 指纹：`spec_fingerprint`＝分类器文件（`pair_clf.fingerprint`）＋组 id＋成员（码位序）＋`sim_cnn.sim_fingerprint(sim)`；`model_sha`＝分类器文件指纹。
- 校准：没有（`calibrate` 一律 None；分 → p 归收尾统一校准）。
- 量法与数（全唐文、史記、殿本按册留出，形近字组 99.5% 以上；多成员组上两两平均与多类逻辑回归判错数相同）：
  ai-team `domain/CV/CV3/Q4-组内判别器-2026-11-30/README.md`。库标签没按刻形分开的异体组先不挂。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from .pair_clf import PairClf


def _members(group: str) -> list[str]:
    from .. import near_registry
    reg = near_registry.load()
    if group not in reg:
        raise ValueError(f"group_disc：登记表里没有组 {group!r}（`group` 要写 config/near_groups/v2.json 的组 id）")
    return sorted(reg.get(group).chars)


class GroupDisc(PairClf):
    """通用组内分类器（Q4，2026-12-01）：书级 `pair_clf` 文件里组内两两的对各判一次、按成员平均，见模块头「group_disc」。"""

    def __init__(self, path: Path, group=None, sim=None):
        from .. import pair_clf
        if group is None or sim is None:
            raise ValueError("group_disc：要写 {path: 分类器文件, group: 登记表组 id, sim: 相似度模型（＝glyph_match.sim_model 的 path）}")
        p = Path(path)
        self.src = p
        self.path = p / "pair_clf.json" if p.is_dir() else p
        self.model = pair_clf.load(self.path)
        self.group = str(group)
        self.chars = _members(self.group)
        self.sim = str(sim)
        pair_clf.check_sim_model(self.model, self.sim)
        idx = {c: i for i, c in enumerate(self.chars)}
        rows = []
        for i, a in enumerate(self.chars):
            for b in self.chars[i + 1:]:
                k = pair_clf.pair_key(a, b)
                pr = self.model["pairs"].get(k)
                if pr is None or k in self.model["context"] or pr["w"] is None or pr["tier"] not in (2, 3):
                    continue
                rows.append((idx[pr["a"]], idx[pr["b"]], pr["w"], float(pr.get("bias", 0.0)), pr["tier"]))
        self.ia = np.array([r[0] for r in rows], dtype=int)
        self.ib = np.array([r[1] for r in rows], dtype=int)
        self.W = np.stack([r[2] for r in rows]).astype(np.float32) if rows else np.zeros((0, 128), np.float32)
        self.bias = np.array([r[3] for r in rows], dtype=np.float32)
        self.tier_min = min((r[4] for r in rows), default=None)
        self.cnt = np.bincount(np.concatenate([self.ia, self.ib]), minlength=len(self.chars)) if rows else np.zeros(len(self.chars), int)
        self.missing = [c for c, n in zip(self.chars, self.cnt) if n == 0]

    def judge(self, emb: np.ndarray) -> tuple[dict, dict]:
        """一格的嵌入 → (sims, evidence)。"""
        ev: dict = {"method": "group_disc", "group": self.group, "n_pairs": int(len(self.ia))}
        if self.missing:
            ev["missing"] = list(self.missing)
        if not len(self.ia):
            return {}, ev
        z = np.clip(self.W @ np.asarray(emb, dtype=np.float32) + self.bias, -40.0, 40.0)
        pb = 1.0 / (1.0 + np.exp(-z))
        tot = np.zeros(len(self.chars))
        np.add.at(tot, self.ib, pb)
        np.add.at(tot, self.ia, 1.0 - pb)
        have = np.nonzero(self.cnt)[0]
        s = {self.chars[i]: round(float(tot[i] / self.cnt[i]), 4) for i in have}
        order = sorted(s, key=lambda c: (-s[c], c))
        top = order[0]
        t = self.chars.index(top)
        vs = {}
        for a, b, p in zip(self.ia, self.ib, pb):
            if a == t:
                vs[self.chars[b]] = round(float(1.0 - p), 4)
            elif b == t:
                vs[self.chars[a]] = round(float(p), 4)
        ev.update(top=top, margin=round(s[top] - (s[order[1]] if len(order) > 1 else 0.0), 4), tier_min=self.tier_min, vs=vs)
        return s, ev

    def score(self, patches: list[np.ndarray], book_id: str, ctx=None, cells: list | None = None) -> list[dict]:
        from ...clustering.normalize import normalize_patch
        from ...clustering.sim_cnn import embed, load_net
        cells = cells or [{} for _ in patches]
        ns = self._norm(ctx)
        norm = [normalize_patch(g, stroke_width=ns, isotropic=bool(c.get("punct"))) for g, c in zip(patches, cells)]
        out = []
        for e in embed(load_net(self.sim), norm):
            s, ev = self.judge(e)
            out.append({"sims": s, "evidence": ev})
        return out

    @staticmethod
    def spec_fingerprint(d: Path, kw: dict) -> str:
        """分类器文件（`pair_clf.fingerprint`）＋组 id＋成员（码位序）＋相似度模型（`sim_cnn.sim_fingerprint`）的短哈希。"""
        from ...clustering.sim_cnn import sim_fingerprint
        from .. import pair_clf
        f = d / "pair_clf.json" if d.is_dir() else d
        g = str(kw.get("group") or "")
        h = hashlib.sha256()
        h.update(pair_clf.fingerprint(f).encode())
        h.update(("|group:" + g + "|chars:" + "".join(_members(g) if g else [])).encode())
        h.update(("|sim:" + (sim_fingerprint(str(kw["sim"])) if kw.get("sim") else "")).encode())
        return h.hexdigest()[:16]

    def fingerprint(self) -> str:
        return self.spec_fingerprint(self.src, {"group": self.group, "sim": self.sim})
