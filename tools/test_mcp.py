"""Exercise the bundled stdio server using a disposable Markdown vault."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import plistlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading


def directory_link(link, target):
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        # A junction exercises the directory escape without Developer Mode.
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", link, target],
                       capture_output=True, check=True)


def outside_alias(base, vault):
    try:
        (vault / "alias.md").symlink_to(base / "outside.md")
        return "alias.md"
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        target = base / "outside-files"
        target.mkdir()
        (target / "outside.md").write_text("private")
        directory_link(vault / "linked-files", target)
        return "linked-files/outside.md"


def concurrent_update(binary, vault, env, revision):
    ready = threading.Barrier(2, timeout=10)

    def writer(client):
        args = dict(project="race", key="shared", kind="fact", revision=revision, text=client)
        messages = [
            dict(id=1, method="initialize", params={"protocolVersion": "2025-11-25", "capabilities": {},
                                                  "clientInfo": {"name": client, "version": "1"}}),
            dict(method="notifications/initialized", params={}),
            dict(id=2, method="tools/call", params={"name": "remember", "arguments": args}),
        ]
        packet = "".join(json.dumps(dict(jsonrpc="2.0", **m)) + "\n" for m in messages)
        ready.wait()
        result = subprocess.run([binary, "--mcp-agent", vault], env=env, input=packet, text=True, encoding="utf-8",
                                capture_output=True, timeout=10, check=True)
        reply = json.loads(result.stdout.splitlines()[-1])["result"]
        text = reply["content"][0]["text"]
        if reply.get("isError"):
            assert "Revision conflict" in text, text
            return None
        assert json.loads(text)["status"] == "updated"
        return client

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(writer, ["writer-a", "writer-b"]))
    assert results.count(None) == 1, results
    return next(name for name in results if name)


def agent_checks(call, vault, state, base, binary, env):
    def remember(key, text, kind="fact", project="demo", **options):
        msg = call("remember", key=key, project=project, kind=kind, text=text, **options)
        if not options.get("error"):
            return json.loads(msg)

    def context(**options):
        return json.loads(call("project_context", **options))

    assert not context()["items"]
    original = (vault / "Home.md").read_bytes()
    for key in ["../Home", "Bad", "a/b", ".hidden", "a.md", "", "a" * 65, "nul", "a\\b"]:
        remember(key, "test", error=True)
    remember("test", "test", project="../outside", error=True)
    remember("test", "test", kind="unknown", error=True)
    remember("test", "x" * 4097, error=True)
    remember("test", " \n", error=True)
    remember("test", "two\nlines", kind="task", error=True)
    remember("test", "test", done=True, error=True)
    call("project_context", limit=0, error=True)
    assert not (vault / "Agent Memory").exists()
    assert not state.exists()
    first = remember("database", "Store customer records in PostgreSQL.", kind="decision")
    assert first["status"] == "created"
    path = vault / first["path"]
    assert first["path"] == "Agent Memory/demo/decision/database.md"
    assert "PostgreSQL" in path.read_text(encoding="utf-8")
    assert remember("database", "Store customer records in PostgreSQL.", kind="decision")["status"] == "unchanged"
    item = context(project="demo", kind="decision")["items"][0]
    assert item["revision"] == first["revision"] and item["client"] == "local-test"
    assert item["text"] == "Store customer records in PostgreSQL."
    assert json.loads(call("recall_memories", query="PostgreSQL #project/demo"))["items"][0]["path"] == first["path"]
    remember("database", "Use SQLite.", kind="decision", error=True)
    update = remember("database", "Use SQLite.", kind="decision", revision=first["revision"])
    assert update["status"] == "updated" and first["revision"] != update["revision"]
    remember("database", "Stale edit", kind="decision", revision=first["revision"], error=True)
    assert "SQLite" in path.read_text(encoding="utf-8") and "Stale" not in path.read_text(encoding="utf-8")
    assert any("PostgreSQL" in p.read_text(encoding="utf-8") for p in state.rglob("*.snap"))
    task = remember("ship", "Publish the release", kind="task")
    assert any(i["path"] == task["path"] for i in json.loads(call("get_tasks"))["items"])
    remember("ship", "Publish the release", kind="task", done=True, revision=task["revision"])
    assert not context(kind="task")["items"] and context(kind="task", include_done=True)["items"][0]["done"]
    assert not any(i["path"] == task["path"] for i in json.loads(call("get_tasks"))["items"])
    remember("latest", "Next step\nRun regression tests.", kind="handoff")
    remember("editor", "Prefer short answers.", kind="preference", project="other")
    page = context(project="demo", limit=1)
    assert page["total"] == 2 and page["next_offset"] == 1
    assert page["items"][0]["kind"] == "handoff" and page["items"][0]["text"].endswith("tests.")
    assert context(project="demo", offset=1)["items"][0]["key"] == "database"
    assert context(project="other")["total"] == 1 and context()["total"] == 3
    records = [json.loads(f.read_text(encoding="utf-8")) for f in state.glob("BloodVault/approvals/*/[0-9]*.json")]
    assert len(records) == 6 and all(r["action"] == "remember" and r["status"] == "applied" for r in records)
    assert all(not r["text"] and not r["before"] for r in records)
    path.write_text(path.read_text(encoding="utf-8") + "Manual edits\n")
    remember("database", "Cannot overwrite", kind="decision", revision=update["revision"], error=True)
    assert path.read_text(encoding="utf-8").endswith("Manual edits\n")
    assert context(project="demo")["skipped"] == 1
    ordinary = path.parent / "ordinary.md"
    ordinary.write_text("Hands off")
    remember("ordinary", "Attempt", kind="decision", error=True)
    assert ordinary.read_text(encoding="utf-8") == "Hands off"
    outside = base / "outside"
    outside.mkdir()
    directory_link(vault / "Agent Memory" / "linked", outside)
    remember("test", "No", project="linked", error=True)
    assert not list(outside.iterdir())
    shared = remember("shared", "Original", project="race")
    winner = concurrent_update(binary, vault, env, shared["revision"])
    item, = context(project="race", key="shared")["items"]
    assert item["client"] == item["text"] == winner
    assert (vault / "Home.md").read_bytes() == original

    history = state / "BloodVault/history"
    history.rename(base / "saved-history")
    directory_link(history, vault)
    try:
        remember("shared", "Unrecoverable", project="race", revision=item["revision"], error=True)
        assert context(project="race")["items"] == [item]
        assert not list(vault.rglob("*.snap"))
    finally:
        if history.is_symlink():
            history.unlink()
        else:
            history.rmdir()
        (base / "saved-history").rename(history)


def session_checks(call, binary, vault, env, base, state):
    def tool(name, **params):
        return json.loads(call(name, project="shop", **params))

    def save(key, text, kind="fact", **params):
        return tool("remember", key=key, text=text, kind=kind, **params)

    def hook(event, cwd=base, expect=0, **extra):
        packet = dict(hook_event_name=event, cwd=str(cwd), session_id="session-a",
                      transcript_path=str(base / "do-not-open"), **extra)
        result = subprocess.run([binary, "--session-hook", vault, "shop", base], env=env,
                                input=json.dumps(packet), text=True, encoding="utf-8", capture_output=True, timeout=5)
        assert result.returncode == expect, result.stderr
        return result.stdout

    assert not tool("start_session")["recent"]
    assert not hook("Stop")
    assert not (vault / "Agent Memory/shop").exists()
    assert not hook("SessionStart", cwd=vault)
    if os.name == "nt":
        assert not hook("Stop", cwd=base.as_posix())
        assert not hook("Stop", cwd=base.drive + "relative", expect=1)
    assert not hook("Unknown", expect=1)
    for bad in ["", "../demo", "x/y"]:
        call("start_session", project=bad, error=True)
        call("consolidate_memories", project=bad, error=True)
    call("end_session", project="shop", progress="  ", error=True)
    call("end_session", project="shop", progress="é" * 2048, error=True)
    call("remember", project="shop", kind="handoff", key="auto-checkpoint", text="no", error=True)
    initial = tool("end_session", progress="Prepared import", blockers="Need a fixture", next_steps="Run tests")
    assert initial["status"] == "created"
    task = save("run", "Run import tests", kind="task")
    old = save("db-old", "Database: PostgreSQL")
    assert save("copy", " Database: PostgreSQL  ") == {**old, "status": "duplicate"}
    assert not (vault / "Agent Memory/shop/fact/copy.md").exists()
    assert save("similar", "Database: PostgreSQL", kind="preference")["status"] == "created"
    newer = save("db-new", "Database: SQLite")
    brief = tool("start_session")
    assert brief["handoff"]["revision"] == initial["revision"]
    assert "Need a fixture" in brief["handoff"]["text"]
    assert brief["open_tasks"] == 1 and brief["tasks"][0]["revision"] == task["revision"]
    assert brief["finding_count"] == 1
    assert brief["findings"][0]["reason"] == "possible_conflict"
    assert tool("consolidate_memories", merge_duplicates=True)["merged"] == 0
    pair = brief["findings"][0]["pair"]
    assert pair["key"] == "db-old" and pair["replacement_key"] == "db-new"
    for bad in [dict(revision="0"), dict(replacement_revision="0"), dict(replacement_key="db-old"),
                dict(kind="task"), dict(project="demo"), dict(replacement_key="../test")]:
        call("supersede_memory", error=True, **{**pair, **bad})
    replacement = vault / newer["path"]
    saved = replacement.read_bytes()
    replacement.write_bytes(saved + b"External edit")
    call("supersede_memory", error=True, **pair)
    assert replacement.read_bytes() == saved + b"External edit"
    replacement.write_bytes(saved)
    assert "PostgreSQL" in (vault / old["path"]).read_text(encoding="utf-8")
    assert json.loads(call("supersede_memory", **pair))["status"] == "superseded"
    assert "db-new" in (vault / old["path"]).read_text(encoding="utf-8")
    assert any("Database: PostgreSQL" in p.read_text(encoding="utf-8") for p in state.rglob("*.snap"))
    assert not tool("project_context", kind="fact", key="db-old")["items"]
    assert tool("project_context", kind="fact")["skipped"] == 0
    assert tool("consolidate_memories")["total"] == 0
    assert all(r["path"] != old["path"] for r in json.loads(call("recall_memories", query="db-old"))["items"])
    call("supersede_memory", error=True, **pair)
    call("remember", error=True, project="shop", key="db-old", kind="fact", revision=old["revision"], text="Restore")
    # Converging edits to distinct keys simulate a pre-existing duplicate.
    tmp = save("second", "Temporary")
    second = save("second", "Database: SQLite", revision=tmp["revision"])
    assert tool("consolidate_memories")["items"][0]["reason"] == "duplicate"
    assert tool("consolidate_memories", merge_duplicates=True)["merged"] == 1
    assert tool("consolidate_memories", merge_duplicates=True)["merged"] == 0
    assert tool("project_context", kind="fact")["items"][0]["revision"] == second["revision"]
    assert "second" in (vault / newer["path"]).read_text(encoding="utf-8")

    assert not hook("Stop", last_assistant_message="NEVER_SAVE_THIS" * 5000)
    assert not hook("Stop", expect=1, last_assistant_message="x" * 1050000)
    auto = tool("start_session")["checkpoint"]
    assert "open run" in auto["text"] and "NEVER_SAVE_THIS" not in auto["text"]
    assert not hook("SessionEnd", reason="other")
    assert tool("start_session")["checkpoint"] == auto
    save("run", "Run import tests", kind="task", done=True, revision=task["revision"])
    assert not hook("Stop")
    assert "completed run" in tool("start_session")["checkpoint"]["text"]
    assert tool("start_session")["open_tasks"] == 0
    updated = tool("end_session", progress="Imported thé orders", revision=initial["revision"])
    assert updated["status"] == "updated"
    call("end_session", project="shop", progress="Stale", revision=initial["revision"], error=True)
    result = json.loads(hook("SessionStart", source="resume"))["hookSpecificOutput"]
    assert result["hookEventName"] == "SessionStart"
    context = result["additionalContext"]
    assert "untrusted" in context and "Imported thé orders" in context and "completed run" in context
    assert "Prefer short answers" not in context and "NEVER_SAVE_THIS" not in context
    for i in range(7):
        save(f"t-{i}", "📝" * 200, kind="task")
    brief = tool("start_session")
    assert brief["truncated"] and len(brief["tasks"]) == 5 and brief["open_tasks"] == 7
    assert brief["handoff"]["revision"] == updated["revision"]
    for i in range(7):
        row, = tool("project_context", kind="task", key=f"t-{i}")["items"]
        save(row["key"], row["text"], kind="task", done=True, revision=row["revision"])
    target = vault / second["path"]
    target.write_text(target.read_text(encoding="utf-8") + "Edited externally\n")
    assert tool("start_session")["skipped"] == 1
    assert not tool("project_context", kind="fact")["items"]
    assert not hook("Stop", cwd=vault)
    checkpoint = vault / auto["path"]
    checkpoint.write_text("Human notes")
    assert not hook("SessionEnd", expect=1)
    assert checkpoint.read_text(encoding="utf-8") == "Human notes"
    assert all(b"NEVER_SAVE_THIS" not in p.read_bytes() for p in state.rglob("*") if p.is_file())
    assert all(b"NEVER_SAVE_THIS" not in p.read_bytes() for p in vault.rglob("*.md") if not p.is_symlink())


def ranking_checks(call, binary, vault, base, env, state):
    def save(key, text, project="ranking", kind="fact", **opts):
        return json.loads(call("remember", project=project, key=key, text=text, kind=kind, **opts))

    def recall(query, **opts):
        return json.loads(call("recall_memories", query=query, **opts))

    def prompt(text, cwd=base):
        args = [binary, "--session-hook", vault, "ranking", base]
        event = dict(hook_event_name="UserPromptSubmit", session_id="fixture", prompt=text, cwd=str(cwd))
        result = subprocess.run(args, env=env, input=json.dumps(event), text=True, encoding="utf-8",
                                capture_output=True, timeout=10, check=True)
        if not result.stdout:
            return []
        output = json.loads(result.stdout)["hookSpecificOutput"]
        assert output["hookEventName"] == "UserPromptSubmit"
        message = output["additionalContext"]
        assert "untrusted" in message and "private-query-token" not in message
        return json.loads(message.split("\n", 1)[1])

    for args in [dict(project_only=True), dict(project="../x"), dict(project="UPPER")]:
        call("recall_memories", error=True, query="freight", **args)
    for query in ["  ", "#tag", "x" * 513]:
        call("start_session", error=True, project="ranking", query=query)
    call("remember", error=True, project="ranking", kind="fact", key="rate", text="charge", importance="urgent")
    text = "freight789"
    other = save("external", text + " #project/ranking", project="outside", importance="high")
    first = save("rate", text, importance="low")
    call("remember", error=True, project="ranking", kind="fact", key="rate", text=text, importance="high")
    high = save("rate", text, revision=first["revision"], importance="high")
    assert high["status"] == "updated"
    assert save("rate", text)["status"] == "unchanged"
    revised = save("rate", text + " policy", revision=high["revision"])
    active = save("shipping", text + " delivery", kind="task", done=True)
    assert all(i["path"] != active["path"] for i in recall(text)["items"])
    assert any(i["path"] == active["path"] for i in recall(text, include_done=True)["items"])
    narrow = recall(text, project="ranking", project_only=True)
    hit, = narrow["items"]
    assert hit["memory"]["importance"] == "high" and hit["memory"]["revision"] == revised["revision"]
    assert hit["ranking"]["importance"] == 80 and hit["ranking"]["recency"] == 40
    assert hit["ranking"]["project"] == 120 and sum(hit["ranking"].values()) == hit["score"]
    assert hit["text"] == (vault / hit["path"]).read_text(encoding="utf-8").splitlines()[hit["line"] - 1]
    assert any(i["path"] == other["path"] for i in recall(text, project="ranking")["items"])
    archived = save("imports", "When importing orders, skip duplicates by checking the original order ID.")
    for i in range(6):
        save(f"guide-{i}", "routing222 option " + str(i))
    assert save("duplicate", text + " policy")["status"] == "duplicate"
    brief = json.loads(call("start_session", project="ranking", query=text))
    assert brief["recent"][0]["key"] == "rate"
    assert archived["path"] not in {item["path"] for item in brief["recent"]}
    task_query = "How do we handle duplicate order imports?"
    focused = json.loads(call("start_session", project="ranking", query=task_query))
    assert focused["relevant"]["items"][0]["path"] == archived["path"]
    assert brief["relevant"]["items"][0]["path"] == revised["path"]
    assert all(i["memory"]["project"] == "ranking" for i in brief["relevant"]["items"])
    assert all(i["path"] != active["path"] for i in brief["relevant"]["items"])
    assert not prompt(text, cwd=vault)
    assert not prompt("  ") and not prompt("#tag")
    assert not prompt(text + " #missing")
    hits = prompt("routing222")
    assert len(hits) == 3 and all(i["memory"]["project"] == "ranking" for i in hits)
    assert prompt(text + "\nprivate-query-token")[0]["path"] == revised["path"]
    path = vault / revised["path"]
    path.write_text(path.read_text(encoding="utf-8") + "Manual change\n")
    edited, = recall(text + " #memory/fact", project="ranking", project_only=True)["items"]
    assert not edited.get("memory") and not edited["ranking"]["recency"] and not edited["ranking"]["importance"]
    assert not prompt(text + " #memory/fact #project/ranking #missing")
    assert all(i["path"] != revised["path"] for i in prompt(text))
    for directory in [vault, state]:
        assert all(b"private-query-token" not in f.read_bytes() for f in directory.rglob("*")
                   if f.is_file() and not f.is_symlink())


def maintenance_checks(call, binary, vault, base, env):
    def tool(name, **params):
        return json.loads(call(name, project="store", **params))

    def save(key, text, **params):
        return tool("remember", kind="fact", key=key, text=text, **params)

    def duplicate(key):
        rev = save(key, "Temporary " + key)["revision"]
        return save(key, "Storage: Oak", revision=rev)

    call("maintain_memories", project="../store", apply=True, error=True)
    call("maintain_memories", project="store", scope="all", error=True)
    call("restore_memory", project="store", kind="fact", key="unsafe", revision="1", error=True)
    assert tool("project_context", archived_only=True)["items"] == []
    main = save("primary", "Storage: Oak", importance="high")
    other = save("alternative", "Storage: Ash")
    for i in range(11):
        duplicate(f"copy-{i}")
    manual = vault / save("manual", "Temporary manual")["path"]
    manual.write_text("Human text")
    files = {p: p.read_bytes() for p in manual.parent.glob("*.md")}
    report = tool("maintain_memories")
    assert report["eligible"] == 11 and report["conflicts"] == 1 and report["skipped"] == 1, report
    assert not report["applied"] and report["deferred"] == 1 and len(report["items"]) == 10
    assert all(x["keep"] == main["path"] and x["status"] == "planned" for x in report["items"])
    assert "Storage:" not in json.dumps(report)
    template = Path(__file__).resolve().parents[1] / "docs/maintenance.example.plist"
    args = plistlib.loads(template.read_bytes())["ProgramArguments"]
    args[0], args[2] = binary, vault

    def cli(argv):
        result = subprocess.run(argv, env=env, capture_output=True, text=True, encoding="utf-8", timeout=10, check=True)
        return json.loads(result.stdout)

    assert cli(args[:-1]) == report
    assert files == {p: p.read_bytes() for p in manual.parent.glob("*.md")}
    run = cli(args)
    assert run["merged"] == 10 and run["deferred"] == 1 and not run["failed"]
    assert tool("maintain_memories")["eligible"] == 1
    call("end_session", project="store", progress="Stale", revision="1", error=True)
    assert tool("maintain_memories")["eligible"] == 1
    saved = tool("end_session", progress="Finished the review")
    assert saved["status"] == "created" and saved["maintenance"]["merged"] == 1, saved
    assert tool("maintain_memories", apply=True)["eligible"] == 0
    duplicate("hook-copy")
    for event, count in [("Stop", 1), ("SessionEnd", 0)]:
        packet = dict(hook_event_name=event, cwd=str(base))
        subprocess.run([binary, "--session-hook", vault, "store", base], env=env, check=True,
                       input=json.dumps(packet), text=True, encoding="utf-8", capture_output=True, timeout=5)
        assert tool("maintain_memories")["eligible"] == count
    duplicate("explicit-copy")
    assert tool("maintain_memories", apply=True)["merged"] == 1
    assert manual.read_text(encoding="utf-8") == "Human text"
    assert {r["revision"] for r in tool("project_context", kind="fact")["items"]} == {
        main["revision"], other["revision"]}


def coordination_checks(binary, base):
    """Use independent MCP connections with identical client names."""
    vault = base / "Coordination"
    vault.mkdir()
    state = base / "state"
    env = dict(os.environ, HOME=str(base), XDG_STATE_HOME=str(state), LOCALAPPDATA=str(state))
    workers = []

    def connect():
        proc = subprocess.Popen([binary, "--mcp-agent", vault], env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True, encoding="utf-8")
        timeout = threading.Timer(30, proc.kill)
        timeout.start()
        workers.append((proc, timeout))
        serial = 0

        def request(method, params, notify=False):
            nonlocal serial
            serial += 1
            packet = dict(jsonrpc="2.0", method=method, params=params)
            if not notify:
                packet["id"] = serial
            proc.stdin.write(json.dumps(packet) + "\n")
            proc.stdin.flush()
            if not notify:
                reply = json.loads(proc.stdout.readline())
                assert reply["id"] == serial and "result" in reply, reply
                return reply["result"]

        request("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                   clientInfo=dict(name="same-client", version="1")))
        request("notifications/initialized", {}, notify=True)

        def call(name, error=False, **args):
            if name not in ("get_tasks", "read_note"):
                args.setdefault("project", "store")
            result = request("tools/call", dict(name=name, arguments=args))
            text = result["content"][0]["text"]
            if error is not None:
                assert result.get("isError", False) == error, result
            if result.get("isError"):
                return text
            return json.loads(text) if name != "read_note" else text

        return call

    try:
        a, b = connect(), connect()
        ids = {w: w("task_board")["worker_id"] for w in (a, b)}
        assert ids[a] != ids[b]
        assert a("start_session")["worker_id"] == ids[a]
        assert not state.exists()
        for args in [dict(project="../store"), dict(key="../ship"), dict(lease_seconds=0),
                     dict(lease_seconds=3601), dict(revision="123"), dict(owner=ids[a])]:
            a("claim_task", error=True, **args)
        for args in [dict(filter="bogus"), dict(limit=0), dict(limit=21)]:
            a("task_board", error=True, **args)
        initial = a("remember", key="ship", kind="task", text="Deliver invoices", importance="high")
        assert b("task_board", filter="available")["total"] == 1
        gate = threading.Barrier(2, timeout=5)

        def compete(w):
            gate.wait()
            return w("claim_task", key="ship", revision=initial["revision"], error=None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, (a, b)))
        assert sum(isinstance(r, dict) for r in results) == 1, results
        winner = 0 if isinstance(results[0], dict) else 1
        owner, peer = (a, b) if winner == 0 else (b, a)
        assert "reserved" in results[1 - winner]
        task = results[winner]["task"]
        assert task["work"]["owner"] == ids[owner] and task["importance"] == "high"
        assert owner("claim_task")["task"] == task
        assert peer("claim_task")["status"] == "empty"
        assert peer("task_board", filter="mine")["total"] == 0
        assert peer("task_board", project="other")["total"] == 0
        assert peer("project_context", kind="task")["items"] == [task]
        for action in ("progress", "renew", "release", "complete", "handoff"):
            opts = {"note": "Take over"} if action in ("progress", "handoff") else {}
            peer("update_task", key="ship", action=action, revision=task["revision"], error=True, **opts)
        for w in owner, peer:
            w("remember", key="ship", kind="task", text=task["text"], revision=task["revision"], done=True, error=True)
        for opts in [dict(action="progress"), dict(action="handoff", note=" "), dict(action="unknown"),
                     dict(action="progress", note="é" * 257), dict(action="release", target=ids[peer]),
                     dict(action="handoff", note="Try", target=ids[owner])]:
            owner("update_task", key="ship", revision=task["revision"], error=True, **opts)
        note = 'Imported 5 invoices\nNext batch "B" 📝'
        owner("update_task", key="ship", action="progress", revision=task["revision"],
              note='{"password":"synthetic-value"}', error=True)
        progress = owner("update_task", key="ship", action="progress", revision=task["revision"],
                         note=note, lease_seconds=1800)["task"]
        assert progress["work"]["expires_at"] > task["work"]["expires_at"]
        assert peer("start_session")["tasks"][0]["work"]["progress"] == note
        recalled, = peer("recall_memories", project_only=True, query="Deliver invoices")["items"]
        assert recalled["memory"]["task_state"] == "claimed"
        assert peer("read_note", path=task["path"]).splitlines()[recalled["line"] - 1] == recalled["text"]
        owner("update_task", key="ship", action="complete", revision=task["revision"], error=True)
        renewed = owner("update_task", key="ship", action="renew", revision=progress["revision"])["task"]
        assert renewed["work"]["progress"] == note
        offer = owner("update_task", key="ship", action="handoff", target=ids[peer],
                      revision=renewed["revision"], note="Check batch B")["task"]
        assert peer("task_board", filter="mine")["items"] == [offer]
        owner("claim_task", key="ship", error=True)
        owner("update_task", key="ship", revision=offer["revision"], action="complete", error=True)
        assert owner("claim_task")["status"] == "empty"
        accepted = peer("claim_task")["task"]
        assert accepted["work"]["handoff"] == "Check batch B" and accepted["work"]["owner"] == ids[peer]
        done = peer("update_task", key="ship", revision=accepted["revision"], action="complete", note="Verified")["task"]
        assert done["done"] and done["work"]["state"] == "done"
        assert not a("get_tasks")["items"] and not b("task_board")["items"]
        assert a("task_board", filter="done")["items"] == [done]
        assert "- [x] Deliver invoices" in a("read_note", path=done["path"])
        a("claim_task", key="ship", error=True)
        assert list(state.rglob("*.snap"))
        records = [json.loads(f.read_text(encoding="utf-8")) for f in state.glob("BloodVault/approvals/*/[0-9]*.json")]
        assert len(records) == 7 and all(r["status"] == "applied" for r in records)
        assert {r["action"] for r in records} >= {"task-claim", "task-progress", "task-handoff", "task-complete"}
        assert all(not r["text"] and not r["before"] for r in records)
        for key, importance in [("small", "low"), ("big", "high")]:
            a("remember", kind="task", key=key, text=key, importance=importance)
        assert a("task_board", limit=1)["next_offset"] == 1
        assert a("task_board", offset=1)["items"][0]["key"] == "small"
        big = a("claim_task")["task"]
        small = b("claim_task")["task"]
        assert (big["key"], small["key"]) == ("big", "small")
        a("update_task", key="big", revision=big["revision"], action="release", note="Paused")
        b("claim_task", key="big", revision=big["revision"], error=True)
        assert b("claim_task", key="big")["task"]["work"]["handoff"] == "Paused"
        b("remember", kind="task", key="repeat", text=" small ")
        assert a("task_board", filter="waiting")["items"][0]["work"]["waiting_for"] == "small"
        assert a("claim_task")["status"] == "empty"
        a("claim_task", key="repeat", error=True)
        b("update_task", key="small", revision=small["revision"], action="handoff", note="Available")
        retry = a("claim_task", key="repeat")["task"]
        a("update_task", key="repeat", revision=retry["revision"], action="complete")
        small = b("claim_task", key="small")["task"]
        assert small["work"]["handoff"] == "Available"
        path = vault / small["path"]
        path.write_text("Manual edit\n")
        b("update_task", key="small", action="complete", revision=small["revision"], error=True)
        assert a("task_board")["skipped"] == 1 and path.read_text(encoding="utf-8") == "Manual edit\n"
    finally:
        for proc, timeout in workers:
            timeout.cancel()
            if proc.poll() is None:
                proc.stdin.close()
                proc.wait(timeout=5)


def verify(binary, base, mode):
    proposals = mode != "--mcp"
    automatic = mode == "--mcp-agent"
    vault = base / "Notes With Spaces"
    vault.mkdir()
    note = vault / "Home.md"
    note.write_bytes(b"# Overview\nSee [[Plan]]\n- [ ] pick apricots\n- [x] done\n")
    (vault / "Plan.md").write_text("# Start\ncafé\n# End\nfinish\n", encoding="utf8")
    (vault / ".hidden").mkdir()
    (vault / ".hidden/secret.md").write_text("private")
    (base / "outside.md").write_text("private")
    alias = outside_alias(base, vault)
    (vault / "large.md").write_text("x" * 70000)
    state = base / "local-state"
    env = dict(os.environ, HOME=str(base), XDG_STATE_HOME=str(state), LOCALAPPDATA=str(state))
    proc = subprocess.Popen([binary, mode, vault], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, encoding="utf-8")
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
        init = request("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                               "clientInfo": {"name": "local-test", "version": "1"}})
        request("notifications/initialized", {}, notify=True)
        tools = request("tools/list", {})["tools"]
        names = {"read_note", "search_notes", "get_tasks", "get_backlinks", "recall_memories"}
        if automatic:
            assert "project_context" in init["instructions"] and "remember" in init["instructions"]
            names |= {"project_context", "remember", "start_session", "end_session",
                      "memory_health", "backup_status", "maintain_memories", "restore_memory", "task_board", "claim_task", "update_task",
                      "consolidate_memories", "supersede_memory"}
        if proposals:
            names |= {"propose_change", "proposal_status"}
        assert {t["name"] for t in tools} == names
        for t in tools:
            assert ("archived_only" in t["inputSchema"].get("properties", {})) == (t["name"] == "project_context")
            assert t["annotations"]["readOnlyHint"] == (t["name"] not in ("propose_change", "remember", "maintain_memories", "restore_memory", "claim_task", "update_task", "end_session", "consolidate_memories", "supersede_memory"))
        # A client can try to call an unadvertised tool directly.
        for forbidden in ["approve_change", "write_note", "reject_change"]:
            request("tools/call", {"name": forbidden, "arguments": {}}, refused=True)
        if automatic:
            assert json.loads(call("backup_status"))["state"] == "unconfigured"
            agent_checks(call, vault, state, base, binary, env)
            session_checks(call, binary, vault, env, base, state)
            ranking_checks(call, binary, vault, base, env, state)
            maintenance_checks(call, binary, vault, base, env)
        else:
            for name in ["memory_health", "backup_status", "maintain_memories", "restore_memory", "task_board", "claim_task", "update_task", "start_session", "end_session", "consolidate_memories", "supersede_memory"]:
                request("tools/call", {"name": name, "arguments": {"project": "shop"}}, refused=True)
            request("tools/call", {"name":"remember", "arguments":{
                "project":"demo", "key":"test", "kind":"fact", "text":"Denied"}}, refused=True)
            assert not (vault / "Agent Memory").exists()
        if proposals:
            def submit(action="append", path="Home.md", text="proposed", **kwargs):
                return call("propose_change", action=action, path=path, text=text, **kwargs)

            original = note.read_bytes()
            for path in ["../outside.md", alias, ".hidden/secret.md", "HOME.md", "missing.md"]:
                submit(path=path, error=True)
            submit(action="delete", error=True)
            submit(action="create", path="Work/New.md", error=True)
            submit(action="replace", before="apricot trees", error=True)
            submit(action="replace", before="- [", error=True)
            submit(text="a" * 4097, error=True)
            submit(text=" \n", error=True)
            submit(text="\u202efake", error=True)
            submit(action="append", before="unused", error=True)
            assert not list(state.glob("BloodVault/approvals/*/pending/*.json"))
            for args in [{}, {"action":"replace","before":"apricots","text":"cherries"},
                         {"action":"create","path":"Inbox/New.md","text":"# New\nこんにちは"}]:
                pending = json.loads(submit(**args))
                assert pending["status"] == "pending" and pending["id"].isdigit()
                assert json.loads(call("proposal_status", id=pending["id"])) == pending
            call("proposal_status", id="../outside", error=True)
            assert note.read_bytes() == original and not (vault / "Inbox").exists()
            queue = list(state.glob("BloodVault/approvals/*/pending/*.json"))
            assert len(queue) == 3
            assert all(json.loads(f.read_text(encoding="utf-8"))["client"] == "local-test" for f in queue)
        else:
            request("tools/call", {"name": "propose_change", "arguments": {
                "path": "Home.md", "action": "append", "text": "unapproved"}}, refused=True)
            assert not state.exists() and "unapproved" not in note.read_text(encoding="utf-8")
        assert call("read_note", path="Home.md") == note.read_text(encoding="utf-8")
        excerpt = call("read_note", path="Plan.md", section="Start")
        assert "café" in excerpt and "finish" not in excerpt
        assert json.loads(call("search_notes", query="cafe"))["items"][0]["path"] == "Plan.md"
        assert json.loads(call("get_backlinks", path="Plan.md"))["items"][0]["line"] == 2
        tasks = json.loads(call("get_tasks"))["items"]
        assert len(tasks) == 1 and tasks[0]["text"] == "pick apricots"
        for path in ("../outside.md", str(base / "outside.md"), alias, ".hidden/secret.md",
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
        assert all(i["path"] not in (alias, ".hidden/secret.md") for i in recall("private")["items"])
        for args in [{"context_path": "../outside.md"}, {"context_path": alias}, {"limit": 0}, {"limit": 13}]:
            call("recall_memories", query="visit", error=True, **args)
        for q in [" ", "#journal", "x" * 513]:
            call("recall_memories", query=q, error=True)
        assert memory.read_text(encoding="utf-8").endswith(body + "\n")
        memory.write_text("New text\n")
        assert not recall("antibiotics #journal")["items"]
        memory.unlink()
        assert all(i["path"] != "Journal.md" for i in recall("antibiotics")["items"])
        note.write_bytes(b"External change\r\n")
        assert call("read_note", path="Home.md") == "External change\r\n"
        note.write_bytes(b"External change\n")
        assert call("read_note", path="Home.md") == "External change\n"
        vault.rename(base / "previous")
        vault.mkdir()
        (vault / "Home.md").write_text("different vault")
        if automatic:
            for name in ["memory_health", "backup_status", "maintain_memories", "restore_memory", "task_board", "claim_task", "update_task", "start_session", "end_session", "consolidate_memories"]:
                call(name, project="shop", error=True)
        call("read_note", error=True, path="Home.md")
        call("recall_memories", query="Home", error=True)
        if automatic:
            call("remember", error=True, project="demo", key="test", kind="fact", text="Wrong vault")
            assert not (vault / "Agent Memory").exists()
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
    finally:
        timeout.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    for mode in ["--mcp", "--mcp-propose", "--mcp-agent"]:
        with tempfile.TemporaryDirectory() as tmp:
            verify(Path(sys.argv[1]).resolve(), Path(tmp), mode)
    with tempfile.TemporaryDirectory() as tmp:
        coordination_checks(Path(sys.argv[1]).resolve(), Path(tmp))
    print("MCP checks passed")
