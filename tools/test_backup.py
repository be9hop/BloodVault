"""Run the installed backup companion offline with disposable vaults and Git remotes."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile


def test(binary, base):
    backup = binary.with_name("BloodVaultBackup")
    env = dict(os.environ, HOME=str(base), LOCALAPPDATA=str(base / "state"),
               XDG_STATE_HOME=str(base / "state"), GIT_CONFIG_GLOBAL="/dev/null",
               GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")
    root = base / "Test Notes"
    root.mkdir()
    store, remote, key = base / "local.git", base / "remote.git", base / "recovery.key"

    def run(*args, data="", fail=False):
        r = subprocess.run(args, env=env, capture_output=True, timeout=40, input=data.encode())
        assert bool(r.returncode) == fail, (args, r.stderr)
        return r.stderr if fail else r.stdout

    def git(repo, *args):
        return run("/usr/bin/git", "--git-dir", repo, *args).strip()

    def tool(folder, name, **kwargs):
        messages = [
            dict(id=1, method="initialize", params={"protocolVersion": "2025-11-25", "capabilities": {},
                                                     "clientInfo": {"name": "restore-test", "version": "1"}}),
            dict(method="notifications/initialized", params={}),
            dict(id=2, method="tools/call", params={"name": name, "arguments": kwargs}),
        ]
        packet = "".join(json.dumps(dict(jsonrpc="2.0", **m)) + "\n" for m in messages)
        reply = json.loads(run(binary, "--mcp-agent", folder, data=packet).splitlines()[-1])["result"]
        assert not reply.get("isError"), reply
        return json.loads(reply["content"][0]["text"])

    def info(folder):
        return json.loads(run(binary, "--backup-info", folder))

    def health():
        return tool(root, "backup_status")

    def save(folder, text, **kwargs):
        return tool(folder, "remember", project="shop", kind="fact", key="shipping", text=text, **kwargs)

    previous = save(root, "Prior version from the history folder")
    current = save(root, "Confidential sample", revision=previous["revision"])
    manual = root / "Manual note.md"
    manual.write_text("Only in the vault")
    (root / "media").mkdir()
    (root / "media/empty.png").write_bytes(b"")
    (root / "media/item.pdf").write_bytes(os.urandom(150000))
    (root / ".private.md").write_text("Hidden")
    tool(root, "propose_change", path=manual.name, action="append", text="Pending proposal")
    state = info(root)
    assert state["verified"] == [current["revision"]]
    assert b"Unsafe" in run(backup, "init", root, store, root / "private.key", fail=True)
    assert not store.exists()
    assert b"Unsafe" in run(backup, "init", root, store, key, "https://example.invalid/backup", fail=True)
    assert not store.exists()
    assert b"Unsafe" in run(backup, "init", root, store, key, "git@github.com:be9hop/BloodVault.git", fail=True)
    assert not key.exists() and not store.exists()
    run("/usr/bin/git", "init", "-q", "--bare", "-b", "main", remote)
    assert b"pushed created" in run(backup, "init", root, store, key, remote)
    assert key.stat().st_mode & 0o077 == 0
    assert health()["state"] == "pushed" and health()["pushed_at"]
    first = git(remote, "rev-parse", "main").decode()
    assert b"unchanged" in run(backup, "run", store, key)
    assert git(remote, "rev-list", "--count", "main") == b"1"
    tree = git(remote, "ls-tree", "-r", "--name-only", "main").splitlines()
    assert b"manifest" in tree and all(n == b"manifest" or n[1:].isdigit() for n in tree)
    for name in tree:
        raw = git(remote, "show", "main:" + name.decode())
        for needle in (b"Confidential sample", b"Prior version", b"shipping", b"Manual note", key.read_bytes()):
            assert needle not in raw
    assert not (remote / "bloodvault.json").exists()
    job = plistlib.loads(run(backup, "schedule", store, key))
    assert job["StartInterval"] == 900 and job["WatchPaths"] == [str(Path(state["receipts"]) / "backup.request")]
    assert job["ProgramArguments"] == [str(backup), "run", str(store), str(key)]
    tool(root, "end_session", project="shop", progress="Second snapshot")
    assert health()["requested"]
    offline = base / "offline"
    remote.rename(offline)
    assert b"pending" in run(*job["ProgramArguments"], fail=True)
    assert health()["state"] == "pending" and not health()["requested"]
    second = git(store, "rev-parse", "main")
    assert second.decode() != first
    offline.rename(remote)
    assert b"pushed unchanged" in run(*job["ProgramArguments"])
    assert git(remote, "rev-parse", "main") == second
    assert git(remote, "rev-list", "--count", "main") == b"2"
    assert health()["state"] == "pushed"

    # Simulate loss of both the original vault and its entire state directory.
    clone = base / "recovered.git"
    run("/usr/bin/git", "clone", "--bare", "--no-local", remote, clone)
    root.rename(base / "disconnected")
    env["XDG_STATE_HOME"] = str(base / "new state")
    run(backup, "verify", clone, key)
    run(backup, "restore", clone, key, root)
    restored = info(root)
    assert restored["verified"] == state["verified"] + [
        tool(root, "start_session", project="shop")["handoff"]["revision"]]
    assert not restored["skipped"] and health()["state"] == "restored"
    assert not (Path(restored["receipts"]) / "pending").exists()
    versions = list(Path(restored["history"]).glob("*/*.snap"))
    assert any("Prior version" in v.read_text() for v in versions)
    assert (root / "media/item.pdf").read_bytes() == (base / "disconnected/media/item.pdf").read_bytes()
    assert not (root / ".private.md").exists()
    run(backup, "resume", clone, key, root)
    assert health()["state"] == "local_only" and git(clone, "rev-parse", "main") == second
    assert save(root, "Healthy after restore", revision=current["revision"])["status"] == "updated"
    run(backup, "run", clone, key)
    assert git(clone, "rev-parse", "main^") == second
    run(backup, "restore", clone, key, root, fail=True)
    older = base / "Older"
    run(backup, "restore", clone, key, older, first)
    assert info(older)["verified"] == state["verified"]
    run(backup, "resume", clone, key, older, fail=True)
    assert (older / manual.name).read_bytes() == manual.read_bytes()
    run(backup, "run", store, key, fail=True)  # Same path but different vault identity.

    # The helper refuses to publish detected credentials or follow note symlinks.
    local, secret = base / "another.git", base / "second.key"
    run(backup, "init", root, local, secret)
    assert health()["state"] == "local_only"
    # A different nonempty destination must reject an unrelated history.
    assert b"pending" in run(backup, "remote", local, secret, remote, fail=True)
    assert git(remote, "rev-parse", "main") == second
    run(backup, "remote", local, secret, "off")
    assert health()["state"] == "local_only" and health()["pushed_at"] == 0
    manual.write_text("api_key = " + "synthetic" * 4)
    assert b"credential" in run(backup, "run", local, secret, fail=True)
    assert health()["state"] == "blocked"
    manual.unlink()
    manual.symlink_to(key)
    run(backup, "run", local, secret, fail=True)
    assert git(local, "rev-list", "--count", "main") == b"1"
    wrong = base / "Wrong"
    run(backup, "restore", clone, secret, wrong, fail=True)
    assert not wrong.exists()
    key.chmod(0o644)
    run(backup, "verify", clone, key, fail=True)
    key.chmod(0o600)
    # Replace one authenticated object with a different valid Git blob.
    run("/usr/bin/git", "--git-dir", clone, "read-tree", "main")
    other = git(clone, "rev-parse", "main:b1").decode()
    git(clone, "update-index", "--cacheinfo", "100644," + other + ",b0")
    bad_tree = git(clone, "write-tree").decode()
    bad = git(clone, "-c", "user.name=test", "-c", "user.email=test@localhost",
              "commit-tree", bad_tree, "-m", "corrupt").decode()
    run(backup, "verify", clone, key, bad, fail=True)
    run(backup, "restore", clone, key, wrong, bad, fail=True)
    assert not wrong.exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
    print("Backup and disaster recovery checks passed")
