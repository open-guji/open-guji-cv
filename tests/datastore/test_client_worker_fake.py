# -*- coding: utf-8 -*-
"""中心库客户端 `WorkerSource` 各接口、`_KeepAliveGetter` 直取图、`BlobCache` 拉缺图（清理 B4b，2026-12-04）。

起一个本机假 Worker（`http.server`，只认测试用的几个路径），不碰真中心库、不要令牌。
分页减半、超时分档另有 `test_client_page_halving.py`、`test_datastore_timeout.py`。
"""
from __future__ import annotations

import hashlib
import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from open_guji_cv.datastore import client as C

BLOBS = {hashlib.sha256(b"img-%d" % i).hexdigest(): b"img-%d" % i for i in range(3)}
EXP_ONLY = hashlib.sha256(b"exp-only").hexdigest()
GONE = hashlib.sha256(b"gone").hexdigest()


class _Worker:
    """假 guji-data Worker。`v2=False` 模拟旧 Worker（不认 cols、多值）；`batch=False` 模拟没有批量签名。"""

    def __init__(self, *, v2=True, batch=True):
        self.v2, self.batch = v2, batch
        self.calls: list[tuple[str, str, dict, object]] = []
        self.rows = [{"id": i, "ws": "demo", "kind": "k%d" % (i % 3), "body": "x" * i} for i in range(7)]
        self.fail_sign_over = None                       # 签名批大于这个数回 503（测拆批）
        self.events: list = []
        self.snapshot: tuple[int, bytes] | None = None
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json", headers=None):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("content-type", ctype)
                self.send_header("content-length", str(len(data)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def _body(self):
                n = int(self.headers.get("content-length") or 0)
                return self.rfile.read(n) if n else b""

            def do_GET(self):
                outer._route(self, "GET", None)

            def do_POST(self):
                outer._route(self, "POST", self._body())

            def do_PUT(self):
                outer._route(self, "PUT", self._body())

            def do_DELETE(self):
                outer._route(self, "DELETE", None)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    # ---- 路由 ----
    def _route(self, h, method, raw):
        u = urllib.parse.urlsplit(h.path)
        q = {k: v[0] if len(v) == 1 else v for k, v in urllib.parse.parse_qs(u.query).items()}
        body = None
        if raw:
            try:
                body = json.loads(raw)
            except ValueError:
                body = raw
        self.calls.append((method, u.path, q, body))
        if not u.path.startswith("/blob/") and h.headers.get("authorization") != "Bearer tok":
            return h._send(401, {"error": "unauthorized", "message": "令牌不对"})
        p = u.path
        if p == "/v1/whoami":
            return h._send(200, {"role": "read"})
        if p == "/v1/status":
            return h._send(200, {"rev": 42 if q.get("branch") == "main" else 7})
        if p == "/v1/tables/changes":
            return h._send(200, {"rows": [{"rev": r} for r in range(int(q["since_rev"]) + 1, 46)][: int(q["limit"])]})
        if p.startswith("/v1/tables/"):
            return self._tables(h, p.rsplit("/", 1)[1], q)
        if p == "/v1/assets/sign-batch":
            if not self.batch:
                return h._send(404, {"error": "not_found", "message": "no route"})
            if self.fail_sign_over and len(body["sha256s"]) > self.fail_sign_over:
                return h._send(503, {"error": "busy", "message": "1102"})
            return h._send(200, {"items": [{"sha256": s, "url": f"{self.url}/blob/{body['bucket']}/{s}"}
                                           for s in body["sha256s"]]})
        if p == "/v1/assets/sign":
            return h._send(200, {"url": f"{self.url}/blob/{body['bucket']}/{body['sha256']}"})
        if p.startswith("/blob/"):
            _, _, bucket, sha = p.split("/")
            data = BLOBS.get(sha) or (b"exp-only" if sha == EXP_ONLY and bucket == "exp" else None)
            return h._send(200, data, "image/png") if data else h._send(404, b"nope", "text/plain")
        if p.startswith("/v1/snapshots/"):
            if method == "PUT":
                self.snapshot = (int(q["rev"]), raw)
                return h._send(200, {"ok": True, "bytes": len(raw)})
            if self.snapshot is None:
                return h._send(404, {"error": "not_found", "message": "none"})
            return h._send(200, self.snapshot[1], "application/gzip", {"x-guji-rev": str(self.snapshot[0])})
        if p == "/v1/branches":
            if method == "GET":
                return h._send(200, {"branches": [{"name": "main"}]})
            if method == "POST":
                return h._send(200, {"created": body})
            return h._send(200, {"deleted": q["name"]})
        if p == "/v1/events":
            self.events.append((q["branch"], body))
            return h._send(200, {"appended": len(body["lines"])})
        if p == "/v1/backups":
            return h._send(200, {"dates": [{"day": "2026-12-01"}]})
        if p.startswith("/v1/backups/"):
            if method == "PUT":
                return h._send(200, {"put": p, "bytes": len(raw)})
            if method == "GET":
                return h._send(200, b"BACKUP", "application/octet-stream")
            return h._send(200, {"deleted": p})
        return h._send(400, {"error": "bad_request", "message": f"不认识 {p}"})

    def _tables(self, h, table, q):
        if table == "workspaces" and "cols" in q and not self.v2:
            return h._send(400, {"error": "bad_request", "message": "unknown param cols"})
        rows = [r for r in self.rows if r["ws"] == q.get("ws", r["ws"])]
        kind = q.get("kind")
        if kind is not None:
            if not self.v2 and "," in str(kind):
                return h._send(200, {"rows": []})
            ks = kind.split(",") if isinstance(kind, str) else kind
            rows = [r for r in rows if r["kind"] in ks]
        after = int(q.get("after", -1))
        rows = [r for r in rows if r["id"] > after]
        lim = int(q["limit"])
        page = rows[:lim]
        if "cols" in q:
            cols = set(q["cols"].split(",")) | {"id"}
            page = [{k: v for k, v in r.items() if k in cols} for r in page]
        nxt = page[-1]["id"] if len(rows) > lim else None
        return h._send(200, {"rows": page, "next": nxt})


@pytest.fixture()
def worker(monkeypatch):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    w = _Worker()
    yield w
    w.close()


def _src(w, **kw):
    return C.WorkerSource(url=w.url, token="tok", branch=kw.pop("branch", "main"), **kw)


def test_needs_token(monkeypatch):
    monkeypatch.delenv("GUJI_DATA_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="GUJI_DATA_TOKEN"):
        C.WorkerSource(url="http://x")


def test_status_whoami_changes_and_describe(worker):
    s = _src(worker)
    assert s.describe().endswith("分支 main")
    assert s.whoami() == {"role": "read"} and s.status() == 42
    assert _src(worker, branch="exp/try").status() == 7
    assert s.changes_since("demo", 43, limit=5) == 2
    assert s.requests == 3


def test_auth_error_raises_central_error_with_code(worker):
    s = C.WorkerSource(url=worker.url, token="wrong")
    with pytest.raises(C.CentralError) as ei:
        s.whoami()
    assert ei.value.status == 401 and ei.value.code == "unauthorized" and "令牌不对" in str(ei.value)


def test_rows_paging_cols_and_multi_value(worker, monkeypatch):
    monkeypatch.setattr(C, "PAGE", 3)
    s = _src(worker)
    assert [r["id"] for r in s.rows("glyphs", "demo")] == list(range(7))       # 跨三页
    got = list(s.rows("glyphs", "demo", cols=["kind"], kind=["k0", "k2"]))
    assert [r["id"] for r in got] == [0, 2, 3, 5, 6] and set(got[0]) == {"id", "kind"}
    assert list(s.rows("glyphs", "demo", kind=[])) == []                         # 空列表：一行不取
    with pytest.raises(ValueError, match="一列"):
        list(s.rows("glyphs", "demo", kind=["k0"], ws_id=["a"]))


def test_rows_old_worker_falls_back_to_one_value_per_call(monkeypatch):
    monkeypatch.setattr(C.time, "sleep", lambda s: None)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    w = _Worker(v2=False)
    try:
        s = _src(w)
        got = list(s.rows("glyphs", "demo", cols=["kind"], kind={"k1", "k0"}))
        assert sorted(r["id"] for r in got) == [0, 1, 3, 4, 6] and "body" in got[0]   # 旧 Worker：整行取
        kinds = [c[2].get("kind") for c in w.calls if c[1] == "/v1/tables/glyphs"]
        assert kinds == ["k0", "k1"]                                                 # 多值逐个查
    finally:
        w.close()


def test_fetch_blobs_batches_and_exp_fallback(worker, monkeypatch):
    monkeypatch.setattr(C, "SIGN_BATCH", 2)
    s = _src(worker)
    got = dict(s.fetch_blobs(list(BLOBS), workers=2))
    assert got == BLOBS
    assert sum(1 for c in worker.calls if c[1] == "/v1/assets/sign-batch") == 2
    # 正式桶 404：主分支直接报，实验分支退到实验桶
    with pytest.raises(C.CentralError) as ei:
        dict(s.fetch_blobs([EXP_ONLY]))
    assert ei.value.status == 404
    assert dict(_src(worker, branch="exp/a").fetch_blobs([EXP_ONLY])) == {EXP_ONLY: b"exp-only"}
    # skip_missing：两条路上的 404 都回 None
    assert dict(s.fetch_blobs([GONE], skip_missing=True)) == {GONE: None}
    assert dict(_src(worker, branch="exp/a").fetch_blobs([GONE], skip_missing=True)) == {GONE: None}


def test_sign_batch_splits_on_503_and_falls_back_to_single(worker):
    s = _src(worker)
    worker.fail_sign_over = 25
    shas = [hashlib.sha256(b"%d" % i).hexdigest() for i in range(60)]
    urls = s._sign_get("main", shas)
    assert len(urls) == 60 and sum(1 for c in worker.calls if c[1] == "/v1/assets/sign-batch") > 3
    worker.batch = False
    s2 = _src(worker)
    assert s2._sign_get("main", shas[:3]).keys() == set(shas[:3]) and s2._no_batch
    assert sum(1 for c in worker.calls if c[1] == "/v1/assets/sign") == 3


def test_snapshot_branches_events_backups(worker):
    s = _src(worker)
    assert s.get_snapshot("demo") is None                                       # 404 → None
    assert s.put_snapshot("demo", 9, b"tar-bytes")["bytes"] == 9
    assert s.get_snapshot("demo") == (9, b"tar-bytes")
    assert s.branches() == [{"name": "main"}]
    assert s.create_branch("exp/x", from_rev=3)["created"] == {"name": "exp/x", "from_rev": 3}
    assert s.create_branch("exp/y")["created"] == {"name": "exp/y"}
    assert s.delete_branch("exp/x") == {"deleted": "exp/x"}
    assert s.append_events("demo", "feedback/events/a.jsonl", ["{}"], branch="exp/x") == {"appended": 1}
    assert worker.events == [("exp/x", {"ws": "demo", "src_path": "feedback/events/a.jsonl", "lines": ["{}"]})]
    assert s.put_backup("2026-12-01", "db.gz", b"zz", "application/gzip")["bytes"] == 2
    assert s.list_backups() == [{"day": "2026-12-01"}]
    assert s.get_backup("2026-12-01", "db.gz") == b"BACKUP"
    assert s.delete_backup("2026-12-01")["deleted"].endswith("2026-12-01")


def test_keepalive_getter_reuses_connection_and_raises_on_404(worker):
    g = C._KeepAliveGetter(C.ssl.create_default_context(), timeout=5)
    sha = next(iter(BLOBS))
    assert g.get(f"{worker.url}/blob/main/{sha}") == BLOBS[sha]
    assert g.get(f"{worker.url}/blob/main/{sha}?v=1") == BLOBS[sha]
    assert len(g.local.conns) == 1
    with pytest.raises(C.CentralError) as ei:
        g.get(f"{worker.url}/blob/main/{GONE}")
    assert ei.value.status == 404


def test_blob_cache_ensure_fetches_missing_and_reports_absent(worker, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GUJI_DATA_MISSING_BLOBS", raising=False)
    cache = C.BlobCache(tmp_path / "cache")
    first = next(iter(BLOBS))
    cache.put(first, BLOBS[first])
    with pytest.raises(C.CentralError, match="sha 不符"):
        cache.put(first, b"tampered")
    s = _src(worker)
    r = cache.ensure(s, list(BLOBS) + [GONE])
    assert r == {"have": 1, "fetched": 2, "missing": [GONE]}
    assert all(cache.has(x) for x in BLOBS) and cache.path(first).read_bytes() == BLOBS[first]
    assert "找不到 1 张图" in capsys.readouterr().err
    assert cache.ensure(s, list(BLOBS)) == {"have": 3, "fetched": 0, "missing": []}
    monkeypatch.setenv("GUJI_DATA_MISSING_BLOBS", "error")
    with pytest.raises(C.CentralError):
        cache.ensure(s, [GONE])


def test_pg_source_has_no_blobs():
    with pytest.raises(C.CentralError, match="R2"):
        C.PgSource(conn=None).fetch_blobs(["x"])
    assert "Postgres" in C.PgSource(conn=None, branch="exp/a").describe()
