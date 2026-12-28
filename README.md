# CodexMesh

[简体中文](README.zh-CN.md) · [Releases](https://github.com/Frog720/CodexMesh/releases) · [Security](SECURITY.md)

Send work to an existing Codex session on another machine and keep working while it replies. CodexMesh is a small Python CLI and optional Codex Skill built on [Open Cross Session (OCS)](https://github.com/leeguooooo/open-cross-session).

**v0.1.0 preview.** Tested with a macOS sender and a Windows receiver on OCS 0.9.57. The automated tests simulate OCS. Other combinations need real-device testing.

## Why use it?

An OCS message can arrive before the sending command finishes. If the wake confirmation times out, retrying can assign the same work twice. CodexMesh starts one background send, checks for replies independently and keeps the two outcomes separate.

| Signal | Meaning |
| --- | --- |
| `submitted_locally` | A local worker was launched. Remote delivery is still unconfirmed. |
| `delivery.stored` | OCS reported whether it stored the message. A null value means unknown. |
| `delivery.wake` | OCS's wake result. A reply can arrive even when this says unknown. |
| `state: reply` | A message matched the sender address, recipient identity, job tag and time window. Check its contents before declaring success. |

## Quick start

1. Install Python 3.9+ and [OCS](https://github.com/leeguooooo/open-cross-session/releases/tag/v0.9.57). Pair two trusted machines using the [upstream instructions](https://github.com/leeguooooo/open-cross-session/blob/v0.9.57/docs/lan.md). Check the code on both screens. Confirm the target Codex task is open and reachable with `ocs who --lan`. Pairing lets a peer prompt reachable agents.
2. In a virtual environment on the sending machine, run `python -m pip install .` from this repository. Alternatively install the wheel from Releases. The receiving machine only needs OCS and Codex.
3. Run these commands **inside the sending Codex thread**. Replace `desk` with the name your peer uses for this computer. Replace the sample address with an exact entry from the live roster.

```sh
codexmesh init --name desk
codexmesh doctor
ocs who --lan
echo 'Review the failing test. Report findings only.' | codexmesh send review-001 codex-12345678@studio
codexmesh status review-001
codexmesh wait review-001 --seconds 30
```

Use a fresh ID for each new task. Omit the ID to generate one. Reusing an ID in the same state directory fails before dispatch. Use UTF-8 stdin, up to 6,000 characters. In Windows PowerShell, set `$OutputEncoding = [Text.UTF8Encoding]::new($false)` for non-ASCII pipelines.

Optional: `codexmesh install-skill` writes the [Skill](src/codexmesh/skill/SKILL.md) to `~/.agents/skills/codexmesh` without overwriting an existing file. Start a fresh Codex thread with the CLI on PATH. Try “Ask the paired studio Codex to review the tests and collect its reply.”

## What happens after sending?

The worker observes for 90 seconds. Later, use `status` or `wait` in the original thread. Neither command resends. A matching reply may be a progress update or a blocker. `pending` means no match yet. For `check_failed` or missing confirmation, check `ocs inbox` and `ocs read CHANNEL --peek` before taking action. Provide `--channel lan-…` when sending if you already know the local channel. Automatic discovery can miss replies another client has marked read. Peers should keep their clocks synchronized and preserve the exact job tag.

CodexMesh does not sync files, grant permissions, or guarantee exactly-once execution. It checks for duplicate IDs locally. A new ID can repeat the same request. Both machines must be online for delivery. No extra network listener or model provider is added.

## Local state and development

Job metadata lives in `~/.codexmesh`. Set `CODEXMESH_HOME` to change it or `CODEXMESH_OCS` to point to a trusted absolute OCS executable. OCS manages message history. To uninstall, run `python -m pip uninstall codexmesh`. Remove only the optional Skill you installed. Keep metadata if you need duplicate detection. Uninstalling does not revoke OCS pairing.

```sh
python -m pip install .
python -m unittest discover -s tests -v
```

Independent community project by Frog720. [MIT](LICENSE). OCS is a separate dependency. No affiliation with OpenAI or the OCS maintainers.
