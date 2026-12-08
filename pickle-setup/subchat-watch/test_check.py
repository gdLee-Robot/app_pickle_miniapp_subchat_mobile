import io
import json
import os
import re
import tempfile
import unittest
import urllib.parse
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SRC = re.search(r"<<'PY'\n(.*?)\nPY\n", (HERE / "check.sh").read_text(encoding="utf-8"), re.S).group(1)
RAW = SRC
SRC = SRC.replace("__SB_URL__", "https://sb.test").replace("__SB_KEY__", "KEY").replace("__SID__", "v2_sid")


class _Resp:
    def __init__(self, body):
        self.headers = {}
        self._b = json.dumps(body).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class CheckTests(unittest.TestCase):
    def run_check(self, rows=None, err=None, state=None, now=2_000_000_000_000, rvk=None, src=None):
        tmp = tempfile.mkdtemp()
        old = os.getcwd()
        os.chdir(tmp)
        seen = []

        def fake(req, timeout=None):
            seen.append(req)
            if err:
                raise err
            return _Resp((rvk or []) if "kind=eq.rvk" in req.full_url else rows)

        try:
            if state is not None:
                Path("state").mkdir()
                Path("state/http.json").write_text(json.dumps(state), encoding="utf-8")
            out, errout = io.StringIO(), io.StringIO()
            code = 0
            with mock.patch("urllib.request.urlopen", fake), mock.patch("time.time", lambda: now / 1000), \
                    mock.patch("sys.stdout", out), mock.patch("sys.stderr", errout):
                try:
                    exec(compile(src or SRC, "check", "exec"), {"__name__": "__main__"})
                except SystemExit as e:
                    code = e.code
            saved = json.loads(Path("state/http.json").read_text(encoding="utf-8")) if Path("state/http.json").exists() else None
            self.err = errout.getvalue()
            return code, out.getvalue().strip(), saved, seen
        finally:
            os.chdir(old)

    def test_quiet(self):
        code, out, saved, seen = self.run_check(rows=[])
        self.assertEqual((code, out), (1, ""))
        self.assertEqual([r.headers["X-sync-id"] for r in seen], ["v2_sid", "v2_sid"])
        self.assertIn("kind=eq.rvk", seen[0].full_url)
        self.assertIn("kind=eq.msg", seen[1].full_url)
        self.assertIn("updated_at.gt.%d" % (2_000_000_000_000 - 600000), urllib.parse.unquote(seen[1].full_url))  # first run: now - 10 min

    def test_new_user_message(self):
        rows = [{"id": "msg:v2_sid:gmabc1234", "kind": "msg", "updated_at": 5}]
        code, out, saved, _ = self.run_check(rows=rows, state={"last_seen_at": 1, "pending": None})
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), [{"id": "gmabc1234", "updated_at": 5}])
        self.assertEqual((saved["last_seen_at"], saved["last_id"]), (5, "msg:v2_sid:gmabc1234"))
        self.assertEqual(saved["pending"], [{"id": "gmabc1234", "updated_at": 5}])

    def test_keyset_tie(self):
        state = {"last_seen_at": 5, "last_id": 'msg:v2_sid:g"m1', "pending": None}
        code, out, saved, seen = self.run_check(rows=[], state=state)
        self.assertEqual(code, 1)
        want = '(updated_at.gt.5,and(updated_at.eq.5,id.gt."msg:v2_sid:g\\"m1"))'
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlparse(seen[1].full_url).query)["or"], [want])
        self.assertEqual(urllib.parse.parse_qs(urllib.parse.urlparse(seen[1].full_url).query)["order"], ["updated_at.asc,id.asc"])

    def test_pending_is_reported_without_network(self):
        code, out, _, seen = self.run_check(rows=[], state={"last_seen_at": 1, "pending": [{"id": "x", "updated_at": 2}]})
        self.assertEqual((code, seen), (0, []))
        self.assertEqual(json.loads(out)[0]["id"], "x")

    def test_only_own_replies(self):
        rows = [{"id": "msg:v2_sid:g1a2b3c4d5e6f", "kind": "msg", "updated_at": 7}]
        code, out, saved, _ = self.run_check(rows=rows, state={"last_seen_at": 1, "pending": None})
        self.assertEqual((code, out), (1, ""))
        self.assertEqual((saved["last_seen_at"], saved["pending"]), (7, None))

    def test_rvk_even_with_future_last_seen(self):
        state = {"last_seen_at": 9_999_999_999_999, "pending": None}  # PC clock skew put last_seen past the rvk row
        code, out, saved, seen = self.run_check(rows=[], rvk=[{"id": "rvk:v2_sid:0"}], state=state)
        self.assertEqual((code, json.loads(out)), (0, {"sid_changed": True}))
        self.assertEqual((saved["last_seen_at"], len(seen)), (9_999_999_999_999, 1))

    def test_unfilled_placeholders(self):
        code, out, saved, seen = self.run_check(rows=[], src=RAW)
        self.assertEqual((code, out, seen), (2, "", []))
        self.assertIn("not set up", self.err)

    def test_http_error(self):
        err = urllib.error.HTTPError("u", 500, "x", {}, None)
        code, out, saved, _ = self.run_check(err=err, state={"last_seen_at": 1, "pending": None})
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(saved["last_seen_at"], 1)


if __name__ == "__main__":
    unittest.main()
