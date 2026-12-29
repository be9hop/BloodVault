"""Small synchronous stdio client for local BloodVault checks."""
from contextlib import contextmanager
import json
import subprocess
import threading


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


@contextmanager
def connection(command, env, client="sync-test", stderr=None):
    proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr, env=env,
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
            require(reply.get("jsonrpc") == "2.0" and reply["id"] == serial, "Unexpected MCP response")
            return reply

    def call(name, fail=False, **args):
        if name == "list":
            return {row["name"] for row in rpc("tools/list", {})["result"]["tools"]}
        reply = rpc("tools/call", dict(name=name, arguments=args))
        if fail:
            require("error" in reply or reply["result"].get("isError"), f"Unexpected success for {name}")
            return
        require("result" in reply and not reply["result"].get("isError"), f"MCP call failed for {name}")
        text = reply["result"]["content"][0]["text"]
        return text if name == "read_note" else json.loads(text)

    try:
        hello = rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                   "clientInfo": {"name": client, "version": "1"}})
        require(hello["result"]["serverInfo"]["name"] == "bloodvault", "Unexpected server")
        rpc("notifications/initialized", {}, True)
        yield call
        proc.stdin.close()
        require(proc.wait(timeout=10) == 0, "MCP server exited unsuccessfully")
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()
