# Read-only project sync from Mac to Windows

The Mac is the sole publisher. Windows agents can read a project's saved memories, search, recall, check the handoff and inspect tasks offline. They have no worker ID and cannot claim, update, hand off, approve or publish anything. Always check with the Mac before starting work. Lease and task states reflect the publication time.

Each feed contains one project's verified active and archived records, including completed tasks, progress and client metadata. Ordinary notes (even tagged ones), other projects, history, approval receipts, pending proposals and backup keys stay on the primary. Verified retirements disappear from the next snapshot. A removed item can remain readable in older encrypted Git commits.

## Requirements

- BloodVault 0.18.0 or newer on both machines, Git with SSH, and Python 3.9 or newer with the optional dependencies listed in `sync-requirements.txt`. The Mac build bundles the scripts in `Contents/Resources`. The Windows release build puts them alongside `bloodvault.exe`.
- An empty private GitHub repository such as `OWNER/BloodVault-Sync`, separate from the application source. Each project uses a randomly named branch. Configure noninteractive SSH and verify the host first. Use a write-capable credential only on the Mac and a read-only deploy key on Windows. The Mac needs an authenticated GitHub CLI (`gh`) to verify private visibility. No GitHub Actions or hosted runner is involved.
- Alternatively, use an existing bare Git repository on a trusted local or mounted filesystem. Supply its absolute path ending in `.git` on each device. For a disposable test, create one with `git init --bare /absolute/path/test.git`. Only the publisher needs write access.
- Keep profiles and invitations outside vaults, source repositories and synced folders. Use user-private directories on both systems. Anyone with a reader profile or invitation can decrypt that feed. The signing key stays in the primary profile. Keep a separate [recovery backup](backup.md).

## Publish an existing project on the Mac

Use the same account and local state directory as BloodVault. The vault must contain verified records for the chosen project. Use one fresh profile per project and primary.

```sh
R="$HOME/Applications/BloodVault.app/Contents/Resources"
D="$HOME/Library/Application Support/BloodVaultSync"
mkdir -p "$D"
chmod 700 "$D"
python3 -m venv "$D/env"
PY="$D/env/bin/python"
"$PY" -m pip install -r "$R/sync-requirements.txt"
S="$R/sync.py"
P="$D/store-primary"
REMOTE="git@github.com:OWNER/BloodVault-Sync.git"
"$PY" "$S" init "$P" "$HOME/Documents/Agent Notes" store "$REMOTE"
"$PY" "$S" invite "$P" "$D/store.invitation"
```

The first command after setting `REMOTE` creates the profile and publishes immediately. If it reports `pending`, fix access and use `sync "$P"` with the same script instead of initializing again. Transfer the invitation over a private channel to the Windows account. Never send the whole primary profile, share the backup recovery key or paste a key into chat.

To keep the primary publishing automatically, leave `"$PY" "$S" watch "$P"` running or install the following optional LaunchAgent. Use only one scheduler per profile. The default interval is five minutes. Each run publishes only if the project changed.

```sh
mkdir -p "$HOME/Library/LaunchAgents"
JOB="$HOME/Library/LaunchAgents/com.be9hop.bloodvault.sync.store.plist"
"$PY" "$S" schedule "$P" > "$JOB"
plutil -lint "$JOB"
launchctl bootstrap "gui/$(id -u)" "$JOB"
```

To stop, use `launchctl bootout "gui/$(id -u)" "$JOB"` and remove that job file. Check the last result with `"$PY" "$S" status "$P"`.

## Join on Windows

These PowerShell examples assume the release files are together under the user's local application directory. Put the invitation into the private profile parent directory first. Use the actual repository name configured on the Mac.

```powershell
$App = Join-Path $env:LOCALAPPDATA 'BloodVault'
$D = Join-Path $env:LOCALAPPDATA 'BloodVaultSync'
$S = Join-Path $App 'sync.py'
$P = Join-Path $D 'store-reader'
py -3 -m venv "$D\env"
$Python = Join-Path $D 'env\Scripts\python.exe'
& $Python -m pip install -r "$App\sync-requirements.txt"
& $Python $S join $P "$D\store.invitation" 'git@github.com:OWNER/BloodVault-Sync.git'
& $Python $S status $P
```

Once the reader reports `current`, remove the transferred invitation copies. The reader profile now contains the decryption key, public verification key and a pinned starting revision. To use files from a source checkout, pass `--binary PATH_TO_EXECUTABLE` immediately before the subcommand.

When ready, configure an MCP client to run the following command with your own absolute paths. The helper serves one project, checks for updates automatically and keeps the same connection open through refreshes. No separate polling task is necessary. Use `sync` for a one-time refresh or `watch` to prefetch without MCP.

```json
{
  "mcpServers": {
    "store-reader": {
      "command": "C:/Users/YOUR_NAME/AppData/Local/BloodVaultSync/env/Scripts/python.exe",
      "args": [
        "C:/Users/YOUR_NAME/AppData/Local/BloodVault/sync.py",
        "serve",
        "C:/Users/YOUR_NAME/AppData/Local/BloodVaultSync/store-reader"
      ]
    }
  }
}
```

## Freshness and conflicts

Call `sync_status` with `{}`. The same information appears in `start_session` and `task_board`. Check `checked_at` (last successful remote contact) and `published_at` (snapshot creation), both in Unix seconds. A project with no recent edits can have an old publication time and a recent check.

| State or reason | What to do |
| --- | --- |
| `published` / `current` | Primary push or reader verification succeeded. |
| `checking` / `offline` | The reader can consult its last verified snapshot. Treat it as potentially stale. |
| `pending` | The primary queued an encrypted commit. Check connectivity, GitHub CLI and SSH access. The next successful run retries. |
| `export_failed` | Inspect `memory_health` on the Mac for skipped records. Verify the binary, source and local state. Fix the problem before retrying. |
| `missing_records` | Investigate disappearing files on the primary. Recover accidental deletions from backup. Only for deliberate removals, run `"$PY" "$S" sync "$P" --accept-removals` once. This permits all currently missing paths in the project. |
| `source_changed` | The vault or its local identity changed. Check the primary before starting a new feed. |
| `conflict` / `history_mismatch` / `branch_missing` | Stop publishing and inspect the branch. Preserve both histories. Restore the last verified history on the remote if possible, or initialize a new primary profile and pair readers again. No automatic force-push or merge occurs. |

The helper uses AES-GCM and Ed25519 through the Python cryptography library. Each signature binds the encrypted snapshot to the project, channel and exact parent commit. Readers validate the chain back to the invitation or last accepted revision. Git exposes timing, object sizes and branch identifiers. Each changed snapshot stores a complete encrypted project, limited to 16 MB before encryption. Monitor repository growth. A new feed with fresh keys and removal of old access are needed to revoke a reader's future access.

The local Git cache holds ciphertext. While serving, a user-private temporary directory holds a decrypted JSON view, atomically replaced on refresh and removed on normal exit. An abrupt termination may leave a temporary copy. Protect the account and disk accordingly. MCP clients and their providers receive the passages they request. This feature does not constrain independent shell or filesystem access.

## Verify without a network

From the repository root, run the following using the Python environment with the sync dependencies. The test uses a temporary local Git remote, synthetic notes and two independent profiles.

```sh
"$PY" tools/test_sync.py dist/BloodVault.app/Contents/MacOS/BloodVault
```

On Windows, run `& $Python tools/test_sync.py dist/bloodvault.exe` after building the release.
