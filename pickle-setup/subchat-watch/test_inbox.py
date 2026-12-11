import base64
import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parent.parent / "scripts" / "subchat-inbox.py"
spec = importlib.util.spec_from_file_location("subchat_inbox", SRC)
inbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inbox)


def fake_call(blob, name="a.bin", mime="image/png", status=200, stall=False):
    paths = []

    def call(method, path):
        paths.append(path)
        q = dict(kv.split("=") for kv in path.split("?")[1].split("&"))
        off, n = int(q["offset"]), int(q["limit"])
        part = b"" if stall else blob[off:off + n]
        body = {"id": "x", "mime": mime, "name": name, "size": len(blob), "b64": base64.b64encode(part).decode()}
        return {"ok": True, "data": {"status": status, "body": json.dumps(body)}}

    return call, paths


class FetchBytesTests(unittest.TestCase):
    def test_reassembles_chunks(self):
        blob = bytes(range(256)) * 1500  # 375 KB -> 4 requests
        call, paths = fake_call(blob)
        with mock.patch.object(inbox, "call", call):
            self.assertEqual(inbox.fetch_bytes("image", "i1"), (blob, "a.bin", "image/png"))
        self.assertEqual(len(paths), 4)
        self.assertTrue(paths[0].startswith("api/image/i1/json?offset=0&limit=%d" % inbox.CHUNK))

    def test_no_progress_aborts(self):
        call, paths = fake_call(b"abc", stall=True)
        with mock.patch.object(inbox, "call", call):
            self.assertIsNone(inbox.fetch_bytes("file", "f1"))
        self.assertEqual(len(paths), 1)

    def test_empty_file_one_request(self):
        call, paths = fake_call(b"", name="e.txt", mime="text/plain")
        with mock.patch.object(inbox, "call", call):
            self.assertEqual(inbox.fetch_bytes("file", "f0"), (b"", "e.txt", "text/plain"))
        self.assertEqual(len(paths), 1)

    def test_bad_status_and_bad_body(self):
        call, _ = fake_call(b"abc", status=404)
        with mock.patch.object(inbox, "call", call):
            self.assertIsNone(inbox.fetch_bytes("file", "f1"))
        bad = lambda m, p: {"data": {"status": 200, "body": "{}"}}
        with mock.patch.object(inbox, "call", bad):
            self.assertIsNone(inbox.fetch_bytes("file", "f1"))


class CallSavedToTests(unittest.TestCase):
    def run_call(self, stdout):
        out = mock.Mock(stdout=stdout)
        with mock.patch.object(inbox.subprocess, "run", return_value=out):
            return inbox.call("GET", "api/x")

    def test_saved_to_restores_full_json(self):
        import os, tempfile
        full = {"ok": True, "data": {"status": 200, "body": "BIG"}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.json")
            Path(p).write_text(json.dumps(full), encoding="utf-8")
            res = self.run_call(json.dumps({"ok": True, "data": {"saved_to": p}}))
        self.assertEqual(res, full)

    def test_without_saved_to_unchanged(self):
        r = {"ok": True, "data": {"status": 200, "body": "{}"}}
        self.assertEqual(self.run_call("log\n" + json.dumps(r)), r)

    def test_missing_file_falls_back(self):
        r = {"ok": True, "data": {"saved_to": "/no/such/file.json"}}
        self.assertEqual(self.run_call(json.dumps(r)), r)

    def test_bad_json_in_file_falls_back(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.json")
            Path(p).write_text("{not json", encoding="utf-8")
            r = {"ok": True, "data": {"saved_to": p}}
            self.assertEqual(self.run_call(json.dumps(r)), r)


if __name__ == "__main__":
    unittest.main()
