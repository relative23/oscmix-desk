# Contributing

## Development setup

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt   # includes the desktop app's toolkit
make check PYTHON=.venv/bin/python
```

The runtime uses only the Python standard library (3.12 or newer). `make check`
also needs `shellcheck` from your distribution (`apt install shellcheck`,
`dnf install ShellCheck`). The test suite needs no audio hardware; tests that need a device or a desktop session
skip or run in their own qualification scripts.

## License of a contribution

oscmix-desk is under the GNU General Public License, version 3 or later
([COPYRIGHT](COPYRIGHT)), and a contribution is taken under the same license. A
change to oscmix in [`patches/`](patches/README.md) is taken under ISC, the
license of oscmix, so that oscmix can take it too.

## The desktop app's toolkit

The app is tested with the Slint that `requirements-app.txt` names, and a package
carries that Slint's published wheels as `packaging/slint-wheels.json` pins them,
with the notices in `packaging/slint-notices.txt`. When the version changes, pin
the new wheels and the source archive and write the notices again:

```sh
python3 scripts/slint-notices.py --inputs build/slint --list   # each input and its address
python3 scripts/slint-notices.py --inputs build/slint          # writes the two files in packaging/
```

The first command lists the files the second reads, each by its place in the
folder and with the address it comes from: fetch them there (the crates are
listed once the wheels are in the folder). The second takes a file only with the
hash that is known for it and fetches nothing. Then read the diff of the notices.
A text under `texts` in the pins belongs to one commit of its source, and
`built_in` names the code inside Slint's binary that Slint's list of components
does not name: both are checked by hand for a new version.

## Checks

| Command | What it runs |
| --- | --- |
| `make check` | ruff, shellcheck, `mypy --strict`, vulture and the test suite |
| `make test-core` | the suite without the window tests, as CI's test matrix runs it; a window refuses to start |
| `make test-window SHARD=k` | the window tests of shard k of `WINDOW_SHARDS` (8), as CI's window job runs them |
| `make coverage` | the suite without the window tests, with branch coverage; fails below `fail_under` in `pyproject.toml` |
| `make flake REPEAT=5` | the suite without the window tests, repeatedly, for timing-dependent failures |
| `make soak SOAK_CYCLES=200` | repeated start/apply/stop cycles |
| `make mutation` | the suite in a forked child, then mutmut and `scripts/mutation-policy.py` |
| `make mutation-shard SHARD=k` | shard k of `SHARDS` (5) of the same run, recorded for the join, as nightly CI runs it |
| `make mutation-join` | joins the recorded shards into `mutants/`, refusing a gap, an overlap, another commit or another mutmut |
| `make mutation-merge` | `mutation-join`, then the same policy |

Use a full Git checkout for the test suite and mutation shards. The
contributor check reads the entire Git log, and upgrade tests install
earlier commits. In a shallow clone, run `git fetch --unshallow` first.

### Mutation tests

Nightly and manually started CI runs split the work across ten jobs.
Each has up to 180 minutes, including the clean tests before and after
the fork. The score requires complete results from all ten jobs.

The mutation targets need the tools pinned in `requirements-mutation.txt`
(`.venv/bin/pip install -r requirements-mutation.txt`) and refuse other
versions before they start. Remove `mutants/` before a mutation run that
should count as a fresh measurement; the score floor is in
`quality/mutation-baseline.json`.

### Writing tests

A test that starts the desktop app's window skips with `app_window.REASON`
where Slint is missing, which makes it a window test (`tests/suite_parts.py`);
CI runs those in eight shards cut by file from the seconds in
`tests/data/window-seconds.json`, so a new file of window tests needs its
measured seconds there (a test says which file lacks them).

A test that replaces a function of this project uses `signed(real, value)` (or
`body=` for a value made on each call) from `tests/support.py`, which takes
exactly the real function's arguments; `tests/test_doubles_signed.py` refuses a
`lambda *args` in its place. Source files stay within 500 lines
(`tests/test_file_size.py`), and ruff refuses a function under `src/` with more
than ten ways through it (`C901`).

### Distribution builds

Distribution builds run in Docker from a clean commit, as in CI:

```sh
python3 scripts/qualify-distribution.py --target alpine322 --output build/alpine-source
python3 scripts/qualify-distribution.py --target ubuntu2404 --native --development \
  --output build/ubuntu-packages
