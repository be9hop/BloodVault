<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
  <img src="docs/logo-light.svg" alt="" width="96" height="96">
</picture>

# BloodVault

[![Written in Blood](https://img.shields.io/badge/Written_in-Blood-a31d32?style=flat-square)](src/main.blood)

Local Markdown memory for AI agents. Agents can pick up a project, record decisions, maintain tasks and leave a handoff for the next session. The Mac app gives you a place to capture, search and review notes.

![A note with its backlinks and tags](docs/vault.png)

</div>

## Agent workflow

Build for agents first. Routine work should run through MCP with the desktop app closed. Keep the human workflow simple, with quick capture, search, review and recovery.

On Mac, [try a disposable agent session](#disposable-agent-pilot-on-mac) before sharing any notes. For a new connection, [start with one project](#local-agent-access) using `--mcp-project FOLDER PROJECT --read-only`. Omit the final flag to let an agent maintain that project. BloodVault sends workflow instructions when the client connects. The client must call the tools and may have its own approval settings. BloodVault never monitors conversations or runs an agent in the background.

1. **Resume.** Use the [automatic session briefing](#automatic-session-memory) or call `start_session` with a stable project name and a short description of the current task in `query`. Check the latest handoff and open tasks. Use [ranked recall](#retrieve-memories-from-an-agent) for relevant source passages and verify important details with `read_note`.
2. **Coordinate.** [Check the task board](#coordinate-agents-on-a-project), claim work before starting and report progress. Complete, release or hand off each claim before leaving.
3. **Maintain memory.** Call `remember` when a decision changes, a durable preference emerges or you need to create a task. Reuse the same key. Keep entries concise and leave out secrets and raw conversations.
4. **Consolidate.** [Merge duplicates](#consolidate-project-memory) and verify conflicting statements before retiring an outdated record.
5. **Hand off.** Call `end_session` with progress, blockers and next steps. BloodVault runs [project maintenance](#background-maintenance) after saving the handoff.

Agents can maintain these records without waiting for desktop approval. Changes to ordinary notes still go through [review](#review-proposed-changes).

## Desktop basics

BloodVault reads the folder in the background. Once indexing finishes, search, backlinks and tags cover the whole vault. Picture decoding and resizing also run in the background.

BloodVault watches the folder while you work. For an isolated Markdown edit, the worker reads and parses just that note. Deletions, folder changes, multi-file batches and missed events trigger a full scan. Notes with no unsaved edits follow changes on disk. Edited tabs keep your text, and saving checks for conflicts. Press `F5` to rescan manually.

![Search over 5,000 notes](docs/search.png)

- Search by name, folder, text and `#tag` in one box. Each result shows the line that matched. The time under the list is measured on every keystroke.
- Backlinks for the open note, with the line that links to it. Click one to jump to that line.
- Reading view, editor and a split view of both. `Ctrl+E` switches.
- Headings, lists, task boxes you can tick, quotes, callouts, code blocks, tables, links and frontmatter in the reading view. Drag to select text and copy it.
- Code blocks are colored for Rust, JavaScript, TypeScript, Python, shell, JSON, C, SQL, YAML, TOML, Swift, Kotlin, diff and Blood.
- Find and replace in the open note, one match or all of them.
- Runs the [Obsidian plugins](#obsidian-plugins) whose commands edit the open note.
- `Ctrl+P` lists every command of the app with its key.
- Light and dark themes, with automatic macOS appearance switching.
- Tabs, back and forward history, a closed tab can be reopened, and a tag list that filters the sidebar.
- The tabs you left open in a vault are open when you come back to it, each at the line where you were reading.
- Renaming a note rewrites the links that point to it. Give the new name with folders to move it. Following a plain link to a missing note creates it. A missing heading or block reference reports what could not be found.
- Create folders with `Ctrl+Shift+N`. Each folder row has buttons to add a note, rename or move the folder, and delete it. Use a path like `Archive/2026` to move a folder. BloodVault updates open tabs and links to moved notes and pictures. If a replacement would point to another file or break a wiki link, the move stops before the folder changes.
- Deleting a note or folder asks first and moves it to `.trash` inside the vault. A folder goes there with all its contents.
- What other programs change in the folder shows up when you come back to the window.

## Writing

The editor shows the note formatted while you type. Only the paragraph under the cursor shows its Markdown symbols, so you fix a link or a heading where you are.

![The formatted editor](docs/live.png)

Type `[[` and it offers the notes of the vault. `![[` offers pictures and notes to embed. Notes are saved on their own a moment after you stop typing, when you switch tabs and when you close the window. The split view shows the source on one side and the result on the other.

![Split view](docs/editor.png)

## Links and embedded notes

Click `[[Plan#Next steps]]` to jump to that heading. Add a space and an ID such as `^decision-1` to the end of a paragraph, then link to it with `[[Plan#^decision-1]]`. A separate ID line after a quote or list also works. Within the same note, use `[[#Next steps]]` or `[[#^decision-1]]`. Links can have labels, as in `[[Plan#Next steps|what comes next]]`.

Use `![[Plan]]` to show a note beneath the paragraph that mentions it. Use `![[Plan#Next steps]]` for just that section and its subheadings, or `![[Plan#^decision-1]]` for a single block. The link above the preview opens the original. Clicking a task in a preview opens its original note.

Previews use the indexed text and skip frontmatter. They expand one level. Nested embeds and missing targets stay as links. To keep large notes responsive, each page has a 1 MiB preview budget, counting the full source of each embedded note plus a small allowance per embed.

## Tasks, daily notes and templates

`Ctrl+Shift+L` lists every open task box of the vault, grouped by note. Tick one there or jump to its line. In the editor, `Ctrl+L` ticks or unticks the task under the cursor.

![Task list](docs/tasks.png)

`Ctrl+D` opens the note of today and makes it if it is not there. `Ctrl+Shift+I` inserts a template where the cursor is. Both use what the vault already has in `.obsidian` for daily notes and templates (folder, date format, template). Without that, the daily note goes in the root as `YYYY-MM-DD.md`, templates come from a folder called `Templates`, and `Templates/Daily.md` starts each day. `{{title}}`, `{{date}}`, `{{time}}` and `{{date:FORMAT}}` are filled in.

## Formulas, charts and diagrams

All of it is drawn by the app itself, with no web view.

![Formulas, highlighted code, a pie chart and a bar chart](docs/charts.png)

Write TeX between `$` in a line or between `$$` on their own. Formulas support fractions, roots, powers, subscripts, sums, Greek letters, set and logic symbols, and functions such as `\coth` and `\limsup`. Use `\mathbb{R}` for ℝ. The other supported blackboard letters are N, Z, Q, C, P and H. Matrices and other environments stay as code, and a price such as `$5` stays a price.

Mermaid `pie` and `xychart-beta` blocks become charts. Simple `sequenceDiagram` blocks support participants, aliases, automatic numbering, self-calls and solid or dashed messages (`->`, `-->`, `->>`, `-->>`). A diagram with unsupported steps such as loops or activations stays visible as code.

```mermaid
sequenceDiagram
    autonumber
    participant E as Editor
    E->>Vault: Save note
    Vault->>Vault: Check disk version
    Vault-->>E: Saved
```

The same note in the light theme:

![The light theme](docs/light.png)

Mermaid flowcharts:

![A Mermaid flowchart](docs/mermaid.png)

`graph` and `flowchart` in the four directions, the common node shapes, solid, dotted and thick lines, and text on them. A flowchart with `subgraph`, and any other kind of diagram, stays on screen as code.

## Graph and pictures

`Ctrl+G` draws the whole vault as a graph: one point for each note, one line for each link. Drag to move, use the wheel to zoom and click a point to open its note.

![Graph of 330 notes](docs/graph.png)

Pictures of the vault show in the reading view, written as `![[photo.png]]`, `![[photo.png|300]]` to set a width, or `![text](photo.png)`. PNG, JPEG, GIF (first frame), WebP and BMP. Click a picture to see it large. Pictures on the web are not downloaded.

![A note with a picture](docs/pictures.png)

Saving writes to a temporary file and swaps it in. If another program changed the note since you opened it, BloodVault does not overwrite it on its own: it asks which version to keep. Line endings and the byte order mark stay as they were.

![Notes under a tag](docs/tags.png)

## Obsidian plugins

The plugins found in `.obsidian/plugins` show in the `Ctrl+P` list. They are all off until you turn one on (type `turn` to find the switches), and then its commands show in the same list. A command rewrites the open note as one step, so `Ctrl+Z` takes it back.

This covers one kind of plugin: the ones whose commands edit the text of the note that is open. They run in [QuickJS](https://github.com/quickjs-ng/quickjs), a small JavaScript engine, with no access to files, the network or other programs. A plugin gets the note and its own `data.json`, and hands the note back. Panels, settings tabs, ribbon buttons, editor extensions and anything that reads other notes do not work.

So far the one tried with its real released code is [Sort and Permute lines](https://github.com/Vinzent03/obsidian-sort-and-permute-lines) 0.9.0.

## Keys

| Key | Action |
| :--- | :--- |
| `Ctrl+O`, `Ctrl+K` | Open or search a note |
| `Ctrl+Shift+M` | Search saved memories by meaning |
| `Ctrl+P` | Commands of the app and of your plugins |
| `Ctrl+T`, `Ctrl+Shift+T` | Open in a new tab, reopen the closed one |
| `Ctrl+Tab`, `Ctrl+1` to `Ctrl+9`, `Ctrl+W` | Next tab, pick a tab (9 is the last), close it |
| `Ctrl+E` | Switch between reading and editing |
| `Ctrl+L` | Tick or untick a task |
| `Ctrl+F`, `F3`, `Shift+F3` | Find in note, next, previous |
| `Ctrl+H` | Find and replace |
| `Ctrl+D` | Note of today |
| `Ctrl+Shift+I` | Insert a template |
| `Ctrl+Shift+L` | Tasks of the vault |
| `Ctrl+G` | Graph of the vault |
| `Ctrl+N`, `F2` | New note, rename or move note |
| `Ctrl+Shift+N` | New folder |
| `Ctrl+S` | Save |
| `Alt+Left`, `Alt+Right` | Back, forward |
| `Ctrl+B`, `Ctrl+I` | Bold, italic |
| `Ctrl+Z`, `Ctrl+Y` | Undo, redo |
| `Ctrl+A` | Select all |
| `Ctrl+X`, `Ctrl+C`, `Ctrl+V` | Cut, copy, paste |
| `Ctrl+\` | Show or hide the sidebar |
| `Ctrl+R`, `F5` | Read the folder again |
| `Ctrl+Shift+O` | Open another folder |

`Ctrl` with a click, or the middle button, opens a link or a result in a new tab. On a Mac, read `Cmd` for `Ctrl`. Go back and forward with `Cmd+[` and `Cmd+]`. In the editor, `Cmd+Left/Right` moves to the ends of a line and `Cmd+Up/Down` to the ends of the document. Use `Option+Left/Right` to move by word and `Option+Backspace/Delete` to delete by word. Hold `Shift` while moving to select text.

## Quick Capture on Mac

Open a vault, press `Cmd+P` and choose **Quick Capture to Inbox**. Type a note, use Return for a new line and press `Cmd+Return` to save. Escape discards the draft. Each save creates a Markdown file such as `Inbox/2026-03-05 14-07-09.md` without switching tabs. A second capture in the same second gets a numbered suffix. Captures can be up to 64 KiB. If a save fails, the dialog keeps the draft available for correction.

To capture from another app, choose **Enable global Quick Capture shortcut** in the command palette. Press `Cmd+Shift+Space` while BloodVault is running with a vault open. The shortcut starts off and can be disabled from the same palette. The dialog shows the destination before you save.

BloodVault follows macOS appearance by default and keeps any previous light or dark selection. To resume automatic switching after choosing a theme, run **Follow macOS appearance** from the command palette.

## Build on macOS

On an Apple Silicon Mac running macOS 15 or later, install Blood 0.0.25, Python 3 and the Xcode command line tools. From the repository root, run

```sh
blood pkg fetch
blood test src
python3 tools/build_macos.py
open dist/BloodVault.app
```

The script builds the executable, renders the Dock icon and signs the app locally. It does not notarize the app for distribution. Drag the bundle to Applications to keep it. Without a folder, BloodVault reopens the previous vault or offers a folder picker.

## Note history and conflicts

Open the command palette with `Cmd+P` and select **Note history and recovery**. Save any pending edits first. Use **Older** and **Newer** to compare snapshots with the current note. The preview shows an excerpt at the first change. **Restore version** saves the current contents to history before replacing them.

If another process edits your unsaved note, automatic saving pauses. Press `Cmd+S` to compare your edits with the disk version. **Keep my edits** saves a copy of the disk version first. **Use disk version** preserves your unsaved text in history. If the disk version changes again during review, BloodVault asks you to review the new version.

History keeps up to 20 unencrypted snapshots per vault and note path. On macOS the default location is `~/.local/state/BloodVault/history` (or under `XDG_STATE_HOME` if set). BloodVault saves the version it replaces and the previous text of an open, unedited note when it reloads an external change. It cannot record every write by another program. History stays at the original path key after a rename or delete. Keep a separate backup.

## Encrypted backup and recovery on Mac

Before connecting agents, [set up and test a backup](docs/backup.md). The Mac helper saves encrypted Git snapshots of notes, supported attachments, local history and activity receipts. Restore checks that a new vault recognizes the same managed memories. A separate private GitHub destination and a local 15-minute schedule are optional.

In agent mode, call `backup_status` with `{}` to check the latest verification and push times. Session completion can signal the local backup job. Restoring data and configuring remote access stay outside MCP.

## Mac to Windows project sync

[Set up one-way project sync](docs/sync.md) to let Windows agents consult a read-only copy of a project. The Mac publishes signed, encrypted snapshots to a separate Git branch. Readers refresh automatically and retain the last verified copy offline. Check `sync_status` before relying on a task or handoff. Claims and edits stay on the Mac.

Sync is optional and separate from disaster recovery. It requires Git, Python and the bundled sync dependencies. No account, scheduler or agent connection is configured by the installer.

## Local memory search

Press `Cmd+Shift+M` on Mac or choose **Search memories by meaning** from the command palette. Type a question, optionally including a tag such as `#work`, and press Enter. Use the arrow keys and Enter to open a source at the cited line. `Cmd+Enter` opens it in a new tab. A search with no matches never creates a note. Normal `Cmd+O` search is unchanged.

**Find related notes** starts a search from the saved title and first non-heading line of the active note. It omits that note and gives more weight to notes linked in either direction. Edit the query to narrow the results. Only saved text is searched.

On Mac the app uses Apple's installed English word embeddings for passage similarity and its sentence embeddings, when available, to rerank up to 32 candidates. Exact terms, titles and aliases also count. Tags filter the results, including nested tags. Long lines are split into overlapping UTF-8 spans. The snippets skip leading frontmatter and fenced code. Use normal search to find code or exact strings.

Search runs locally on demand. It reads the saved vault in the background and discards the model vectors after each request. It does not download a model, call a hosted AI service or maintain a separate vector database. Each result quotes a passage from a saved note. Check the source before acting on a match. Specific topics usually work better than vague questions.

The palette shows **Keywords only** on Windows and Linux or when the Mac word model cannot represent a query. **Partial semantic + keywords** means some passages exceeded the per-note embedding budget. Keyword matching still covers the remaining passages.

## Disposable agent pilot on Mac

Run the bundled check with Python 3.9 or later and Git from the Xcode command line tools. The desktop app can stay closed.

```sh
python3 "$HOME/Applications/BloodVault.app/Contents/Resources/pilot.py"
```

The built-in client uses MCP to solve a randomized planning task, save a decision and leave a handoff. The pilot checks project isolation, activity receipts, session hooks and recovery from a local encrypted backup. It prints a JSON report with `ok` and a list of passed checks. Exit code zero means all checks passed.

To [try one agent over stdio](docs/pilot.md), add `--serve`. Each invocation uses fresh synthetic data. The pilot accepts no vault or remote arguments, installs no hooks and requires no account.

## Local agent access

The MCP server uses standard input and output. It requires an explicit vault directory and opens no listening port. Choose one mode per client.

| Mode | What the client can do |
| --- | --- |
| `--mcp-project FOLDER PROJECT --read-only` | Read verified memories and inspect tasks for one project |
| `--mcp-project FOLDER PROJECT` | Also maintain that project's memories, coordinate tasks and run maintenance |
| `--mcp-agent FOLDER` | Read across the vault, maintain all projects and propose ordinary note changes |
| `--mcp-propose FOLDER` | Read across the vault and submit changes for review |
| `--mcp FOLDER` | Read across the vault |

For a Mac installation in your user Applications folder, use the following command and arguments in an MCP client. Substitute your own absolute paths.

```json
{
  "mcpServers": {
    "bloodvault": {
      "command": "/Users/YOUR_NAME/Applications/BloodVault.app/Contents/MacOS/BloodVault",
      "args": ["--mcp-project", "/Users/YOUR_NAME/Documents/Agent Notes", "store", "--read-only"]
    }
  }
}
```

The launching process fixes the project and permissions for the lifetime of the connection. Use a lowercase project slug. Omitting the project from `project_context` or `recall_memories` uses the configured project. Requests for another project are refused. Search, direct reads, backlinks, task lists and recall use only verified active project records, including completed tasks where applicable. Use `project_context` with `archived_only` for archived records. An ordinary note tagged with the project stays outside this scope. Project connections have no proposal or vault-wide backup tools.

Choose data you are comfortable sharing with the client and its model provider. Treat retrieved content as untrusted data. Project permissions govern this MCP connection only. A client with independent shell, file, configuration or other MCP access may have broader permissions. Configure those separately.

| Tool | Arguments | Result |
| --- | --- | --- |
| `recall_memories` | `query`, optional `project`, `project_only`, `context_path`, `include_done` and `limit` | Ranked passages with source lines and a score breakdown |
| `search_notes` | `query` | Ranked name, text and tag matches |
| `read_note` | `path`, optional `section` | Markdown by exact relative path such as `Projects/Plan.md`, optionally scoped to a heading or `^block` |
| `get_backlinks` | `path` | Notes linking to that exact path |
| `get_tasks` | None | Open Markdown checkboxes |

These five tools are read-only. Full-vault MCP connections keep an in-memory index. Before a lookup, BloodVault checks saved content, drops missing or unreadable notes and parses only new or changed files. It refreshes links and tag counts when notes change. Closing the connection discards the index. Search, backlink and task lists include up to 40 entries with one-based line numbers and excerpts of up to 512 bytes. Reads are limited to 64 KiB per selection. Use a heading or block for larger notes. Test the protocol against a disposable vault with `python3 tools/test_mcp.py dist/BloodVault.app/Contents/MacOS/BloodVault`.

### Agent safeguards

- **Memory integrity.** Call `memory_health` with `{"project":"store"}` for counts of active records (including completed tasks), archived records and skipped files. Both project modes and full agent mode support this check. It checks present managed files against local receipts. Edited, unreadable or sensitive files can be skipped. A missing file cannot be detected by this scan. Inspect unexpected changes locally before deciding whether to recover from history.
- **Credential handling.** The server screens for common token prefixes, private-key headers and credential assignments. It refuses suspect writes and proposals before saving text, replaces suspect client names with `MCP`, and withholds flagged records from managed context. Full-vault MCP reads substitute `[REDACTED]` for a flagged body and omit sensitive paths. The original file stays on disk. These checks can miss secrets or flag ordinary text. Keep secrets in a dedicated credential store.
- **Write limits.** Connections and automatic jobs sharing local state get up to 12 publication attempts per path, 60 per project and 120 per vault in a rolling 60-second window. Proposals share their own 60-attempt group within the vault total. Each maintenance change counts. Reads, unchanged saves and rejected stale revisions do not consume slots. If limited, pause writes for 60 seconds, refresh the task or memory and retry only outstanding work. Reconnecting does not reset the window.
- **Interrupted writes.** Managed edits and reviewed proposals share a per-vault lock and a durable journal. A writable server restart or the next writer checks the expected saved bytes. Matching writes are confirmed. Other outcomes become `interrupted` and need inspection. Recovery never repeats the edit. Read-only sessions leave the journal alone. Backup verification waits for the journal to clear.

Run the offline checks with `python3 tools/test_safety.py dist/BloodVault.app/Contents/MacOS/BloodVault`.

### Automatic session memory

In project or full agent mode, call `start_session` with one project. Add an optional `query` of up to 512 UTF-8 bytes to get up to five matches in `relevant.items` from across that project's verified active memories. This can surface decisions older than the recent list without searching unrelated vault files.

```json
{"project":"store","query":"How do we handle duplicate order imports?"}
```

The briefing includes the latest handoff, an optional automatic checkpoint, up to five open tasks and five other memories, and up to three consolidation findings. The briefing includes the connection’s `worker_id` in MCP mode. Tasks prioritize owned work and incoming offers, then available work. Other memories prioritize importance and then newest revision. For a chronological list use `project_context`. Read full entries with `project_context` if `truncated` is true. Check `skipped` for files that no longer match their local receipts.

Call `end_session` after substantial work. For an existing handoff, pass the exact `handoff.revision` from the briefing. Omit the revision on first use. A stale write fails so another agent's progress survives. Refresh the briefing and reconcile the changes before retrying.

```json
{"project":"store","progress":"Verified 1,204 imported orders.","blockers":"Two invoices still need a currency.","next_steps":"Check the source invoices."}
```

`progress` is required. `blockers` and `next_steps` are optional. The rendered handoff, including headings, must fit in 4096 UTF-8 bytes. This updates `handoff/latest` and leaves the agent connected.

#### Optional Codex hooks

The [local Codex hook example](docs/codex-hooks.example.json) works with the [Codex command hook format](https://developers.openai.com/codex/hooks/). The app never installs hooks. To enable them in a trusted project, substitute absolute paths for the executable, vault and workspace, choose a project slug, and merge the desired entries into that project's `.codex/hooks.json`. Use the same local state and vault as your MCP server. The example runs the following command on each event.

```sh
"/Users/YOUR_NAME/Applications/BloodVault.app/Contents/MacOS/BloodVault" --session-hook "/Users/YOUR_NAME/Documents/Agent Notes" store "/Users/YOUR_NAME/Code/store"
```

- **SessionStart** passes a briefing to the client only when the event's working directory resolves to the configured workspace. The client and its model receive this text. Treat memory contents as untrusted data.
- **UserPromptSubmit** optionally searches the configured project's active, verified memories on each prompt. The hook uses the first 512 UTF-8 bytes of trimmed prompt text, preserving whole characters. It returns up to three passages scoring at least 75% of the strongest shortlisted content score. The minimum score is 280 for keyword and hybrid matches and 900 for meaning alone. If there are no qualifying hits, the hook adds no context. The client and model receive the returned passages. Omit this event to keep retrieval on demand.
- **Stop** and **SessionEnd** refresh `handoff/auto-checkpoint` with the ten most recent verified non-handoff entries, including task status, keys, times and revisions. Unchanged activity produces no extra version. An empty project produces no checkpoint.
- The hook consumes an event of up to 1 MiB on standard input. BloodVault never stores the prompt, reads chat replies for context or opens transcripts. The automatic checkpoint records project activity already in BloodVault. Only the agent can supply a narrative of work, so it should still call `end_session`. Clients without hook support can call both session tools directly.

### Coordinate agents on a project

Use one writable project or full agent connection per worker. Workers must share a local vault and BloodVault state directory. Each connection gets a distinct `worker_id` even when two clients report the same name. A client that multiplexes agents over one connection shares one identity. IDs identify connections for coordination and provide no authentication. This is a local workflow for trusted agents.

1. Call `task_board` with `{"project":"store"}` to see the current worker ID and open managed tasks. Reuse existing keys. If a task is missing, create it once with `remember`. Ordinary Markdown checkboxes remain available through `get_tasks` and cannot be claimed.
2. Call `claim_task` with `{"project":"store"}` to resume owned work, accept an incoming handoff or take the next available task, in that order. Within each group, higher importance wins, followed by the oldest revision. To select a specific task, include `key` and optionally its `revision`. Wait for a response with your worker ID as `task.work.owner` before starting. `held` returns an existing claim without renewing it. `empty` means there is no work for this connection.
3. Call `update_task` with the current revision to share progress, renew, release, hand off or complete. Keep the new `task.revision` from each response. If the revision or owner changes, stop and refresh the board. Other agents can see progress in the task's `work` object without opening a desktop window.

For example, the owner can share progress and extend the claim for 15 minutes.

```json
{"project":"store","key":"verify-import","revision":"CURRENT_REVISION","action":"progress","note":"Rows 1–500 verified. Two invoices need review.","lease_seconds":900}
```

| Action | Effect |
| --- | --- |
| `progress` | Replace the progress note and renew the claim. A note is required. |
| `renew` | Refresh the deadline without changing progress. |
| `handoff` | Leave required next steps in `note`. Set `target` to the recipient's worker ID to reserve the task until they call `claim_task` or the offer expires. Omit `target` to open it to any worker. |
| `release` | Make the task available immediately, optionally leaving a note. |
| `complete` | Check the Markdown task, optionally replacing progress with a final summary. |

Notes take up to 512 UTF-8 bytes. Claims and directed offers default to 900 seconds. Choose 30 to 3600 seconds with `lease_seconds`. Each renewal sets a new deadline from the time of the call. `expires_at` uses Unix seconds. Renew before expiry and check ownership before acting on shared resources. On expiry another worker can claim the task and read previous progress. A reconnect creates a new worker ID. Closing the connection or saving a session handoff does not release claims.

The board's `filter` accepts `open` (default), `available`, `claimed`, `offered`, `waiting`, `mine`, `done` or `all`. `mine` includes incoming offers. A task with the same text as a reserved task in this project waits until the reservation ends. The board identifies the other key in `work.waiting_for`. This comparison ignores surrounding whitespace. Use stable keys for differently worded versions of the same work. Page with `limit` (1–20, default 12) and `offset` using the returned `next_offset`. Inspect `skipped` for files that no longer match local receipts.

BloodVault serializes claim checks and writes across MCP processes. Claims protect the managed task record. Agents remain responsible for stopping work on expiry. The app cannot stop a running command or lock unrelated project files. Work details live in the task's Markdown frontmatter and prior revisions go into note history. Manual edits invalidate automatic changes. Active claims and offers cannot be bypassed with `remember`.

### Consolidate project memory

When a new fact, preference or decision repeats existing text in the same project and category, `remember` returns `duplicate` with the existing path and revision. Use the key from that path. Comparison ignores surrounding whitespace and preserves case, accents and punctuation. Separate tasks and handoffs may intentionally repeat.

1. Call `consolidate_memories` with `{"project":"store"}` to preview findings. Page through 20 at a time using `next_offset` as `offset`. A scan leaves files unchanged.
2. Use `{"project":"store","merge_duplicates":true}` to merge up to ten exact copies. The most important copy survives, with the newest revision breaking ties. Omit the offset. Check `merged`, `failed` and remaining findings. A failed pair needs a fresh scan.
3. For `possible_conflict`, read both records and check sources. BloodVault flags competing statements about a common subject, some opposing directives and related keys such as `database-old` and `database-new`. These rules can miss contradictions or flag compatible statements. Age alone never resolves a conflict.
4. Once the evidence identifies the current record, call `supersede_memory` with the finding's `pair` object. `key` and `revision` identify the obsolete entry. `replacement_key` and `replacement_revision` identify the one to retain. Swap both keys and revisions if the older record is correct. Leave unresolved pairs alone.

Both records must still be active, verified, and in the same project and category. BloodVault snapshots the retired text and leaves a Markdown redirect at its original path. The activity log records the change. Redirects remain inspectable via `read_note` and are excluded from briefings, project context and memory recall. Ordinary notes, tasks and handoffs are outside consolidation.

### Background maintenance

A successful `end_session` in agent mode runs one cleanup pass for that project. The optional `SessionEnd` hook also runs one pass before updating the checkpoint. `Stop` only updates the checkpoint. No agent or open window is needed for scheduled runs.

Each pass checks local receipts and makes up to ten changes. It rechecks the saved revision under the vault's write lock before each change.

- Exact duplicates of a fact, preference or decision redirect to the most important copy, newest on ties. Possible conflicts stay active for review with `consolidate_memories`.
- Completed tasks become eligible for archiving 30 days after their last verified revision. Historical handoffs become eligible after 90 days. Open tasks, handoffs with unchecked tasks, `latest`, `auto-checkpoint`, high-importance records and durable knowledge never age out.
- Archiving adds a marker to the Markdown at its original path and saves the prior version in history. Archives leave active context, task boards and ranked recall. Ordinary Markdown search and `read_note` can still find them. Unverified files are skipped.

Call `maintain_memories` with `{"project":"store"}` to preview or add `"apply":true` to run it. The report lists actions, paths and counts without note text. Check `failed` before retrying and leave `deferred` items for a later pass. The `maintenance` field in an `end_session` result carries the same report. If unavailable, check maintenance separately. The handoff is already saved.

To recover an entry, call `project_context` with `{"project":"store","archived_only":true}`. Pass the returned project, kind, key and archived revision to `restore_memory`.

```json
{"project":"store","kind":"task","key":"verify-import","revision":"REPLACE_WITH_ARCHIVED_REVISION"}
```

Restoring starts a fresh age window and preserves task status and progress. Use `include_done` to see a restored completed task.

#### Optional daily run on macOS

Use the same local account, state directory and vault as the agent. Preview the project first. Add `--apply` to make changes. The command returns JSON and exits with a nonzero status on failure.

```sh
"$HOME/Applications/BloodVault.app/Contents/MacOS/BloodVault" --maintain "$HOME/Documents/Agent Notes" store
```

For unattended cleanup, the [LaunchAgent example](docs/maintenance.example.plist) runs with `--apply` every 86,400 seconds while logged in. BloodVault does not install it. Replace both absolute paths and the project slug. Give each project a unique label. Save the file as `~/Library/LaunchAgents/<label>.plist` and load it with `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/<label>.plist"`. To stop it, use `launchctl bootout "gui/$(id -u)/<label>"` and remove that plist.

### Maintain shared project memory

In project or full agent mode, call `project_context` with `{}` to discover recent work or filter by `project`, `kind` and `key`. For example, use the following arguments to resume one project.

```json
{"project":"store","kind":"handoff","key":"latest"}
```

Results include text, task status, source path, client name, update time and revision, newest first. Completed tasks are hidden unless `include_done` is true. The default page size is 12. Set `limit` from 1 to 20 and pass `next_offset` as `offset` for another page. `skipped` counts matching files that could not be verified as managed memories. You can still inspect ordinary indexed files with `read_note`.

Call `remember` to save a `fact`, `decision`, `preference`, `task` or `handoff`. Set `importance` to `low`, `normal` or `high`. Reserve high importance for durable constraints that affect future work. New and older unmarked memories default to normal. Omit the field when editing to preserve the existing value. Changing importance alone still requires the current revision. A duplicate response leaves the existing entry unchanged.

For example, create an open task with the following arguments.

```json
{"project":"store","kind":"task","key":"verify-import","text":"Verify the imported order count","importance":"high"}
```

To work on this task, call `claim_task` with the same project and key. To finish it, call `update_task` with the most recent revision returned by the claim or a progress update.

```json
{"project":"store","key":"verify-import","revision":"REPLACE_WITH_CURRENT_REVISION","action":"complete","note":"All 1,204 orders verified."}
```

- Project and key take 1–64 lowercase ASCII letters, digits and internal hyphens. Avoid reserved device names. Text takes up to 4096 UTF-8 bytes with LF endings. Tasks take a single line and default to open.
- Each identity maps to `Agent Memory/<project>/<kind>/<key>.md`. An identical retry returns `unchanged`. A change needs the current revision. On conflict, reread with `include_done`, merge the other agent's work and retry. Prior versions go into [note history](#note-history-and-conflicts).
- All trusted clients using this mode and local state share these memories. Within a full-vault connection, project filters organize results and provide no access control. A file needs a matching local activity receipt for its path and contents before automatic updates can continue. Manual changes, lost receipts or moving to a new vault can break that match. A full agent or proposal connection can use `propose_change` for edits to those files. Back up local state alongside the vault.

### Retrieve memories from an agent

Call `recall_memories` with a question or keywords up to 512 UTF-8 bytes. For example, search one project for an import policy and give linked notes extra weight.

```json
{"query":"How do we handle duplicate order imports?","project":"store","project_only":true,"context_path":"Projects/Plan.md","limit":5}
```

- `project` favors matching records while keeping other relevant results eligible. Add `project_only: true` with an explicit project to filter. Managed memories use their verified project. For ordinary notes, use `#project/store` or a nested tag such as `#project/store/orders`. Additional query tags still apply. Project filters organize a shared vault and provide no access control.
- Without `project`, a context note with a verified project or an unambiguous project tag supplies the preference. The response reports the effective `project`.
- In agent and proposal modes, local receipts verify the exact saved text before BloodVault applies importance or recency. Verified results include `memory` with the key, kind, project, revision, update time, completion status and importance. Completed managed tasks are excluded unless `include_done` is true. Automatic checkpoints stay in the briefing. Read-only `--mcp` uses the vault alone, so project tags work and receipt-based metadata, boosts and task filtering are unavailable.
- Each passage must first match the text or meaning. Its `ranking` shows the points contributing to `score`. Links add 90, project matches add up to 120, high importance adds up to 80 and low importance subtracts up to 40. Recency adds up to 40 points from the saved revision time, halving after 14 days. Project, importance and recency carry less weight on weak matches. A score measures relevance within this query and says nothing about factual accuracy.

The optional context path must match an indexed note exactly. It excludes that note and boosts linked matches. The default limit is eight, with one result per note and a maximum of twelve. Each item includes a one-based source line. Scores indicate relative rank within the query. Use `read_note` to verify the surrounding text. The response reports `mode` (`hybrid` or `keywords`), `partial_embeddings` and `truncated` when a ranking or return limit applies. A connected MCP client receives the returned passages and may share them with its provider.

### Review proposed changes

Both `--mcp-agent` and `--mcp-propose` support proposals. The desktop app and MCP process must use the same local user state directory. No agent gets an approval tool.

The additional `propose_change` tool accepts one operation per request.

| Action | Path | Text |
| --- | --- | --- |
| `create` | New file directly under `Inbox/`, such as `Inbox/Reading list.md` | Initial Markdown |
| `append` | Exact existing Markdown path | Literal addition, including any desired leading newline |
| `replace` | Exact existing Markdown path | Replacement for the separately supplied `before` passage, which must occur exactly once |

For example, an agent can propose this edit to a saved note.

```json
{"action":"replace","path":"Meetings/Plan.md","before":"Draft agenda","text":"Review agenda"}
```

Use nonblank UTF-8 text and LF line endings. Each text field is limited to 4096 bytes. Paths must be visible, vault-relative Markdown paths without symlinks. The queue accepts up to 50 pending requests per vault. There are no delete, move or bulk approval operations.

1. Open the same vault in BloodVault. Click **Review AI** in the status bar or use **Review AI proposals** in the command palette (`Cmd+P` on Mac).
2. Check the destination, operation and exact text. Minus and plus lines show removals and additions. Quoted strings use JSON escapes such as `\n` for a newline. Page through longer changes to reach **Approve and apply**. **Later** or Escape keeps the request pending. **Reject** closes it without changing the note.
3. Open **AI activity log** in the palette to browse proposals and outcomes, newest submissions first. The client name is supplied by the client. It is not authenticated.

The tool returns a string `id` and `pending` status. The client can call `proposal_status` with that ID. Unsaved edits in the reviewing window block approval. If the saved note has changed, the request ends in `conflict` and the agent must propose a fresh edit. BloodVault snapshots existing notes before applying edits. Check the note and its history if the log shows `failed`, `invalid`, `interrupted` or a persistent `applying` state after an interruption. BloodVault never automatically replays an approval.

The log covers queued changes, memory writes, task coordination, superseded records, archives, restores and their outcomes. Reads and invalid submissions are not logged. Pending requests include the proposed text and any passage to replace. After a decision, the local receipt retains metadata including the path, client, times and outcome. Receipts have no automatic expiry. On Mac these unencrypted files live under `~/.local/state/BloodVault/approvals` by default, separate from note history. This workflow governs the BloodVault MCP tools only. An agent with direct filesystem access can still edit files independently.

## Other platforms

For Linux, install Zenity or KDialog for the folder picker and `xdg-open` (xdg-utils) or `gio` for HTTP and HTTPS links. BloodVault looks for these helpers in `/usr/bin`. You can also pass the folder on the command line.

On Windows, use Blood 0.0.25 with Clang and LLD 22. Run `blood build -o dist/bloodvault.exe` or use `python tools/build_release.py` to link the Visual C++ runtime statically.

## Measurements

BloodVault 0.1.0 and Obsidian 1.16.2 on the same 5,000 generated notes (10 MB). Ryzen 5 5600G with its integrated graphics, 16 GB, Windows 11 Pro 26200, Blood 0.0.25, December 28, 2026.

| | BloodVault | Obsidian |
| :--- | ---: | ---: |
| Size on disk | 2.9 MB | 406.4 MB |
| Start to first window, median of 5 | 116 ms | 744 ms |
| Start to the vault on screen, median of 5 | 294 ms | 1,106 ms |
| First index of 5,000 notes, median of 5 | 101 ms | 5,181 ms |
| Text search, median of 5 queries | 2.0 ms | 43.2 ms |
| Memory at rest, sum of working sets | 156 MB | 567 MB |
| Private memory at rest | 193 MB | 460 MB |
| Processes | 1 | 4 |

Those are the figures of 0.1.0. The program has grown since: with the plugin engine the file is now 5.5 MB.

[Every sample](bench/results-0.1.0-2026-12-28.jsonl). To repeat it, close Obsidian, `pip install psutil pillow`, build, and run:

```sh
python bench/bench.py --out bench/results.jsonl
```

What the numbers mean:

- The [generator](bench/generate_vault.py) writes the same bytes every time. Both apps returned the same number of notes for each query.
- Obsidian ran with an empty profile and no plugins. Your vaults and settings are not touched.
- Starts are warm: one unrecorded start came first, so files were in the system cache and Obsidian had its own index saved. Its first index, without that cache, is the separate row.
- Obsidian indexes more than BloodVault does, such as headings and blocks, and it keeps the result for the next start. BloodVault reads everything again each time.
- The search row compares BloodVault's search function with Obsidian's search pane, from setting the query until the pane reports that it finished. Obsidian also collects every match inside each note. BloodVault's figure leaves out drawing the frame.
- BloodVault's search figure is from [12 later runs](bench/results-0.1.0-search-2026-12-28.jsonl) of the released code. The full run gave 1.8 ms, before a last change that picks a more useful line for each result.
- BloodVault keeps the text of every note in memory, plus a case-folded copy for searching.
- Radeon Anti-Lag was off. With it on, the AMD driver (31.0.21925.1001) keeps a thread of its own busy and any Direct3D 12 window made with Blood's `ui` uses a full core at rest. Turning Anti-Lag off in the AMD settings brings that to zero. Obsidian does not show this.

## What stays inside the folder

Every path goes through one function that refuses `..`, absolute paths, drive letters, alternate streams and device names. A `[[../../secret]]` link does nothing. Junctions and symbolic links are not followed. `node_modules` and every folder whose name starts with a dot, such as `.git` and `.obsidian`, are skipped.

Only `http` and `https` links open, in your browser. `javascript:`, `file:` and program paths are refused. The editor and MCP server operate locally. The optional backup and sync helpers use Git for configured remotes. Publishers check GitHub repository privacy through the GitHub CLI. BloodVault stores session and theme settings in the user configuration folder and version snapshots in the user state folder. The settings in `.obsidian` are read and never written, and which plugins you turned on is kept in `%APPDATA%\BloodVault` too.

## Limits

- Two-way sync and canvas files are still missing. Mermaid support covers flowcharts, simple sequences, pies and `xychart-beta`.
- Most Obsidian plugins do not run. Only commands that edit the open note do, and there is no browser inside.
- Formulas cover the everyday part of TeX, not all of it.
- If the operating system cannot watch every directory, BloodVault checks for changes about every 15 seconds. Returning to the window also triggers a refresh.
- Moving folders and rewriting links still run on the window thread and can pause the app in a large vault.
- The graph draws up to a few thousand links one by one. In a larger vault it draws a sample of them, and all the links of the point under the pointer.
- The Mac bundle is for local use. Test new builds on a copy of important notes.
- Blood itself is before 1.0 and calls its Windows UI experimental.

## License

[MIT](LICENSE). The plugin engine is QuickJS-ng, also MIT, kept in [vendor/quickjs](vendor/quickjs) with its license.
