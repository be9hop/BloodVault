"""Exercise the bundled stdio server using a disposable Markdown vault."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading


def verify(binary, base, proposals):
    vault = base / "Notes With Spaces"
    vault.mkdir()
    note = vault / "Home.md"
    note.write_text("# Overview\nSee [[Plan]]\n- [ ] pick apricots\n- [x] done\n", encoding="utf8")
    (vault / "Plan.md").write_text("# Start\ncafé\n# End\nfinish\n", encoding="utf8")
    (vault / ".hidden").mkdir()
    (vault / ".hidden/secret.md").write_text("private")
    (base / "outside.md").write_text("private")
    (vault / "alias.md").symlink_to(base / "outside.md")
    (vault / "large.md").write_text("x" * 70000)
    mode = "--mcp-propose" if proposals else "--mcp"
    state = base / "local-state"
    proc = subprocess.Popen([binary, mode, vault], env=dict(os.environ, HOME=str(base),
                            XDG_STATE_HOME=str(state), LOCALAPPDATA=str(state)), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, encoding="utf8")
    timeout = threading.Timer(30, proc.kill)
    timeout.start()
    serial = 0

    def request(method, params, notify=False, refused=False):
        nonlocal serial
        serial += 1
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            packet["id"] = serial
        proc.stdin.write(json.dumps(packet) + "\n")
        proc.stdin.flush()
        if not notify:
            reply = json.loads(proc.stdout.readline())
            assert reply.get("id") == serial, reply
            if refused:
                assert "error" in reply or reply.get("result", {}).get("isError"), reply
                return
            assert "result" in reply, reply
            return reply["result"]

    def call(name, error=False, **args):
        result = request("tools/call", {"name": name, "arguments": args})
        assert result.get("isError", False) == error, result
        return result["content"][0]["text"]

    try:
        request("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                               "clientInfo": {"name": "local-test", "version": "1"}})
        request("notifications/initialized", {}, notify=True)
        tools = request("tools/list", {})["tools"]
        names = {"read_note", "search_notes", "get_tasks", "get_backlinks", "recall_memories"}
        if proposals:
            names |= {"propose_change", "proposal_status"}
        assert {t["name"] for t in tools} == names
        for t in tools:
            assert t["annotations"]["readOnlyHint"] == (t["name"] != "propose_change")
        # A client can try to call an unadvertised tool directly.
        for forbidden in ["approve_change", "write_note", "reject_change"]:
            request("tools/call", {"name": forbidden, "arguments": {}}, refused=True)
        if proposals:
            def submit(action="append", path="Home.md", text="proposed", **kwargs):
                return call("propose_change", action=action, path=path, text=text, **kwargs)

            original = note.read_bytes()
            for path in ["../outside.md", "alias.md", ".hidden/secret.md", "HOME.md", "missing.md"]:
                submit(path=path, error=True)
            submit(action="delete", error=True)
            submit(action="create", path="Work/New.md", error=True)
            submit(action="replace", before="apricot trees", error=True)
            submit(action="replace", before="- [", error=True)
            submit(text="a" * 4097, error=True)
            submit(text=" \n", error=True)
            submit(text="\u202efake", error=True)
            submit(action="append", before="unused", error=True)
            assert not state.exists()
            for args in [{}, {"action":"replace","before":"apricots","text":"cherries"},
                         {"action":"create","path":"Inbox/New.md","text":"# New\nこんにちは"}]:
                pending = json.loads(submit(**args))
                assert pending["status"] == "pending" and pending["id"].isdigit()
                assert json.loads(call("proposal_status", id=pending["id"])) == pending
            call("proposal_status", id="../outside", error=True)
            assert note.read_bytes() == original and not (vault / "Inbox").exists()
            queue = list(state.glob("BloodVault/approvals/*/pending/*.json"))
            assert len(queue) == 3
            assert all(json.loads(f.read_text())["client"] == "local-test" for f in queue)
        else:
            request("tools/call", {"name": "propose_change", "arguments": {
                "path": "Home.md", "action": "append", "text": "unapproved"}}, refused=True)
            assert not state.exists() and "unapproved" not in note.read_text()
        assert call("read_note", path="Home.md") == note.read_text()
        excerpt = call("read_note", path="Plan.md", section="Start")
        assert "café" in excerpt and "finish" not in excerpt
        assert json.loads(call("search_notes", query="cafe"))["items"][0]["path"] == "Plan.md"
        assert json.loads(call("get_backlinks", path="Plan.md"))["items"][0]["line"] == 2
        tasks = json.loads(call("get_tasks"))["items"]
        assert len(tasks) == 1 and tasks[0]["text"] == "pick apricots"
        for path in ("../outside.md", str(base / "outside.md"), "alias.md", ".hidden/secret.md",
                     "large.md", "HOME.md"):
            call("read_note", error=True, path=path)
        assert not json.loads(call("search_notes", query="private"))["items"]
        memory = vault / "Journal.md"
        body = "The physician prescribed antibiotics to treat my infection."
        memory.write_text(f"---\ntags: [journal/visit]\n---\n# Appointment\n\n{body}\n")
        def recall(query, **options):
            return json.loads(call("recall_memories", query=query, **options))

        hit = recall("antibiotics #journal", limit=1)["items"][0]
        assert (hit["path"], hit["line"], hit["heading"], hit["text"]) == ("Journal.md", 6, "Appointment", body)
        answer = recall("The doctor gave me medicine for an illness", limit=1)
        if answer["mode"] == "hybrid":
            assert answer["items"][0]["path"] == "Journal.md" and answer["items"][0]["reason"] == "semantic", answer
        else:
            assert answer["mode"] == "keywords"
        assert not recall("antibiotics #journal", context_path="Journal.md")["items"]
        assert not recall("private #hidden")["items"]
        assert all(i["path"] not in ("alias.md", ".hidden/secret.md") for i in recall("private")["items"])
        for args in [{"context_path": "../outside.md"}, {"context_path": "alias.md"}, {"limit": 0}, {"limit": 13}]:
            call("recall_memories", query="visit", error=True, **args)
        for q in [" ", "#journal", "x" * 513]:
            call("recall_memories", query=q, error=True)
        assert memory.read_text().endswith(body + "\n")
        memory.write_text("New text\n")
        assert not recall("antibiotics #journal")["items"]
        memory.unlink()
        assert all(i["path"] != "Journal.md" for i in recall("antibiotics")["items"])
        note.write_text("External change\n")
        assert call("read_note", path="Home.md") == "External change\n"
        vault.rename(base / "previous")
        vault.mkdir()
        (vault / "Home.md").write_text("different vault")
        call("read_note", error=True, path="Home.md")
        call("recall_memories", query="Home", error=True)
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
    finally:
        timeout.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    for proposals in [False, True]:
        with tempfile.TemporaryDirectory() as tmp:
            verify(Path(sys.argv[1]).resolve(), Path(tmp), proposals)
    print("MCP checks passed")
