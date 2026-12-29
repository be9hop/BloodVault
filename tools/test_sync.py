"""Offline end-to-end sync tests against a disposable Git remote and two profiles."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager


@contextmanager
def connection(command, env):
    proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env,
                            text=True, encoding="utf-8")
    timer = threading.Timer(90, proc.kill)
    timer.start()
    serial = 0

    def rpc(method, params, notify=False):
        nonlocal serial
        serial += 1
        packet = dict(jsonrpc="2.0", method=method, params=params)
        if not notify:
            packet["id"] = serial
        proc.stdin.write(json.dumps(packet) + "\n")
        proc.stdin.flush()
        if not notify:
            reply = json.loads(proc.stdout.readline())
            assert reply["id"] == serial, reply
            return reply

    def call(name, fail=False, **args):
        if name == "list":
            return {row["name"] for row in rpc("tools/list", {})["result"]["tools"]}
        reply = rpc("tools/call", dict(name=name, arguments=args))
        if fail:
            assert "error" in reply or reply["result"].get("isError"), reply
            return
        result = reply["result"]
        assert not result.get("isError"), result
        text = result["content"][0]["text"]
        return text if name == "read_note" else json.loads(text)

    try:
        rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                           "clientInfo": {"name": "sync-test", "version": "1"}})
        rpc("notifications/initialized", {}, True)
        yield call
    finally:
        proc.stdin.close()
        try:
            assert proc.wait(timeout=10) == 0
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def wait_for(reader, **fields):
    until = time.monotonic() + 20
    while time.monotonic() < until:
        status = reader("sync_status")
        if all(status[k] == v for k, v in fields.items()):
            return status
        time.sleep(0.25)
    raise AssertionError((status, fields))


def test(binary, base):
    root = base / "Primary notes"
    root.mkdir()
    state, remote = base / "State", base / "remote.git"
    primary, replica = base / "Mac", base / "Windows"
    invite = base / "pair.json"
    script = binary.parent.parent / "Resources/sync.py"
    if not script.exists():
        script = binary.with_name("sync.py")
    if not script.exists():
        script = Path(__file__).with_name("sync.py")
    cmd = [sys.executable, script, "--binary", binary]
    env = dict(os.environ, HOME=str(base), XDG_STATE_HOME=str(state), LOCALAPPDATA=str(state),
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file",
               GIT_AUTHOR_NAME="test", GIT_COMMITTER_NAME="test", GIT_AUTHOR_EMAIL="test@localhost",
               GIT_COMMITTER_EMAIL="test@localhost")

    def run(*args, fail=False, data=b""):
        p = subprocess.run(args, env=env, input=data, capture_output=True, timeout=30)
        assert bool(p.returncode) == fail, (args, p.stdout, p.stderr)
        return p.stdout

    def sync(*args, fail=False):
        return json.loads(run(*cmd, *args, fail=fail))

    def git(*args):
        return run("git", "--git-dir", remote, *args).strip()

    run("git", "init", "-q", "--bare", "-b", "main", remote)
    (root / "Manual.md").write_text("Only on the Mac #project/store")
    with connection([binary, "--mcp-agent", root], env) as writer:
        def save(key, text, kind="fact", project="store", **args):
            return writer("remember", project=project, key=key, kind=kind, text=text, **args)

        foreign = save("private", "Unrelated project", project="another")
        note = save("material", "Confidential quartz 🪨")
        job = save("ship", "Ship to Dallas", kind="task")
        task = writer("claim_task", project="store", key="ship", revision=job["revision"])["task"]
        writer("end_session", project="store", progress="Packed the last order")
        first = sync("init", primary, root, "store", remote)["revision"]
        assert sync("sync", primary)["revision"] == first
        assert "sync" in plistlib.loads(run(*cmd, "schedule", primary))["ProgramArguments"]
        run(*cmd, "invite", primary, invite)
        ticket = json.loads(invite.read_bytes())
        assert not {"signing", "vault", "source", "remote"}.intersection(ticket)
        assert ticket["anchor"] == first
        ref = "refs/heads/bloodvault-" + ticket["channel"]
        assert git("rev-parse", ref).decode() == first
        assert git("ls-tree", "--name-only", first) == b"snapshot"
        packet = git("show", first + ":snapshot")
        assert all(part not in packet for part in [b"quartz", b"store", b"material", b"Agent Memory"])
        assert sync("join", replica, invite, remote)["revision"] == first
        run(*cmd, "invite", replica, base / "leak", fail=True)
        run(*cmd, "serve", primary, fail=True)
        wrong = base / "wrong.json"
        wrong.write_text(json.dumps(dict(ticket, public="A" * 43 + "=")))
        wrong.chmod(0o600)
        assert sync("join", base / "other", wrong, remote, fail=True)["state"] == "conflict"
        with connection([*cmd, "serve", replica, "--interval", "5"], env) as reader:
            wait_for(reader, revision=first, state="current")
            assert reader("list") == {"memory_health", "read_note", "search_notes", "recall_memories",
                                      "get_tasks", "get_backlinks", "task_board", "project_context",
                                      "start_session", "sync_status"}
            assert reader("project_context")["total"] == 3
            assert reader("memory_health", project="store")["active"] == 3
            assert reader("start_session", project="store", query="quartz")["sync"]["revision"] == first
            assert "quartz" in reader("read_note", path=note["path"])
            assert reader("recall_memories", query="quartz")["items"][0]["path"] == note["path"]
            assert reader("search_notes", query="quartz")["items"]
            reader("read_note", path="Manual.md", fail=True)
            reader("read_note", path=foreign["path"], fail=True)
            reader("project_context", project="another", fail=True)
            reader("claim_task", project="store", key="ship", fail=True)
            reader("update_task", project="store", key="ship", action="complete",
                   revision=task["revision"], fail=True)
            reader("remember", project="store", key="wrong", kind="fact", text="No", fail=True)
            board = reader("task_board", project="store")
            assert board["items"][0]["work"]["owner"] == task["work"]["owner"]
            assert not board["worker_id"] and not reader("task_board", project="store", filter="mine")["items"]
            offline = base / "offline.git"
            remote.rename(offline)
            save("material", "Granite", revision=note["revision"])
            writer("update_task", project="store", key="ship", action="complete", revision=task["revision"])
            pending = sync("sync", primary, fail=True)
            assert pending["state"] == "pending"
            wait_for(reader, state="offline", revision=first)
            assert "quartz" in reader("read_note", path=note["path"])
            offline.rename(remote)
            second = sync("sync", primary)["revision"]
            assert second == pending["revision"] and second != first
            wait_for(reader, state="current", revision=second)
            assert "Granite" in reader("read_note", path=note["path"])
            assert not reader("task_board", project="store")["items"]
            assert reader("task_board", project="store", filter="done")["total"] == 1
            git("update-ref", ref, first)
            wait_for(reader, state="conflict", revision=second)
            assert "Granite" in reader("read_note", path=note["path"])
            assert sync("sync", primary, fail=True)["state"] == "conflict"
            assert git("rev-parse", ref).decode() == first
            git("update-ref", ref, second)
        # Replaying an authentic old packet with a new Git parent must fail.
        forged = git("commit-tree", first + "^{tree}", "-p", second, "-m", "different parent").decode()
        git("update-ref", ref, forged)
        assert sync("sync", replica, fail=True)["revision"] == second
        git("update-ref", ref, second)
        assert sync("sync", replica)["state"] == "current"
        old = save("retired", "Outdated")
        sync("sync", primary)
        updated = save("current", "New policy")
        writer("supersede_memory", project="store", kind="fact", key="retired", revision=old["revision"],
               replacement_key="current", replacement_revision=updated["revision"])
        merged = sync("sync", primary)["revision"]
        assert sync("sync", replica)["revision"] == merged
        (root / note["path"]).write_text("External edit")
        assert sync("sync", primary, fail=True)["reason"] == "export_failed"
        (root / note["path"]).unlink()
        assert sync("sync", primary, fail=True)["reason"] == "missing_records"
        assert git("rev-parse", ref).decode() == merged
        assert sync("sync", primary, "--accept-removals")["revision"] != second
        assert sync("sync", replica)["state"] == "current"
        assert not list(replica.rglob("*.md"))
        assert not list(replica.rglob("snapshot.json"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
    print("Project sync checks passed")
