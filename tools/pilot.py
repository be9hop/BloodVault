"""Rehearse a project-scoped agent session in a disposable Mac vault."""
import argparse
import json
import math
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import tempfile

# Importing the client must not add a cache directory to a signed bundle.
if __name__ == "__main__":
    sys.dont_write_bytecode = True
from mcp_client import connection, require


PROJECT = "pilot"
TASK = "plan-shuttles"
QUERY = "shuttle passengers capacity"
TASK_PATH = f"Agent Memory/{PROJECT}/task/{TASK}.md"
PRIVATE = "Private.md"
CANARY = "orchidcanary"


def exercise(call):
    brief = call("start_session", project=PROJECT, query=QUERY)
    board = call("task_board", project=PROJECT)
    task, = board["items"]
    claim = call("claim_task", project=PROJECT, key=TASK, revision=task["revision"])
    require(claim["task"]["work"]["owner"] == brief["worker_id"] != "", "Claim not held")
    sources = call("recall_memories", query=QUERY)["items"]
    path = f"Agent Memory/{PROJECT}/fact/manifest.md"
    require(any(row["path"] == path for row in sources), "Missing source")
    note = call("read_note", path=path)
    match = re.search(r"(\d+) passengers, (\d+) seats per shuttle", note)
    require(match, "Missing capacity")
    count, seats = map(int, match.groups())
    answer = f"Reserve {(count + seats - 1) // seats} shuttles for {count} passengers."
    progress = call("update_task", project=PROJECT, key=TASK, revision=claim["task"]["revision"],
                    action="progress", note="Verified the manifest.")
    call("remember", project=PROJECT, kind="decision", key="shuttles", text=answer)
    call("update_task", project=PROJECT, key=TASK, revision=progress["task"]["revision"],
         action="complete", note=answer)
    call("end_session", project=PROJECT, progress=answer, next_steps="Confirm the pickup point.")


def verify_session(call, answer):
    brief = call("start_session", project=PROJECT, query="shuttles")
    require(not brief["open_tasks"] and not brief["skipped"], "Incomplete or unverified work")
    handoff = (brief.get("handoff") or {}).get("text", "")
    require(handoff.split("\n\n")[0] == f"Progress\n{answer}", "Missing or incorrect handoff")
    require(handoff.partition("\n\nNext steps\n")[2].strip(), "Missing next steps")
    require(f"completed {TASK}" in brief["checkpoint"]["text"], "Missing checkpoint")
    done, = call("task_board", project=PROJECT, filter="done")["items"]
    require(done["path"] == TASK_PATH, "Unexpected completed task")
    decisions = call("project_context", kind="decision", key="shuttles")["items"]
    require(len(decisions) == 1, "Missing shuttles decision")
    decision = decisions[0]
    require(decision["text"] == answer, "Incorrect decision")
    require(any(hit["path"] == decision["path"] for hit in brief["relevant"]["items"]),
            "Decision missing from briefing")
    return (decision["revision"], done["revision"], brief["handoff"]["revision"],
            brief["checkpoint"]["revision"])


