# Backup and recovery on macOS

The signed Mac bundle includes `BloodVaultBackup`. Setup is opt-in. Start with a dedicated vault and one backup store. The app and helper must run as the same user with the same `XDG_STATE_HOME`, if set. You need Git from the Xcode command line tools. All examples use a terminal on the Mac.

## Start locally

Use an existing vault and two unused paths outside it. The parent directories must exist. Keep the store and recovery key separate from each other, your vault, and your source repositories.

```sh
B="$HOME/Applications/BloodVault.app/Contents/MacOS/BloodVaultBackup"
V="$HOME/Documents/Agent Notes"
S="$HOME/Library/Application Support/BloodVault-Memory.git"
K="$HOME/.bloodvault-recovery.key"
"$B" init "$V" "$S" "$K"
"$B" verify "$S" "$K"
```

**Keep an independent, secure copy of the recovery key before relying on these snapshots.** The helper creates this owner-only file with a random 256-bit key and a stable vault identifier. It has no password reset. Never paste it into an agent session, save it in a note or commit it. Anyone with both the key and the repository can read the backups. The MCP server has no key, restore, or repository configuration tool. A separate agent with unrestricted shell access as your user can still read user files.

Each run checks the original folder identity, collects saved files and checks them again for changes. It uses CryptoKit AES-GCM with fresh nonces for changed files and the manifest. Authentication binds files to the vault ID and relative path. Unchanged encrypted blobs are reused. Only the sealed files and manifest enter Git. Git still reveals commit timing, file counts, sizes and reuse across snapshots. History grows as files change. Monitor repository size and keep an independent backup such as an encrypted Time Machine disk.

| Included | Excluded |
| --- | --- |
| Markdown, PNG, JPEG, GIF, WebP, BMP and PDF files | Hidden files and folders, dependencies, other formats, empty directories and unsaved changes |
| Current and archived agent memories, task state and redirects | Active connections and operating system locks |
| This vault's note history and activity receipts | Pending proposals, preferences, credentials, backup configuration and search indexes |

An eligible symlink, an inaccessible file, a file above 90 MiB or a concurrent change can fail the run. Common credential patterns in Markdown, history and receipt text block publication. Detection is incomplete and does not inspect images or PDFs. A flagged prior version may remain in history after editing a note. Investigate and rotate real credentials before retrying. Avoid storing secrets in the vault.

## Optional private GitHub destination

Create a dedicated **empty private** GitHub repository, with no README, license, workflows or collaborators. Keep it separate from the application source. The helper needs working noninteractive GitHub SSH access and an authenticated GitHub CLI at `/opt/homebrew/bin/gh` or `/usr/local/bin/gh` to check repository visibility. Verify the host and SSH identity before scheduling. A repository-specific SSH key limits access. No GitHub Actions runner or Git LFS is used.

```sh
"$B" remote "$S" "$K" git@github.com:OWNER/BloodVault-Memory.git
```

This saves the destination locally and immediately attempts to push the entire encrypted history to `main`. Before a GitHub push, the helper requires the GitHub API to confirm private visibility. It never force-pushes or merges another writer's history. A failed check or push leaves the local commit available and reports `pending`. Fix access or connectivity and run `"$B" run "$S" "$K"` to retry. To stop future pushes, use `"$B" remote "$S" "$K" off`. Previously published commits remain on the remote. A pre-created local bare repository with an absolute path ending in `.git` also works as a destination.

## Schedule unattended backups

```sh
mkdir -p "$HOME/Library/LaunchAgents"
JOB="$HOME/Library/LaunchAgents/com.be9hop.bloodvault.backup.plist"
"$B" schedule "$S" "$K" > "$JOB"
plutil -lint "$JOB"
launchctl bootstrap "gui/$(id -u)" "$JOB"
```

The schedule command prints a plist. Loading it starts a run at login, every 15 minutes while logged in and when the session-end request file changes. Successful MCP `end_session` and the optional `SessionEnd` hook request a run once a status file exists. Requests coalesce. The timer covers missed signals. On a failure, the next run retries. No changes means no new commit. Stop the job with `launchctl bootout "gui/$(id -u)" "$JOB"` and remove that plist to keep it disabled. Recreate the job if paths change.

Agents can read `backup_status` with `{}` in agent mode. Check both the state and the age of `verified_at` and `pushed_at` in Unix seconds. Zero means no recorded success. `requested` signals outstanding work and does not prove that a job is loaded. `skipped` counts unverified managed files. These are retained as ordinary notes. A stale timestamp can indicate a stopped job, missing key, changed folder or permissions failure.

| State | Meaning |
| --- | --- |
| `unconfigured` | No local backup status |
| `local_only` | Local Git snapshot verified |
| `pushed` | Remote main confirmed at the verified commit |
| `pending` | Local copy verified, remote push or confirmation failed |
| `blocked` | Possible credential detected |
| `failed` | Last snapshot attempt failed |
| `restored` | Recovered copy, automatic backups need setup |

## Recover on a replacement Mac

Stop writers and the old scheduled job. Install BloodVault, copy the recovery key to a private path, and restore into **a new folder with no existing history or approval directory**. Existing destinations are refused. Use the local bare store directly if available. To recover from GitHub instead, use a fresh bare clone.

```sh
B="$HOME/Applications/BloodVault.app/Contents/MacOS/BloodVaultBackup"
S="$HOME/Library/Application Support/Recovered-Memory.git"
K="$HOME/.bloodvault-recovery.key"
V="$HOME/Documents/Recovered Agent Notes"
chmod 600 "$K"
git clone --bare git@github.com:OWNER/BloodVault-Memory.git "$S"
"$B" verify "$S" "$K"
"$B" restore "$S" "$K" "$V"
```

Every backup reads back and authenticates the Git tree, manifest and file contents before advancing the branch. Restore also reads back the newly written files, assigns history and receipts to the destination's local path and filesystem identity, then checks the verified memory revisions against the manifest. Ordinary copies of Markdown alone cannot recover that trust. Verify that the chosen commit is recent enough. A valid older snapshot can still be replayed.

To continue the same timeline on a **fresh bare clone**, run the following before editing the recovered vault. This requires a matching restoration of the latest commit. Recreate the scheduled job with the new paths.

```sh
"$B" resume "$S" "$K" "$V"
"$B" remote "$S" "$K" git@github.com:OWNER/BloodVault-Memory.git
```

For historical recovery, list revisions with `git --git-dir="$S" log main --format='%H %ci'` and append the full commit ID to `verify` and `restore`. Restore older snapshots into separate folders for inspection. Keep one active writer per backup timeline. Two-way sync is outside this feature.

## Local recovery test

`python3 tools/test_backup.py dist/BloodVault.app/Contents/MacOS/BloodVault` creates disposable vaults, state directories, keys and local bare Git repositories. It exercises restoration with fresh state, continued writes, history, missed pushes, divergent remotes, tampering and invalid keys. It does not require a GitHub account.
