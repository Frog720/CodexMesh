import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from codexmesh.cli import matches, SKILL


class MeshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = dict(
            os.environ,
            CODEXMESH_HOME=temp.name,
            CODEXMESH_OCS=str(Path(__file__).resolve().with_name("fake_ocs.py")),
            PYTHONUTF8="1",
            HOME=temp.name,
            USERPROFILE=temp.name,
        )
        self.call("init", "--name", "desk")

    def call(self, *args, ok=True):
        p = subprocess.run(
            [sys.executable, "-m", "codexmesh.cli", *args],
            env=self.env,
            input="Review 你好",
            encoding="utf8",
            capture_output=True,
            timeout=20,
        )
        if not ok:
            self.assertNotEqual(p.returncode, 0)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_doctor(self):
        self.assertEqual(self.call("doctor")["peers"], ["studio"])

    def test_skill_never_overwrites(self):
        dest = Path(self.call("install-skill")["installed"])
        self.assertEqual(dest.read_bytes(), SKILL.read_bytes())
        self.call("install-skill", ok=False)

    def test_bad_addresses_and_ids(self):
        for args in (
            ["../escape", "codex-12345678@studio"],
            ["sample01", "--oops"],
            ["sample01", "codex-12345678@a/b"],
            ["sample01", "codex-12345678@studio", "--channel", "local"],
        ):
            self.call("send", *args, ok=False)
        self.assertFalse((self.root / "calls").exists())

    def test_early_reply_survives_unknown_wake(self):
        self.env["TEST_DELAY"] = "yes"
        args = ("send", "sample01", "codex-12345678@studio")
        self.assertEqual(self.call(*args)["state"], "submitted_locally")
        try:
            self.call(*args, ok=False)
            early = self.call("wait", "sample01", "--seconds", "3")
            self.assertEqual(early["body"], "[job-sample01] 收到")
            self.assertEqual(early["delivery"], "unconfirmed")
        finally:
            (self.root / "release").touch()
        for _ in range(100):
            if (self.root / "jobs/sample01/delivery.json").exists():
                break
            time.sleep(0.1)
        result = self.call("status", "sample01")
        self.assertEqual(result["state"], "reply")
        self.assertEqual(result["delivery"]["wake"], "unknown")
        self.assertEqual((self.root / "calls").read_text(), "1")
        self.env["TEST_THREAD"] = "other"
        self.call("status", "sample01", ok=False)

    def test_reject_wrong_or_stale_receipts(self):
        job = dict(
            sender="worker.studio", identity="codex:one", tag="[job-one]", start=100
        )
        row = {
            "from": job["sender"],
            "to_identity": job["identity"],
            "self": False,
            "ts": "2026-01-01T00:00:00Z",
            "body": job["tag"],
        }
        self.assertTrue(matches(row, job))
        for k, v in (
            ("from", "wrong"),
            ("to_identity", "wrong"),
            ("self", True),
            ("ts", "1970-01-01T00:00:00Z"),
            ("ts", "bad"),
            ("body", "[job-one2]"),
        ):
            self.assertFalse(matches({**row, k: v}, job))


if __name__ == "__main__":
    unittest.main()
