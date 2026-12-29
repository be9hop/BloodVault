"""Offline isolation, recovery, redaction and reconnect tests using real MCP processes."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile


def verify(binary, base):
    root, state = base / "Vault", base / "state"
    root.mkdir()
    env = dict(os.environ, HOME=str(base), XDG_STATE_HOME=str(state), LOCALAPPDATA=str(state))
    admin = ["--mcp-agent", root]
    scoped = ["--mcp-project", root, "shop"]
    reader = [*scoped, "--read-only"]
    secret = "ghp_" + "synthetic" * 4

    def request(mode, name, refused=False, **args):
        # Reconnect on every call. Neither worker ID nor client name grants authority.
        messages = [
            dict(id=1, method="initialize", params={"protocolVersion": "2025-11-25", "capabilities": {},
                                                    "clientInfo": {"name": secret, "version": "1"}}),
            dict(method="notifications/initialized", params={}),
            dict(id=2, method="tools/list", params={}) if name == "list" else
            dict(id=2, method="tools/call", params={"name": name, "arguments": args}),
        ]
        packet = "".join(json.dumps(dict(jsonrpc="2.0", **m)) + "\n" for m in messages)
        result = subprocess.run([binary, *mode], env=env, input=packet, capture_output=True,
                                text=True, check=True, timeout=10)
        reply = json.loads(result.stdout.splitlines()[-1])
        assert secret not in result.stdout + result.stderr
        if refused:
            assert "error" in reply or reply["result"].get("isError"), reply
            return reply
        data = reply["result"]
        assert not data.get("isError"), data
        if name == "list":
            return {row["name"] for row in data["tools"]}
        raw = data["content"][0]["text"]
        return raw if name == "read_note" else json.loads(raw)

    basic = {"memory_health", "read_note", "search_notes", "recall_memories", "get_tasks",
             "get_backlinks", "project_context", "task_board", "start_session"}
    assert request(reader, "list") == basic
    assert not state.exists()
    for name in ["backup_status", "proposal_status", "propose_change"]:
        assert name not in request(scoped, "list")
        request(scoped, name, True)
    request(reader, "remember", True, project="shop", key="item", kind="fact", text="No writes")
    request(reader, "end_session", True, project="shop", progress="No writes")
    assert not state.exists() and not list(root.iterdir())
    foreign = request(admin, "remember", project="other", kind="task", key="foreign", text="hiddenword")
    ordinary = root / "Public.md"
    ordinary.write_text("- [ ] hiddenword #project/shop\n[[item]]")
    item = dict(project="shop", key="item", kind="fact")
    result = request(scoped, "remember", text="Local quartz", **item)
    assert "Local quartz" in request(reader, "read_note", path=result["path"])
    assert request(reader, "project_context")["items"][0]["client"] == "MCP"
    assert request(reader, "project_context")["total"] == 1
    assert request(reader, "memory_health", project="shop")["active"] == 1
    for path in [foreign["path"], ordinary.name]:
        request(reader, "read_note", True, path=path)
        request(scoped, "get_backlinks", True, path=path)
        request(scoped, "recall_memories", True, query="quartz", context_path=path)
    assert not request(reader, "search_notes", query="hiddenword")["items"]
    assert not request(reader, "get_backlinks", path=result["path"])["items"]
    assert not request(reader, "get_tasks")["items"]
    assert request(reader, "recall_memories", query="quartz")["items"][0]["path"] == result["path"]
    for name, params in [
        ("remember", dict(kind="fact", key="rogue", text="Wrong scope")),
        ("project_context", {}), ("task_board", {}), ("memory_health", {}), ("start_session", {}),
        ("end_session", dict(progress="wrong")), ("claim_task", {}), ("maintain_memories", dict(apply=True)),
        ("consolidate_memories", dict(merge_duplicates=True)), ("recall_memories", dict(query="hiddenword")),
    ]:
        request(scoped, name, True, project="other", **params)
    assert not (root / "Agent Memory/other/fact/rogue.md").exists()
    assert not request(admin, "task_board", project="other", filter="claimed")["items"]

    request(scoped, "remember", True, text=secret, revision=result["revision"], **item)
    request(scoped, "end_session", True, project="shop", progress="Done", blockers=secret)
    request(admin, "propose_change", True, action="append", path=ordinary.name, text=secret)
    task = request(scoped, "remember", project="shop", key="test", kind="task", text="Carry boxes")
    claim = request(scoped, "claim_task", project="shop", key="test", revision=task["revision"])
    request(scoped, "update_task", True, project="shop", key="test", revision=claim["task"]["revision"],
            action="progress", note=secret)
    assert all(secret.encode() not in path.read_bytes() for path in base.rglob("*") if path.is_file())
    ordinary.write_text("hiddenword\n" + secret)
    for mode in [["--mcp", root], ["--mcp-propose", root], admin]:
        assert request(mode, "read_note", path=ordinary.name) == "[REDACTED]"
        assert all(row["path"] != ordinary.name for row in request(mode, "search_notes", query="hiddenword")["items"])
        assert all(row["path"] != ordinary.name for row in request(mode, "recall_memories", query="hiddenword")["items"])

    # Recreate the exact on-disk states on either side of the final receipt update.
    receipts, = (state / "BloodVault/approvals").iterdir()
    receipt = receipts / (result["revision"] + ".json")
    row = json.loads(receipt.read_text())
    marker = receipts / "inflight"
    for manual in [False, True]:
        row["status"] = "applying"
        receipt.write_text(json.dumps(row))
        marker.write_text(result["revision"])
        if manual:
            (root / result["path"]).write_text("Manual change")
        assert request(reader, "memory_health", project="shop")["skipped"] == 1
        assert marker.exists()
        report = request(scoped, "memory_health", project="shop")
        assert report["skipped"] == int(manual) and not marker.exists()
        assert json.loads(receipt.read_text())["status"] == ("interrupted" if manual else "applied")
    request(reader, "read_note", True, path=result["path"])
    assert (root / result["path"]).read_text() == "Manual change"
    args = dict(project="shop", key="loop", kind="fact")
    revision = ""
    for i in range(12):
        revision = request(scoped, "remember", text=f"version {i}", revision=revision, **args)["revision"]
    assert request(scoped, "remember", text="version 11", revision=revision, **args)["status"] == "unchanged"
    refused = request(admin, "remember", True, text="version 12", revision=revision, **args)
    assert "limit" in str(refused)
    assert request(reader, "project_context", key="loop")["items"][0]["revision"] == revision


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
    print("Agent safety checks passed")
