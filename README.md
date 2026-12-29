<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
  <img src="docs/logo-light.svg" alt="" width="96" height="96">
</picture>

# BloodVault

[![Written in Blood](https://img.shields.io/badge/Written_in-Blood-a31d32?style=flat-square)](src/main.blood)

A native app for folders of Markdown notes, written in [Blood](https://github.com/anomalyco/blood). It opens an Obsidian vault as it is: plain `.md` files, `[[wikilinks]]`, `#tags` and YAML frontmatter. One executable, no browser engine, no account.

![A note with its backlinks and tags](docs/vault.png)

</div>

## What it does

BloodVault reads the folder in the background. Once indexing finishes, search, backlinks and tags cover the whole vault. Picture decoding and resizing also run in the background.

BloodVault watches the folder while you work. Notes with no unsaved edits follow changes on disk. Edited tabs keep your text, and saving checks for conflicts. Press `F5` to rescan manually.

![Search over 5,000 notes](docs/search.png)

- Search by name, folder, text and `#tag` in one box. Each result shows the line that matched. The time under the list is measured on every keystroke.
- Backlinks for the open note, with the line that links to it. Click one to jump to that line.
- Reading view, editor and a split view of both. `Ctrl+E` switches.
- Headings, lists, task boxes you can tick, quotes, callouts, code blocks, tables, links and frontmatter in the reading view. Drag to select text and copy it.
- Code blocks are colored for Rust, JavaScript, TypeScript, Python, shell, JSON, C, SQL, YAML, TOML, Swift, Kotlin, diff and Blood.
- Find and replace in the open note, one match or all of them.
- Runs the [Obsidian plugins](#obsidian-plugins) whose commands edit the open note.
- `Ctrl+P` lists every command of the app with its key.
- Dark and light theme.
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

## Download

Get `bloodvault.exe` from the [latest release](https://github.com/DevModee/BloodVault/releases/latest) and run it. There is no installer. It needs 64-bit Windows and nothing else installed. The file is not signed, so SmartScreen may warn the first time. Its SHA-256 is in the release.

The same release has builds for Linux (x86_64, glibc 2.38 or newer, Vulkan) and macOS (Apple Silicon, 15 or newer, not signed). They are experimental: CI builds them and they pass the tests, but nobody has used them by hand yet. Each one has a `README.txt` with how to run it.

When building this branch on Linux, install Zenity or KDialog for the folder picker and `xdg-open` (xdg-utils) or `gio` for HTTP and HTTPS links. BloodVault looks for these helpers in `/usr/bin`. You can also pass the folder on the command line.

## Build

You need Blood 0.0.25, and Clang and LLD 22 for the C parts: its UI package and the plugin engine.

```sh
blood build -o dist/bloodvault.exe
dist/bloodvault.exe path/to/vault
```

Without a folder it opens the last one, or asks. Run the tests with `blood test src`.

A program built that way needs the Visual C++ runtime on the PC that runs it. The released one is built with `python tools/build_release.py`, which links that part in.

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

Only `http` and `https` links open, in your browser. `javascript:`, `file:` and program paths are refused. BloodVault makes no network requests of its own. Outside the vault it writes the path of the last folder, the theme, and the tabs open in each one with your place in each note, in `%APPDATA%\BloodVault`. The settings in `.obsidian` are read and never written, and which plugins you turned on is kept in `%APPDATA%\BloodVault` too.

## Limits

- Sync and canvas files are still missing. Mermaid support covers flowcharts, simple sequences, pies and `xychart-beta`.
- Most Obsidian plugins do not run. Only commands that edit the open note do, and there is no browser inside.
- Formulas cover the everyday part of TeX, not all of it.
- If the operating system cannot watch every directory, BloodVault checks for changes about every 15 seconds. Returning to the window also triggers a refresh.
- Moving folders and rewriting links still run on the window thread and can pause the app in a large vault.
- The graph draws up to a few thousand links one by one. In a larger vault it draws a sample of them, and all the links of the point under the pointer.
- Windows x64 is the build in daily use. The Linux and macOS builds are experimental.
- Blood itself is before 1.0 and calls its Windows UI experimental.

## License

[MIT](LICENSE). The plugin engine is QuickJS-ng, also MIT, kept in [vendor/quickjs](vendor/quickjs) with its license.
