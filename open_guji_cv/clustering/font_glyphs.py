"""字體渲染字形入庫（P1 語義候選層）。

把開源字體按字表渲染成 canonical 圖塊，作為**獨立來源**進字形庫：

- 每套字體一個 ``edition_tag``（``font:jigmo`` / ``font:iming`` …），
  ``sources.kind='font'``。``(edition_tag, char)`` 唯一鍵保證它和刻本
  字形永不合併，檢索時 ``GlyphDB.query(editions=[...], kinds=[...])``
  可以只挑其中一兩個庫比對，命中結果的 ``DBHit.edition_tag/kind``
  直接說明字形出自哪個庫。
- **字形圖不進 Git，字體檔進**：15.5 萬張 canonical PNG 無損打包也要
  ~420MB / 15.5 萬個文件，會顯著拖垮倉庫；而字形是「字體檔 + 字表」的
  確定性函數。故 ``export_store`` 跳過 kind='font' 的整條鏈，改把兩套
  可自由再分發的字體收在 ``fonts/``（Jigmo CC0、I.Ming IPA License，
  見 ``fonts/README.md``）。任一份克隆跑
  ``python -m open_guji_cv glyph-db import-font`` 即可重建出完全相同的
  字形。清單見 ``config/fonts/manifest.json``。

渲染幾何按 canonical 規範（glyph_canonical_format.md §4）：渲染到大
畫布、字面 ≤195px、四周留白，再 ``to_canonical(clean=False)`` 質心
居中——與刻本圖塊走同一條歸一路徑，兩邊才可比。
"""

from __future__ import annotations

from open_guji_cv.cv_root import cv_root
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .canonical import CANON_SIZE, encode_png, to_canonical
from .normalize import normalize_patch

RENDER_CANVAS = 384        # 渲染畫布（大於 canonical，留足白邊）
RENDER_TARGET = 190        # 目標字面高（≤ canonical 內容區 195px）
MIN_INK_PIXELS = 12        # 低於此視為空白/缺字（.notdef 多為全空或方框）


@dataclass
class FontSpec:
    """一套字體來源：可由多個 TTF 檔組成（如 Jigmo 分三檔覆蓋不同區段）。"""
    edition_tag: str          # font:jigmo
    font_paths: list[Path]    # 按優先序，先命中的檔勝出
    title: str = ""
    script_style: str = ""    # mincho / song / kai …
    license: str = ""
    notes: str = ""

    @property
    def source_id(self) -> str:
        return self.edition_tag


def font_codepoints(path: str | Path) -> set[int]:
    """字體 cmap → 碼位集合（只讀映射表，與 build_charset.py 同款）。"""
    from fontTools.ttLib import TTFont
    font = TTFont(str(path), fontNumber=0, lazy=True)
    cps: set[int] = set()
    for table in font["cmap"].tables:
        cps.update(table.cmap.keys())
    font.close()
    return cps


#: 竖排时**整字旋转 90°** 的标点（`vertical-rl`）。这些符号在竖排版面里是横放的：
#: 北行日錄实测书上的 `「` 是 84×33 的扁框，字体原样渲染出来近方形，两者 cov 只有
#: 0.12；字体顺时针转 90° 后 0.9998（书上同符号自比也是 0.9998）。不转的后果：播种时
#: 字体 top-1 把每个 `「` 判成 `一`、`」` 判成 `—`，两套字体一致地反 → 全书 170 个引号
#: 一个都没进库 → Step5-a 只能给出候选 `一`，Step9 文本里引号全变成「一」。
#: **逗号句号顿号不在此列**（实测转了反而从 0.97 掉到 0.24）——它们在竖排里只是挪位置、
#: 不转向。中文标点的竖排形态本就分这两类，别一刀切。
VERTICAL_ROTATED_PUNCT = frozenset("「」『』（）《》〈〉【】〔〕｛｝")


