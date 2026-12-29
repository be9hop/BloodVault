"""Single-writer BloodVault project sync. No server, checkout or merge on the reader."""
import argparse
from base64 import b64decode, b64encode
from contextlib import contextmanager
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAX_BYTES = 16_777_216
OID = re.compile(r"[0-9a-f]{40}")
GITHUB = re.compile(r"git@github\.com:([A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*)\.git")
VERSION = b"BloodVault project sync v1\0"


class Conflict(Exception):
    """Pause without replacing either side of the timeline."""


class Offline(Exception):
    pass


def require(ok, reason="validation"):
    if not ok:
        raise Conflict(reason)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def key64(data):
    return b64encode(data).decode("ascii")


def create(file, data):
    fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def replace(file, data):
    tmp = file.with_name("." + os.urandom(12).hex())
    create(tmp, data)
    try:
        os.replace(tmp, file)
    finally:
        tmp.unlink(missing_ok=True)


def private(file):
    require(not file.is_symlink() and file.is_file() and file.stat().st_size < 65536)
    if os.name != "nt":
        require(file.stat().st_uid == os.getuid() and not file.stat().st_mode & 0o077)
    return json.loads(file.read_bytes())


@contextmanager
def locked(profile):
    # OS locks are released if the process is interrupted.
    with (profile / "lock").open("a+b") as f:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def remote_url(raw):
    if GITHUB.fullmatch(raw):
        require(raw.lower() != "git@github.com:be9hop/bloodvault.git")
        return raw
    remote = Path(raw)
    require(remote.is_absolute() and remote.name.endswith(".git") and remote.name != ".git")
    return str(remote.resolve())


