"""Exercise the bundled stdio server using a disposable Markdown vault."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading


def verify(binary, base):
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
    proc = subprocess.Popen([binary, "--mcp", vault], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, encoding="utf8")
    timeout = threading.Timer(30, proc.kill)
    timeout.start()
    serial = 0

    def request(method, params, notify=False):
        nonlocal serial
        serial += 1
        packet = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            packet["id"] = serial
        proc.stdin.write(json.dumps(packet) + "\n")
        proc.stdin.flush()
        if not notify:
            reply = json.loads(proc.stdout.readline())
            assert reply.get("id") == serial and "result" in reply, reply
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
        assert {t["name"] for t in tools} == {"read_note", "search_notes", "get_tasks", "get_backlinks"}
        assert all(t["annotations"]["readOnlyHint"] for t in tools)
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
        note.write_text("External change\n")
        assert call("read_note", path="Home.md") == "External change\n"
        vault.rename(base / "previous")
        vault.mkdir()
        (vault / "Home.md").write_text("different vault")
        call("read_note", error=True, path="Home.md")
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
    finally:
        timeout.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(sys.argv[1]).resolve(), Path(tmp))
    print("MCP checks passed")