class FontRenderer:
    """單套字體（可多檔）的字形渲染器，緩存 PIL font 與 cmap。"""

    def __init__(self, font_paths: list[Path], target: int = RENDER_TARGET,
                 canvas: int = RENDER_CANVAS, stroke_width: int = 0,
                 vertical: bool = False):
        """``stroke_width``：渲染时给每笔描边加粗（PIL ``stroke_width``，单侧像素，画布尺度
        canvas=384、字面 190px）。默认 0 = 原样。2026-09-15 加：现代排印本的扫描件（1-bit、
        墨扩）笔画比字体渲染粗一截——北行日錄归一到 64px 后书 5.5px、方正/Noto 渲染 2.7px，
        不加粗时匹配分数主要在量粗细差，字体排名与笔宽严格同序。"""
        from PIL import ImageFont
        self.canvas = canvas
        self.target = target
        self.stroke_width = int(stroke_width)
        #: 竖排：`VERTICAL_ROTATED_PUNCT` 里的符号渲染后顺时针转 90°（见该常量的说明）。
        self.vertical = bool(vertical)
        self._fonts = []
        for p in font_paths:
            # size 給字面高的 1.15 倍：字體 em 框含上下留白，實際墨高
            # 通常只有 size 的 0.8~0.9，渲完再由 to_canonical 精確定尺
            self._fonts.append(
                (font_codepoints(p),
                 ImageFont.truetype(str(p), int(target * 1.15))))

    def has(self, char: str) -> bool:
        cp = ord(char)
        return any(cp in cps for cps, _ in self._fonts)

    def render(self, char: str) -> np.ndarray | None:
        """渲染單字 → canonical 256×256 灰度圖；缺字/空白返回 None。"""
        from PIL import Image, ImageDraw
        cp = ord(char)
        font = next((f for cps, f in self._fonts if cp in cps), None)
        if font is None:
            return None
        img = Image.new("L", (self.canvas, self.canvas), 255)
        draw = ImageDraw.Draw(img)
        bbox = draw.textbbox((0, 0), char, font=font)
        x = (self.canvas - (bbox[2] - bbox[0])) // 2 - bbox[0]
        y = (self.canvas - (bbox[3] - bbox[1])) // 2 - bbox[1]
        if self.stroke_width > 0:
            draw.text((x, y), char, fill=0, font=font,
                      stroke_width=self.stroke_width, stroke_fill=0)
        else:
            draw.text((x, y), char, fill=0, font=font)
        arr = np.asarray(img, dtype=np.uint8)
        if int((arr < 128).sum()) < MIN_INK_PIXELS:
            return None                      # 字體聲稱有、實際渲染為空
        if self.vertical and char in VERTICAL_ROTATED_PUNCT:
            arr = np.rot90(arr, 3).copy()    # 顺时针 90°：竖排里括号类标点是横放的
        # 字體本就乾淨，關掉為刻本切分寫的邊緣殘渣啟發式
        return to_canonical(arr, clean=False)


_WORKER: dict = {}


def _worker_init(font_paths: list[str], vertical: bool = False) -> None:
    _WORKER["r"] = FontRenderer([Path(p) for p in font_paths], vertical=vertical)


def _worker_render(char: str):
    """渲染 + 歸一 + 編碼（純 CPU，可並行）。返回 None 表示缺字/空白。"""
    canon = _WORKER["r"].render(char)
    if canon is None:
        return None
    norm = normalize_patch(canon, strip_lines=False)    # 字体没有版框，细横不是界行
    if not norm.any():
        return None
    return (char, encode_png(canon), float((canon < 128).mean()), norm)