def run(args, data=b"", network=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_NO_REPLACE_OBJECTS="1",
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file:ssh", GH_PROMPT_DISABLED="1",
               GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=10",
               GIT_AUTHOR_NAME="BloodVault", GIT_COMMITTER_NAME="BloodVault",
               GIT_AUTHOR_EMAIL="sync@localhost", GIT_COMMITTER_EMAIL="sync@localhost")
    try:
        result = subprocess.run(args, input=data, capture_output=True, env=env, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise (Offline() if network else Conflict()) from error
    if result.returncode:
        raise Offline() if network else Conflict()
    return result.stdout


def git(profile, *args, data=b"", network=False):
    return run(["git", "--git-dir", profile / "objects.git", "-c", "core.hooksPath=/dev/null",
                "-c", "gc.auto=0", *args], data, network).strip(b"\n")


def export(binary, root, project):
    try:
        data = run([binary, "--sync-export", root, project])
    except Conflict as exc:
        raise Conflict("export_failed") from exc
    require(len(data) <= 16_000_000)
    return json.loads(data)


def init_profile(profile, conf):
    profile.mkdir(mode=0o700)
    run(["git", "init", "-q", "--bare", "--object-format=sha1", profile / "objects.git"])
    create(profile / "config.json", encode(conf))


def init(args):
    root = args.vault.resolve(strict=True)
    profile = args.profile.resolve()
    require(profile != root and root not in profile.parents and profile not in root.parents)
    remote = remote_url(args.remote)
    if not GITHUB.fullmatch(remote):
        require(root not in Path(remote).parents and Path(remote) != root and profile != Path(remote))
    first = export(args.binary, root, args.project)
    require(first["items"])
    signing = Ed25519PrivateKey.generate()
    init_profile(profile, dict(project=args.project, remote=remote, vault=str(root), source=first["source"],
                               channel=os.urandom(16).hex(), secret=key64(AESGCM.generate_key(bit_length=256)),
                               public=key64(signing.public_key().public_bytes_raw()),
                               signing=key64(signing.private_bytes_raw())))


def invite(profile, dest):
    with locked(profile):
        conf = private(profile / "config.json")
        state = private(profile / "state.json")
        require("signing" in conf and state["state"] == "published")
        root = Path(conf["vault"])
        require(root not in dest.resolve().parents and profile.resolve() not in dest.resolve().parents)
        # The invitation pins a known commit and never carries a signing key or vault path.
        fields = {k: conf[k] for k in ("channel", "project", "secret", "public")}
        create(dest, encode(dict(fields, anchor=state["revision"])))


def join(args):
    conf = private(args.invitation)
    require(set(conf) == {"channel", "project", "secret", "public", "anchor"})
    require(OID.fullmatch(conf["anchor"]) and re.fullmatch("[0-9a-f]{32}", conf["channel"]))
    require(re.fullmatch("[a-z0-9][a-z0-9-]{0,63}", conf["project"]))
    require(all(len(b64decode(conf[k], validate=True)) == 32 for k in ("secret", "public")))
    init_profile(args.profile, dict(conf, remote=remote_url(args.remote)))


def domain(conf, parent):
    return VERSION + encode([conf["channel"], conf["project"], parent])


def commit(profile, conf, parent, items):
    nonce = os.urandom(12)
    aad = domain(conf, parent)
    key = AESGCM(b64decode(conf["secret"]))
    signing = Ed25519PrivateKey.from_private_bytes(b64decode(conf["signing"]))
    payload = encode({"published_at": int(time.time()), "items": items})
    require(len(payload) <= 16_000_000)
    box = nonce + key.encrypt(nonce, payload, aad)
    packet = signing.sign(aad + box) + box
    blob = git(profile, "hash-object", "-w", "--stdin", data=packet)
    tree = git(profile, "mktree", data=b"100644 blob " + blob + b"\tsnapshot\n")
    parents = ["-p", parent] if parent else []
    return git(profile, "commit-tree", tree.decode(), *parents, "-m", "Encrypted project snapshot").decode()


def read_commit(profile, conf, revision, *, decrypt=True):
    require(OID.fullmatch(revision))
    line = git(profile, "rev-list", "-1", "--parents", revision).decode().split()
    require(len(line) in (1, 2) and line[0] == revision)
    parent = line[1] if len(line) == 2 else ""
    tree = git(profile, "ls-tree", revision)
    require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\tsnapshot", tree))
    blob = tree.split()[2].decode()
    require(92 <= int(git(profile, "cat-file", "-s", blob)) <= MAX_BYTES)
    # Binary packets can end with a newline. Read them without trimming.
    packet = run(["git", "--git-dir", profile / "objects.git", "cat-file", "blob", blob])
    aad = domain(conf, parent)
    Ed25519PublicKey.from_public_bytes(b64decode(conf["public"])).verify(packet[:64], aad + packet[64:])
    if not decrypt:
        return parent, None
    message = json.loads(AESGCM(b64decode(conf["secret"])).decrypt(packet[64:76], packet[76:], aad))
    require(all(e["project"] == conf["project"] for e in message["items"]))
    return parent, message


def check_chain(profile, conf, tip, anchor):
    # A reader may know the encryption key. Only the primary can sign a
    # snapshot and its exact parent. Reject rollbacks, merges and forks.
    cursor = tip
    while cursor != anchor:
        require(cursor, "history_mismatch")
        try:
            cursor, _ = read_commit(profile, conf, cursor, decrypt=False)
        except (Conflict, InvalidSignature) as exc:
            raise Conflict("history_mismatch") from exc


def advertised(profile, conf, ref):
    url = conf["remote"]
    match = GITHUB.fullmatch(url)
    if match and "signing" in conf:
        visibility = run(["gh", "api", "--hostname", "github.com", "repos/" + match[1],
                          "--jq", ".visibility"], network=True)
        require(visibility.strip() == b"private", "private_remote_required")
    refs = git(profile, "ls-remote", "--refs", url, ref, network=True).decode().split()
    if not refs:
        return ""
    require(len(refs) == 2 and refs[1] == ref and OID.fullmatch(refs[0]))
    return refs[0]


def exchange(profile, binary, accept_removals=False):
    with locked(profile):
        conf = private(profile / "config.json")
        url = remote_url(conf["remote"])
        ref = "refs/heads/bloodvault-" + conf["channel"]
        status = profile / "state.json"
        state = private(status) if status.exists() else dict(revision="", checked_at=0, confirmed="")
        primary = "signing" in conf
        current = state["revision"]
        try:
            if primary:
                fresh = export(binary, conf["vault"], conf["project"])
                require(fresh["source"] == conf["source"], "source_changed")
                old = read_commit(profile, conf, current)[1]["items"] if current else []
                if fresh["items"] != old:
                    removed = {e["path"] for e in old} - {e["path"] for e in fresh["items"]}
                    require(removed.issubset(fresh["retired"]) or accept_removals, "missing_records")
                    current = commit(profile, conf, current, fresh["items"])
                    require(read_commit(profile, conf, current)[1]["items"] == fresh["items"])
                    git(profile, "update-ref", "refs/heads/current", current)
                    state.update(revision=current, state="pending")
                    replace(status, encode(state))
                require(current)
                tip = advertised(profile, conf, ref)
                if tip != current:
                    require(tip or not state["confirmed"], "branch_missing")
                    if tip:
                        check_chain(profile, conf, current, tip)
                        if state["confirmed"]:
                            check_chain(profile, conf, tip, state["confirmed"])
                    git(profile, "push", "--no-follow-tags", url, current + ":" + ref, network=True)
                    require(advertised(profile, conf, ref) == current)
            else:
                tip = advertised(profile, conf, ref)
                require(tip, "branch_missing")
                if tip != current:
                    git(profile, "fetch", "--no-tags", "--no-recurse-submodules", url, ref, network=True)
                    require(git(profile, "rev-parse", "FETCH_HEAD").decode() == tip)
                    check_chain(profile, conf, tip, current or conf["anchor"])
                read_commit(profile, conf, tip)
                git(profile, "update-ref", "refs/heads/current", tip)
                current = tip
            state.update(revision=current, confirmed=current, checked_at=int(time.time()), reason="",
                         state="published" if primary else "current")
        except Offline:
            state.update(state="pending" if primary else "offline", reason="transport")
        except Conflict as error:
            state.update(state="conflict", reason=str(error) or "validation")
        except (ValueError, InvalidTag, InvalidSignature, KeyError):
            state.update(state="conflict", reason="validation")
        replace(status, encode(state))
        return state


def view(profile, target, state):
    conf = private(profile / "config.json")
    require("signing" not in conf and state["revision"])
    _, snapshot = read_commit(profile, conf, state["revision"])
    info = dict(project=conf["project"], state=state["state"], revision=state["revision"], reason=state.get("reason", ""),
                checked_at=state["checked_at"], published_at=snapshot["published_at"])
    payload = encode(dict(sync=info, items=snapshot["items"]))
    require(len(payload) <= MAX_BYTES)
    replace(target, payload)


def serve(args):
    profile = args.profile
    conf = private(profile / "config.json")
    require("signing" not in conf)
    # A running connection gets a private, short-lived view. No Markdown
    # checkout or activity receipts are installed on the secondary device.
    with tempfile.TemporaryDirectory(prefix="bv-reader-") as folder:
        target = Path(folder) / "snapshot.json"
        cached = private(profile / "state.json") if (profile / "state.json").exists() else {}
        if cached.get("revision"):
            view(profile, target, dict(cached, state="checking"))
        else:
            view(profile, target, exchange(profile, args.binary))
        # Windows needs explicit inheritable handles for an MCP client's pipes.
        child = subprocess.Popen([args.binary, "--mcp-replica", folder, conf["project"]],
                                 stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr)
        stop = threading.Event()

        def refresh():
            while not stop.is_set():
                try:
                    state = exchange(profile, args.binary)
                    if not stop.is_set():
                        view(profile, target, state)
                except (Conflict, OSError, ValueError, InvalidTag, InvalidSignature, KeyError):
                    # Keep the previous authenticated document and make its age visible.
                    if not stop.is_set():
                        try:
                            old = json.loads(target.read_bytes())
                            old["sync"].update(state="conflict", reason="local_cache")
                            replace(target, encode(old))
                        except OSError:
                            pass
                stop.wait(args.interval)

        thread = threading.Thread(target=refresh, daemon=True)
        thread.start()
        try:
            return child.wait()
        finally:
            stop.set()
            if child.poll() is None:
                child.terminate()
                child.wait()
            thread.join(timeout=1)


def executable():
    here = Path(__file__).resolve().parent
    for binary in [here / "bloodvault.exe", here.parent / "MacOS/BloodVault"]:
        if binary.is_file():
            return str(binary)
    return "bloodvault"


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default=executable(), help="BloodVault executable")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, fields in {"init": ["vault", "project", "remote"], "invite": ["invitation"],
                         "join": ["invitation", "remote"], "sync": [], "watch": [],
                         "serve": [], "status": [], "schedule": []}.items():
        command = commands.add_parser(name)
        command.add_argument("profile", type=Path)
        for field in fields:
            command.add_argument(field, type=Path if field in ("invitation", "vault") else str)
        if name == "sync":
            command.add_argument("--accept-removals", action="store_true",
                                 help="Allow missing records to leave the next primary snapshot")
        if name in ("watch", "serve", "schedule"):
            command.add_argument("--interval", type=int, default=300, help="seconds between syncs")
    args = parser.parse_args()
    if getattr(args, "interval", 300) < 5:
        parser.error("Choose at least five seconds")
    profile = args.profile.resolve()
    if args.command == "init":
        init(args)
    elif args.command == "join":
        join(args)
    elif args.command == "invite":
        invite(profile, args.invitation)
        return 0
    elif args.command == "status":
        print(json.dumps(private(profile / "state.json")))
        return 0
    elif args.command == "schedule":
        conf = private(profile / "config.json")
        binary = shutil.which(args.binary)
        require(binary)
        job = dict(Label="com.be9hop.bloodvault.sync." + conf["channel"],
                   ProgramArguments=[sys.executable, str(Path(__file__).resolve()), "--binary",
                                     binary, "sync", str(profile)],
                   StartInterval=args.interval, ProcessType="Background", RunAtLoad=True,
                   EnvironmentVariables={k: os.environ[k] for k in ("XDG_STATE_HOME", "PATH") if k in os.environ})
        sys.stdout.buffer.write(plistlib.dumps(job))
        return 0
    elif args.command == "serve":
        return serve(args)
    while True:
        state = exchange(profile, args.binary, getattr(args, "accept_removals", False))
        print(json.dumps(state), flush=True)
        if args.command != "watch":
            return 0 if state["state"] in ("published", "current") else 1
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Conflict, Offline, InvalidSignature, InvalidTag, OSError, ValueError, KeyError, TypeError):
        sys.exit("Sync refused. Check the profile, permissions, project, remote and last verified revision.")
