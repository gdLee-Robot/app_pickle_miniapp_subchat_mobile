import base64
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
import app as mod  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = "abcd2345efgh6789"
SID = "v2_43332535ae82366dca4dd1e7958596afa70cbf6a"


class _Resp:
    def __init__(self, body=b""):
        self._b = body

    def read(self, n=-1):
        return self._b if n < 0 else self._b[:n]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSupabase:
    """In-memory sync_store honoring sync_code eq, quoted or= keyset, order, limit, x-sync-id, Prefer."""

    def __init__(self):
        self.rows = {}
        self.down = False
        self.status = None  # force HTTP status for writes
        self.calls = 0
        self.deletes = []  # DELETE urls

    def __call__(self, req, timeout=None):
        self.calls += 1
        if self.down:
            raise urllib.error.URLError("network down")
        u = urllib.parse.urlparse(req.full_url)
        q = urllib.parse.parse_qs(u.query)
        hdr = {k.lower(): v for k, v in req.headers.items()}
        sid = hdr.get("x-sync-id", "")
        method = req.get_method()
        if method == "POST":
            if self.status:
                raise urllib.error.HTTPError(req.full_url, self.status, "x", {}, None)
            rows = json.loads(req.data.decode())
            ignore = "ignore-duplicates" in hdr.get("prefer", "")
            for r in rows:
                if r["sync_code"] != sid:
                    raise urllib.error.HTTPError(req.full_url, 403, "rls", {}, None)
            for r in rows:
                if ignore and r["id"] in self.rows:
                    continue
                self.rows[r["id"]] = dict(r)
            return _Resp()
        want = q["sync_code"][0][3:]
        if want != sid:  # RLS: nothing visible under another x-sync-id
            return _Resp(b"[]") if method == "GET" else _Resp()
        if method == "DELETE":
            self.deletes.append(req.full_url)
            ids = None
            if "id" in q:
                ids = {re.sub(r"\\(.)", r"\1", x) for x in re.findall(r'"((?:[^"\\]|\\.)*)"', q["id"][0])}
            for k in [k for k, r in self.rows.items() if r["sync_code"] == want and (ids is None or k in ids)]:
                del self.rows[k]
            return _Resp()
        rows = [r for r in self.rows.values() if r["sync_code"] == want]
        if "or" in q:
            m = re.match(r'^\(updated_at\.gt\.(-?\d+),and\(updated_at\.eq\.(-?\d+),id\.gt\."((?:[^"\\]|\\.)*)"\)\)$', q["or"][0])
            assert m, "or= not in quoted form: " + q["or"][0]
            t, t2, rid = int(m.group(1)), int(m.group(2)), re.sub(r"\\(.)", r"\1", m.group(3))
            assert t == t2
            rows = [r for r in rows if r["updated_at"] > t or (r["updated_at"] == t and r["id"] > rid)]
        rows.sort(key=lambda r: (r["updated_at"], r["id"]))
        rows = rows[: int(q.get("limit", ["1000"])[0])]
        return _Resp(json.dumps(rows).encode())


def v1_seal(code, text):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = hashlib.pbkdf2_hmac("sha256", code.encode(), b"pickle-subchat-v1", 60000, 32)
    iv = os.urandom(12)
    return "enc1:" + base64.b64encode(iv + AESGCM(key).encrypt(iv, text.encode(), None)).decode()


def durl(raw, mime="text/plain"):
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        mod.DB_PATH = os.path.join(self.tmp, "s.db")
        mod._flusher_started = True  # no timer thread in tests
        mod._last_pull_ts = 0.0
        mod._mig_retry_at = 0.0
        self.fake = FakeSupabase()
        p = mock.patch("urllib.request.urlopen", self.fake)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.c = mod.app.test_client()
        self.addCleanup(self.wait_pull)  # runs first: no background pull outlives its test
        # tests see the old synchronous behaviour; RoomOpenTests stops this patch to test the real thread
        self.kp = mock.patch.object(mod, "kick_pull", self.sync_kick)
        self.kp.start()
        self.addCleanup(self.kp.stop)

    @staticmethod
    def sync_kick():
        if time.time() - mod._last_pull_ts >= 1.5:
            mod._bg_pull()

    def wait_pull(self):
        t = mod._pull_thread
        if t:
            t.join(10)

    def open_room(self, rid="r1"):
        """get_room pulls in the background now: finish a pull first, then open the room."""
        self.wait_pull()  # an earlier get may still have a pull running that missed new rows
        mod._last_pull_ts = 0.0
        mod.kick_pull()
        self.wait_pull()
        return self.c.get(f"/api/room/{rid}")

    def meta(self, k, d=""):
        with mod.db() as conn:
            return mod._get_meta(conn, k, d)

    def set_meta(self, k, v):
        with mod.db() as conn:
            mod._set_meta(conn, k, v)
            conn.commit()

    def code(self):
        self.c.get("/api/sync/info")
        return self.meta("sync_code_v2")

    def pull(self):
        self.wait_pull()
        mod._last_pull_ts = 0.0
        with mod.db() as conn:
            mod.pull_from_supabase(conn, force=True)

    def mkroom(self, rid="r1"):
        self.assertTrue(self.c.post("/api/rooms", json={"id": rid, "title": "T"}).json["ok"])

    def remote_row(self, code, kind, suffix, obj, ts):
        sid = mod.sid_of(code)
        rid = f"{kind}:{sid}:{suffix}"
        self.fake.rows[rid] = {"id": rid, "sync_code": sid, "kind": kind, "updated_at": ts,
                               "data": mod.seal(code, rid, json.dumps(obj))}