def import_font(db, spec: FontSpec, chars, batch_commit: int = 2000,
                progress_every: int = 0, jobs: int = 1,
                vertical: bool = False) -> dict:
    """按字表渲染一套字體並入庫（冪等：重跑覆寫同 instance_id）。

    每字一個實例、一個 glyph、一個 exemplar（role='render'）。
    glyph.status 一律 'sparse'——字體每字僅一形，下游據此降權。

    `vertical=True`：括号类标点渲染后转 90°（见 `VERTICAL_ROTATED_PUNCT`）。
    竖排本的字体模板必须这样建，否则 `「」《》` 在库里是竖放的、跟书上对不上。
    """
    renderer = FontRenderer([Path(p) for p in spec.font_paths], vertical=vertical)
    t0 = time.time()
    cur = db.conn.cursor()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur.execute(
        """INSERT INTO sources (source_id, collection, title, edition_tag,
             script_style, notes, kind, created_at)
           VALUES (?,?,?,?,?,?,'font',?)
           ON CONFLICT(source_id) DO UPDATE SET
             title=excluded.title, notes=excluded.notes,
             script_style=excluded.script_style, kind='font'""",
        (spec.source_id, "font", spec.title, spec.edition_tag,
         spec.script_style,
         json.dumps({"license": spec.license, "notes": spec.notes,
                     "fonts": [Path(p).name for p in spec.font_paths]},
                    ensure_ascii=False),
         now))

    n_ok = n_missing = 0
    if jobs > 1:
        import multiprocessing as mp
        pool = mp.Pool(jobs, initializer=_worker_init,
                       initargs=([str(x) for x in spec.font_paths], vertical))
        produced = pool.imap(_worker_render, chars, chunksize=64)
    else:
        pool = None
        produced = (_worker_render_serial(renderer, c) for c in chars)
    for i, item in enumerate(produced):
        if item is None:
            n_missing += 1
            continue
        char, png, ink, norm = item
        iid = f"{spec.edition_tag}:{ord(char):05X}"
        cur.execute(
            """INSERT INTO instances (instance_id, source_id, page, col, idx,
                 bbox, patch_png, ink_ratio, width, height, quality_flags,
                 label, label_status, label_confidence, semantic, unicode_cp,
                 ids, updated_at)
               VALUES (?,?,'font',0,?,NULL,?,?,?,?,'[]',?,'rendered',1.0,
                       NULL,?,NULL,?)
               ON CONFLICT(instance_id) DO UPDATE SET
                 patch_png=excluded.patch_png, updated_at=excluded.updated_at""",
            (iid, spec.source_id, ord(char), png,
             ink, float(CANON_SIZE), float(CANON_SIZE),
             char, ord(char), now))
        cur.execute(
            """INSERT INTO glyphs (edition_tag, char, semantic, unicode_cp,
                 ids, status, n_confirmed, updated_at)
               VALUES (?,?,NULL,?,NULL,'sparse',1,?)
               ON CONFLICT(edition_tag, char) DO UPDATE SET
                 updated_at=excluded.updated_at""",
            (spec.edition_tag, char, ord(char), now))
        gid = cur.execute(
            "SELECT glyph_id FROM glyphs WHERE edition_tag=? AND char=?",
            (spec.edition_tag, char)).fetchone()[0]
        cur.execute("INSERT OR REPLACE INTO exemplars VALUES (?,?,?,?)",
                    (gid, iid, "render", now))
        db._write_derived(cur, iid, norm)
        n_ok += 1
        if n_ok % batch_commit == 0:
            db.conn.commit()
        if progress_every and (i + 1) % progress_every == 0:
            el = time.time() - t0
            print(f"  [{spec.edition_tag}] {i + 1}/{len(chars)} "
                  f"入库 {n_ok} 缺字 {n_missing} "
                  f"{(i + 1) / el:.0f} 字/秒 "
                  f"剩余 ~{(len(chars) - i - 1) / max((i + 1) / el, 1) / 60:.0f} 分",
                  flush=True)
    if pool is not None:
        pool.close()
        pool.join()
    _record_font_manifest(db, spec, chars, n_ok, vertical)
    db.conn.commit()
    return {"edition": spec.edition_tag, "glyphs": n_ok,
            "missing": n_missing, "requested": len(chars)}


def _record_font_manifest(db, spec: FontSpec, chars, n_ok: int, vertical: bool) -> None:
    """在库的 font_manifests 表记这套字体域是用哪些字体文件、哪份字表导的（GUJI-609）。

    ``clustering.glyph_fp.font_domain_fingerprint`` 读它：换了字体文件或字表，读字体域的步骤才知道要过期。"""
    import hashlib

    from .glyph_fp import FONT_TABLE, FONT_TABLE_SQL

    def _sha(p: Path) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for blk in iter(lambda: f.read(1 << 20), b""):
                h.update(blk)
        return h.hexdigest()
    man = {"fonts": {Path(p).name: _sha(Path(p)) for p in spec.font_paths},
           "chars_sha256": hashlib.sha256("".join(chars).encode("utf-8")).hexdigest(),
           "n_chars": len(chars), "glyphs": n_ok, "vertical": bool(vertical)}
    db.conn.execute(FONT_TABLE_SQL)
    db.conn.execute(f"INSERT OR REPLACE INTO {FONT_TABLE} (edition_tag, manifest) VALUES (?, ?)",
                    (spec.edition_tag, json.dumps(man, sort_keys=True)))


def _worker_render_serial(renderer, char):
    canon = renderer.render(char)
    if canon is None:
        return None
    norm = normalize_patch(canon, strip_lines=False)
    if not norm.any():
        return None
    return (char, encode_png(canon), float((canon < 128).mean()), norm)


# ── 字表 ──────────────────────────────────────────────────

