# Release notes — gnome-next-meeting

## v0.4.2

- **Security maintenance: FreeBSD package now built against FreeBSD 15.2.**
  No functional change and no source change: the program, its CLI and the
  Debian/Ubuntu packages are identical to 0.4.1. The FreeBSD `.pkg` is now
  cross-compiled against the 15.2-RELEASE base system instead of 15.1, so it
  links the current base libraries (libc and friends) rather than ones from a
  superseded release.

Details:

- `.woodpecker/release.yaml`: the `base.txz` URL for the FreeBSD sysroot
  moves from 15.1-RELEASE to 15.2-RELEASE; `scripts/check-target-freshness.sh`
  `FREEBSD_RELEASE_PINNED` follows (it reports the pin current again).
- The sysroot member list was re-verified against the 15.2 `base.txz`: every
  listed file extracts, no symlink dangles, and the sonames are unchanged
  (`libc.so.7`, `libm.so.5`, `libutil.so.10`, `librt.so.1`, `libthr.so.3`,
  `libgcc_s.so.1`). The clang `--target` stays `x86_64-unknown-freebsd15`
  (the major ABI), and `fetch-freebsd-deps.py` already follows the
  `FreeBSD:15:amd64/latest` package repository, so neither needed a change.
- This is the same bump for every FreeBSD build, but only this program is
  packaged for FreeBSD today (`opencode-podman-status` is Linux-only).
- The FreeBSD CI step cannot be exercised outside CI; the first tagged release
  after this is its real test (the step is `failure: ignore`, so a break never
  blocks the Linux packages).

## v0.4.1

- **Fix: a meeting ending exactly when another starts now always sorts
  above the starting one.** Previously, which of the two lines came first
  depended on the meetings' internal identity hashes - effectively random
  from a user's point of view - because the sort order checked that hash
  before the event's kind. `nm_event_compare()` now checks the event kind
  (end vs. start) right after the timestamp, before the identity hash, so an
  end landing on the same second as a different meeting's start is always
  shown first. Two coinciding events of the *same* kind (e.g. two meetings
  both ending, or both starting, at once) are unaffected and still fall
  back to the identity hash to decide their order.

## v0.4.0

