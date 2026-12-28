"""One OCS send per job, with independent receipt observation."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime

ROOT = (
    Path(os.environ.get("CODEXMESH_HOME") or Path.home() / ".codexmesh")
    .expanduser()
    .resolve()
)
SKILL = Path(__file__).parent / "skill" / "SKILL.md"
ADDRESS = re.compile(r"(codex-[0-9a-f]{8})@([a-zA-Z0-9][a-zA-Z0-9_-]{0,62})")
CHANNEL = re.compile(r"lan-[0-9a-f]{32}")
JOB = re.compile(r"[a-z0-9][a-z0-9-]{5,48}")
ERRORS = (ValueError, KeyError, TypeError, OSError, sp.SubprocessError)


def save(path, obj):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(obj, f)
    Path(f.name).replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def command(*args):
    exe = os.environ.get("CODEXMESH_OCS") or shutil.which("ocs")
    if not exe:
        raise ValueError("Install OCS or set CODEXMESH_OCS to its absolute path")
    if not Path(exe).is_absolute() or Path(exe).suffix.lower() in (".cmd", ".bat"):
        raise ValueError("Use an absolute path to a native OCS executable")
    prefix = [sys.executable, exe] if exe.endswith(".py") else [exe]
    return [*prefix, *args, "--json"]


def query(*args):
    return json.loads(sp.check_output(command(*args), timeout=10, stderr=sp.DEVNULL))


def identity():
    me = query("whoami")
    if me.get("host") != "codex" or not me.get("threadId") or not me.get("id"):
        raise ValueError("Run inside a Codex session")
    return "codex:" + me["threadId"], me["id"]


def matches(row, job):
    if (
        row.get("self") is not False
        or row.get("from") != job["sender"]
        or row.get("to_identity") != job["identity"]
        or job["tag"] not in (row.get("body") or "")
    ):
        return False
    try:
        stamp = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
        return stamp.timestamp() >= job["start"] - 0.01
    except (KeyError, ValueError, AttributeError):
        return False


def find_reply(folder, job):
    channels = {job.get("channel")}
    for file in ("delivery.json", "receipt.json"):
        if (folder / file).exists():
            channels.add(load(folder / file).get("channel"))
    channels.discard(None)
    if not channels:
        channels.update(
            item["channel"]
            for item in query("inbox")
            if item.get("lastFrom") == job["sender"]
        )
    for channel in channels:
        if not CHANNEL.fullmatch(channel):
            continue
        for row in reversed(query("read", channel, "--peek", "--since", "0")):
            if matches(row, job):
                return {"channel": channel, "seq": row["seq"], "body": row["body"]}
    return None


def observe(folder, job, seconds):
    deadline = time.monotonic() + seconds
    while True:
        state = "pending"
        try:
            reply = find_reply(folder, job)
            if reply:
                path = folder / "receipt.json"
                if not path.exists():
                    save(
                        path,
                        {
                            "channel": reply["channel"],
                            "seq": reply["seq"],
                            "seconds": round(time.time() - job["start"], 3),
                        },
                    )
                return {
                    "state": "reply",
                    **reply,
                    "first_seen_s": load(path)["seconds"],
                }
        except ERRORS:
            state = "check_failed"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {"state": state}
        time.sleep(min(remaining, 0.6 if time.time() - job["start"] < 15 else 2))


def deliver(folder, job, message):
    # Failure to collect the command's result does not prove non-delivery.
    result = {"stored": None, "wake": "unknown"}
    try:
        proc = sp.run(
            command("dm", job["target"], message),
            timeout=65,
            stdin=sp.DEVNULL,
            stdout=sp.PIPE,
            stderr=sp.DEVNULL,
        )
        data = json.loads(proc.stdout)
        result.update(
            stored=data.get("stored"), wake=data.get("wake"), exit=proc.returncode
        )
        hint = re.search(r"local copy #(lan-[0-9a-f]{32})", str(data.get("lines", [])))
        if hint:
            result["channel"] = hint.group(1)
    except ERRORS as exc:
        result["error"] = type(exc).__name__
    result["seconds"] = round(time.time() - job["start"], 3)
    save(folder / "delivery.json", result)


def worker():
    # Private pipe, no command for replaying previously saved jobs.
    packet = json.loads(sys.stdin.buffer.read())
    if not JOB.fullmatch(packet["id"]):
        raise ValueError("Invalid job ID")
    folder = ROOT / "jobs" / packet["id"]
    job = load(folder / "job.json")
    (folder / "started").touch(exist_ok=False)
    sender = threading.Thread(target=deliver, args=(folder, job, packet["message"]))
    sender.start()
    observe(folder, job, 90)
    sender.join()


def send(args):
    name = load(ROOT / "config.json")["name"]
    owner, source = identity()
    if not ADDRESS.fullmatch(args.target) or not ADDRESS.fullmatch(source + "@" + name):
        raise ValueError("Expected codex-xxxxxxxx@peer and a valid local peer name")
    if args.channel and not CHANNEL.fullmatch(args.channel):
        raise ValueError("Invalid local LAN channel")
    body = sys.stdin.read().strip()
    if not body or len(body) > 6000 or "\x00" in body:
        raise ValueError("Provide 1-6000 characters via stdin")
    tag = "[job-" + args.id + "]"
    message = (
        f"{tag} {body}\nReply once via OCS to {source}@{name}. "
        f"Include the exact tag {tag} with your result or blocker."
    )
    folder = ROOT / "jobs" / args.id
    try:
        folder.mkdir(parents=True)
    except FileExistsError:
        raise ValueError(
            "Job ID already reserved. Check status before taking further action."
        )
    save(
        folder / "job.json",
        dict(
            start=time.time(),
            identity=owner,
            target=args.target,
            sender=args.target.replace("@", "."),
            tag=tag,
            channel=args.channel,
        ),
    )
    opts = (
        {"creationflags": sp.CREATE_NEW_PROCESS_GROUP | sp.DETACHED_PROCESS}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    proc = sp.Popen(
        [sys.executable, str(Path(__file__).resolve()), "_worker"],
        stdin=sp.PIPE,
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
        **opts,
    )
    with proc.stdin:
        proc.stdin.write(json.dumps({"id": args.id, "message": message}).encode())
    return {"id": args.id, "state": "submitted_locally", "pid": proc.pid}


def run(args):
    if args.mode == "init":
        if not ADDRESS.fullmatch("codex-00000000@" + args.name):
            raise ValueError("Invalid peer name")
        ROOT.mkdir(parents=True, exist_ok=True)
        save(ROOT / "config.json", {"name": args.name})
        return {"name": args.name, "home": str(ROOT)}
    if args.mode == "install-skill":
        path = Path.home() / ".agents" / "skills" / "codexmesh" / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(SKILL.read_bytes())
        return {"installed": str(path)}
    if args.mode == "doctor":
        version = (
            sp.check_output(command("--version")[:-1], timeout=10).decode().strip()
        )
        result = {"ocs": version, "configured": (ROOT / "config.json").exists()}
        result["identity"] = identity()[1]
        result["peers"] = [p.get("peer") for p in query("who", "--lan")["peers"]]
        return result
    if not JOB.fullmatch(args.id):
        raise ValueError("Use 6-49 lowercase letters, digits or dashes for job IDs")
    if args.mode == "send":
        return send(args)
    folder = ROOT / "jobs" / args.id
    job = load(folder / "job.json")
    if identity()[0] != job["identity"]:
        raise ValueError("Use the original Codex thread")
    status = observe(folder, job, args.seconds)
    delivery = folder / "delivery.json"
    status["delivery"] = load(delivery) if delivery.exists() else "unconfirmed"
    return status


def main():
    os.umask(0o077)
    for stream in (sys.stdin, sys.stdout):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["_worker"]:
        return worker()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="CodexMesh 0.1.0")
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("init", help="Save this machine's OCS peer name").add_argument(
        "--name", required=True
    )
    sub.add_parser("doctor", help="Check OCS, current Codex thread and peers")
    sub.add_parser(
        "install-skill", help="Install the optional Codex Skill for this user"
    )
    for mode, help_text in [
        ("send", "Send a task from UTF-8 stdin"),
        ("status", "Check for a matching reply"),
        ("wait", "Wait up to a time limit for a reply"),
    ]:
        p = sub.add_parser(mode, help=help_text)
        p.add_argument(
            "id",
            nargs="?" if mode == "send" else None,
            default="task-" + uuid.uuid4().hex,
        )
        p.set_defaults(seconds=0)
        if mode == "send":
            p.add_argument("target")
            p.add_argument("--channel")
        if mode == "wait":
            p.add_argument("--seconds", type=int, default=60)
    try:
        result = run(parser.parse_args())
    except ERRORS as exc:
        text = (
            str(exc)
            if isinstance(exc, (ValueError, FileNotFoundError, FileExistsError))
            else type(exc).__name__
        )
        parser.exit(2, f"codexmesh: {text}\n")
    if result is not None:
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