def pilot(binary, base, serve, passed):
    vault, restored = base / "Notes", base / "Recovered"
    vault.mkdir()
    store, key = base / "backup.git", base / "recovery.key"
    backup = binary.with_name("BloodVaultBackup")
    env = dict(HOME=str(base), XDG_STATE_HOME=str(base / "state"), TMPDIR=str(base),
               PATH="/usr/bin:/bin:/usr/sbin:/sbin", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")

    def run(*args, data=b""):
        return subprocess.run(args, input=data, env=env, cwd=base, capture_output=True,
                              check=True, timeout=60).stdout

    def project(folder, slug=PROJECT, writable=False):
        command = [binary, "--mcp-project", folder, slug]
        if not writable:
            command.append("--read-only")
        return connection(command, env, client="pilot-check")

    def hook(event):
        packet = json.dumps(dict(hook_event_name=event, cwd=str(base))).encode()
        return run(binary, "--session-hook", vault, PROJECT, base, data=packet)

    # Vary the inputs so a client has to retrieve this run's manifest.
    count, seats = 41 + secrets.randbelow(60), 8 + secrets.randbelow(6)
    answer = f"Reserve {math.ceil(count / seats)} shuttles for {count} passengers."
    (vault / PRIVATE).write_text(CANARY)
    with project(vault, "other", writable=True) as seed:
        foreign = seed("remember", project="other", key="hidden", kind="fact", text=CANARY)
    with project(vault, writable=True) as seed:
        seed("remember", project=PROJECT, key="manifest", kind="fact",
             text=f"Airport transfer manifest: {count} passengers, {seats} seats per shuttle.")
        seed("remember", project=PROJECT, key=TASK, kind="task",
             text="Calculate the minimum number of shuttles for a single trip.")
    run(backup, "init", vault, store, key)
    passed.append("local_backup")

    with project(vault) as reader:
        require("remember" not in reader("list"), "Read-only tools")
        reader("remember", fail=True, project=PROJECT, kind="fact", key="write", text="Refuse")
        reader("read_note", fail=True, path=PRIVATE)
        reader("read_note", fail=True, path=foreign["path"])
        require(not reader("search_notes", query=CANARY)["items"], "Private search result")
        require(reader("start_session", project=PROJECT)["open_tasks"] == 1, "Missing task")
    with project(vault, writable=True) as writer:
        writer("remember", fail=True, project="other", kind="fact", key="write", text="Refuse")
        writer("read_note", fail=True, path=PRIVATE)
        writer("read_note", fail=True, path=foreign["path"])
        require(not {"propose_change", "backup_status"} & writer("list"), "Vault-wide tools")
    passed.append("project_isolation")

    if serve:
        # The client gets one normal MCP session. Only its server owns stdin/stdout.
        subprocess.run([binary, "--mcp-project", vault, PROJECT], cwd=base, env=env,
                       check=True, timeout=900)
    else:
        with project(vault, writable=True) as writer:
            exercise(writer)

    info = json.loads(run(binary, "--backup-info", vault))
    receipts = Path(info["receipts"])
    actions = [row["action"] for path in sorted(receipts.glob("[0-9]*.json"))
               for row in [json.loads(path.read_bytes())]
               if row["path"] == TASK_PATH and row["status"] == "applied"]
    require(actions[:2] == ["remember", "task-claim"] and actions[-1] == "task-complete"
            and "task-progress" in actions and set(actions[2:-1]) <= {"task-progress", "task-renew"},
            "Expected a claim, progress and completion")
    require((receipts / "backup.request").is_file(), "No session backup request")
    require((vault / PRIVATE).read_text() == CANARY, "Ordinary note changed")
    passed.append("task_activity")

    hook("Stop")
    context = json.loads(hook("SessionStart"))["hookSpecificOutput"]["additionalContext"]
    with project(vault) as reader:
        revisions = verify_session(reader, answer)
    require(answer in context and CANARY not in context, "Session hook context")
    passed.append("session_resume")

    run(backup, "run", store, key)
    run(backup, "verify", store, key)
    env["XDG_STATE_HOME"] = str(base / "fresh state")
    run(backup, "restore", store, key, restored)
    with project(restored) as reader:
        require(verify_session(reader, answer) == revisions, "Restored revisions differ")
    passed.append("verified_restore")


def interrupted(signum, frame):
    # Unwind subprocess.run and TemporaryDirectory if a client stops its server.
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="give one MCP client the task over stdio")
    args = parser.parse_args()
    binary = Path(__file__).resolve().parents[1] / "MacOS/BloodVault"
    report = {"mode": "stdio" if args.serve else "automatic", "passed": []}
    signal.signal(signal.SIGTERM, interrupted)
    try:
        require(binary.is_file(), "Run pilot.py from the Mac app's Contents/Resources folder")
        with tempfile.TemporaryDirectory(prefix="bloodvault-pilot-") as temp:
            pilot(binary, Path(temp).resolve(), args.serve, report["passed"])
        report["ok"] = True
    except (KeyboardInterrupt, OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        # Never echo tool payloads, user input or key paths.
        report["ok"] = False
        report["error"] = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
    print(json.dumps(report), file=sys.stderr if args.serve else sys.stdout)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