def load_charset(path: str | Path) -> list[str]:
    """字表檔 → 字列表。

    支持兩種格式：每行一個字的純文本，或 charset.ranges.tsv
    （``start<TAB>end`` 十六進制碼位區間，# 開頭為註釋）。
    """
    p = Path(path)
    chars: list[str] = []
    seen: set[int] = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2 and all(_parse_cp(x) is not None for x in parts[:2]):
            lo, hi = _parse_cp(parts[0]), _parse_cp(parts[1])
            for cp in range(lo, hi + 1):
                if cp not in seen:
                    seen.add(cp)
                    chars.append(chr(cp))
        else:
            for ch in parts[0]:
                if ord(ch) not in seen:
                    seen.add(ord(ch))
                    chars.append(ch)
    return chars


def load_manifest(path: str | Path) -> tuple[list[FontSpec], dict]:
    """字體清單 JSON → (FontSpec 列表, 全局設定)。

    清單只記**去哪找字體**與版本信息，字體檔本身不進倉庫；
    ``font_paths`` 支持 ``$VAR`` 與 ``~`` 展開，缺檔的條目原樣返回，
    由調用方決定是跳過還是報錯。
    """
    import os
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    # 未設 GUJI_FONT_DIR 時指向倉庫自帶的 fonts/（見 fonts/README.md）
    env = dict(os.environ)
    env.setdefault("GUJI_FONT_DIR",
                   str(cv_root() / "fonts"))
    specs = []
    for f in data.get("fonts", []):
        paths = [Path(os.path.expandvars(p) if "$" not in p
                      else _expand(p, env)).expanduser()
                 for p in f["font_paths"]]
        specs.append(FontSpec(
            edition_tag=f["edition_tag"], font_paths=paths,
            title=f.get("title", ""), script_style=f.get("script_style", ""),
            license=f.get("license", ""), notes=f.get("notes", "")))
    return specs, data


def import_fonts_from_manifest(db, manifest_path: str | Path,
                               vertical: bool = False,
                               only: str | None = None,
                               charset: str | Path | None = None,
                               limit: int | None = None,
                               progress_every: int = 5000,
                               jobs: int = 1, use_pack: bool = True) -> dict:
    """按清單批量導入字體字形。缺失字體檔的條目跳過並記在結果裡。

    `use_pack`：先找同一套字体、字表、代码渲出来的预建件（本机或 R2，`clustering/font_pack.py`），
    有就整表拷进来，不再逐字渲染（云端 4 核两套 12–15 分钟 → 拷表）；没有才渲染。"""
    specs, data = load_manifest(manifest_path)
    if only:
        specs = [s for s in specs if s.edition_tag == only]
        if not specs:
            raise SystemExit(f"清單裡沒有 edition_tag={only}")
    chars = load_charset(charset or data["charset"])
    if limit:
        chars = chars[:limit]
    results, skipped = [], []
    for spec in specs:
        missing_files = [str(p) for p in spec.font_paths if not p.exists()]
        if missing_files:
            skipped.append({"edition": spec.edition_tag,
                            "missing_files": missing_files,
                            "hint": "该字体未随仓库提交，需自行下载到 "
                                    "$GUJI_FONT_DIR（见 fonts/README.md）"})
            continue
        if use_pack and not limit:
            from .font_pack import find_pack, import_pack
            f, fetched = find_pack(spec, chars, vertical)
            if f is not None:
                try:
                    r = import_pack(db, f, spec.edition_tag)
                finally:
                    if fetched:
                        f.unlink(missing_ok=True)
                results.append({**r, "missing": len(chars) - r["glyphs"], "requested": len(chars),
                                "from_pack": f.name})
                continue
        results.append(import_font(db, spec, chars, vertical=vertical,
                                   progress_every=progress_every, jobs=jobs))
    return {"charset_size": len(chars), "imported": results,
            "skipped": skipped}


def _expand(text: str, env: dict) -> str:
    """按給定環境展開 $VAR（os.path.expandvars 只認真實環境變量）。"""
    import string
    return string.Template(text).safe_substitute(env)


def _parse_cp(s: str) -> int | None:
    """``U+4E00`` / ``0x4E00`` / ``4E00`` → 碼位；不是碼位返回 None。"""
    s = s.strip().removeprefix("U+").removeprefix("0x")
    if not s:
        return None
    try:
        return int(s, 16)
    except ValueError:
        return None