class Tests(Base):
    def test_a_vectors(self):
        self.assertEqual(mod.sid_of(CODE), SID)
        self.assertEqual(mod.key_of(CODE).hex(), "e6efa23b74a3bbe0ab0aca87f029a85971a3bab9dbf8228f906cf6be5e93284f")
        with mock.patch("os.urandom", return_value=bytes(range(12))):
            s = mod.seal(CODE, f"msg:{SID}:g1", '{"id":"g1","t":"hi"}')
        self.assertEqual(s, "enc2:AAECAwQFBgcICQoLwVxG816b+Dc8YAWhXQQ9+AvWk4yz5Jeu3Sh3KF4p/MKf5pRj")
        self.assertEqual(mod.open_(CODE, f"msg:{SID}:g1", s), '{"id":"g1","t":"hi"}')
        self.assertIsNone(mod.open_(CODE, f"msg:{SID}:g2", s))
        self.assertEqual(mod.display_code(CODE), "abcd-2345-efgh-6789")

    def test_b_fresh_install(self):
        j = self.c.get("/api/sync/info").json
        self.assertNotIn("sync_code", j)
        self.assertEqual(len(self.meta("sync_code_v2")), 32)
        self.assertTrue(mod.valid_code(self.meta("sync_code_v2")))
        self.assertFalse(mod.valid_code(CODE))  # a 16-char v2 code is no longer valid
        self.assertEqual((j["mig_skipped"], j["crypto_ok"]), (0, True))
        self.assertEqual(self.fake.calls, 0)
        with open(os.path.join(HERE, "app.py"), encoding="utf-8") as f:
            src = f.read()
        # the old shared default exists only as a "never migrate" marker, not as a fallback code
        self.assertEqual([l for l in src.splitlines() if "pklvmq7b" in l], ['LEGACY_SHARED = {"pklvmq7b"}  # old v1 default shared by every install: never copy or delete its rows'])
        self.assertNotIn("DEFAULT_CODE", src)
        self.assertNotIn("DEFAULT_SYNC_CODE", src)

    def _legacy(self, corrupt):
        self.c.get("/api/sync/info")  # create schema
        legacy = "pkl7x2q9"
        self.set_meta("sync_code_v2", "")
        self.set_meta("sync_code", legacy)
        for kind, suf, obj in (("room", "r1", {"id": "r1", "title": "Old", "at": 5}),
                               ("msg", "m1", {"id": "m1", "room_id": "r1", "r": "u", "t": "hello", "at": 6, "seq": 1})):
            rid = f"{kind}:{legacy}:{suf}"
            self.fake.rows[rid] = {"id": rid, "sync_code": legacy, "kind": kind, "updated_at": 10,
                                   "data": v1_seal(legacy, json.dumps(obj))}
        if corrupt:
            self.fake.rows[f"msg:{legacy}:bad"] = {"id": f"msg:{legacy}:bad", "sync_code": legacy, "kind": "msg",
                                                   "updated_at": 11, "data": "enc1:AAAAAAAAAAAAAAAAAAAAAAAA"}
        return legacy

    def _info_after_migration(self):
        self.c.get("/api/sync/info")
        mod._mig_thread.join(10)
        return self.c.get("/api/sync/info").json

    def test_c_migration(self):
        legacy = self._legacy(False)
        j = self._info_after_migration()
        code = self.meta("sync_code_v2")
        self.assertTrue(mod.valid_code(code))
        self.assertEqual((j["mig_skipped"], self.meta("mig_pending_v2")), (0, ""))
        sid = mod.sid_of(code)
        self.assertEqual(sorted(self.fake.rows), [f"msg:{sid}:m1", f"room:{sid}:r1"])
        r = self.fake.rows[f"msg:{sid}:m1"]
        self.assertEqual(json.loads(mod.open_(code, r["id"], r["data"]))["t"], "hello")
        self.assertFalse([r for r in self.fake.rows.values() if r["sync_code"] == legacy])

    def test_c_migration_corrupt_keeps_legacy(self):
        legacy = self._legacy(True)
        j = self._info_after_migration()
        self.assertEqual(j["mig_skipped"], 1)
        self.assertTrue(mod.valid_code(self.meta("sync_code_v2")))
        self.assertEqual(len([r for r in self.fake.rows.values() if r["sync_code"] == legacy]), 3)
        self.assertEqual(len([r for r in self.fake.rows.values() if r["sync_code"] != legacy]), 2)

    def test_c_migration_network_down_resumes_with_same_code(self):
        self._legacy(False)
        self.fake.down = True
        self._info_after_migration()
        self.assertEqual(self.meta("sync_code_v2"), "")
        pending = self.meta("mig_pending_v2")
        self.assertTrue(mod.valid_code(pending))
        self.assertGreater(mod._mig_retry_at, mod.time.time())  # retry is scheduled, not lost
        self.fake.down = False
        mod._mig_retry_at = 0.0
        self._info_after_migration()
        self.assertEqual(self.meta("sync_code_v2"), pending)

    def test_d_sealed_push_outbox_flush(self):
        code = self.code()
        self.mkroom()
        j = self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "secret text", "at": 1000}).json
        self.assertEqual(j["seq"], 1)
        rid = f"msg:{mod.sid_of(code)}:m1"
        row = self.fake.rows[rid]
        self.assertTrue(row["data"].startswith("enc2:"))
        self.assertNotIn("secret", json.dumps(self.fake.rows))
        self.assertEqual(json.loads(mod.open_(code, rid, row["data"]))["t"], "secret text")
        self.fake.down = True
        self.c.post("/api/message", json={"id": "m2", "room_id": "r1", "t": "offline", "at": 2000})
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 1)
        self.assertNotIn(f"msg:{mod.sid_of(code)}:m2", self.fake.rows)
        self.fake.down = False
        mod.flush_outbox()
        self.assertIn(f"msg:{mod.sid_of(code)}:m2", self.fake.rows)
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 0)
        # 4xx is not queued
        self.fake.status = 403
        self.c.post("/api/message", json={"id": "m3", "room_id": "r1", "t": "x", "at": 3000})
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 0)
        # duplicate id keeps the first seq
        self.fake.status = None
        self.assertEqual(self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "again"}).json["seq"], 1)

    def test_d_seal_failure_goes_to_outbox_not_plaintext(self):
        code = self.code()
        with mock.patch.object(mod, "seal", side_effect=RuntimeError("boom")):
            mod.push_rows(code, [("room", "x", {"id": "x", "title": "plain!"}, 1)])
        self.assertEqual(self.fake.rows, {})
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 1)
        mod.flush_outbox()
        (row,) = self.fake.rows.values()
        self.assertTrue(row["data"].startswith("enc2:"))

    def test_e_skew_and_tombstones(self):
        code = self.code()
        T = 10_000_000
        p = mock.patch.object(mod, "_now_ms", return_value=T)  # the phone's own rd row must not move the cursor past T
        p.start()
        self.addCleanup(p.stop)
        self.set_meta("last_pull_at", T)
        self.remote_row(code, "room", "r1", {"id": "r1", "title": "R", "at": T - 130000}, T - 130000)
        self.remote_row(code, "msg", "m1", {"id": "m1", "room_id": "r1", "r": "a", "t": "old", "at": T - 120000, "seq": 9},
                        T - 120000)
        self.pull()
        j = self.c.get("/api/room/r1").json
        self.assertEqual([m["t"] for m in j["msgs"]], ["old"])
        self.assertEqual(j["msgs"][0]["seq"], 1)  # seq assigned locally
        rev1 = j["rev"]
        self.assertGreater(rev1, 0)
        # remote edit of an existing message overwrites content, keeps seq
        self.remote_row(code, "msg", "m1", {"id": "m1", "room_id": "r1", "r": "a", "t": "new", "react": "x", "at": T, "seq": 9},
                        T - 60000)
        self.pull()
        m = self.c.get("/api/room/r1").json["msgs"][0]
        self.assertEqual((m["t"], m["react"], m["seq"]), ("new", "x", 1))
        # delete then old msg row is re-read in the overlap window: no resurrection
        self.remote_row(code, "del", "msg:m1", {"kind": "msg", "id": "m1"}, T + 1000)
        self.pull()
        self.assertEqual(self.c.get("/api/room/r1").json["msgs"], [])
        self.pull()
        self.assertEqual(self.c.get("/api/room/r1").json["msgs"], [])
        self.assertEqual(self.meta("pull_open_fail"), "0")

    def test_e_unopenable_rows_counted_and_pagination(self):
        code = self.code()
        mod.PAGE_SIZE = 2
        self.addCleanup(setattr, mod, "PAGE_SIZE", 500)
        for i in range(5):
            self.remote_row(code, "room", f"r{i}", {"id": f"r{i}", "title": f"T{i}", "at": i}, 100 + i)
        sid = mod.sid_of(code)
        self.fake.rows[f"room:{sid}:bad"] = {"id": f"room:{sid}:bad", "sync_code": sid, "kind": "room",
                                             "updated_at": 50, "data": "enc2:AAAA"}
        self.pull()
        self.assertEqual(len(self.c.get("/api/rooms").json["rooms"]), 5)
        self.assertEqual(self.meta("pull_open_fail"), "1")

    def test_f_file_roundtrip(self):
        code = self.code()
        self.mkroom()
        raw = b"hello \x00\x01 file"
        name = "보고서 final.txt"
        r = self.c.post("/api/file", json={"id": "f1", "room_id": "r1", "name": name, "data_url": durl(raw), "at": 5})
        self.assertEqual(r.json["size"], len(raw))
        rid = f"file:{mod.sid_of(code)}:f1"
        self.assertEqual(json.loads(mod.open_(code, rid, self.fake.rows[rid]["data"]))["name"], name)
        g = self.c.get("/api/file/f1")
        self.assertEqual(g.data, raw)
        self.assertIn("filename*=UTF-8''" + urllib.parse.quote(name, safe=""), g.headers["Content-Disposition"])
        self.assertTrue(g.headers["Content-Disposition"].startswith("attachment"))
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "", "at": 6,
                                          "file": {"id": "f1", "name": name, "size": len(raw), "mime": "text/plain"}})
        self.assertEqual(self.c.get("/api/room/r1").json["msgs"][0]["file"]["id"], "f1")
        st = self.c.get("/api/storage").json
        self.assertEqual((st["file_count"], st["file_bytes"]), (1, len(raw)))
        rev = self.c.get("/api/room/r1").json["rev"]
        self.assertTrue(self.c.delete("/api/file/f1").json["ok"])
        j = self.c.get("/api/room/r1").json
        self.assertNotIn("file", j["msgs"][0])
        self.assertGreater(j["rev"], rev)
        self.assertEqual(self.c.get("/api/file/f1").status_code, 404)
        self.assertIn(f"del:{mod.sid_of(code)}:file:f1", self.fake.rows)

    def test_f_limits(self):
        self.code()
        big = self.c.post("/api/file", json={"id": "f2", "name": "b", "data_url": durl(b"x" * (150 * 1024 + 1))})
        self.assertEqual((big.status_code, big.json["error"]), (413, "too_large"))
        ok = self.c.post("/api/file", json={"id": "f3", "name": "b", "data_url": durl(b"x" * (150 * 1024))})
        self.assertEqual(ok.status_code, 200)
        bad = self.c.post("/api/file", json={"id": "f4", "name": "b", "data_url": "data:text/plain;base64,@@@@"})
        self.assertEqual(bad.status_code, 400)
        bad = self.c.post("/api/image", json={"id": "i1", "data_url": "data:image/png;base64,@@@@"})
        self.assertEqual(bad.status_code, 400)
        big = self.c.post("/api/image", json={"id": "i2", "data_url": durl(b"x" * (5 * 1024 * 1024 + 1), "image/png")})
        self.assertEqual(big.status_code, 413)
        ok = self.c.post("/api/image", json={"id": "i3", "room_id": "r1", "data_url": durl(b"\x89PNG", "image/png")})
        self.assertEqual(ok.json["size"], 4)
        self.assertEqual(self.c.get("/api/image/i3").data, b"\x89PNG")

    def test_g_pending_reply(self):
        self.code()
        self.mkroom()
        rev0 = self.c.get("/api/room/r1").json["rev"]
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "question", "at": 1000})
        p = self.c.get("/api/pending").json["pending"]
        self.assertEqual(p, [{"room_id": "r1", "title": "T",
                              "messages": [{"id": "m1", "t": "question", "imgs": [], "file": {}, "at": 1000}]}])
        self.assertTrue(self.c.post("/api/typing", json={"room_id": "r1", "seconds": 0}).json["ok"])
        r = self.c.post("/api/reply", json={"room_id": "r1", "id": "a1", "text": "answer", "at": 2000}).json
        self.assertEqual(r["seq"], 2)
        self.assertEqual(self.c.get("/api/pending").json["pending"], [])
        j = self.c.get("/api/room/r1").json
        self.assertEqual([m["t"] for m in j["msgs"]], ["question", "answer"])
        self.assertGreater(j["rev"], rev0)
        self.assertEqual(self.c.get("/api/rooms").json["rooms"][0]["rev"], j["rev"])
        self.c.post("/api/react", json={"id": "a1", "react": "x"})
        self.assertGreater(self.c.get("/api/room/r1").json["rev"], j["rev"])

    def test_new_code_v2_to_v2(self):
        code = self.code()
        self.mkroom()
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "keep", "at": 1})
        r = self.c.post("/api/sync/new_code")
        self.assertTrue(r.json["ok"])
        new = self.meta("sync_code_v2")
        self.assertNotEqual(new, code)
        self.assertNotIn("sync_code", r.json)
        old_rows = [x for x in self.fake.rows.values() if x["sync_code"] == mod.sid_of(code)]
        self.assertEqual([x["id"] for x in old_rows], [f"rvk:{mod.sid_of(code)}:0"])
        self.assertIn("at", json.loads(mod.open_(code, old_rows[0]["id"], old_rows[0]["data"])))
        rid = f"msg:{mod.sid_of(new)}:m1"
        self.assertEqual(json.loads(mod.open_(new, rid, self.fake.rows[rid]["data"]))["t"], "keep")
        self.fake.down = True
        r = self.c.post("/api/sync/new_code")
        self.assertEqual((r.status_code, r.json["ok"]), (500, False))


