# Release notes — opencode-podman-status

## v0.4.1

- **Security maintenance: dependency updates, no functional change.** The
  locked `serde` family and `serde_json` are updated to current releases.
  The previously locked `serde`, `serde_core` and `serde_derive` 1.0.229 had
  been yanked from crates.io, and the locked `serde_json` 1.0.151 was
  affected by three published advisories (RUSTSEC-2026-0649, -0650 and
  -0659). None of them is reachable from this program in a meaningful way
  (see Details), but the lockfile should not pin yanked or advisory-affected
  releases.

Details:

- `Cargo.lock` only: `serde`, `serde_core`, `serde_derive` 1.0.229 -> 1.0.230
  and `serde_json` 1.0.151 -> 1.0.158. No other crate moved, and
  `Cargo.toml`'s dependency requirements (`serde = "1"`, `serde_json = "1"`,
  `libc = "0.2"`) are unchanged.
- RUSTSEC-2026-0649 (`RawValue` deserialized from a `Map` skips validation)
  and RUSTSEC-2026-0659 (`bool` map key can yield a non-UTF-8 error message)
  need `RawValue` / `bool`-keyed maps, which this program never uses.
- RUSTSEC-2026-0650 (stack overflow parsing a `Value` from crafted input,
  bypassing the nesting limit) applies in principle to the `serde_json::Value`
  parse of `podman ps` output in `src/discover.rs`; that input is local, so
  the practical risk was low.
- Checked with the crates.io per-version API (yanked flag) and OSV's
  `crates.io` ecosystem query for every locked crate; after the update none
  is yanked and none has an advisory.
- The status plugin's reported `VERSION` follows `Cargo.toml` (now 0.4.1).
- `cargo test`: 224 passed. `cargo clippy --all-targets`: no warnings.

## v0.4.0

- **New: optional window-title plugin.** A second plugin, independent of the
  status plugin, puts the container's hostname into the opencode TUI's
  terminal/tmux window title: `OpenCode (<hostname>)` on the home screen and
  `OpenCode (<hostname>) | <session title>` inside a session. Enable it by
  listing its path in `tui.json`; the status plugin still goes in
  `opencode.json`, and either can be enabled without the other. `<hostname>`
  is `HOSTNAME` from the environment when set, otherwise the system hostname,
  so `--hostname <name>` (or `-e HOSTNAME=<name>`) gives a friendly one.
  TUI-only: it does nothing under `opencode serve`, `web` or the desktop app.