- **New: colour buttons with DAK's tmux-style tags.** DAK (>= 0.13, `markup`
  left at its default `"tmux"`) understands tags like `#[fg=red,bold]` in
  button text. `--fmt KEYS=TAGS` wraps this program's own countdown lines in
  such tags:
  - `KEYS` is one or more comma-separated keys: `start`/`end` for a
    not-yet-started/in-progress line normally, `soon`/`ending` for the same
    two line kinds once the remaining time drops under a threshold
    (`--soon MINUTES`/`--ending MINUTES`, each defaulting to 10 and rejected
    below 1), and `none` for the `----` no-meetings marker.
  - `--fmt` is repeatable and takes a comma-separated key list before the
    `=`; a later use of the same key overrides an earlier one. `TAGS` must be
    made only of `#[...]` tags - no bare text, no newlines - rejected at
    startup otherwise (a bad command line, same as any other), and before
    connecting to the calendar backend at all.
  - With no `--fmt` given, output is byte-for-byte the old plain text. With
    any `--fmt` key set, every countdown line - including `----` - gets a
    leading tag: the one configured for that line's own key, or `#[default]`
    for a key left unset. Keys never fall back to a related one: leaving
    `soon` unset does **not** borrow `start`'s tag (and likewise `ending`
    from `end`), so a line whose exact key was never given always renders
    `#[default]` regardless of what any other key was set to.
  - `--before`/`--after` text is never tagged; only the countdown lines
    `nm_format()` renders get one.
  - See [Colouring buttons](README.markdown#colouring-buttons).

## v0.3.3

- The FreeBSD `.pkg` declared far more runtime dependencies than
  `gnome-next-meeting` actually needs: installing it with `pkg install`
  transitively pulled in the entire WebKitGTK browser engine (an embedded
  web view used only by `evolution-data-server`'s optional OAuth2
  account-sign-in feature) plus GTK4, OpenLDAP, `libgweather`, and a few
  smaller unused pieces - none of which `gnome-next-meeting` links against or
  needs at runtime, since it only calls `libecal-2.0`'s calendar API and has
  no GUI at all. The FreeBSD package's declared dependencies are now trimmed
  to what the binary actually links against; the binary itself is unchanged.
  This also makes the FreeBSD leg of the release pipeline noticeably faster,
  since it no longer downloads and unpacks that unnecessary closure.
- Low-level: `scripts/fetch-freebsd-deps.py` gained a repeatable
  `--exclude NAME` flag to prune a named package (and anything only
  reachable through it) from a `--root`'s dependency closure before
  downloading; `release.yaml`'s `evolution-data-server` closure now excludes
  `webkit2-gtk_60`, `gtk4`, `db5`, `libcanberra-gtk3`, `libcanberra`,
  `openldap26-client`, `libgweather4`, and `geocode-glib2`. See NOTES.md for
  how this list was derived from `databases/evolution-data-server`'s
  `OPTIONS_DEFAULT` and how to re-derive it if that changes upstream.

## v0.3.2

- Low-level: the `.deb` installed the binary under `/usr/local/bin` instead of
  `/usr/bin`. `/usr/local` is reserved for the local admin by Debian policy and
  is never owned by any other package, so `dak-nuggets` ended up the sole
  claimant of that directory; removing the package then tried to `rmdir
  /usr/local`, which failed loudly ("Device or resource busy - directory may
  be a mount point?") whenever `/usr/local` happened to be a separate mount -
  a legitimate, policy-sanctioned setup (e.g. a shared/NFS `/usr/local`).
  `ci-deb.sh` now passes `--prefix=/usr` to Meson, matching Debian convention;
  the FreeBSD `.pkg` already correctly used `/usr/local` (FreeBSD's own
  standard prefix for packaged software) and is unaffected.

## v0.3.1

- The package synopsis and description now describe what the program actually
  does. Both the `.deb` and the FreeBSD `.pkg` still advertised the 0.2
  behaviour ("Prints HH:MM until the next calendar event of the day"), which
  has been wrong since 0.3.0 introduced a countdown per meeting and the
  countdown to the end of the meeting in progress.
- Low-level: the synopsis/description moved out of `ci-deb.sh` and
  `ci-freebsd.sh` into a single `package-metadata.sh` that both source, so the
  two packaging formats can no longer drift apart. It also carries a
  `PKG_METADATA_REVIEWED_FOR` marker; the new
  `scripts/check-package-metadata.sh` fails the build when a program's
  `major.minor` moves past the version its description was last reviewed
  against, and also checks Debian synopsis hygiene. It runs from both target
  orchestrators and from the new root `make check-metadata`.

## v0.3.0

- The output is no longer a single countdown to the next meeting: every
  remaining meeting of the day now gets its own six-character line, soonest
  first. A leading space means "time until this meeting starts"; a leading
  `-` means "time until the meeting you are in right now ends", which the
  program previously could not report at all.
- Overlapping ("clashing") meetings are handled: each keeps its own line, so a
  meeting starting before the current one ends is plainly visible.
- The same meeting subscribed in more than one calendar is now shown once
  instead of twice, so duplicates no longer use up the few lines available.
- A meeting under way keeps counting down to its end even when that end falls
  after midnight, so the hours field can exceed 24 (for example `-27:15`).
- New `--lines N` (`-l`) option caps how many countdown lines are printed,
  defaulting to 3 — exactly what a DAK button LCD displays. `N` below 1 is
  rejected.
- `--help` now shows the program version.
- `--before` / `--after` still work and now wrap the whole block of countdowns
  once, rather than each line, and still apply to the `----` marker.
- Countdowns falling at the same second keep a stable order between runs.
- Low-level: `NextMeeting` became a collection of `NmEvent {kind, when, key}`
  records in a `GArray` instead of a single start time; `nm_consider()` takes
  the instance's end time and identity hash as well; new `nm_clear()`,
  `nm_key()`, `nm_sort()` (which also collapses exact duplicates, before the
  line limit is applied) and `nm_help_summary()`; `nm_format()` /
  `nm_decorate()` take a line limit. `main.c` stops discarding
  `instance_end`, derives the identity hash from UID + RECURRENCE-ID (or the
  instance start) + SUMMARY via a locally implemented 32-bit FNV-1a, and moves
  the EDS query's lower bound from `now` back to midnight so meetings already
  under way are returned. The version reaches `--help` via `-DGNM_VERSION`,
  injected from `meson.project_version()`.
- Low-level: new `make coverage` target (root and program level) reporting
  `gcovr` line/branch coverage of the unit-tested logic layer; `gcovr` is an
  optional dev dependency and nothing in CI or packaging depends on it. The
  unit suite grew from 16 to 39 cases and `next_meeting.c` is at 100% line
  coverage, with every branch of this program's own logic exercised.
- Low-level: the EDS path was additionally verified by hand against real
  `VEVENT`s (in-progress, clashing, all-day, finished, overnight, begun
  yesterday, begun three days ago, recurring, a moved occurrence, and one with
  no DTEND) — confirming that `e_cal_client_generate_instances_sync()` returns
  instances overlapping the window with their true start unclipped (so the
  lower bound can stay at midnight), and that EDS stamps a distinct
  RECURRENCE-ID on every expanded occurrence, which is what keeps sibling
  occurrences from being de-duplicated. See `NOTES.md` for the headless
  seeding and probing recipes.

## v0.2.0

- New `--before` / `--after` options (short `-b` / `-a`) wrap the countdown
  output with arbitrary text, and `\n`, `\t` and `\\` in that text are
  expanded, so newlines can be added around the time. The decoration also
  applies to the `----` no-meeting marker.
- `--help` now prints a usage summary of the available options.
- Low-level: option parsing uses GLib's `GOptionContext`; the escape
  expansion and decoration logic lives in the testable `next_meeting.c`
  (`nm_expand_escapes()`, `nm_decorate()`) and is covered by new unit tests.

## v0.1.0

- Initial version: prints the time remaining until the next calendar event
  of the day (`HH:MM`, or `----` when none remain) by reading the enabled
  calendars from Evolution Data Server.
- Fixed a build error against current EDS (`e_cal_client_connect_sync`
  returns `EClient *`, not `ECalClient *`; needs an `E_CAL_CLIENT()` cast)
  and removed an unused variable, so the program now compiles cleanly with
  Meson and runs successfully against a live EDS session.
- All-day events are now ignored when computing the next meeting: a `HH:MM`
  countdown doesn't apply to them, and their DATE-only value has no reliable
  timezone to convert from.