def pc_preq(fake, t, nonce, name="PC-1"):
    """Fake PC: post a preq under the temp code t. Returns the PC's X25519 private key."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

    priv = X25519PrivateKey.generate()
    pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    ps = mod.pair_sid(t)
    rid = f"preq:{ps}:{nonce}"
    obj = {"pub": base64.b64encode(pub).decode(), "name": name, "nonce": nonce}
    fake.rows[rid] = {"id": rid, "sync_code": ps, "kind": "preq", "updated_at": 1,
                      "data": mod._seal_k(mod.pair_key(t), rid, json.dumps(obj))}
    return priv


class ReviewFixTests(Base):
    def test_shared_legacy_code_never_copied_or_deleted(self):
        self.c.get("/api/sync/info")
        self.set_meta("sync_code_v2", "")
        self.set_meta("sync_code", "pklvmq7b")
        rid = "room:pklvmq7b:other"  # another user's row under the old shared default
        self.fake.rows[rid] = {"id": rid, "sync_code": "pklvmq7b", "kind": "room", "updated_at": 1,
                               "data": v1_seal("pklvmq7b", json.dumps({"id": "other", "title": "Not mine"}))}
        self.fake.calls = 0
        j = self.c.get("/api/sync/info").json
        code = self.meta("sync_code_v2")
        self.assertTrue(mod.valid_code(code))
        self.assertEqual((self.meta("sync_code"), j["mig_skipped"], self.fake.calls), ("", 0, 0))
        self.assertEqual(list(self.fake.rows), [rid])  # nothing copied, nothing deleted

    def test_direct_write_drops_queued_older_version(self):
        code = self.code()
        self.fake.down = True
        self.c.post("/api/rooms", json={"id": "r1", "title": "v1"})
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 1)
        self.fake.down = False
        self.c.post("/api/rooms", json={"id": "r1", "title": "v2"})
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 0)
        mod.flush_outbox()
        rid = f"room:{mod.sid_of(code)}:r1"
        self.assertEqual(json.loads(mod.open_(code, rid, self.fake.rows[rid]["data"]))["title"], "v2")

    def test_tombstone_survives_revoke(self):
        self.code()
        self.mkroom()
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "x", "at": 1})
        self.fake.down = True
        self.c.delete("/api/message/m1")
        self.fake.down = False
        self.assertTrue(self.c.post("/api/sync/new_code").json["ok"])  # drops the queued del
        self.assertTrue(self.c.post("/api/sync/push_all").json["ok"])
        self.assertIn(f"del:{mod.sid_of(self.meta('sync_code_v2'))}:msg:m1", self.fake.rows)

    def test_foreign_plain_outbox_row_stays_queued(self):
        self.code()
        mod._outbox_put({"id": "room:v2_other:x", "sync_code": "v2_other", "kind": "room", "updated_at": 1,
                         "data": "{}", "plain": True})
        mod.flush_outbox()
        self.assertEqual(self.fake.rows, {})
        self.assertEqual(self.c.get("/api/sync/info").json["outbox"], 1)

    def test_migration_deletes_only_read_ids(self):
        code = self.code()
        self.mkroom()
        self.c.post("/api/sync/new_code")
        self.assertTrue(self.fake.deletes and all("id=in." in u for u in self.fake.deletes))

    def test_push_all_never_overwrites_cloud_rows(self):
        code = self.code()
        self.mkroom()
        self.remote_row(code, "room", "r1", {"id": "r1", "title": "Cloud", "at": 1}, 5)
        self.assertTrue(self.c.post("/api/sync/push_all").json["ok"])
        rid = f"room:{mod.sid_of(code)}:r1"
        self.assertEqual(json.loads(mod.open_(code, rid, self.fake.rows[rid]["data"]))["title"], "Cloud")

    def test_only_passive_images_inline(self):
        self.code()
        self.c.post("/api/image", json={"id": "i1", "data_url": durl(b"<svg/>", "image/svg+xml")})
        self.c.post("/api/image", json={"id": "i2", "data_url": durl(b"\x89PNG", "image/png")})
        g = self.c.get("/api/image/i1")
        self.assertEqual(g.headers["Content-Type"], "application/octet-stream")
        self.assertTrue(g.headers["Content-Disposition"].startswith("attachment"))
        self.assertEqual(g.headers["X-Content-Type-Options"], "nosniff")
        g = self.c.get("/api/image/i2")
        self.assertEqual(g.headers["Content-Type"], "image/png")
        self.assertNotIn("Content-Disposition", g.headers)
        self.c.post("/api/file", json={"id": "f1", "name": "a.html", "data_url": durl(b"<b>", "text/html")})
        self.assertEqual(self.c.get("/api/file/f1").headers["Content-Type"], "application/octet-stream")


class PairTests(Base):
    def setUp(self):
        super().setUp()
        self.code()
        self.out = []  # every API response text, to prove the secret never leaks

    def api(self, method, path, **kw):
        r = getattr(self.c, method)(path, **kw)
        self.out.append(r.get_data(as_text=True))
        return r.json

    def start(self):
        j = self.api("post", "/api/pair/start")
        return j, mod.norm_code(j["code"])

    def rows_of(self, t):
        ps = mod.pair_sid(t)
        return [r for r in self.fake.rows.values() if r["sync_code"] == ps]

    def assert_clean(self, t):
        self.assertEqual(self.rows_of(t), [])
        self.assertEqual(self.meta("pair_state"), "")

    def at(self, delta):
        real = mod.time.time()
        return mock.patch("time.time", lambda: real + delta)

    def adv(self, secs):
        """Poll status every 15 s of fake time up to secs (the page keeps polling, so it is never stale)."""
        s = None
        for d in list(range(15, secs, 15)) + [secs]:
            with self.at(d):
                s = self.api("get", "/api/pair/status")
            if s["state"] == "ended":
                break
        return s

    def test_start_and_rotation(self):
        j, t = self.start()
        self.assertTrue(re.fullmatch(r"[a-z2-9]{8}", j["code"]))
        self.assertEqual(j["expires_in"], 60)
        (r,) = self.rows_of(t)
        self.assertEqual(r["id"], f"pready:{mod.pair_sid(t)}:0")
        self.assertIn("exp", json.loads(mod._open_k(mod.pair_key(t), r["id"], r["data"])))
        s = self.api("get", "/api/pair/status")
        self.assertEqual((s["state"], s["code"]), ("waiting", j["code"]))
        s = self.adv(61)
        t2 = mod.norm_code(s["code"])
        self.assertNotEqual(t2, t)
        self.assertEqual(self.rows_of(t), [])
        (r2,) = self.rows_of(t2)
        self.assertEqual(r2["kind"], "pready")
        # a new start replaces the previous session's rows too
        _, t3 = self.start()
        self.assertEqual(self.rows_of(t2), [])
        self.assertEqual(len(self.rows_of(t3)), 1)

    def test_request_timeout_freezes_rotation(self):
        _, t = self.start()
        pc_preq(self.fake, t, "ab" * 16)
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "request")
        self.assertEqual(self.adv(50)["state"], "request")  # rotation is frozen while a request is pending
        self.assertEqual(len(self.rows_of(t)), 2)
        s = self.adv(61)
        self.assertEqual((s["state"], s["reason"]), ("ended", "timeout"))
        self.assert_clean(t)

    def test_approve_pack_done(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF

        _, t = self.start()
        nonce = "ab" * 16
        priv = pc_preq(self.fake, t, nonce, "my laptop")
        s = self.api("get", "/api/pair/status")
        self.assertEqual((s["state"], s["name"]), ("request", "my laptop"))
        self.assertTrue(self.api("post", "/api/pair/answer", json={"approve": True})["ok"])
        ps = mod.pair_sid(t)
        rid = f"pres:{ps}:{nonce}"
        d = json.loads(mod._open_k(mod.pair_key(t), rid, self.fake.rows[rid]["data"]))
        self.assertTrue(d["ok"])
        shared = priv.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(d["eph"])))
        k = HKDF(algorithm=hashes.SHA256(), length=32, salt=ps.encode(), info=b"pickle-subchat-pair-v1").derive(shared)
        raw = base64.b64decode(d["box"])
        secret = AESGCM(k).decrypt(raw[:12], raw[12:], nonce.encode()).decode()
        self.assertEqual(secret, self.meta("sync_code_v2"))
        self.assertEqual(len(secret), 32)
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "approved")
        pid = f"pack:{ps}:{nonce}"
        self.fake.rows[pid] = {"id": pid, "sync_code": ps, "kind": "pack", "updated_at": 2,
                               "data": mod._seal_k(mod.pair_key(t), pid, "{}")}
        self.assertEqual(self.api("get", "/api/pair/status"), {"ok": True, "state": "ended", "reason": "done"})
        self.assert_clean(t)
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "idle")
        # the old temp code is dead: a late request is never answered
        pc_preq(self.fake, t, "cd" * 16)
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "idle")
        self.assertEqual([r["kind"] for r in self.rows_of(t)], ["preq"])
        self.assertFalse(self.api("post", "/api/pair/answer", json={"approve": True})["ok"])
        self.assertEqual([r["kind"] for r in self.rows_of(t)], ["preq"])
        self.assertFalse(self.api("get", "/api/sync/info")["pair_active"])
        for text in self.out:
            self.assertNotIn(secret, text)

    def test_approved_without_pack_times_out(self):
        _, t = self.start()
        pc_preq(self.fake, t, "ab" * 16)
        self.api("get", "/api/pair/status")
        self.api("post", "/api/pair/answer", json={"approve": True})
        s = self.adv(61)
        self.assertEqual((s["state"], s["reason"]), ("ended", "unconfirmed"))
        self.assert_clean(t)

    def test_reject(self):
        _, t = self.start()
        pc_preq(self.fake, t, "ab" * 16)
        self.api("get", "/api/pair/status")
        self.assertTrue(self.api("post", "/api/pair/answer", json={"approve": False})["ok"])
        ps = mod.pair_sid(t)
        rid = f"pres:{ps}:{'ab' * 16}"
        self.assertEqual(json.loads(mod._open_k(mod.pair_key(t), rid, self.fake.rows[rid]["data"])), {"ok": False})
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "rejecting")
        s = self.adv(11)
        self.assertEqual((s["state"], s["reason"]), ("ended", "rejected"))
        self.assert_clean(t)

    def test_multi_and_cancel(self):
        _, t = self.start()
        pc_preq(self.fake, t, "ab" * 16)
        pc_preq(self.fake, t, "cd" * 16)
        s = self.api("get", "/api/pair/status")
        self.assertEqual((s["state"], s["reason"]), ("ended", "multi"))
        self.assert_clean(t)
        _, t = self.start()
        pc_preq(self.fake, t, "ab" * 16)
        self.api("get", "/api/pair/status")
        self.assertTrue(self.api("get", "/api/sync/info")["pair_active"])
        self.assertTrue(self.api("post", "/api/pair/cancel")["ok"])
        self.assert_clean(t)
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "idle")

    def test_junk_and_wrong_key_rows_are_ignored(self):
        _, t = self.start()
        ps = mod.pair_sid(t)
        rid = f"preq:{ps}:x"  # sealed with another key
        self.fake.rows[rid] = {"id": rid, "sync_code": ps, "kind": "preq", "updated_at": 1,
                               "data": mod._seal_k(mod.pair_key("aaaaaaaa"), rid, "{}")}
        rid2 = f"preq:{ps}:y"  # bad public key length
        self.fake.rows[rid2] = {"id": rid2, "sync_code": ps, "kind": "preq", "updated_at": 1,
                                "data": mod._seal_k(mod.pair_key(t), rid2, json.dumps({"pub": "AAAA", "nonce": "y"}))}
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "waiting")
        self.assertFalse(self.api("post", "/api/pair/answer", json={"approve": True})["ok"])

    def test_cleanup_retry_and_stale_state(self):
        _, t = self.start()
        self.fake.down = True
        self.api("post", "/api/pair/cancel")
        self.assertEqual({e["ps"] for e in json.loads(self.meta("pair_cleanup"))}, {mod.pair_sid(t)})
        self.assertEqual(self.meta("pair_state"), "")
        self.fake.down = False
        self.assertEqual(len(self.rows_of(t)), 1)
        self.pull()
        self.assertEqual(self.rows_of(t), [])
        left = json.loads(self.meta("pair_cleanup"))  # only the +90 s second delete is left
        self.assertEqual(len(left), 1)
        self.assertGreater(left[0]["due"], mod.time.time())
        # leftover state older than 30 s is removed on the first request after a restart
        _, t = self.start()
        with self.at(200):
            mod._pair_started.clear()
            self.api("get", "/api/sync/info")
        self.assert_clean(t)

    def test_second_preq_after_approval_is_ignored(self):
        _, t = self.start()
        ps = mod.pair_sid(t)
        pc_preq(self.fake, t, "ab" * 16)
        self.api("get", "/api/pair/status")
        self.api("post", "/api/pair/answer", json={"approve": True})
        pc_preq(self.fake, t, "cd" * 16)
        self.assertEqual(self.api("get", "/api/pair/status")["state"], "approved")
        self.assertNotIn(f"pres:{ps}:{'cd' * 16}", self.fake.rows)
        pid = f"pack:{ps}:{'ab' * 16}"
        self.fake.rows[pid] = {"id": pid, "sync_code": ps, "kind": "pack", "updated_at": 2,
                               "data": mod._seal_k(mod.pair_key(t), pid, "{}")}
        s = self.api("get", "/api/pair/status")
        self.assertEqual((s["state"], s["reason"]), ("ended", "done"))
        self.assert_clean(t)

    def test_no_poll_for_31s_drops_session(self):
        _, t = self.start()
        with self.at(31):
            with mod.db() as conn:
                mod._pair_maintenance(conn)
        self.assert_clean(t)

    def test_pair_sid_from_slow_key(self):
        self.assertEqual(mod.pair_sid("abcd2345"), "p2_" + hashlib.sha256(mod.pair_key("abcd2345")).hexdigest()[:40])

    def test_late_rows_removed_after_90s(self):
        _, t = self.start()
        ps = mod.pair_sid(t)
        pc_preq(self.fake, t, "ab" * 16)
        self.api("get", "/api/pair/status")
        self.api("post", "/api/pair/answer", json={"approve": True})
        pid = f"pack:{ps}:{'ab' * 16}"
        self.fake.rows[pid] = {"id": pid, "sync_code": ps, "kind": "pack", "updated_at": 2,
                               "data": mod._seal_k(mod.pair_key(t), pid, "{}")}
        self.assertEqual(self.api("get", "/api/pair/status")["reason"], "done")
        self.assertEqual([e["ps"] for e in json.loads(self.meta("pair_cleanup"))], [ps])
        pc_preq(self.fake, t, "cd" * 16)  # orphan row posted after done
        self.assertEqual(len(self.rows_of(t)), 1)
        with self.at(91):
            with mod.db() as conn:
                mod._pair_maintenance(conn)
        self.assertEqual(self.rows_of(t), [])
        self.assertEqual(json.loads(self.meta("pair_cleanup")), [])

    def test_secret_never_in_responses(self):
        secret = self.meta("sync_code_v2")
        self.mkroom()
        for path in ("/api/sync/info", "/api/load", "/api/rooms", "/api/storage"):
            self.api("get", path)
        self.api("post", "/api/sync/new_code")
        new = self.meta("sync_code_v2")
        self.api("get", "/api/sync/info")
        for text in self.out:
            self.assertNotIn(secret, text)
            self.assertNotIn(new, text)
            self.assertNotIn(mod.display_code(secret), text)
            self.assertNotIn(mod.display_code(new), text)


class ProfileTests(Base):
    def test_validation(self):
        for ok in ("조영재", "Pickle Bot", "가" * 30):
            self.assertEqual(mod.valid_pickle_name(ok), ok)
        self.assertEqual(mod.valid_pickle_name("  조영재 "), "조영재")
        for bad in ("", "   ", "가" * 31, "내 이름은 조영재야.", "조영재!", "a\nb", "\u200b", "a?", "a。", 123, None, "네 이름", "이름"):
            self.assertIsNone(mod.valid_pickle_name(bad), repr(bad))

    def test_endpoint(self):
        code = self.code()
        with mock.patch.object(mod, "push_rows", return_value="ok") as pr:
            self.assertEqual(self.c.post("/api/profile", json={"name": "조영재"}).json, {"ok": True, "changed": True})
            self.assertEqual(pr.call_count, 1)
            c, specs = pr.call_args[0]
            self.assertEqual((c, specs[0][0], specs[0][1], specs[0][2]["name"]), (code, "prof", "pickle", "조영재"))
            self.assertEqual(f"{specs[0][0]}:{mod.sid_of(code)}:{specs[0][1]}", f"prof:{mod.sid_of(code)}:pickle")
            self.assertEqual(self.c.post("/api/profile", json={"name": "조영재"}).json, {"ok": True, "changed": False})
            self.assertEqual(pr.call_count, 1)
            r = self.c.post("/api/profile", json={"name": "나는 피클이야."})
            self.assertEqual((r.status_code, r.json["error"]), (400, "invalid_name"))
            self.assertEqual(pr.call_count, 1)
        self.assertEqual(self.meta("pickle_name"), "조영재")
        self.assertEqual(self.c.get("/api/pcs").json["pickle_name"], "조영재")

    def test_non_object_body_and_push_failure(self):
        self.assertEqual(self.c.post("/api/profile", json=["x"]).status_code, 400)
        with mock.patch.object(mod, "push_rows", side_effect=RuntimeError("net")):
            self.assertEqual(self.c.post("/api/profile", json={"name": "Bot"}).json, {"ok": True, "changed": True})
        self.assertEqual(self.meta("pickle_name"), "Bot")

    def test_row_id_and_pcs_null(self):
        self.assertIsNone(self.c.get("/api/pcs").json["pickle_name"])
        self.c.post("/api/profile", json={"name": "Bot"})
        sid = mod.sid_of(self.meta("sync_code_v2"))
        self.assertEqual(self.fake.rows[f"prof:{sid}:pickle"]["kind"], "prof")


class FeedbackTests(Base):
    PNG = b"\x89PNG" + b"x" * 10
    JPG = b"\xff\xd8\xff" + b"y" * 10

    def img(self, raw, mime="image/png"):
        return {"name": "a", "mime": mime, "b64": base64.b64encode(raw).decode()}

    def test_bad_inputs(self):
        ok = [self.img(self.PNG)]
        cases = [
            ("   ", []), ("x" * 2001, []), ("hi", ok * 4),
            ("hi", [self.img(self.PNG, "image/gif")]),
            ("hi", [self.img(self.JPG, "image/png")]),
            ("hi", [self.img(b"")]),
            ("hi", [self.img(b"\x89PNG" + b"z" * (3 * 1024 * 1024))]),
            ("hi", [{"mime": "image/png", "b64": "!!!"}]),
        ]
        for text, imgs in cases:
            self.assertEqual(mod.send_feedback(text, imgs), {"ok": False, "error": "bad"})
            r = self.c.post("/api/feedback", json={"text": text, "images": imgs})
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self.fake.calls, 0)

    def test_success(self):
        seen = []

        def fake(req, timeout=None):
            seen.append((req.full_url, req.data, req.get_header("Content-type"), req.get_header("User-agent")))
            return _Resp(b'{"id":"a b"}')

        with mock.patch("urllib.request.urlopen", fake):
            r = self.c.post("/api/feedback", json={"text": "hello", "images": [self.img(self.PNG), self.img(self.JPG, "image/jpeg")]})
        self.assertEqual((r.status_code, r.json), (200, {"ok": True}))
        self.assertEqual(len(seen), 3)
        self.assertEqual(seen[0][0], mod.FEEDBACK_URL + "/feedback")
        self.assertEqual(json.loads(seen[0][1]), {"app": "PickleSubChat", "platform": "mobile", "ver": mod.APP_VERSION, "text": "hello", "images": 2})
        self.assertEqual(seen[0][2], "application/json")
        self.assertEqual(seen[1][0], mod.FEEDBACK_URL + "/feedback/img?id=a%20b&n=0")
        self.assertEqual((seen[1][1], seen[1][2]), (self.PNG, "image/png"))
        self.assertEqual(seen[2][0], mod.FEEDBACK_URL + "/feedback/img?id=a%20b&n=1")
        self.assertEqual((seen[2][1], seen[2][2]), (self.JPG, "image/jpeg"))
        for s in seen:
            self.assertEqual(s[3], "PickleSubChat/" + mod.APP_VERSION)

    def test_hangul_and_non_object_body(self):
        bodies = []
        with mock.patch("urllib.request.urlopen", lambda req, timeout=None: bodies.append(req.data) or _Resp(b'{"id":"1"}')):
            r = self.c.post("/api/feedback", json={"text": "가" * 2000, "images": []})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(chr(92) + "u", bodies[0].decode("utf-8"))
        self.assertEqual(self.c.post("/api/feedback", json=[1, 2]).status_code, 400)

    def test_network_error(self):
        def boom(req, timeout=None):
            raise urllib.error.URLError("down")

        with mock.patch("urllib.request.urlopen", boom):
            r = self.c.post("/api/feedback", json={"text": "hello", "images": []})
        self.assertEqual((r.status_code, r.json), (502, {"ok": False, "error": "network"}))


class UpdateCheckTests(Base):
    def run_check(self, body=b"9.9.9", url="/api/update/check", now=None, err=None):
        calls = []

        def fake(req, timeout=None):
            calls.append((req.full_url, timeout, req.get_header("User-agent")))
            if err:
                raise err
            return _Resp(body)

        with mock.patch("urllib.request.urlopen", fake), mock.patch.object(mod, "_now_ms", lambda: now or 1_000_000):
            r = self.c.get(url)
        return r, calls

    def test_newer_and_request(self):
        major, minor, patch = mod.APP_VERSION.split(".")
        latest = "%s.%s.%d" % (major, minor, int(patch) + 1)
        r, calls = self.run_check((latest + "\nignored").encode())
        self.assertEqual(r.json, {"ok": True, "current": mod.APP_VERSION, "latest": latest, "newer": True, "checked_at": 1_000_000})
        self.assertEqual(calls, [(mod.VERSION_URL, 6, "PickleSubChat/" + mod.APP_VERSION)])
        self.assertTrue(self.run_check(b"1.10.0\r\n")[0].json["newer"])

    def test_same_or_older_not_newer(self):
        for body in (mod.APP_VERSION.encode(), b"1.1.9"):
            self.set_meta("upd_at", 0)
            r, _ = self.run_check(body, url="/api/update/check?force=1")
            self.assertEqual((r.json["ok"], r.json["newer"]), (True, False))

    def test_garbage_and_network_error(self):
        for body in (b"abc", b"1.2", b"", b"1.2.3.4", b"<html>"):
            r, _ = self.run_check(body, url="/api/update/check?force=1")
            self.assertEqual(r.json, {"ok": False, "error": "check_failed", "current": mod.APP_VERSION})
            self.assertEqual(r.status_code, 200)
        r, _ = self.run_check(err=urllib.error.URLError("down"), url="/api/update/check?force=1")
        self.assertEqual((r.status_code, r.json["ok"]), (200, False))

    def test_cache_and_force(self):
        self.assertTrue(self.run_check(b"1.3.0", now=1_000)[1])
        r, calls = self.run_check(b"2.0.0", now=1_000 + 86400 * 1000 - 1)
        self.assertEqual((calls, r.json["latest"], r.json["checked_at"]), ([], "1.3.0", 1_000))
        r, calls = self.run_check(b"2.0.0", url="/api/update/check?force=1", now=2_000)
        self.assertEqual((len(calls), r.json["latest"]), (1, "2.0.0"))
        r, calls = self.run_check(b"3.0.0", now=2_000 + 86400 * 1000)
        self.assertEqual((len(calls), r.json["latest"]), (1, "3.0.0"))

    def test_failed_auto_check_backoff(self):
        down = urllib.error.URLError("down")
        self.assertFalse(self.run_check(err=down, now=5_000)[0].json["ok"])
        r, calls = self.run_check(b"1.3.0", now=5_000 + 3600 * 1000 - 1)
        self.assertEqual((calls, r.json["ok"]), ([], False))
        r, calls = self.run_check(b"1.3.0", url="/api/update/check?force=1", now=5_000 + 10)
        self.assertEqual((len(calls), r.json["ok"]), (1, True))
        self.assertEqual(self.run_check(err=down, now=9_000_000)[0].json["ok"], True)  # fresh cache, no fetch
        self.set_meta("upd_latest", "")
        self.assertFalse(self.run_check(err=down, now=9_000_000)[0].json["ok"])
        r, calls = self.run_check(b"1.3.0", now=9_000_000 + 3600 * 1000)
        self.assertEqual((len(calls), r.json["ok"]), (1, True))


class PcListTests(Base):
    A, B = "a" * 12, "b" * 12

    def hb(self, code, suffix, obj, ts):
        self.remote_row(code, "hb", suffix, obj, ts)
        self.set_meta("last_pull_at", 0)  # test timestamps are far in the past: re-read everything

    def pcs(self):
        mod._last_pull_ts = 0.0  # skip the 1.5 s pull throttle
        return self.c.get("/api/pcs").json["pcs"]

    def test_apply_named_and_legacy(self):
        code = self.code()
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "  DESK\x07TOP  "}, 5_000_000)
        self.hb(code, "mobile", {"client": "mobile"}, 9_000_000)
        self.hb(code, "pc:zzz", {"client": "pc", "pc_id": "zzz", "name": "bad"}, 9_000_000)
        self.hb(code, "pc:" + self.B, {"client": "pc", "pc_id": self.A, "name": "mismatch"}, 9_000_000)
        self.hb(code, "pc:" + self.B, {"client": "mobile", "pc_id": self.B, "name": "m"}, 9_000_000)
        r = self.pcs()
        self.assertEqual([(x["pc_id"], x["name"], x["last_seen"], x["legacy"]) for x in r], [(self.A, "DESKTOP", 5_000_000, False)])
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "X" * 60}, 6_000_000)
        self.pull()
        r = self.pcs()[0]
        self.assertEqual((r["name"], r["last_seen"]), ("X" * 40, 6_000_000))
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "old"}, 1_000)  # older: no change
        self.pull()
        r = self.pcs()[0]
        self.assertEqual((r["name"], r["last_seen"]), ("X" * 40, 6_000_000))

    def test_legacy_rule(self):
        code = self.code()
        now = 10_000_000
        self.hb(code, "pc", {"client": "pc"}, now)
        r = self.pcs()
        self.assertEqual([(x["pc_id"], x["legacy"]) for x in r], [("", True)])
        # shown even next to a named PC (it may be another, old PC)
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "N"}, now + 60_000)
        self.assertEqual(sorted(x["pc_id"] for x in self.pcs()), ["", self.A])
        # a new PC's own legacy row (with pc_id) makes the unknown entry obsolete
        self.hb(code, "pc", {"client": "pc", "pc_id": self.A, "name": "N"}, now + 90_000)
        self.assertEqual([x["pc_id"] for x in self.pcs()], [self.A])

    def test_seen_at_is_phone_time(self):
        code = self.code()
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_000)
        t0 = mod._now_ms()
        r = self.pcs()[0]
        self.assertEqual(r["last_seen"], 5_000_000)
        self.assertLessEqual(abs(r["seen_at"] - t0), 5000)
        with mock.patch.object(mod, "_now_ms", return_value=r["seen_at"] + 999_000):
            self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_000)  # same ts
            self.assertEqual(self.pcs()[0]["seen_at"], r["seen_at"])
            self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_001)  # newer ts
            self.assertEqual(self.pcs()[0]["seen_at"], r["seen_at"] + 999_000)

    def test_off_heartbeat(self):
        code = self.code()
        pc = {"client": "pc", "pc_id": self.A, "name": "A"}
        self.hb(code, f"pc:{self.A}", pc, 5_000_000)
        self.assertFalse(self.pcs()[0]["off"])
        self.hb(code, f"pc:{self.A}", {**pc, "off": True}, 6_000_000)
        self.pull()
        self.assertTrue(self.pcs()[0]["off"])
        self.hb(code, f"pc:{self.A}", pc, 7_000_000)  # PC started again
        self.pull()
        self.assertFalse(self.pcs()[0]["off"])
        self.hb(code, f"pc:{self.A}", {**pc, "off": True}, 6_500_000)  # older off must not override
        self.pull()
        self.assertFalse(self.pcs()[0]["off"])
        self.hb(code, f"pc:{self.A}", {**pc, "off": "yes"}, 8_000_000)  # only a real true counts
        self.pull()
        self.assertFalse(self.pcs()[0]["off"])

    def test_off_column_migration(self):
        import sqlite3
        path = os.path.join(self.tmp, "old.db")
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE pcs (pc_id TEXT PRIMARY KEY, name TEXT DEFAULT '', last_seen INTEGER DEFAULT 0)")
        conn.execute("INSERT INTO pcs (pc_id, name, last_seen) VALUES ('x', 'old', 1)")
        mod._ensure_schema(conn)
        conn.commit()
        self.assertEqual(conn.execute("SELECT off, seen_at FROM pcs").fetchall(), [(0, 0)])
        mod._ensure_schema(conn)  # second run is a no-op
        conn.close()

    def test_kick(self):
        code = self.code()
        sid = mod.sid_of(code)
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_000)
        self.hb(code, "pc", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_000)  # new PC's legacy row
        self.hb(code, "pc:" + self.B, {"client": "pc", "pc_id": self.B, "name": "B"}, 5_000_000)
        self.assertEqual(len(self.pcs()), 2)
        for bad in ({}, {"pc_id": "xx"}, {"pc_id": ""}, {"pc_id": "c" * 12}):
            self.assertIn(self.c.post("/api/pcs/kick", json=bad).status_code, (400, 404))
        self.assertTrue(self.c.post("/api/pcs/kick", json={"pc_id": self.A}).json["ok"])
        self.assertEqual([x["pc_id"] for x in self.pcs()], [self.B])
        krid = f"kick:{sid}:{self.A}"
        self.assertEqual(self.fake.rows[krid]["kind"], "kick")
        self.assertEqual(json.loads(mod.open_(code, krid, self.fake.rows[krid]["data"]))["pc_id"], self.A)
        self.assertNotIn(f"hb:{sid}:pc:{self.A}", self.fake.rows)
        self.assertIn(f"hb:{sid}:pc:{self.B}", self.fake.rows)
        # the kicked id never comes back, whatever the timestamp (legacy or per-PC row)
        self.hb(code, "pc", {"client": "pc", "pc_id": self.A, "name": "A"}, 99_000_000_000_000)
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 99_000_000_000_000)
        self.assertEqual([x["pc_id"] for x in self.pcs()], [self.B])

    def test_kick_rejected_and_queued(self):
        code = self.code()
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_000)
        self.assertEqual(len(self.pcs()), 1)
        self.fake.status = 403
        r = self.c.post("/api/pcs/kick", json={"pc_id": self.A})
        self.assertEqual((r.status_code, r.json["ok"]), (502, False))
        self.assertEqual(len(self.pcs()), 1)  # still listed, can be retried
        self.fake.status = 503
        self.assertTrue(self.c.post("/api/pcs/kick", json={"pc_id": self.A}).json["ok"])  # queued
        self.assertEqual(self.pcs(), [])
        with mod.db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM outbox WHERE row_id LIKE 'kick:%'").fetchone()[0], 1)

    def test_kick_legacy_refused(self):
        code = self.code()
        self.hb(code, "pc", {"client": "pc"}, 5_000_000)
        self.assertEqual(len(self.pcs()), 1)
        self.assertEqual(self.c.post("/api/pcs/kick", json={"pc_id": ""}).status_code, 400)

    def test_new_code_clears_pcs(self):
        code = self.code()
        self.hb(code, f"pc:{self.A}", {"client": "pc", "pc_id": self.A, "name": "A"}, 5_000_000)
        self.assertEqual(len(self.pcs()), 1)
        self.assertTrue(self.c.post("/api/sync/new_code").json["ok"])
        self.assertEqual(self.pcs(), [])

    def test_sync_watch_has_no_secret(self):
        code = self.code()
        r = self.c.get("/api/sync/watch")
        self.assertEqual(r.json, {"sid": mod.sid_of(code), "sb_url": mod.SUPABASE_URL, "sb_key": mod.SUPABASE_KEY})
        self.assertNotIn(code, r.get_data(as_text=True))
        self.assertNotIn(mod.display_code(code), r.get_data(as_text=True))


class ReadSyncTests(Base):
    def setUp(self):
        super().setUp()
        self.t0 = mod._now_ms() + 1000  # rows newer than the room row the phone wrote itself

    def _read_at(self, rid="r1"):
        with mod.db() as conn:
            r = conn.execute("SELECT read_at FROM pc_reads WHERE room_id = ?", (rid,)).fetchone()
        return r["read_at"] if r else None

    def _rd(self, code, at, client="pc", rid="r1", ts=1):
        self.remote_row(code, "rd", f"{rid}:{client}", {"room_id": rid, "client": client, "at": at}, self.t0 + ts)

    def test_rd_pull_max_merge(self):
        code = self.code()
        self.mkroom()
        self._rd(code, 5000, ts=1)
        self.pull()
        self.assertEqual(self._read_at(), 5000)
        self._rd(code, 3000, ts=2)  # lower never wins
        self.pull()
        self.assertEqual(self._read_at(), 5000)
        self._rd(code, 7000, ts=3)
        self.pull()
        self.assertEqual(self._read_at(), 7000)
        self._rd(code, 9000, client="mobile", ts=4)  # only the PC row counts
        self._rd(code, 9000, rid="nope", ts=5)  # room missing: row still stored (harmless)
        self.pull()
        self.assertEqual((self._read_at(), self._read_at("nope")), (7000, 9000))

    def test_rd_clears_unread(self):
        code = self.code()
        self.mkroom()
        self.remote_row(code, "msg", "a1", {"id": "a1", "room_id": "r1", "r": "a", "t": "x", "at": 1000}, self.t0 + 1)
        self.assertEqual(self.c.get("/api/rooms").json["rooms"][0]["unread"], 1)
        self._rd(code, 1000, ts=2)
        mod._last_pull_ts = 0.0
        self.assertEqual(self.c.get("/api/rooms").json["rooms"][0]["unread"], 0)

    def test_rd_clears_unread_with_x_user_header(self):
        code = self.code()
        self.mkroom()
        h = {"X-User": "u-123"}
        self.remote_row(code, "msg", "a1", {"id": "a1", "room_id": "r1", "r": "a", "t": "x", "at": 1000}, self.t0 + 1)
        self.assertEqual(self.c.get("/api/rooms", headers=h).json["rooms"][0]["unread"], 1)
        self._rd(code, 1000, ts=2)
        mod._last_pull_ts = 0.0
        self.assertEqual(self.c.get("/api/rooms", headers=h).json["rooms"][0]["unread"], 0)
        self._rd(code, 10, ts=3)  # lower marker never reduces it
        self.pull()
        self.assertEqual(self._read_at(), 1000)
        self.assertEqual(self.c.get("/api/rooms", headers=h).json["rooms"][0]["unread"], 0)

    def test_room_delete_removes_pc_reads(self):
        code = self.code()
        self.mkroom()
        self._rd(code, 500, ts=1)
        self.pull()
        self.assertEqual(self._read_at(), 500)
        self.c.delete("/api/rooms/r1")
        self.assertIsNone(self._read_at())
        self._rd(code, 600, ts=2)  # tombstoned room: marker ignored
        self.pull()
        self.assertIsNone(self._read_at())
        self.mkroom("r2")
        self._rd(code, 700, rid="r2", ts=3)
        self.pull()
        self.assertEqual(self._read_at("r2"), 700)
        self.remote_row(code, "del", "room:r2", {"kind": "room", "id": "r2"}, self.t0 + 4)  # PC deletes the room
        self.pull()
        self.assertIsNone(self._read_at("r2"))

    def test_old_schema_db_gets_pc_reads(self):
        import sqlite3
        conn = sqlite3.connect(mod.DB_PATH)
        conn.execute("CREATE TABLE reads (user_id TEXT NOT NULL, room_id TEXT NOT NULL, read_at INTEGER NOT NULL, PRIMARY KEY (user_id, room_id))")
        conn.commit()
        conn.close()
        mod._schema_done.discard(mod.DB_PATH)
        with mod.db() as c2:
            self.assertEqual(c2.execute("SELECT COUNT(*) FROM pc_reads").fetchone()[0], 0)

    def test_rd_post_after_room_open(self):
        code = self.code()
        self.mkroom()
        mod._rd_last.clear()
        rid = f"rd:{mod.sid_of(code)}:r1:mobile"
        self.c.get("/api/room/r1")  # no 'a' message yet: nothing queued
        mod.flush_outbox()
        self.assertNotIn(rid, self.fake.rows)
        self.remote_row(code, "msg", "a1", {"id": "a1", "room_id": "r1", "r": "a", "t": "x", "at": 1234}, self.t0 + 1)
        mod._last_pull_ts = 0.0
        self.open_room()
        self.assertNotIn(rid, self.fake.rows)  # queued only, the response never waits for the network
        mod.flush_outbox()
        d = json.loads(mod.open_(code, rid, self.fake.rows[rid]["data"]))
        self.assertEqual(d, {"room_id": "r1", "client": "mobile", "at": 1234})
        self.assertEqual(self.meta("rdpush:r1"), "1234")
        self.fake.rows[rid]["updated_at"] = 1  # a second open must not post again
        self.c.get("/api/room/r1")
        mod.flush_outbox()
        self.assertEqual(self.fake.rows[rid]["updated_at"], 1)
        self.remote_row(code, "msg", "a2", {"id": "a2", "room_id": "r1", "r": "a", "t": "y", "at": 2000}, self.t0 + 2)
        mod._last_pull_ts = 0.0
        self.open_room()  # newer message but < 2 s since the last post: skipped
        mod.flush_outbox()
        self.assertEqual(json.loads(mod.open_(code, rid, self.fake.rows[rid]["data"]))["at"], 1234)
        mod._rd_last.clear()
        mod._last_pull_ts = 0.0
        self.open_room()
        mod.flush_outbox()
        self.assertEqual(json.loads(mod.open_(code, rid, self.fake.rows[rid]["data"]))["at"], 2000)

    def test_rd_rejected_is_remembered(self):
        code = self.code()
        self.mkroom()
        mod._rd_last.clear()
        self.remote_row(code, "msg", "a1", {"id": "a1", "room_id": "r1", "r": "a", "t": "x", "at": 1234}, self.t0 + 1)
        mod._last_pull_ts = 0.0
        self.fake.status = 403
        self.open_room()
        mod.flush_outbox()
        self.assertEqual(self.meta("rdpush:r1"), "1234")  # no retry loop
        self.assertEqual(self.c.get("/api/room/r1").status_code, 200)

    def test_rd_for_missing_room_and_clamp(self):
        code = self.code()
        self._rd(code, 4000, rid="gone", ts=1)  # no room row: still stored
        self._rd(code, 2**70, rid="big", ts=2)  # must not raise OverflowError in the pull
        self._rd(code, -5, rid="neg", ts=3)
        self.pull()
        self.assertEqual((self._read_at("gone"), self._read_at("big"), self._read_at("neg")), (4000, 2**62, 0))
        self.assertEqual(self.meta("pull_open_fail"), "0")

    def test_rdpush_meta_cleared_on_new_code(self):
        self.code()
        self.set_meta("rdpush:r1", "999")
        self.assertTrue(self.c.post("/api/sync/new_code").json["ok"])
        self.assertEqual(self.meta("rdpush:r1", "none"), "none")


class RoomOpenTests(Base):
    def setUp(self):
        super().setUp()
        self.kp.stop()  # real kick_pull (background thread)

    def cloud_msg(self, code, text="cloud"):
        self.set_meta("last_pull_at", 0)
        self.remote_row(code, "msg", "c1", {"id": "c1", "room_id": "r1", "r": "a", "t": text, "at": 1000}, 2000)

    def test_existing_room_opens_without_network(self):
        code = self.code()
        self.mkroom()
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "local", "at": 5})
        self.cloud_msg(code)
        self.fake.calls = 0
        mod._last_pull_ts = 0.0
        with mock.patch.object(mod, "kick_pull") as k:
            j = self.c.get("/api/room/r1").json
        self.assertEqual((self.fake.calls, k.call_count), (0, 1))
        self.assertEqual([m["t"] for m in j["msgs"]], ["local"])

    def test_background_pull_shows_up_and_bumps_rev(self):
        code = self.code()
        self.mkroom()
        rev0 = self.c.get("/api/room/r1").json["rev"]
        self.wait_pull()
        self.cloud_msg(code)
        mod._last_pull_ts = 0.0
        mod.kick_pull()
        self.wait_pull()
        j = self.c.get("/api/room/r1").json
        self.assertEqual([m["t"] for m in j["msgs"]], ["cloud"])
        self.assertGreater(j["rev"], rev0)

    def test_room_missing_locally_is_pulled_synchronously(self):
        code = self.code()
        self.remote_row(code, "room", "r9", {"id": "r9", "title": "Cloud", "at": 1000}, 2000)
        self.set_meta("last_pull_at", 0)
        mod._last_pull_ts = 0.0
        with mock.patch.object(mod, "kick_pull") as k:
            r = self.c.get("/api/room/r9")
        self.assertEqual((r.status_code, r.json["room"]["title"], k.call_count), (200, "Cloud", 0))
        mod._last_pull_ts = 0.0
        self.assertEqual(self.c.get("/api/room/nope").status_code, 404)

    def test_reply_pulled_after_open_stays_unread(self):
        code = self.code()
        self.mkroom()
        with mock.patch.object(mod, "kick_pull"):
            self.c.get("/api/room/r1")
        self.cloud_msg(code)
        self.pull()
        self.assertEqual(self.c.get("/api/rooms").json["rooms"][0]["unread"], 1)
        self.c.get("/api/room/r1")  # shows the reply: now read
        self.wait_pull()
        self.assertEqual(self.c.get("/api/rooms").json["rooms"][0]["unread"], 0)

    def test_locked_reads_write_does_not_500(self):
        self.code()
        self.mkroom()
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "local", "at": 5})
        real = mod.get_db

        class Locked:
            def __init__(s, c):
                s.c = c

            def __getattr__(s, n):
                return getattr(s.c, n)

            def execute(s, sql, *a):
                if sql.lstrip().startswith("INSERT INTO reads"):
                    raise sqlite3.OperationalError("database is locked")
                return s.c.execute(sql, *a)

        with mock.patch.object(mod, "get_db", lambda: Locked(real())), mock.patch.object(mod, "kick_pull"):
            r = self.c.get("/api/room/r1")
        self.assertEqual((r.status_code, [m["t"] for m in r.json["msgs"]]), (200, ["local"]))

    def test_missing_room_waits_for_running_pull(self):
        code = self.code()
        self.remote_row(code, "room", "r9", {"id": "r9", "title": "Cloud", "at": 1000}, 2000)
        self.set_meta("last_pull_at", 0)
        mod._last_pull_ts = time.time()  # inside the throttle: force must bypass it
        mod._pull_lock.acquire()
        threading.Timer(0.3, mod._pull_lock.release).start()
        r = self.c.get("/api/room/r9")
        self.assertEqual((r.status_code, r.json["room"]["title"]), (200, "Cloud"))

    def test_kick_pull_runs_one_thread_at_a_time(self):
        gate, runs = threading.Event(), []
        mod._last_pull_ts = 0.0
        with mock.patch.object(mod, "pull_from_supabase", lambda conn, force=False: (runs.append(1), gate.wait(5))):
            mod.kick_pull()
            first = mod._pull_thread
            mod.kick_pull()
            self.assertIs(mod._pull_thread, first)
            gate.set()
            self.wait_pull()
        self.assertEqual(len(runs), 1)


class JsonRouteTests(Base):
    def test_image_and_file_json(self):
        self.code()
        self.mkroom()
        img, fil = b"\x89PNG\x00\xff\xfe\x80", b"\xff\x00bin\xc3\x28"
        self.c.post("/api/image", json={"id": "i1", "room_id": "r1", "data_url": durl(img, "image/png")})
        self.c.post("/api/file", json={"id": "f1", "room_id": "r1", "name": "a b.bin", "data_url": durl(fil, "application/zip")})
        j = self.c.get("/api/image/i1/json").json
        self.assertEqual((j["id"], j["mime"], j["size"], base64.b64decode(j["b64"])), ("i1", "image/png", len(img), img))
        self.assertNotIn("name", j)
        j = self.c.get("/api/file/f1/json").json
        self.assertEqual((j["name"], j["mime"], j["size"], base64.b64decode(j["b64"])), ("a b.bin", "application/zip", len(fil), fil))
        for u in ("/api/image/x/json", "/api/file/x/json"):
            r = self.c.get(u)
            self.assertEqual((r.status_code, r.json["ok"]), (404, False))

    def slices(self, url, step=None):
        out, off, size = b"", 0, None
        while size is None or off < size:
            r = self.c.get(url + f"?offset={off}&limit={step or mod.JSON_CHUNK_MAX}")
            self.assertLess(len(r.data), 192 * 1024)
            part = base64.b64decode(r.json["b64"])
            size = r.json["size"]
            self.assertTrue(part or size == 0)
            out, off = out + part, off + len(part)
        return out, r.json

    def test_json_chunked_download(self):
        self.code()
        self.mkroom()
        big = os.urandom(300 * 1024)
        self.c.post("/api/image", json={"id": "big", "room_id": "r1", "data_url": durl(big, "image/png")})
        self.c.post("/api/file", json={"id": "f3", "room_id": "r1", "name": "t.bin", "data_url": durl(b"abc")})
        self.c.post("/api/file", json={"id": "f0", "room_id": "r1", "name": "e.bin", "data_url": durl(b"")})
        got, j = self.slices("/api/image/big/json")
        self.assertEqual((got, j["size"], j["mime"]), (big, len(big), "image/png"))
        self.assertEqual(self.slices("/api/image/big/json", 50_000)[0], big)
        # limit above the cap is clamped, so the reply stays under the reply cap
        r = self.c.get("/api/image/big/json?offset=0&limit=99999999")
        self.assertEqual(len(base64.b64decode(r.json["b64"])), mod.JSON_CHUNK_MAX)
        self.assertLess(len(r.data), 192 * 1024)
        self.assertEqual(base64.b64decode(self.c.get("/api/image/big/json?offset=-5&limit=4").json["b64"]), big[:4])
        r = self.c.get(f"/api/image/big/json?offset={len(big) + 10}&limit=4").json
        self.assertEqual((r["b64"], r["size"]), ("", len(big)))
        self.assertEqual(self.slices("/api/file/f3/json")[0], b"abc")
        got, j = self.slices("/api/file/f0/json")
        self.assertEqual((got, j["size"], j["name"]), (b"", 0, "e.bin"))
        self.assertEqual(base64.b64decode(self.c.get("/api/image/big/json").json["b64"]), big)  # no limit: whole blob

    def test_rooms_last_at(self):
        self.code()
        self.mkroom()
        self.c.post("/api/message", json={"id": "m1", "room_id": "r1", "t": "q", "at": 5000})
        self.c.post("/api/reply", json={"room_id": "r1", "id": "a1", "text": "a", "at": 9000})
        self.mkroom("r2")
        by = {r["id"]: r for r in self.c.get("/api/rooms").json["rooms"]}
        self.assertEqual(by["r1"]["last_at"], 9000)
        self.assertEqual(by["r2"]["last_at"], by["r2"]["at"])


if __name__ == "__main__":
    unittest.main()