- **New: `--title <slot|name>`.** Prints the string the window-title plugin puts
  on a container's window (`OpenCode (<hostname>)`) and nothing else, with no
  trailing newline, so a desktop shortcut can raise that window. The README's
  [Bringing a window into focus](README.markdown#bringing-a-window-into-focus)
  gives a one-line `gdbus` call for GNOME Shell (with the "Activate Window By
  Title" extension) and a one-line `kdotool` call for KDE Plasma.

Details:

- The plugin is `plugin/opencode-window-title.js`, installed next to the status
  plugin at `/usr/share/opencode-podman-status/opencode-window-title.js` by the
  `.deb`, and under `$PREFIX/share/opencode-podman-status/` by `make install`.
- opencode sets the window title itself (`OpenCode`, or `OC | <session title>`
  in a session) and has no config key for a custom one, so the plugin re-applies
  its own through the TUI plugin API's `renderer.setTerminalTitle`. It polls
  `route.current`/`state.session` once a second and unconditionally reasserts
  its title on every tick, rather than only when something looked different:
  core's own title effect always runs once on mount, which can land after the
  plugin's first write and clobber it even with no further route or session
  change to detect. The session title is truncated the way core truncates it
  (> 40 characters becomes the first 37 plus `…`). Turning off the command
  palette's "terminal title" toggle clears the title, as core would. See
  `NOTES.md` §6e.
- The status plugin is unchanged apart from its reported `VERSION`, which
  follows `Cargo.toml` (now 0.4.0). Its routes, auth and tracked state are
  untouched, and the two plugins load from different config files.
- `--title` reuses `--instance`'s slot/name matching (slot number, full name, or
  shortened name), then runs one `podman inspect --format '{{json
  .Config.Hostname}} {{json .Config.Env}}'` and applies the plugin's own
  precedence: `HOSTNAME` from the container's environment, trimmed and only when
  non-empty, otherwise its system hostname. It never probes the container. A
  slot or name that does not exist, or podman stuck behind a container lock,
  prints nothing and exits 0 (leaving an unused button blank); any other podman
  failure is still an error.

## v0.3.0

- **New: colour buttons with DAK's tmux-style tags.** DAK (>= 0.13, `markup`
  left at its default `"tmux"`) understands tags like `#[fg=red,bold]` in
  button text. Two new options wrap this program's own lines in such tags:
  - `--fmt KEYS=TAGS` colours the aggregate summary. Keys are `run0`/`wait0`/
    `done0` (that line at a zero count), `run1`/`wait1`/`done1` (non-zero, 1-9)
    and `unknown` (the three dashed lines shown while podman itself did not
    answer in time - see the busy-podman behaviour below - falling back to
    that line's own zero format, then to plain `#[default]`, when `unknown`
    is not set).
  - `--details-fmt KEYS=TAGS` colours only the state line of an `--instance`
    button: keys `run`/`wait`/`done`/`error`/`unknown` (the last for `----`).
    The name and time lines stay plain (`#[default]`) once any
    `--details-fmt` key is set, so only the word that changes gets coloured.
  - Both options are repeatable, take a comma-separated key list before the
    `=`, and a later use of the same key overrides an earlier one. `TAGS` must
    be made only of `#[...]` tags - no bare text, no newlines - which is
    rejected at startup otherwise (a bad command line, same as any other).
  - With neither option given, output is byte-for-byte the old plain text;
    with one given, every line it covers gets a leading tag (a configured
    one, or `#[default]`), so a colour from one refresh can never leak into
    the next line or the next run.
  - See [Colouring buttons](README.markdown#colouring-buttons).

## v0.2.2

- **Fixed: buttons showed "Error" while a container was being terminated.**
  While a container is being removed (including a `--rm` container that has
  just stopped), podman stops answering until its storage is deleted, which
  can take 15 s or more. The helper waited for podman with no time limit, so
  DAK killed it after 5 s and drew "Error". Now every run finishes within 4 s.
  While podman is stuck, the summary button shows `run: -` / `wait:-` /
  `done:-` and a `--instance` button shows `------` / `????` / `--:--`, both
  without an error. Real state comes back as soon as podman answers again.
  If podman is missing or fails outright, that is still reported as an error.
- **Fixed: a container disappearing at the wrong moment failed the whole run.**
  A container removed between the helper's two podman calls made the second
  call fail, and with it every button. The helper now usually makes only one
  podman call, and if the second call is needed, it drops just the container
  that vanished.

Details:

- Each podman call runs in its own process group with a deadline. At the
  deadline the whole group is killed and reaped. The helper does not wait for
  pipe EOF past the deadline, and an exited podman gets 200 ms to flush.
- One 4 s budget covers the whole run. Discovery must finish 1 s before the end
  (so podman gets up to 3 s), and each container's probe deadline is
  `min(--timeout, time left)`. The parallel probe collector stops waiting at
  the run deadline and reports any probe still running as failed.
- A podman timeout (`DiscoverError::TimedOut`) gives placeholders with exit 0
  and the reason on stderr. Any other podman failure (`Failed`) is still an
  error, and `--list` reports both kinds as errors.
- PIDs are taken from `podman ps --format json`'s `Pid` field. `podman inspect`
  runs only for containers listed without one, and its output is used even when
  it exits non-zero.
- The status plugin is unchanged apart from its reported `VERSION`, which
  follows Cargo.toml.
- Reproduced and verified on rootless podman 5.4.2; measurements are in
  `NOTES.md` §6c.
- `main.rs` and `discover.rs` are now fully `rustfmt`-formatted. That accounts
  for some formatting-only changes in the diff.

## v0.2.1

- **Fixed: the status plugin could add ~15-20 s to opencode's own startup.**
  Enabling the plugin sometimes made opencode itself slow to start, with no
  visible cause. The plugin's startup logged its own "serving on ..." message
  by calling back into opencode's own HTTP API, and waited for that call to
  finish before letting opencode continue starting up - but opencode's API is
  not necessarily reachable yet that early in its own startup, and opencode
  waits for every plugin to finish before continuing. The plugin no longer
  waits for that log call (or the two failure ones - invalid port, bind
  failure) to complete; opencode's startup is no longer able to depend on it
  either way. No other behaviour changes: same routes, same auth, same
  tracked state.

## v0.2.0

- **New: read-only status plugin.** Enable
  `/usr/share/opencode-podman-status/opencode-podman-status.js` in
  `opencode.json` and run opencode **without `--port`**. `--port` exposes
  opencode's full remote-control API, through which anything that can reach it
  can answer permission prompts and run commands with no human check. That
  includes the agent itself, from inside its own container. The plugin serves
  only state and timestamps and can change nothing. The README's Security
  section explains this in full.
- **New: `Error` state** (plugin only). A turn that failed is shown as `Error`
  on `--instance` and `error` in `--list`, and is counted on the `wait:` line
  of the summary. A user abort is not an error.
- **New: password support** for opencode started with
  `OPENCODE_SERVER_PASSWORD`, via `--password-file` (recommended) or
  `--password`, plus `--username`. One password is used for all containers.
- **New:** `--source auto|plugin|api` and `--plugin-port`. `--list` shows which
  server answered (`via=`).
- **Security hardening:** the helper no longer runs any of its own logic inside
  containers. `--timeout` is now a hard budget for everything one container
  costs. Responses and request counts are capped. Server-supplied IDs are
  validated before they are used in requests, and control characters are never
  printed.
- **Fixed:** probing a freshly started opencode could time out, because it
  keeps the connection open after a complete response.

### Implementation detail

- **Namespace transport rewritten** (`src/ns_socket.rs` replaces
  `src/nsenter.rs`).
  - Before: a forked child re-executed the program with `__probe` inside the
    container's user and network namespaces, and reported back JSON. So the
    whole HTTP and JSON stack ran with the container's user-namespace
    credentials; it inherited DAK's environment and working directory; it
    broke when a package upgrade replaced `/proc/self/exe`; and the parent
    waited on it with no bound.
  - Now the child makes only raw async-signal-safe syscalls, in order:
    `PR_SET_DUMPABLE=0`, `setns(user)`, `setns(net)`, 12 × `socket()`, then one
    `sendmsg` carrying the descriptors via `SCM_RIGHTS` plus a `[stage, errno]`
    report, then `_exit`. Buffers are prepared before `fork`. The parent owns
    received descriptors immediately, kills the child on the deadline, and
    always reaps it.
  - A socket stays in the namespace it was created in, so the parent connects
    it (non-blocking, against the deadline) to the container's loopback, and
    does all HTTP itself without ever changing namespace.
  - `__probe` is now an unknown argument.
- **Port discovery** by socket ownership now runs from the host, reading
  `/proc/<container-pid>/net/tcp{,6}`. It was re-validated as an unprivileged
  UID.
- **HTTP client**, `http::Client`, generic over a `Connect` trait:
  - one absolute deadline, re-applied before every read and write, so a server
    that drips bytes can't outlast it;
  - a 1 MiB per-response cap (was 8 MiB, silently truncated) and a 4 MiB byte
    budget per container;
  - request paths must be printable ASCII with no spaces;
  - session IDs must match `[A-Za-z0-9_]{1,64}` before they go into a path, so
    a crafted `/session/status` can't inject CRLF or steer requests to other
    routes.
- **Content-Length framing.** Cold opencode 1.18.32 sends a complete
  `Content-Length` response and then ignores `Connection: close`. The old
  "read to EOF" therefore hung until the timeout; this is very likely what the
  earlier "1500 ms is too short" observation actually was. Malformed,
  conflicting or over-cap lengths are errors.
- **Passwords** (`src/auth.rs`):
  - HTTP Basic, with hand-rolled RFC 4648 base64;
  - validation: no empty password, no `:` in the username, no control
    characters;
  - a warning for group- or other-readable files, a 4 KiB limit, and exactly
    one trailing newline stripped;
  - redacted from every `Debug` impl;
  - HTTP 401 has an explanatory message.
- **Plugin** (`plugin/opencode-podman-status.js`):
  - `Bun.serve` on `127.0.0.1` only, port `OPENCODE_STATUS_PORT` (default
    4097);
  - GET-only, four routes, with opencode's shapes reduced to type and
    `since_ms`;
  - Basic auth mirroring `OPENCODE_SERVER_PASSWORD`, compared in constant time
    and checked before routing;
  - state is built from bus events, as measured on 1.18.32. `since_ms` is set
    only on a real change. An error persists through the idle that follows it.
    `MessageAbortedError` is ignored. Pending prompts are dropped when their
    session goes idle, because opencode's own `/permission` keeps aborted
    prompts forever;
  - memory is bounded, state is shared per process through `globalThis`, and
    there is exactly one export (opencode rejects non-function exports);
  - installed at `/usr/share/opencode-podman-status/` by the `.deb` and under
    `$PREFIX/share/...` by `make install`;
  - `make test` runs `bun test` when Bun is present.
- **Verification:**
  - tested end to end against real opencode 1.18.32 inside `unshare -Urn`,
    both the TUI without `--port` and `serve --port` with a password, including
    permission, question, error, slow-turn and abort sequences;
  - 170 Rust tests and 24 plugin tests pass;
  - `tests/namespace-entry.sh` passes both as root and as an unprivileged UID.

## v0.1.1

- Low-level: the `.deb` installed the binary under `/usr/local/bin` instead of
  `/usr/bin`. `/usr/local` is reserved for the local admin by Debian policy and
  is never owned by any other package, so `dak-nuggets` ended up the sole
  claimant of that directory; removing the package then tried to `rmdir
  /usr/local`, which failed loudly ("Device or resource busy - directory may
  be a mount point?") whenever `/usr/local` happened to be a separate mount -
  a legitimate, policy-sanctioned setup (e.g. a shared/NFS `/usr/local`).
  `ci-deb.sh` now stages the binary at `usr/bin/opencode-podman-status`,
  matching Debian convention. This program has no FreeBSD packaging (Linux
  only), so there is no `.pkg` counterpart affected.

## v0.1.0

First release.

Reports what each opencode instance running in a rootless podman container on this
machine is doing. With no arguments it prints three six-character lines sized for a
DAK button — `run: 3`, `wait:1`, `done:5` — counting instances that are working,
that are waiting for an answer from you, and that are idle. `--instance` gives one
container's name, state and how long it has been in that state; `--list` prints a
diagnostic table.

Each container needs `opencode --port 4096` (the same port everywhere is correct).
Nothing else: no published ports, no bind mounts, no labels, no plugins, no
password.

Linux only, and deliberately so — it works by entering a rootless podman
container's namespaces, and rootless podman does not exist on FreeBSD.

### Implementation detail

- **Transport.** opencode's TUI listens on the container's `127.0.0.1`, which is
  unreachable from the host: loopback is per network namespace and rootless podman
  gives the host no route to container addresses. So for each container the program
  forks, moves the child into the container's user and network namespaces with
  `setns(2)`, and re-executes itself there. This needs no privileges beyond being
  the user who started the containers, because that user owns the container's user
  namespace and therefore holds `CAP_SYS_ADMIN` in it — the same mechanism
  `podman unshare` uses. The user namespace must be joined before the network
  namespace; the reverse fails `EPERM`.
- **`--port` is mandatory in the container, and config cannot replace it.** A plain
  `opencode` opens no socket at all and talks to its own server in-process via a
  `fetch` shim. The TUI resolves its network options without consulting the config,
  so the `server` block is inert for it — documented behaviour, since the schema
  scopes that block to `serve` and `web`.
- **Namespace identity is read, not inferred.** `/proc/<pid>/ns/{user,net}` is
  authoritative; nothing reasons about podman's network topology.
- **opencode's port is found by socket ownership, never by trying ports.** Inside
  the container the probe finds the processes named `opencode`, collects the socket
  inodes they hold from `/proc/<pid>/fd`, and keeps only listeners in the container's
  `/proc/net/tcp` with a matching inode. Other servers sharing the container are
  never contacted. A pre-release build sent a health check to every listening port
  instead, so neighbouring servers logged errors about requests they never asked
  for - found in first real use, and covered now by a regression test with a decoy
  server. It also lets the probe say precisely *why* a container is unreachable:
  opencode not running, or running without `--port`.
- **Three GETs per container** — `/session/status`, `/question`, `/permission`.
  `/session/status` omits idle sessions (verified with idle sessions present), so an
  empty map means nothing is working. Subagents are deliberately not filtered out:
  if a subagent is working the container is working.
- **Durations come from opencode's IDs.** IDs embed the low 48 bits of
  `unix_millis * 4096 + counter`, in one of two variants — ascending, or
  complemented so IDs sort newest-first. `ses_` is descending while `msg_` is
  ascending, so the variant is looked up per prefix rather than guessed; an early
  attempt to guess it by plausibility was wrong near the ~795-day wrap boundary and
  was caught by unit tests. Unknown prefixes yield no timestamp rather than a
  fabricated one.
- **Errors are not representable.** `session.error` is an event, not a status, so a
  polling design cannot see it — hence three buckets, not four.
- **No HTTP dependency.** Every request is a loopback GET with `Connection: close`,
  so the body is everything until EOF: no chunked encoding or `Content-Length`
  handling. `serde_json` is kept, because that is where a hand-rolled bug would
  hide. Dependencies are `serde`, `serde_json` and `libc`.
- **Default timeout 2500 ms.** Warm requests measure 1.5–5 ms and a cold first
  `/session/status` about 360 ms, but an earlier 1500 ms default was observed to
  time out when probing the instant `/global/health` began answering. Probes run in
  parallel, so this bounds the whole run rather than each container.
- **Slots are creation order, oldest first, with container ID as a tiebreaker** so
  same-second creations cannot swap between runs. Podman labels were considered and
  rejected: they are immutable after container creation, so the program could not
  assign them itself.
- **Security.** The port is an unauthenticated full-control API, so the program
  relies on `--port` binding `127.0.0.1` only and on loopback being per namespace.
  A password was rejected deliberately: opencode reads it only from the environment,
  and everything it spawns inherits that environment, so it would be readable by
  the in-container code it would defend against.
- 113 unit tests, plus an opt-in `tests/namespace-entry.sh` covering namespace entry
  against a fake opencode in a nested user namespace, next to a decoy server that
  must receive no requests. That one is kept out of
  `make test` because creating a nested user namespace is commonly forbidden in CI.
