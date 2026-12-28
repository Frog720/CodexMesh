"""Deterministic OCS double. All files are inside a per-test temporary folder."""

import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime, timezone

root = Path(os.environ["CODEXMESH_HOME"])
mode = sys.argv[1]
channel = "lan-" + "a" * 32
sender = "codex-12345678.studio"
if mode == "--version":
    print("ocs fixture")
elif mode == "whoami":
    print(
        json.dumps(
            dict(
                host="codex",
                id="codex-11111111",
                threadId=os.getenv("TEST_THREAD", "one"),
            )
        )
    )
elif mode == "who":
    print(json.dumps({"peers": [{"peer": "studio"}]}))
elif mode == "dm":
    with (root / "calls").open("a", encoding="utf8") as f:
        f.write("1")
    assert sys.argv[2] == "codex-12345678@studio"
    assert "codex-11111111@desk" in sys.argv[3]
    if os.getenv("TEST_DELAY"):
        for _ in range(200):
            if (root / "release").exists():
                break
            time.sleep(0.05)
    print(
        json.dumps(dict(stored=True, wake="unknown", lines=["local copy #" + channel]))
    )
    sys.exit(3)
elif mode == "inbox":
    print(json.dumps([dict(channel=channel, lastFrom=sender)]))
elif mode == "read":
    assert "--peek" in sys.argv
    row = {
        "self": False,
        "from": sender,
        "to_identity": "codex:one",
        "seq": 1,
        "ts": datetime.now(timezone.utc).isoformat(),
        "body": "[job-sample01] 收到",
    }
    invalid = [
        dict(row, self=True),
        dict(row, body="wrong"),
        dict(row, to_identity="wrong"),
        dict(row, ts="2020-01-01T00:00:00Z"),
        dict(row, **{"from": "wrong"}),
    ]
    print(json.dumps([row] + invalid))
