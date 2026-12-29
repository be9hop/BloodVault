"""Check the packaged Mac pilot, including client failures and cleanup."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from mcp_client import connection
from pilot import exercise


def test(binary, base):
    script = binary.parent.parent / "Resources/pilot.py"
    command = [sys.executable, "-B", script]
    env = dict(os.environ, HOME=str(base), XDG_STATE_HOME=str(base / "untouched"), TMPDIR=str(base))
    expected = ["local_backup", "project_isolation", "task_activity", "session_resume", "verified_restore"]

    result = subprocess.run(command, env=env, capture_output=True, timeout=60, check=True)
    assert json.loads(result.stdout) == dict(ok=True, mode="automatic", passed=expected)
    assert not list(base.iterdir())
    command.append("--serve")
    for case in ("abandoned", "wrong decision", "no handoff", "no next steps", "success"):
        with tempfile.TemporaryFile() as log:
            try:
                with connection(command, env, client="trial-client", stderr=log) as call:
                    def client(name, **args):
                        if case == "wrong decision" and name == "remember":
                            args["text"] = "Reserve 999 shuttles."
                        if name == "end_session":
                            if case == "no handoff":
                                return
                            if case == "no next steps":
                                del args["next_steps"]
                        return call(name, **args)

                    if case != "abandoned":
                        exercise(client)
            except RuntimeError as exc:
                assert case != "success" and str(exc) == "MCP server exited unsuccessfully", exc
            else:
                assert case == "success", case
            log.seek(0)
            report = json.load(log)
            assert report["mode"] == "stdio" and report["ok"] == (case == "success"), report
            if case == "success":
                assert report["passed"] == expected
            else:
                assert report["error"] == {
                    "abandoned": "Expected a claim, progress and completion",
                    "wrong decision": "Incorrect decision",
                    "no handoff": "No session backup request",
                    "no next steps": "Missing next steps",
                }[case], report
        assert not list(base.iterdir()), case
    assert not (script.parent / "__pycache__").exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
    print("Disposable Mac agent pilot checks passed")
