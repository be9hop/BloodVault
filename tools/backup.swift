// macOS backup companion. Only ciphertext enters the bare Git repository.
// The live vault is never a Git worktree and MCP never receives the key.
import Foundation
import CryptoKit
import Darwin

let fm = FileManager.default
let encoder = JSONEncoder()
let decoder = JSONDecoder()
let helper = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath()
let engine = helper.deletingLastPathComponent().appendingPathComponent("BloodVault")
let maxBytes = 90 * 1024 * 1024
let mainRef = "refs/heads/main"
enum Failure: Error { case invalid, busy, blocked, pending, changed, unsafePath, command, damaged }
func check(_ ok: Bool, _ error: Failure = .invalid) throws { if !ok { throw error } }
func now() -> Int { Int(Date().timeIntervalSince1970) }
// Foundation drops /private from existing /private/var URLs but retains
// it for missing children. Canonicalize the parent even before creation.
func path(_ input: String) throws -> URL {
    let url = URL(fileURLWithPath: input)
    let leaf = url.lastPathComponent
    guard !input.isEmpty, !["", ".", "..", "/"].contains(leaf),
          let parent = realpath(url.deletingLastPathComponent().path, nil) else { throw Failure.unsafePath }
    defer { free(parent) }
    let result = URL(fileURLWithPath: String(cString: parent)).appendingPathComponent(leaf)
    var st = stat()
    if lstat(result.path, &st) == 0 { try check(st.st_mode & S_IFMT != S_IFLNK, .unsafePath) }
    else { try check(errno == ENOENT, .unsafePath) }
    return result
}
func separate(_ a: URL, _ b: URL) throws {
    let x = a.path.lowercased() + "/", y = b.path.lowercased() + "/"
    try check(a.path != "/" && b.path != "/" && !x.hasPrefix(y) && !y.hasPrefix(x), .unsafePath)
}
func fresh(_ url: URL) throws {
    try check(mkdir(url.path, 0o700) == 0, .unsafePath)
}
func ensureDirectory(_ url: URL) throws {
    try fm.createDirectory(at: url, withIntermediateDirectories: true)
    let fd = open(url.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW_ANY)
    try check(fd >= 0, .unsafePath)
    close(fd)
}
func read(_ url: URL, key: Bool = false) throws -> Data {
    let fd = open(url.path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW_ANY)
    try check(fd >= 0, .unsafePath)
    let file = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
    defer { try? file.close() }
    var st = stat()
    try check(fstat(fd, &st) == 0 && st.st_mode & S_IFMT == S_IFREG && st.st_size <= maxBytes, .unsafePath)
    if key { try check(st.st_uid == getuid() && st.st_mode & 0o077 == 0 && st.st_nlink == 1, .unsafePath) }
    let data = try file.read(upToCount: maxBytes + 1) ?? Data()
    try check(data.count == st.st_size, .changed)
    return data
}
func matches(_ s: String, _ pattern: String) -> Bool {
    s.range(of: pattern, options: .regularExpression) != nil
}
func oid(_ s: String) throws -> String {
    try check(matches(s, #"^[a-f0-9]{40}\z"#), .damaged)
    return s
}
func text(_ data: Data) -> String { String(decoding: data, as: UTF8.self).trimmingCharacters(in: .newlines) }

// Feed input from a private temporary file to avoid pipe deadlocks on large trees.
// Inputs are only ciphertext, Git object identifiers, or staging paths.
@discardableResult
func process(_ executable: String, _ args: [String], input: Data? = nil,
             consume: ((FileHandle) throws -> Void)? = nil) throws -> Data {
    let task = Process(), output = Pipe()
    task.executableURL = URL(fileURLWithPath: executable)
    task.arguments = args
    var env = ProcessInfo.processInfo.environment.filter { !$0.key.hasPrefix("GIT_") }
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_SSH_COMMAND"] = "/usr/bin/ssh -o BatchMode=yes -o ConnectTimeout=12 -o ServerAliveInterval=15 -o ServerAliveCountMax=2"
    env["GIT_AUTHOR_NAME"] = "BloodVault"
    env["GIT_COMMITTER_NAME"] = "BloodVault"
    env["GIT_AUTHOR_EMAIL"] = "backup@localhost"
    env["GIT_COMMITTER_EMAIL"] = "backup@localhost"
    task.environment = env
    task.standardOutput = output
    task.standardInput = FileHandle.nullDevice
    if let input {
        let temp = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try input.write(to: temp, options: .withoutOverwriting)
        defer { try? fm.removeItem(at: temp) }
        task.standardInput = try FileHandle(forReadingFrom: temp)
    }
    try task.run()
    let stream = output.fileHandleForReading
    var data = Data()
    do {
        if let consume { try consume(stream) }
        else { data = try stream.readToEnd() ?? Data() }
    } catch {
        try? stream.close()
        if task.isRunning { task.terminate() }
        task.waitUntilExit()
        throw error
    }
    task.waitUntilExit()
    try check(task.terminationStatus == 0, .command)
    return data
}

struct Info: Codable, Equatable {
    let root, receipts, history: String
    let verified: [String]
    let skipped: Int
    var dirs: [String: URL] {
        ["notes": URL(fileURLWithPath: root), "activity": URL(fileURLWithPath: receipts),
         "history": URL(fileURLWithPath: history)]
    }
    var status: URL { URL(fileURLWithPath: receipts).appendingPathComponent("backup-status.json") }
    var signal: URL { URL(fileURLWithPath: receipts).appendingPathComponent("backup.request") }
}
func inspect(_ vault: String) throws -> Info {
    try decoder.decode(Info.self, from: process(engine.path, ["--backup-info", vault]))
}
struct Health: Codable {
    var state = "failed", verified_at = 0, pushed_at = 0, files = 0, skipped = 0
}
struct Binding: Codable {
    let id, root, receipts: String
    let remote: String?
}
struct Recovery: Codable {
    let id: String
    let secret: Data
    func seal(_ bytes: Data, _ role: String) throws -> Data {
        try AES.GCM.seal(bytes, using: SymmetricKey(data: secret),
                         authenticating: Data("BloodVault/1/\(id)/\(role)".utf8)).combined!
    }
    func openBox(_ bytes: Data, _ role: String) throws -> Data {
        try AES.GCM.open(AES.GCM.SealedBox(combined: bytes), using: SymmetricKey(data: secret),
                         authenticating: Data("BloodVault/1/\(id)/\(role)".utf8))
    }
}
struct Record: Codable, Equatable {
    let digest: Data
    let blob: String
}
struct Manifest: Codable, Equatable {
    let version: Int
    let id: String
    let verified: [String]
    let skipped: Int
    let files: [String: Record]
    var blobs: [String] { files.values.map(\.blob).sorted() }
}

// Restrict both capture and restore to the same portable file classes.
func allowed(_ name: String) -> Bool {
    let parts = name.components(separatedBy: "/")
    guard parts.count > 1 && !parts.contains(where: {
        $0.isEmpty || $0.hasPrefix(".") || $0.contains("\\") || $0 == "node_modules" ||
        $0 == "$RECYCLE.BIN" || $0.rangeOfCharacter(from: .controlCharacters) != nil
    }) else { return false }
    switch parts[0] {
    case "notes":
        return ["md","png","jpg","jpeg","gif","bmp","webp","pdf"].contains((name as NSString).pathExtension.lowercased())
    case "activity": return matches(name, #"^activity/[0-9]+\.json\z"#)
    case "history": return matches(name, #"^history/[0-9]+/[0-9]+\.snap\z"#)
    default: return false
    }
}
let secrets = try! NSRegularExpression(pattern:
    #"(?i)-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|\bsk-(?:proj-)?|AKIA|xox[baprs]-)[a-z0-9_-]{16,}|(?:password|api[_-]?key|access[_-]?token|client[_-]?secret)["']?\s*[:=]\s*["']?[^\s"']{8,}"#)
func scan(_ bytes: Data, name: String) throws {
    if name.hasPrefix("notes/") && !name.lowercased().hasSuffix(".md") { return }
    let s = String(decoding: bytes, as: UTF8.self)
    try check(secrets.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)) == nil, .blocked)
}
func inventory(_ info: Info) throws -> [String: URL] {
    var files = [String: URL]()
    func walk(_ base: URL, _ prefix: String) throws {
        for file in try fm.contentsOfDirectory(at: base, includingPropertiesForKeys: nil) {
            let leaf = file.lastPathComponent, name = prefix + "/" + leaf
            if leaf.hasPrefix(".") || leaf == "node_modules" || leaf == "$RECYCLE.BIN" { continue }
            var st = stat()
            try check(lstat(file.path, &st) == 0, .changed)
            if st.st_mode & S_IFMT == S_IFDIR {
                if prefix == "activity" || (prefix.hasPrefix("history") && (prefix != "history" || !matches(leaf, #"^[0-9]+\z"#))) { continue }
                try walk(file, name)
            } else if allowed(name) {
                try check(st.st_mode & S_IFMT == S_IFREG && files[name] == nil, .unsafePath)
                files[name] = file
            }
        }
    }
    for (label, base) in info.dirs where fm.fileExists(atPath: base.path) {
        try check(try path(base.path).path == base.path, .unsafePath)
        try walk(base, label)
    }
    return files
}

func exactBytes(_ file: FileHandle, _ count: Int) throws -> Data {
    var data = Data()
    while data.count < count {
        guard let part = try file.read(upToCount: count - data.count), !part.isEmpty else { throw Failure.damaged }
        data.append(part)
    }
    return data
}

struct Store {
    let dir: URL
    let key: Recovery
    var config: URL { dir.appendingPathComponent("bloodvault.json") }
    var options: [String] {
        ["--git-dir=\(dir.path)", "-c", "core.hooksPath=/dev/null", "-c", "protocol.allow=never",
         "-c", "protocol.file.allow=always", "-c", "protocol.ssh.allow=always"]
    }
    @discardableResult
    func git(_ args: [String], _ input: Data? = nil) throws -> Data {
        try process("/usr/bin/git", options + args, input: input)
    }
    func head() throws -> String? {
        let result = text(try git(["for-each-ref", "--format=%(objectname)", mainRef]))
        return result.isEmpty ? nil : try oid(result)
    }
    func tree(_ manifest: Manifest, _ box: String) -> String {
        var entries = manifest.blobs.enumerated().map { "100644 blob \($0.element)\tb\($0.offset)" }
        entries.append("100644 blob \(box)\tmanifest")
        return entries.sorted { $0.split(separator: "\t").last! < $1.split(separator: "\t").last! }
            .joined(separator: "\n") + "\n"
    }
    func load(_ revision: String) throws -> Manifest {
        let commit = try oid(revision)
        let box = try oid(text(git(["rev-parse", "--verify", "\(commit):manifest"])))
        let payload = try key.openBox(git(["cat-file", "blob", box]), "manifest")
        let manifest = try decoder.decode(Manifest.self, from: payload)
        try check(manifest.id == key.id && manifest.version == 1, .damaged)
        for (name, record) in manifest.files {
            try check(allowed(name), .unsafePath)
            _ = try oid(record.blob)
        }
        try check(try git(["ls-tree", commit]) == Data(tree(manifest, box).utf8), .damaged)
        return manifest
    }

    // Read Git's stored bytes, authenticate each file against its original path,
    // and verify the content digest. A single Git process handles all objects.
    func verify(_ manifest: Manifest, into destination: Info? = nil) throws {
        let names = manifest.files.keys.sorted()
        let requests = names.map { manifest.files[$0]!.blob + "\n" }.joined()
        try process("/usr/bin/git", options + ["cat-file", "--batch"], input: Data(requests.utf8)) { stream in
            for name in names {
                let record = manifest.files[name]!
                var line = Data()
                while line.last != 10 {
                    try check(line.count < 100, .damaged)
                    line.append(try exactBytes(stream, 1))
                }
                let fields = text(line).split(separator: " ")
                guard fields.count == 3 && fields[0] == record.blob && fields[1] == "blob",
                      let size = Int(fields[2]), size >= 28 && size <= maxBytes + 28 else { throw Failure.damaged }
                let clear = try key.openBox(exactBytes(stream, size), "file/" + name)
                try check(try exactBytes(stream, 1) == Data([10]) && Data(SHA256.hash(data: clear)) == record.digest, .damaged)
                if let destination {
                    let split = name.split(separator: "/", maxSplits: 1)
                    guard let base = destination.dirs[String(split[0])] else { throw Failure.unsafePath }
                    let target = base.appendingPathComponent(String(split[1]))
                    try ensureDirectory(target.deletingLastPathComponent())
                    try clear.write(to: target, options: .withoutOverwriting)
                    try check(try read(target) == clear, .damaged)
                }
            }
        }
    }

    func snapshot(_ info: Info) throws -> (String, Manifest, Bool) {
        let parent = try head(), old = try parent.map(load)
        let files = try inventory(info)
        let scratch = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fresh(scratch)
        defer { try? fm.removeItem(at: scratch) }
        var records = [String: Record](), changed = [String](), paths = ""
        for name in files.keys.sorted() {
            let data = try read(files[name]!)
            try scan(data, name: name)
            let digest = Data(SHA256.hash(data: data))
            if let previous = old?.files[name], previous.digest == digest {
                records[name] = previous
            } else {
                let target = scratch.appendingPathComponent(String(changed.count))
                try key.seal(data, "file/" + name).write(to: target, options: .withoutOverwriting)
                records[name] = Record(digest: digest, blob: "")
                changed.append(name)
                paths += target.path + "\n"
            }
        }
        // Detect concurrent changes including same-length edits and receipt writes.
        try check(try inspect(info.root) == info && inventory(info) == files, .changed)
        for (name, file) in files {
            try check(try Data(SHA256.hash(data: read(file))) == records[name]?.digest, .changed)
        }
        if !changed.isEmpty {
            let ids = text(try git(["hash-object", "-w", "--no-filters", "--stdin-paths"], Data(paths.utf8))).split(separator: "\n")
            try check(ids.count == changed.count, .damaged)
            for (name, value) in zip(changed, ids) {
                records[name] = Record(digest: records[name]!.digest, blob: try oid(String(value)))
            }
        }
        let manifest = Manifest(version: 1, id: key.id, verified: info.verified, skipped: info.skipped, files: records)
        if let parent, manifest == old {
            try verify(manifest)
            return (parent, manifest, false)
        }
        let envelope = try key.seal(encoder.encode(manifest), "manifest")
        try check(envelope.count <= maxBytes)
        let box = try oid(text(git(["hash-object", "-w", "--stdin"], envelope)))
        let root = try oid(text(git(["mktree"], Data(tree(manifest, box).utf8))))
        let parents = parent.map { ["-p", $0] } ?? []
        let commit = try oid(text(git(["commit-tree", root] + parents + ["-m", "Encrypted BloodVault snapshot"])))
        let stored = try load(commit)
        try check(stored == manifest, .damaged)
        try verify(stored)
        try git(["update-ref", mainRef, commit, parent ?? ""])
        return (commit, manifest, true)
    }
    func push(_ remote: String, revision: String) throws {
        if remote.hasPrefix("git@github.com:") {
            let repo = String(remote.dropFirst("git@github.com:".count).dropLast(4))
            guard let gh = ["/opt/homebrew/bin/gh", "/usr/local/bin/gh"].first(where: fm.isExecutableFile) else { throw Failure.pending }
            let result = try process(gh, ["api", "--hostname", "github.com", "repos/" + repo, "--jq", ".visibility"])
            try check(text(result) == "private", .pending)
        }
        try git(["push", "--no-verify", "--no-follow-tags", remote, "\(revision):\(mainRef)"])
        let refs = text(try git(["ls-remote", "--refs", remote, mainRef]))
        try check(refs == revision + "\t" + mainRef, .pending)
    }
}

func validateRemote(_ value: String?, dir: URL, vault: URL) throws -> String? {
    guard let value else { return nil }
    if matches(value, #"^git@github\.com:[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*\.git\z"#) {
        try check(value.lowercased() != "git@github.com:be9hop/bloodvault.git", .unsafePath)
        return value
    }
    try check(value.hasPrefix("/") && value.hasSuffix(".git"), .unsafePath)
    let local = try path(value)
    try check(local.lastPathComponent != ".git", .unsafePath)
    try separate(local, dir)
    try separate(local, vault)
    return local.path
}

func initialize(_ root: URL, _ dir: URL, _ file: URL, remote: String?) throws -> Store {
    try separate(root, dir)
    try separate(root, file)
    let info = try inspect(root.path)
    let target = try validateRemote(remote, dir: dir, vault: root)
    for state in [info.receipts, info.history] {
        let base = URL(fileURLWithPath: state)
        try separate(base, dir)
        try separate(base, file)
    }
    try check(!fm.fileExists(atPath: file.path), .unsafePath)
    try fresh(dir)
    let key = Recovery(id: UUID().uuidString, secret: SymmetricKey(size: .bits256).withUnsafeBytes { Data($0) })
    let store = Store(dir: dir, key: key)
    do {
        try store.git(["init", "-q", "--bare", "--initial-branch=main", "--object-format=sha1", dir.path])
        let binding = Binding(id: key.id, root: info.root, receipts: info.receipts, remote: target)
        try encoder.encode(binding).write(to: store.config, options: .withoutOverwriting)
        try encoder.encode(key).write(to: file, options: .withoutOverwriting)
    } catch {
        try? fm.removeItem(at: dir)
        throw error
    }
    return store
}

// A new Mac may continue a cloned timeline only from a byte-for-byte
// restoration of its tip. Never rebind the original machine's repository.
func resume(_ store: Store, root: URL, file: URL) throws {
    try separate(root, store.dir)
    try separate(root, file)
    let info = try inspect(root.path)
    let health = try decoder.decode(Health.self, from: read(info.status))
    guard health.state == "restored", let commit = try store.head() else { throw Failure.changed }
    let manifest = try store.load(commit)
    let files = try inventory(info)
    try check(info.verified == manifest.verified && info.skipped == manifest.skipped &&
              files.count == manifest.files.count, .changed)
    for (name, url) in files {
        try check(try Data(SHA256.hash(data: read(url))) == manifest.files[name]?.digest, .changed)
    }
    try store.verify(manifest)
    let binding = Binding(id: store.key.id, root: info.root, receipts: info.receipts, remote: nil)
    try encoder.encode(binding).write(to: store.config, options: .withoutOverwriting)
}

func run(_ store: Store, file: URL, schedule: Bool, setRemote: String? = nil) throws {
    let binding = try decoder.decode(Binding.self, from: read(store.config))
    try check(binding.id == store.key.id)
    let root = try path(binding.root)
    try separate(root, store.dir)
    try separate(root, file)
    let info = try inspect(root.path)
    try check(info.root == binding.root && info.receipts == binding.receipts, .changed)
    try ensureDirectory(info.status.deletingLastPathComponent())
    if schedule {
        let plist: [String: Any] = [
            "Label": "com.be9hop.bloodvault.backup." + binding.id,
            "ProgramArguments": [helper.path, "run", store.dir.path, file.path],
            "StartInterval": 900, "RunAtLoad": true, "ProcessType": "Background",
            "WatchPaths": [info.signal.path], "ThrottleInterval": 30,
            "EnvironmentVariables": ProcessInfo.processInfo.environment.filter { $0.key == "XDG_STATE_HOME" }
        ]
        try FileHandle.standardOutput.write(contentsOf: PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0))
        return
    }
    let fd = open(store.dir.appendingPathComponent("backup.lock").path, O_RDWR | O_CREAT | O_NOFOLLOW_ANY, 0o600)
    try check(fd >= 0, .unsafePath)
    defer { close(fd) }
    try check(flock(fd, LOCK_EX | LOCK_NB) == 0, .busy)
    var health = (try? decoder.decode(Health.self, from: read(info.status))) ?? Health()
    var remote = binding.remote
    if let setRemote {
        remote = try validateRemote(setRemote == "off" ? nil : setRemote, dir: store.dir, vault: root)
        let updated = Binding(id: binding.id, root: binding.root, receipts: binding.receipts, remote: remote)
        try encoder.encode(updated).write(to: store.config, options: .atomic)
        health.pushed_at = 0
    }
    do {
        // Drop the old signal before reading files. New sessions can signal again.
        if unlink(info.signal.path) != 0 && errno != ENOENT { throw Failure.unsafePath }
        let (commit, manifest, changed) = try store.snapshot(info)
        health.files = manifest.files.count
        health.skipped = manifest.skipped
        health.verified_at = now()
        health.state = "local_only"
        if let remote {
            do {
                // Disconnected local volumes and unavailable GitHub access
                // must never prevent a new verified local snapshot.
                try check(try validateRemote(remote, dir: store.dir, vault: root) == remote, .unsafePath)
                try store.push(remote, revision: commit)
            } catch { throw Failure.pending }
            health.state = "pushed"
            health.pushed_at = now()
        }
        try encoder.encode(health).write(to: info.status, options: .atomic)
        print("\(health.state) \(changed ? "created" : "unchanged") \(commit) files=\(health.files) skipped=\(health.skipped)")
    } catch {
        switch error {
        case Failure.pending: health.state = "pending"
        case Failure.blocked: health.state = "blocked"
        default: health.state = "failed"
        }
        try encoder.encode(health).write(to: info.status, options: .atomic)
        throw error
    }
}

// Never replace a destination, merge old approvals into an existing queue,
// or import the source machine's lock, credentials or backup configuration.
func restore(_ store: Store, _ manifest: Manifest, into destination: URL, file: URL) throws {
    try separate(destination, store.dir)
    try separate(destination, file)
    try fresh(destination)
    var created = [destination]
    do {
        let info = try inspect(destination.path)
        for label in ["activity", "history"] {
            let dir = info.dirs[label]!
            try separate(destination, dir)
            try separate(store.dir, dir)
            try ensureDirectory(dir.deletingLastPathComponent())
            try fresh(dir)
            created.append(dir)
        }
        try store.verify(manifest, into: info)
        let result = try inspect(destination.path)
        try check(result.receipts == info.receipts && result.verified == manifest.verified &&
                  result.skipped == manifest.skipped, .damaged)
        let health = Health(state: "restored", verified_at: now(), files: manifest.files.count, skipped: result.skipped)
        try encoder.encode(health).write(to: info.status, options: .withoutOverwriting)
        print("restored files=\(manifest.files.count) verified_memories=\(result.verified.count) skipped=\(result.skipped)")
    } catch {
        for dir in created.reversed() { try? fm.removeItem(at: dir) }
        throw error
    }
}

let usage = """
BloodVaultBackup init VAULT STORE KEY [git@github.com:OWNER/PRIVATE.git | /absolute/remote.git]
BloodVaultBackup run STORE KEY
BloodVaultBackup remote STORE KEY git@github.com:OWNER/PRIVATE.git|/absolute/remote.git|off
BloodVaultBackup schedule STORE KEY
BloodVaultBackup verify STORE KEY [FULL_COMMIT]
BloodVaultBackup restore STORE KEY NEW_FOLDER [FULL_COMMIT]
BloodVaultBackup resume CLONED_STORE KEY RESTORED_FOLDER
"""
func main(_ a: [String]) throws {
    umask(0o077)
    if a == ["--help"] { print(usage); return }
    guard let cmd = a.first, let sizes = ["init": [4,5], "run": [3], "remote": [4], "schedule": [3],
                                          "restore": [4,5], "resume": [4], "verify": [3,4]][cmd],
          sizes.contains(a.count) else { throw Failure.invalid }
    let dir = try path(a[cmd == "init" ? 2 : 1]), file = try path(a[cmd == "init" ? 3 : 2])
    try separate(dir, file)
    if cmd == "init" {
        let store = try initialize(path(a[1]), dir, file, remote: a.count == 5 ? a[4] : nil)
        try run(store, file: file, schedule: false)
        return
    }
    let key = try decoder.decode(Recovery.self, from: read(file, key: true))
    try check(key.secret.count == 32 && UUID(uuidString: key.id) != nil)
    let store = Store(dir: dir, key: key)
    if cmd == "resume" { try resume(store, root: path(a[3]), file: file) }
    if cmd == "verify" || cmd == "restore" {
        let revision = try a.count == sizes.last ? oid(a.last!) : store.head()
        guard let revision else { throw Failure.damaged }
        let manifest = try store.load(revision)
        if cmd == "restore" { try restore(store, manifest, into: path(a[3]), file: file) }
        else {
            try store.verify(manifest)
            print("verified \(revision) files=\(manifest.files.count) skipped=\(manifest.skipped)")
        }
    } else { try run(store, file: file, schedule: cmd == "schedule", setRemote: cmd == "remote" ? a[3] : nil) }
}
do { try main(Array(CommandLine.arguments.dropFirst())) }
catch {
    let message: String
    switch error {
    case Failure.invalid: message = usage
    case Failure.pending: message = "Local snapshot verified. Push pending. Check remote privacy and access, then retry run."
    case Failure.blocked: message = "Possible credential in notes or history. No snapshot published."
    case Failure.changed: message = "Vault identity or files changed. Check the source and retry."
    case Failure.busy: message = "Backup already running."
    case Failure.unsafePath: message = "Unsafe, occupied or inaccessible path, insecure key permissions or oversized file."
    default: message = "Backup failed. Check the recovery key, repository integrity, paths and available disk space."
    }
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}
