"""R2 取不到时的备用来源：私有 GitHub 仓库里的副本（2026-12-29 起；R2 仍是第一来源，原件不删）。

只管 ``ext="txt"`` 的文件（语料库、模型、字体按 sha 存的非图片文件）。仓库里每个仓的 ``sha-index.tsv`` 列出
``sha256<TAB>路径<TAB>提交号``，按它经 GitHub contents 接口取原文件，核 sha 后才返回。

仓库地址只在这里一处配置；转移或改名时改 ``DEFAULT_REPOS``，或设环境变量 ``GUJI_GITHUB_FALLBACK_REPOS``
（逗号分隔 ``owner/repo``，设成空串＝关闭备用）。令牌读 ``GUJI_GITHUB_TOKEN``、``GH_TOKEN``、``GITHUB_TOKEN`` 中第一个有值的。
"""
from __future__ import annotations

import hashlib
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_REPOS = ("open-guji-core/guji-corpus", "open-guji-core/guji-models")
INDEX_FILE = "sha-index.tsv"
_API = "https://api.github.com"


def repos() -> list[str]:
    v = os.environ.get("GUJI_GITHUB_FALLBACK_REPOS")
    if v is None:
        return list(DEFAULT_REPOS)
    return [x.strip() for x in v.split(",") if x.strip()]


def _token() -> str:
    for k in ("GUJI_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        if os.environ.get(k):
            return os.environ[k]
    return ""


def _get(url: str, timeout: int = 120) -> bytes:
    # 私有仓的原文件走 contents 接口（raw.githubusercontent.com 对私有仓不认这类令牌）；单文件上限 100MB
    headers = {"user-agent": "open-guji-cv-fallback", "accept": "application/vnd.github.raw"}
    if _token():
        headers["authorization"] = "Bearer " + _token()
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return r.read()


class GithubFallback:
    def __init__(self) -> None:
        self._index: dict[str, tuple[str, str, str]] | None = None

    def _load(self) -> dict[str, tuple[str, str, str]]:
        if self._index is None:
            idx: dict[str, tuple[str, str, str]] = {}
            for repo in repos():
                try:
                    text = _get(f"{_API}/repos/{repo}/contents/{INDEX_FILE}?ref=main").decode()
                except (urllib.error.URLError, OSError) as e:
                    print(f"  ！GitHub 备用仓 {repo} 读不到索引：{e}", file=sys.stderr, flush=True)
                    continue
                for line in text.splitlines():
                    parts = line.split("\t")
                    if len(parts) == 3:
                        idx.setdefault(parts[0], (repo, parts[1], parts[2]))
            self._index = idx
        return self._index

    def fetch(self, sha: str) -> bytes | None:
        """从备用仓取一个文件；索引里没有、读不到或 sha 不符都返回 None。"""
        hit = self._load().get(sha)
        if not hit:
            return None
        repo, path, ref = hit
        try:
            data = _get(f"{_API}/repos/{repo}/contents/{urllib.parse.quote(path)}?ref={ref}")
        except (urllib.error.URLError, OSError):
            return None
        return data if hashlib.sha256(data).hexdigest() == sha else None