```

The openSUSE Leap 16 images fetch build dependencies from
`download.opensuse.org` over HTTPS. If that download fails or runs for
six minutes, the build tries `cdn.opensuse.org` with a fresh cache.
Zypper checks both repository and package signatures. Only downloads
are retried. The RPM installation runs once from the completed cache.

A `--native` run builds the service's package and the desktop app's package, for
which it fetches the pinned Slint wheel while the image is built, and the
packages of an earlier release (`--previous-tag`) with its GTK companion. In the
container it installs, upgrades and removes them. It upgrades the earlier
release with its companion to service and app, which must take the companion
away and must leave everything as it was while a mixer still runs, and it has
the service's package refuse a change of both while a service runs, after which
the installed app must still be the one that starts. It starts the
installed app before an X server without a screen: the window must be there under
the application's name and drawn, a request to end must end the app cleanly, and
every library the running app has open must belong to a package that the app's
package asks for. The run's log holds a picture of the window. It then shows the
window twice on the example desk, with the same texts changed before the window is
there and while it stands: both screens must be the same pixel for pixel, because
the toolkit's own binary lays a late text out by other ways than the binary of the
window tests. Last it starts the installed app by its command before the installed
backend, with simulated MIDI in the interface's place: the app must find the
backend, ask the interface for its state and write nothing else, stand by while the
installed command line applies two profiles, find a backend that takes the first
one's place, and wait when an operation holds the interface as it starts. The check
reads the window as an assistive tool does, by the accessibility bus: the status
bar's texts, and a key it presses while an operation holds the interface, which
must reach the interface once, when the operation is over. On Ubuntu 24.04 the same
check runs again inside a GNOME and a KDE session on Wayland and an Xfce session on
X11, where the app must have taken the session's kind of display. The second
step, `scripts/qualify-repositories.py`, makes signed repositories of the
service's package, the app's and the repository client and has `apt`, `dnf` or
`zypper` install, upgrade, repair and remove service and app from them.

## Hardware verification

With a Fireface UCX II attached, a running backend and a quiet bus:

```sh
python3 scripts/verify-hardware.py --sink <stereo-sink> --evidence hardware-evidence.json
```

Name the sink explicitly. The artifact's `sink_channels` must map every used
sink to `["FL", "FR"]`, and the artifact's `firmware` must name the USB
revision and DSP version. `complete` must be true, `unmeasured` empty and
every entry in `routes` must have `ok: true` with its playback pair and sink.
The device reports no playback matrix, so the same routes are also shown by
sound through output loopback, with the monitors off, the headphones unplugged
and 48 V off:

```sh
python3 scripts/verify-loopback-routes.py --evidence loopback-route-evidence.json
```

It writes only the loopback flags of each route's outputs and gives each one
back to the state it measured there, which a live microphone on the capture
channel cannot fake; `ok` and `complete` must be true and `unmeasured` empty.
Every release also runs `scripts/sweep-writes.py`: the release workflow
requires its record for the tagged runtime. Nothing else may play through the
interface while it runs: a stream that starts ends the sweep, which then gives
every register its value back.

## Releases

1. Update `__version__` in `src/oscmix_desk/constants.py`, date its section in
   `CHANGELOG.md`, and in the same commit the README's latest-release line, the
   version in the commands of `docs/RELEASE-ARTIFACTS.md` and a section in
   `docs/UPGRADING.md`. `tests/test_docs_current.py` refuses a tree where these
   disagree, and checks the other facts the docs repeat from the code.
2. Run the checks above on the release commit, on every supported Python
   version, plus `make check` once with the interface switched off.
3. Record the hardware verification, the loopback routes, the write sweep and
   the service lifecycle for the same runtime and backend build.
4. Create the draft release and attach the evidence files (`release-notes.md`,
   `software-qualification.json`, `lifecycle.json`, `hardware-evidence.json`,
   `loopback-route-evidence.json`, `write-sweep-ucx2.json`) before pushing the
   tag. The release workflow checks them against the tagged sources, builds and
   attests the artifacts and attaches everything to the draft.
5. Build the packages of the tag again on a computer of your own and compare them with
   the draft's. Sign nothing while a difference is unexplained.
6. Publish the signed package repositories with the publication workflow, attach
   `SHA256SUMS.asc` and `SHA256SUMS-arch.asc`, verify the downloads and the
   repositories, then publish the draft. GitHub locks a published release and the
   `v*` tags: whatever is missing then stays missing. A renewal of the repositories
   between two releases has a pre-release of its own, `repositories-<snapshot>`, and
   starts the workflow with `renewal`.

See [release artifacts](docs/RELEASE-ARTIFACTS.md) for how users verify a
download.
