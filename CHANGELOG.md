# Changelog

## 0.12.2 -- 2027-01-02

### Added

- The desktop app opens its window as you left it: in the size you gave it, or maximized.
  Until you change it, the window still opens in a size that fits the screen, and on a
  screen with less room a kept size takes what fits
  ([guide](docs/DESKTOP-APP.md#size)).

### Fixed

- Opened on a workspace nobody sees, the desktop app stood still with an NVIDIA graphics
  card on Wayland until somebody looked at it: it did not connect to the interface and
  could not be closed.
- An address past the last input, such as `/input/21/phase`, no longer ends the backend, and
  the backend holds an input gain within the channel's range by itself: 500 dB went out as it
  came. The service, the app and the remote control check both before they send, so only
  another program on the backend's own socket could reach this (patch 0023).
- An input that is muted before the backend has read the interface is silent. The mute
  silenced only the cells the backend knew by then, and those reported afterwards could
  keep sounding (patch 0024).

### Evidence

- The six measurements the backend's patches rest on were taken again on a UCX II with the
  series that holds patches 0023 and 0024 (2026-12-31 and 2027-01-01): 24 phase cases, 20
  output loopback cases, all ten playback pairs, a cell at 0.5, the refresh echo and the
  recorder's commands passed, and every run gave the interface back as it was.
- With 0.12.2 in place, a UCX II was switched off and on (2027-01-02): the service started by
  itself, no value had changed, and all five playback routes of the desk carried a test tone.

## 0.12.1 -- 2026-12-27

### Added

- At an interface whose playback mix nobody has noted, the desktop app asks once what the
  playback channels shall do: stay as they are, play 1:1 or be off. A UCX II never reports
  that mix, so the app used to show every playback send as off without a word. Nothing is
  written before you answer, and the Device menu opens the question again
  ([guide](docs/DESKTOP-APP.md#the-playback-channels-at-a-new-interface)).
- The desktop app says when a newer version is out, and `Update now` installs it. At its
  start and then once a day it asks GitHub for the latest release, and a blue key at the foot
  of the window opens `Updates`. A press fetches and checks the new packages, the system asks
  for your password, and the app and the service stop and start again with the new version.
  That works with the project's package repositories and on Arch; for every other
  installation the window says what to do. Nothing is installed without a press, and nothing
  is sent about you or your interface. `Check for updates…` in the Help menu checks at once.
  The daily check is on as shipped; the Preferences or `[app]` with `updates = off` in
  routing.conf turn it off ([guide](docs/DESKTOP-APP.md#a-newer-version)).
- An update installs only what the project signed. The key is not kept on GitHub, so
  somebody who takes over the project's page there cannot have a package installed by the
  app ([what is checked](docs/SECURITY-MODEL.md#installing-a-newer-release)).
- Each release carries signatures of its checksum lists, made with the key of the package
  repositories: `SHA256SUMS.asc` for all files and `SHA256SUMS-arch.asc` for the Arch
  packages ([how to check them](docs/RELEASE-ARTIFACTS.md#check-the-projects-signature)).
- A published release is locked on GitHub from this version on: its files and its tag cannot
  be exchanged afterwards ([release files](docs/RELEASE-ARTIFACTS.md)).
- A channel can be marked by a colour: grey, red, orange, yellow, green, blue or pink. In
  the desktop app a right press on a strip opens the menu with its `Colour` line, and the
  strip wears the colour. In a desk file it is `colour = blue` in an input, playback or
  output section. The interface has no register for it, so nothing is written there
  ([guide](docs/DESKTOP-APP.md#colours)).
- The track of a take the interface's recorder plays on a channel can be set: by the
  `Play track` knob in a channel's settings, by `playchan = 5` in an input or output
  section, and over OSC. 0 plays none. A linked pair holds one track and plays it and the
  one after it. Measured on a UCX II: the outputs ADAT 7/8 played the tracks 1 and 2 of a
  take at their recorded levels. What an input plays has not been measured yet.

### Changed

- The desktop app keeps one shape in every window. The window's height sets the size of
  everything in it, and its width only shows more channel strips or fewer. Until now a strip
  took its width from the window, and the panels at the right took what the strips left over,
  so both got thicker and thinner with the window. The smallest window is 840 x 672 pixels
  instead of 960 x 768 ([guide](docs/DESKTOP-APP.md#size)).
- The three rows of the mixer have colours of their own: a soft red for the inputs, blue for
  the playback channels and green for the outputs.
- The README's film and pictures show the mixer as it looks now, with channels marked by
  colour. The film is 1:55 long and has a chapter on the colours.

## 0.12.0 -- 2026-12-25

### Added

- An OSC remote control: `[remote]` in `routing.conf` lets a tablet with TouchOSC
  or a program of your own work the mixer over UDP with oscmix's addresses while
  the service runs. It is off by default, takes commands only from the addresses
  you name, refuses values out of a register's range, and leaves 48 V alone unless
  you allow it. Reports and meters go back to every client. Tried with TouchOSC
  on an iPad at a UCX II ([guide](docs/OSC-REMOTE.md)).
- The desktop app has a Desk settings window for what a desk file says beside the
  mix: the base, the clock and the hardware options, the pins, the output mirrors,
  the remote control, watching, quiet switches and which interface the service looks
  for. It changes single lines of `routing.conf` or a profile and keeps the comments
  ([guide](docs/DESKTOP-APP.md#the-desks-settings)).
- The Device window sets the clock source, the word clock switches and the hardware
  options, which it only showed before. It asks first where the sound can stop, and
  reads the interface again after a change. In the Desk window, `Use desk` works for
  these options too. Tried on a UCX II with the lock of its keys, and every option it
  writes was written and read back there.
- The Desk window adds to the desk's file what the interface holds and the file does not
  say yet: its page `Add` lists what you set in the app first, then every other route and
  value, and puts the chosen ones into `routing.conf` or the profile in effect. `Save live`
  writes the level, pan and volume of a route too, which it refused before. Comments and
  everything else in the file stay as they are
  ([guide](docs/DESKTOP-APP.md#the-desk-in-the-app)).
- The Desk files window renames a profile, removes one from the lists and creates a first
  `routing.conf` that sets nothing. A renamed profile stays the desk in effect if it was,
  and the file of a removed one is kept beside the others as `NAME.conf.removed`
  ([guide](docs/DESKTOP-APP.md#the-desks-files)).
- A desk can name its channels and mark them for the interface's recorder: `name = Guitar`
  and `record = true` in an input or output section. Both are remembered by default. The
  Desk window compares, adds and saves them like every other value, and a capture or export
  now holds the marks. The interface never reports a name. The marks of all 40 channels
  were measured on a UCX II, the names have not been tried on one yet.
- The About window names who made oscmix-desk, with the relative23 logo, and opens the
  project's GitHub page and its issues, where to ask for support, in the browser.
- The README plays a captioned mixer tour of 1:47 on GitHub, from the first
  headphone mix to desk files and reconnecting the interface, with music that
  follows the faders, keys and clicks on screen. It also has a
  direct MP4 download, a hardware-free demo guide, screenshots of the routing
  matrix and channel DSP, and the results of a UCX II reconnect test.

### Changed

- A reload now begins to watch the interface when `[desk] enforce = watch` was added
  to `routing.conf`. Until now that needed a restart of the service.
- The desktop app knows what was written last where the interface reports nothing: the
  playback mix, the channels' names and loopback. It shows the desk's values after its
  start instead of a silent playback mix, and the Desk window says whether the value
  written last is the desk's. `--status`, `--capture` and `--dump-config
  --include-written` count the app's and the OSC remote control's writes too. The notes
  are gone when the computer is switched off.
- The app launcher and README now share the Phase icon, a waveform cut
  through a circle.
- The equalizer panel shows a low cut's steepness as 6, 12, 18 or
  24 dB/oct without a question mark. The four settings were measured on
  outputs of a UCX II, and the example configuration and
  `docs/FEATURE-SURFACE.md` now say which `slope` stands for which.

### Fixed

- The desktop app's keyboard shortcuts work again after a click on a key that goes away: the
  closing key of a window or a panel, the answer to a question, or a key on a strip when `X`
  then switched to the matrix. Before, the app heard no key until the next click.
- Stopping the service while it wrote a log line left the backend running until it was
  killed five seconds later, with a traceback in the journal. The service now ends the
  backend at once. A stop in the first moments of a start is no longer reported as a
  failed start.
- Repository verification now accepts the transitional APT package for
  0.11.0 alongside the service and desktop app. All three must come from
  the same build.
- The README and desktop guide now show the compact mixer with active
  meters and a green connection indicator for a simulated UCX II.
- The openSUSE Leap 16 test images now switch to a second package source
  if a dependency download stalls or fails.
- Each mutation shard now fetches the full Git history needed to check
  the contributor list before testing mutants. CI allows each shard
  180 minutes after two runs stopped just short of completion at 150, and the
  run is split into ten shards instead of five: one had come within seven
  minutes of that limit.
- The package check in a GNOME session now waits until the shell has opened
  its overview before it leaves it. On a slow runner the check looked at the
  app's window while the overview still showed it small, and failed.

### Tests

- A full mutation run must now score at least 90 % (88 % before). New tests
  run a session from the device search to its end inside the test process and
  hold the rules between a desk, the interface's reports and what is written
  back, the refusals of a faulty configuration, the waits at their deadlines
  and what each command line action is given.
- The backend's tests wait until it listens. They used to wait for its socket's
  file, which is there a moment earlier, and a busy machine refused them.
- MIDI IN and MIDI OUT of a UCX II are tested with a cable from one to the other:
  notes and controllers on all 16 channels, clock and SysEx of up to 16 KB came
  back unchanged and in order, at rest and while oscmix-desk changed settings.

## 0.11.0 -- 2026-12-20

The mixer window is oscmix-desk's own now: a desktop app that shows the interface, works on
its mix and handles the desk. It takes the place of the upstream GTK mixer, which no
installation brings any more. From this version on the project is under the GNU General
Public License. Read the [upgrade notes](docs/UPGRADING.md#upgrading-to-0110) first.

### Added

- **Monitor on Phones 7/8** on an input strip routes a single microphone to both
  ears. The desk and captured profiles can now send an independent input to a
  linked output pair with its own level and pan. After a headphone send changes,
  the app reads it back before saving a profile.
- The desktop app `oscmix-desk-app`, drawn with [Slint](https://slint.dev) 1.19.1 through
  its Python API ([guide](docs/DESKTOP-APP.md)). Its window has three rows of channel strips
  with faders, knobs, meters with a held peak and keys for mute, solo and phase; panels for
  a channel's settings, its equalizer with the curve drawn, and its dynamics with the
  transfer line; the effects; the control room; a matrix of every send; a window for the
  nine bands of the Room EQ; snapshots, groups and layouts. It has menus, a menu on every
  strip, keys for the whole window, typed values, undo and redo, and it opens in a size that
  fits the screen. With `--demo` it shows an example desk without an interface.
- The app works on the interface through the backend, as a client beside the desk
  (`oscmix_desk.guiclient`). It builds its desk from what the interface reports, writes the
  values a hand changes, takes in what the interface or another program changes, and waits
  while a desk operation holds the interface. It writes nothing when it connects, but for
  one case: solo, Speaker B, the external input, Mute FX and talkback reach the interface as
  levels of the mix, and after an app was killed the next start puts the kept mix back.
- The stereo link, the phase of each side of a pair and the gain of each channel of a pair
  from the app. The interface holds a link: the app writes it, reads the interface anew and
  builds its desk from the answer.
- The desk in the app. The Desk window holds the desk in effect against the interface, every
  declared register in a line, judged as `--diff` judges it. It switches desks, reloads the
  service, compares two desks, checks the files, and keeps the interface as a profile, each
  by the service's own functions and with the outcome in the command line's words. `Use desk`
  sets one value of the desk on the interface; `Save live` writes the interface's value into
  that one line of the desk's file.
- The Desk files window edits `routing.conf` and the profiles as text. A save is refused when
  a desk would load worse than before or when the file changed meanwhile. The window also
  shows the interface as the config `--dump-config` writes.
- The interface's recorder (DURec) in the app: its state, the list of the medium's files,
  keys for play, stop, record, delete and the choice of a file, and a `REC` key on every
  input and output that marks the channel for recording. Ending a recording and deleting a
  file are asked about first.
- The app keeps between two runs, in `~/.config/oscmix-desk/app/preferences.json`, its view
  options and for each interface the control room's places, the names given to channels, the
  hidden channels, the layouts, the groups' members and the snapshots.
- The package `oscmix-desk-app` for DEB, RPM and Arch, x86-64 only. It needs the service's
  package of exactly its version and revision and replaces `oscmix-desk-gtk`. It brings the
  pinned Slint wheel, the font Archivo and the notices of Slint's components. It does not
  change while the app runs, and the app does not start while its package or the service's
  is being changed.
- `./install.sh` installs the app with a source installation, after the service. The Slint
  wheel is downloaded from PyPI once and taken only with the pinned hash; `--slint-wheel FILE`
  gives it as a file and `--without-app` leaves the app out. The Nix package holds the app
  too (`withApp = false` leaves it out).
- Every release offers the source of the Slint that the app's packages hold, as the asset
  `slint-<version>-source.tar`.
- Service modules that the app uses and other programs may: `oscmix_desk.deskedit` (one value
  of a desk file set to what the interface reports), `oscmix_desk.deskfiles` (a desk file
  checked and saved as text), and `capture_of` and `export_of` in `oscmix_desk.reads`.

### Changed

- The upstream GTK mixer is gone from every kind of installation, with its launcher
  `oscmix-launch`, its menu entry and the module `oscmix_desk.launcher`. The packages and the
  installer build the backend without it, and an upgrade removes what an earlier release
  installed. For APT, `oscmix-desk-gtk` is built once more as an empty transitional package,
  so that `apt upgrade` brings the app by itself.
- The license. From this version on oscmix-desk is free software under the GNU General Public
  License, version 3 or (at your option) any later version. Releases up to 0.10.2 stay under
  MIT. The changes to oscmix in `patches/` are offered under ISC, oscmix's own license. The
  packages declare `GPL-3.0-or-later AND ISC AND Unlicense` and carry the notice `COPYRIGHT`
  beside the texts.
- `oscmix-session --status --json` reports schema 3: `desktop` describes the desktop app
  (`command`, `version`, `toolkit`, `problem`) instead of the GTK mixer, and
  `installation.maintenance` names the markers `service`, `core` and `app`. The text form
  says `problem: none` where nothing is wrong; it said `unknown`
  ([status](docs/STATUS.md#json-schema-3)).
- The backend's patch series changes no file of upstream's GTK mixer any more. Patches 0007
  and 0015 are out of it, 0003 and 0005 lost their parts for `gtk/`
  ([patches](patches/README.md)).
- The service and the command line still need nothing but the standard library.

### Fixed

- The Desk window now confirms when it has requested a reload. The service
  can still be applying the desk when the request returns.
- On X11, the app ignores outdated monitor dimensions that extend beyond the
  screen. This keeps the bottom of the mixer visible after a screen resize.
- If the MIDI connection ends just before Linux removes the USB device, the service
  checks again after 100 ms. This avoids a needless restart on unplug while still
  reporting a backend failure if the interface stays connected.
- The backend tells a program that connects how the interface's recorder stands (patch 0021).
  It passed a report on only where it differed from zero or from the last one, so a recorder
  without a medium was never told, and a program that connected later learned nothing until
  the next change. A refresh now says again what the interface has reported.
- The backend passes the recorder's commands on to the interface (patch 0022). Play, stop,
  record and delete named no register, so the messages wrote nothing. A record first sets the
  interface's clock to the computer's local time, and a delete goes out only for a file of
  the reported list.
- The Nix package builds again. Its source hash still belonged to the oscmix revision of
  0.8.1, so `nix-build packaging/nix` of the releases 0.9.0 to 0.10.2 stops with a hash
  mismatch. A test now holds the hash to the revision of the patch series.
- `oscmix-session --pipewire-sinks` no longer points a named output at the wrong connector.
  On ALSA's HiFi profile PipeWire shows a UCX II as one sink per connector, and the command
  took the first one whatever channels it holds: a sink for playback 1/2 went to the AES
  output, without a word. It now takes only a sink that starts at the interface's first
  channel, and otherwise ends with an error that names the `pro-audio` profile. Generate the
  file again if the card is on the HiFi profile.
- A package's file modes followed the umask of whoever built it: under 077 the RPM and the
  Arch package held files only root may open. `scripts/build-package.py` builds under 022
  whatever the shell's is.

### Evidence

- The measurements of phase, a cell at 0.5, the refresh echo, playback mute and output
  loopback were taken again on a UCX II with the backend series of this release (2026-12-12),
  and the source proofs that had carried them from the series of 0.10.1 are gone. 24 phase
  cases, 20 loopback cases and all ten playback pairs passed, and every probe gave the
  interface back as it was.
- The recorder's commands were measured with the same series (2026-12-13,
  `tests/data/durec-commands-ucx2.json`): the app's keys recorded two takes of two marked
  inputs, chose one, played it and deleted both, the interface answered each command with the
  state it asks for, and a read afterwards differed from the read before in none of 2251
  values. Not measured: whether the clock words set the interface's clock right, pause, and
  whether anything was heard.
- On the same UCX II the app linked and parted an input pair, turned the phase of one side,
  marked a pair for recording and set a typed level (2026-12-11), and switched to a profile
  and back (2026-12-12). The interface confirmed each value at a read.
- The measurement probes give the interface back to the second dump of a backend they
  started, because the first can hold values no later dump repeats, and the playback-mute
  probe asks when its capture began instead of guessing it from the writes before.
- The package qualification runs the installed app in a container of each native target: its
  window is drawn, it connects to the installed backend with simulated MIDI, writes nothing
  of its own while the command line applies two profiles, waits while an operation holds the
  interface, and finds a backend that takes an ended one's place. On Ubuntu 24.04 the same
  check runs inside GNOME, KDE Plasma and Xfce sessions. The upgrade of an earlier release
  with its GTK companion and a refused upgrade beside a running mixer are part of it.
- The service's and the app's packages were installed, upgraded, rolled back and removed on
  Silverblue 45 in a virtual machine (2026-12-14, SELinux enforcing). Over six
  cycles of deep sleep, with a signal receiver in the mixer's place, the resume hook reloaded
  the service four times, got over a reload that was made to fail and left a stopped service
  alone. The app opened its window with the example desk in a GNOME session. The NixOS
  lifecycle in a virtual machine, OpenRC and runit were not run again for this release.

### Tests

- The app's window is tested without a display: Slint's development binary draws it into
  memory, and the tests read its elements and pixels and send it pointer and key events. CI
  runs these tests once, in eight shards, and every other job runs the suite without them.
- `requirements-dev.txt` installs the app's toolkit and its development binary too. They need
  Python 3.12 or newer on x86-64 or ARM with glibc 2.35 or musl 1.2.
- A mutation run copies the app's package beside the service's, which it mutates: the app's
  tests run service code too, and without the package the run ended at the first of them.

### Documentation

- A [guide to the desktop app](docs/DESKTOP-APP.md). The
  [feature surface](docs/FEATURE-SURFACE.md) compares the desk with the backend and the app
  instead of upstream's GTK mixer.
- The README and the example config name all five outcomes of a switch; they left out a
  switch that was written but read back with other values. Troubleshooting says when
  `enforce = watch` ends after it was removed from the config (at the next report, without a
  reload) and how much the backend queues for a slow client (1024 packets or 256 KiB, since
  0.8.0; it said 32). The security model says who writes the desk's files. The architecture
  says that an input-monitoring route gets a named output too; it said the opposite.

## 0.10.2 -- 2026-11-16

### Added

- `scripts/verify-loopback-routes.py` shows each declared playback route by sound: a left
  and a right tone into the route's sink must land, with output loopback on its output pair,
  on the odd and on the even capture channel with 30 dB between them. The device does not
  report the loopback flags either, so the tool measures each one before and after the
  route, where a live microphone on the capture channel cannot pass for loopback, and gives
  it back to its own state. The release requires its record, `loopback-route-evidence.json`,
  beside the hardware evidence, and `release.yml` checks it against the tagged runtime, the
  backend series and the routes of the hardware evidence. 0.9.0 attached such a record by
  hand; 0.10.0 and 0.10.1 went out without one, because nothing asked for it.

### Changed

- A wait for the interface ends at its timeout: the last poll sleeps only until the
  deadline instead of up to a second past it.
- The write journal no longer stores a write whose arguments do not match its type tags cut
  short: it warns and stays as it was, as when it cannot be written.
- A failed command of the repository builder names what it wrote to stderr. The release run
  of 0.10.1 lost a fixture key to `gpg --quick-gen-key` once, and its log said only the exit
  status.

### Fixed

- The backend no longer ends when the UCX II reports its DURec file list with a count of
  zero after a file index, or with a negative count or index (patch 0020). It exited through
  `fatal(NULL)`, which printed `Invalid argument` whatever had failed, and the service
  restarted it: seen here on 2026-08-30 and five times from 2026-11-11 to 11-16. `fatal()`
  now prints the error it was called for.
- The write sweep (`scripts/sweep-writes.py`) gives the device its values back when a
  playback stream starts during a probe. The changed USB playback mode ended the measurement,
  as it must, but refused the restoration as well: on 2026-11-15 a browser that began to play
  during the release sweep left 32 registers and their linked partners at their probe values,
  among them the auto level of twenty inputs, until they were written back. The restoration
  still refuses another card and a stream mode that was never measured.

### Evidence

- The measurements taken with the backend series of 0.10.1 (phase, a cell at 0.5, the
  refresh echo, playback mute and output loopback) carry to the series with patch 0020 by a
  source proof instead of being recorded again, the user's choice: 0020 changes only the
  DURec file list and `fatal()`, and wherever the backend of 0.10.1 did not exit it does
  the same. `tests/series_carry.py` holds the chain, and `tests/backend_mixer/durec_files.c`
  replays the reports that ended the backend and, built against both series, those it
  survived.

### Tests

- Mutants nothing can kill are gone. Python 3.12 brought an explicit `strict=False` to nine
  `zip()` calls; where the lengths are checked just above or equal by construction it
  changed nothing, and `strict=None` or no flag behave the same, so 25 mutants survived
  every run. The record thread is joined on every path and needs no daemon flag, and a test
  now pins that its own failure is the one the operation raises.
- A verify test of a mono route waited out two 10 s verify timeouts: its scripted dump
  lacked the link state every device reports, so it passed on the retry path it was meant
  to rule out. It now verifies at once and checks the whole write order. The architecture
  test parsed every test file once per public name, and the read-command tests waited out
  the production read windows although their scripted peer answers in one bundle. In the
  final gates on the same host the suite took 205 s instead of 255 s, with 76 tests more.
- The evidence rules of `release.yml` run in CI (`tests/test_release_evidence.py`): a
  consistent draft passes, and each record that breaks a rule is refused, the loopback rules
  among them. They ran only at a release before.
- What `apply_routing`, the verifier and the mix repair decide before they send is tested:
  the retention and gain prechecks, the AutoSet-off exemption, an input link kept under live
  AutoSet, the peak-safe path, the lease during the retry's settle wait, and the repair of an
  owned playback mute. The mutation run of 0.10.1 left each of them unguarded.
- Test doubles take the arguments of what they replace (`signed` in `tests/support.py`): 78
  doubles that took any arguments let a caller drop or misname one unnoticed, and
  `tests/test_doubles_signed.py` refuses a new one.

### Documentation

- The release artifacts page says how to check a single download, such as the subscription
  helper, against the attested checksums. The repository page says that a helper update
  clears this repository's APT lists, so one more `apt update` follows it.
- CONTRIBUTING says that every release runs the write sweep, as the release workflow
  requires its record; it said so only for a changed register model.

## 0.10.1 -- 2026-11-15

### Changed

- Docs, examples, docstrings, tests and recorded fixtures use the placeholder
  serial `12345678` instead of the serial of the UCX II that took the
  measurements; the measured values are unchanged. A test refuses any other
  serial than the made-up ones of the multi-device cases, so a new recording
  cannot bring the real one back.
- The measurement tools (`verify-hardware.py`, `sweep-writes.py`,
  `record-dump.py` and the probes) write the placeholder into their records
  wherever the serial stood, and add `device_pseudonym`: an HMAC of the serial
  keyed with the machine ID, so records still show which box they measured
  without naming it. The FX probe compares an inventory by that pseudonym. The
  tools still read the serial while they run, to pick the box and find its
  ALSA card and PipeWire nodes.
- Troubleshooting explains the backend's `operation lease expired` and
  `disconnecting slow consumer` messages, and the docs are brought up to date
  with 0.10.0: the README and the verification recipe named 0.9.0, the
  evidence table listed a record 0.10.0 did not attach, and patches 0003-0005
  had no section. A test now checks every fact the docs repeat from the code
  or the release history.

### Fixed

- A profile switch, start or reload no longer loses its backend lease while it
  stores the write journal and the device record. Both are fsynced, and a disk
  that stalled for some seconds outlasted the backend's five-second idle limit:
  the backend ended the lease, and an applied profile was reported as not
  verified ("Broken pipe"). The records are now written beside the operation
  while it keeps sending KEEPALIVEs. Seen once in CI on 2026-11-14 and
  reproduced with a write journal fsync stalled for six seconds.

## 0.10.0 -- 2026-11-14

### Added

- Fedora 45 native packages and a signed `fedora45` repository channel, beside
  Fedora 44. The repository publication accepts a channel that the previous
  publication did not have yet, without a predecessor; every earlier channel
  still has to continue.

### Changed

- Python 3.12 or newer is required, as announced with 0.9.0: the installer
  check, the package dependencies and CI (3.12 to 3.15). The workarounds for
  3.9 to 3.11 are gone and the sources use the newer syntax.
- The nightly mutation run is split into five shards by mutant number and
  judged as one run (`make mutation-shard`, `make mutation-merge`): a
  missing, partial or overlapping shard gives no score, and a night without
  a score fails the run, while a lower score still only reports. The single
  job had reached the 330-minute limit. `make mutation` stays the full local
  run. mutmut and pytest are pinned together in `requirements-mutation.txt`,
  and every mutation target refuses other versions: mutmut 3.7.0 cannot run
  under pytest 9.2.
- Room EQ delay accepts the device's whole range, 0 to 42 ms; 0.9.0 stopped
  at 4.25 ms, the backend's node table, which the backend does not enforce.
  Measured through output loopback at 0, 10, 20, 30 and 42 ms: 10.000 ms per
  backend unit.

### Fixed

- Phase inverts the signal on the UCX II. The device has no phase of its own: its phase
  registers changed nothing, measured through output loopback on all 20 outputs and inputs
  1-4. The backend now also negates the mix coefficients the channel takes part in, as
  TotalMix FX does (patch 0018); measured again, every one inverts.
- A mix cell at exactly 0.5 (-6.0206 dB, or a stereo input on an unlinked output at 0 dB)
  no longer turns the signal around: the backend wrote it as 0x4000, which the device reads
  as -0.5 (patch 0017, measured before and after).
- A refresh no longer writes every reported input cell back: 800 coefficient words per
  refresh before, 8 after, and cells keep their exact level instead of the report's 0.1 dB
  (patch 0019).
- Repository staging and the publication checks read the RPM payload digest
  under RPM 6 as well (Fedora 44/45, Ubuntu 26.04), where the tag is named
  `PAYLOADSHA256`; RPM 4 calls it `PAYLOADDIGEST`.
- The Debian and Ubuntu qualification images install `build-essential`, as
  the installer and the README tell users, instead of `gcc make`: on Ubuntu
  26.04.1 gcc only recommends the C library headers, and the backend build
  stopped at `assert.h`.
- The source installer's preflight reads `OSCMIX_PACKAGE_GUARD` like
  `uninstall.sh`, so the test suite runs on a machine with the native
  package installed. The upgrade tests start from 0.9.0 as well.

### Evidence

- Playback mute was recorded again with the shipped backend series
  (`scripts/probe-playback-mute.py`): a usbmon capture of every pair's ON and OFF, and a
  tone through loopback that was gone while muted. It replaces the 2026-10-08 projection and
  its carry-forward, which ended with the series it covered.
- Phase, a cell at 0.5 and the refresh echo were measured before and after the patches
  (`scripts/probe-phase.py`, `scripts/probe-refresh-echo.py`); output loopback was measured
  again on all 20 outputs, with Room EQ delay up to 42 ms.

### Documentation

- The upgrade notes say what 0.10.0 changes for an existing desk, above all that a declared
  `phase` is now heard.
- Troubleshooting says that the interface stores its settings a few seconds
  after the last change, and to wait before switching it off.
- The playback matrix pages add the Windows measurements of 2026-11-06: the
  UCX II reports the matrix to no client in class-compliant or USB mode, and
  TotalMix FX keeps its own copy as well.

## 0.9.0 -- 2026-11-07

0.9.0 is the last release for Python 3.9 to 3.11; the next one requires
Python 3.12 or newer. Every packaged distribution already ships 3.12 or later.

### Added

- `[output:N] loopback = on|off`: capture channel N carries output N instead
  of input N. The device never reports the flag, so the read-back names it
  unverifiable; it is remembered by default and written when declared.
  Measured on a UCX II on all 20 outputs with `scripts/probe-loopback.py`,
  which needs no cable and gives back every register it touches.
- Room EQ delay in milliseconds: `[roomeq:output:N] delay = 2.5 ms`, from 0
  to 4.25 ms, measured through loopback (one backend unit is 10 ms, one step
  0.01 ms). Exports write milliseconds; a number without a unit still means
  the backend's OSC units.
- `[desk] peak-safe = true` in routing.conf makes an explicit switch or
  restore quiet: every output the switch changes goes to -65 dB first, the
  links, matrix and channel state follow, and each output gets back the
  volume the desk declares, else the one it reported -- on a failed switch
  too. Starts, repairs and reloads are not quieted; profiles inherit the
  setting.
- Desk keeps a write journal per interface and user beside its lock
  (`/run/oscmix-desk/<interface>.written.<uid>.json`): every write the
  backend acknowledged, stored after each apply and when the operation ends,
  under the lock. A reader takes each register's latest write from every
  user's file. It covers this boot only and is never taken as proof of the
  hardware state.
- `[desk] enforce = watch` in routing.conf keeps a reader connection open
  while the service runs: a report that contradicts a value the desk pins
  -- a change at the unit's front panel or a link change, which the
  device announces itself, or a value in a state dump another client asks
  for -- leads, once the reports rest for two seconds, to the same
  selective reconcile a reload runs. Reports during desk's own
  operations, remembered values, a
  base and gains AutoSet owns never do. A register the device sets back
  three times within a minute is left to it until the desk changes or a
  reload. `apply`, the default, never watches; profiles inherit the setting
  and may not set it.
- `--dump-config --include-written` adds the playback routes and mute
  flags desk itself last wrote, which the device does not report, in a
  section marked unconfirmed; mute flags stay commented out.
- `[desk] base = clear-inputs | clear-submixes | straight-playback | daw`
  makes a desk a whole matrix: every input and/or playback cell no route
  sets is silenced, or playback pair N plays on output pair N. Silencing
  links nothing, and where the device folds a register onto its linked
  partner the cell is written but not compared, so `--diff` and the
  read-back stay quiet after a clean apply. Straight playback is declared
  as routes of the base, which link a playback or output pair no route
  names only when the desk sets both its channels alike, and never an
  input pair. It is written on an
  explicit start or switch and remembered afterwards; `keep` (the default)
  changes nothing.
- `[output:N] mirror = S` (or a pair `S/S+1`) mirrors an output: every
  route declared for the source is declared again for the mirror, without
  its output volume, and each apply keeps both submixes equal. Widths
  must match, and a mirror may neither mirror a mirror nor have routes of
  its own. A mirror gets no desktop sink of its own.
- `--capture NAME` saves the device's reported state, plus the playback
  routes desk last wrote, as the new profile NAME: every value declared,
  the remembered ones as starting values a switch writes, gains AutoSet
  owns left to it, `[desk] base = clear-inputs` so the input routes are
  the whole monitoring matrix, device and ports inherited from
  routing.conf. Playback cells desk did not write since the boot are left
  alone, never silenced, and the command says when it knows none. It never
  replaces a file, and the profile appears only once it has loaded.
- `--diff-profile A B` lists what two desks set differently -- profile
  names, or `:main` for routing.conf -- with each register's value on
  both sides and any policy change, without connecting to the device.
  It exits 3 when they differ, like `--diff`.
- `--status` reports the playback matrix of the interface
  (`playback_matrix`), which the device never reports: `known (CC Mix
  preset <name>)` when, since the interface appeared, the device reported
  CC Mode on and a CC Mix preset and nothing wrote playback -- static
  evidence about the firmware, not a read-back; `re-established by the
  desk` when, since then, the desk wrote every playback register it
  declares with the declared value and the device reported CC Mix
  "TotalMix App" -- a record of acknowledged writes, never a hardware
  confirmation; or `unknown`, with the reason. "Since the interface
  appeared" is since the running backend started. Playback writes by the
  GTK mixer, other clients without a journal or the front panel are not
  visible.
- A start with input routes compares the device's input mix with the desk
  before its first write, as TotalMix FX does when it connects: within
  0.07 dB for a level and 0.007 of full scale for a pan. A difference is a
  warning naming the route, the device value and the declared value, and
  `--status` shows the last check (`connect_check`); the start then
  applies the desk as before, with no prompt and no refusal. The check
  costs one refresh before the first write, the same one the apply uses
  when it needs a fresh AutoSet observation.
- Desk keeps the CC Mode and CC Mix reports it saw and the last connect
  check beside the write journal
  (`/run/oscmix-desk/<interface>.seen.<uid>.json`), under the journal's
  rules.

### Changed

- The backend pin moves to upstream `89ed835`, which sends the output's own
  index in the loopback word instead of `0xffffffff` for every output
  (upstream #38, #39). Two patches join the series: 0015 binds the GTK
  mixer's High Damp slider to `/reverb/highdamp`, the node the backend
  declares (it was bound to `/reverb/damp`, which nothing answers), and
  0016 lets the lease owner's WRITE renew the five-second idle time as a
  KEEPALIVE does, so MIDI backpressure on a long write no longer ends the
  lease of a desk that is waiting for its acknowledgement. The refresh dump
  was recorded again at the new pin; the playback-mute evidence of
  2026-10-08 is carried to it by a source proof, since none of the changed
  lines is on the path that writes playback mute
  (`tests/data/playback-mute-carry-forward-ucx2.json`).
- The read-back after an apply or reconcile warns when the device reports
  a DSP load of 100 % or more: at 96 kHz, Room EQ on 16 channels reads
  back as on at a load of 110, so some reported effects do not run and no
  flag shows it.
- Desk paces its writes 10 ms apart. The backend acknowledges a write once
  the MIDI message is queued, and an unpaced burst loses writes on the
  wire: measured on a UCX II, a 400-write base left 3 of 4 changed cells
  unchanged; paced, every write landed and the read-back confirmed it.
- Room EQ on more than 16 outputs, or Crossfeed on more than 4 stereo
  outputs, is refused before any write: when the config loads, and when
  a switch would turn either on beyond the limit, counting the outputs it
  does not set as the device reports them and both channels of a linked
  pair. A start, repair or reload leaves those switch-ons to the device
  instead, says so, and applies the rest. The device's own load limiter
  would otherwise leave the extra ones off.
- Output sections accept `volumecal =` from -24.00 to +3.00 dB in 0.01 dB
  steps. DEVICE feedback is verifiable and PIN is the default. Calibration
  is separate from the normal output fader.
- Stereo routes accept `pan =` as an integer from -100 to 100, with a
  finite level above -65 dB and linked source/output pairs. Conflicting
  aliases and unsupported mono/split configurations refuse before writes;
  export omits states this syntax cannot reproduce.
- Playback sections accept `mute =`, with REMEMBER as the default and
  re-established rather than DEVICE-verified state. Both pair members
  must agree. OFF requires a complete declared pair-to-20-output matrix,
  including silent cells. Temporary ON precedes the matrix and final OFF
  follows it; unknown cached ownership blocks indirect unmute repairs.
- The prepared backend reconstructs stereo pan without endpoint divisions
  or negative-width singularities. Mix coefficients and metadata share
  one MIDI frame. Playback mute re-establishes every column cell, including
  zero values and repeated OFF. MIDI writes have a bounded deadline and
  propagate failures; these rules do not make audio transitions atomic.
- UCX II inputs 1–4 accept `autoset = true` or `false`, with verifiable
  warm DEVICE feedback and REMEMBER flags. Repairs preserve AutoSet-owned
  gains and linked partners, including when ownership feedback is unknown.
  Initial or explicit gain changes require fresh AutoSet-off confirmation;
  explicit off flags are confirmed first and on flags follow gains.
  Declared AutoSet-on conflicts with explicit PIN for an affected gain.
  Direct measurements cover flags and restoration, not overload protection.
- Input channel sections accept `msproc = true` or `false` for M/S
  processing. DEVICE feedback is verifiable; REMEMBER is the default
  and `[pin] input.msproc = pin` enables later repair. Direct warm linked
  measurements cover all 20 inputs; independent unlinked behavior was
  measured on inputs 13/14.
- Programmatic boolean settings reject values outside 0/1 before writes.
  A known channel option on an unsupported channel also refuses the
  entire write plan, matching file-based validation.
- Input and output channel sections accept `fx =` for FX send/return,
  from -65 to 0 dB with the backend's 0.1 dB rounding. DEVICE feedback
  is verifiable; values default to REMEMBER and `[pin]` overrides apply.
  Config validation, write planning and config export share these rows.
- Output channel sections accept `pan =` for balance, as an integer
  from -100 to 100. DEVICE feedback is verifiable, REMEMBER is the
  default, and `[pin] output.pan = pin` enables later repair. Direct
  warm linked measurements cover all 20 outputs and both endpoints.
- Python callers use `open_desk()` and `Desk.apply()`, `.verify()` and
  `.repair()`. Startup, profile switching, SIGHUP and read commands share
  its connection lifetime and writers retain one device lock and lease.
  `ApplyIntent`, `VerifyResult` and all documented exit constants are
  exported. `apply_routing`, `verify_routing`, `verify_and_repair` and
  CLI-internal `run_session` leave the root API; their modules remain importable.
- `Policy` and `Control` are exported for the existing config fields and
  optional profile-backend argument. Profile injection remains compatible;
  ordinary operations still manage the checked connection themselves.
- `Overrides` and `overrides=` name config/profile invocation settings;
  `CommandLine`, the existing positional arguments and `said=` remain
  compatible. Supplying both override inputs is a `TypeError` before I/O.
  `BackendControlError` names failed coordinated backend operations;
  `ReceivePortError` remains an alias for the same exception class.
- `Outcome.state` is an `OutcomeState` enum. The four original exported
  state constants are its members and still compare equal to their string values.
  Path fields are immutable tuples; construction and `dataclasses.replace`
  reject contradictory facts. Read-back, persistence and durability default
  to false and must be stated explicitly when constructing a result.
- Profile results preserve differing, missing and invalid feedback in
  separate immutable fields. `APPLIED_MISMATCHED` reports a completed write
  with a known read-back problem; the CLI returns `EXIT_DIFFERS` (3), while
  retaining the write, marker and service facts and existing failure priorities.
  Missing or unreportable feedback remains `APPLIED_UNVERIFIED`.
- Restore and its dry-run preview share main-config validation. Both refuse
  when no main config exists, instead of previewing defaults as a valid restore.
- `--strict` and keyword-only `strict=True` config/profile API options reject
  unknown or unsupported sections instead of ignoring declarations. Strict
  effective selection refuses an unusable active profile. Startup re-reads
  under the lock retain this mode: an invalid desk fails before writes or
  readiness; an invalid SIGHUP desk is skipped. Explicit valid selection or
  restore can recover a broken active profile, and previews validate the
  same target. The default compatibility and startup fallback remain.
- `--check` strictly validates the main config, every profile and the stored
  selection offline. Unreadable directories and broken `.conf` entries
  refuse the check; it never opens a device connection or changes a marker.
- Active profiles are remembered per config file. `routing.conf` keeps
  `active-profile`; a custom config uses `active-profile.<config filename>`.
  Selecting or restoring one desk no longer changes another desk's marker
  in the same directory. `active_profile()` now discovers the config when
  called without a path.
- Legacy `[osc]` ports remain accepted and validated but no longer make a
  profile or reloaded desk belong to another machine. Device name, USB ID
  and serial still determine compatibility.
- Python `switch_profile()` and `restore_main()` now honour installation
  maintenance fences and the same service hand-over as the CLI.
  `Outcome.reload_failed` reports a refused service reload while preserving
  the device and profile marker result; partial writes still exit with code 1.
- Property tests have no per-example deadline: host load must not turn a
  correctness check into a latency test.
- The source service requires the same per-user opt-in as native packages.
  `install.sh --disable` stops automatic operation without rebuilding or
  replacing the runtime; hotplug cannot restart the disabled desk. Older
  source units retain their custom contents and receive the condition with
  a backup. Upgrades adopt old activation once and then preserve an explicit
  opt-out, including after a failed disable. Source uninstall removes this
  permission, and native migration refuses a remaining opt-in.

### Documentation

- The upstream fix for `/output/N/loopback` is recorded with its
  measurement on a UCX II in `tests/data/loopback-output-index-ucx2.json`.
- The UCX II cannot report its playback matrix: USB captures (2026-09-28
  to 2026-11-02), a hardware test (2026-10-30), static analysis of its
  firmware (2026-10-27 to 2026-11-04) and TotalMix FX on macOS (static,
  2026-11-03) and on an iPad (hardware, 2026-11-04) agree. The status,
  feature and troubleshooting pages say so instead of treating read-back
  as still to come.
- The upgrade notes say what an existing desk needs before 0.9.0 and what
  a rollback to 0.8.1 needs: 0.8.1 refuses a config with an option it does
  not know. Troubleshooting explains the Room EQ and Crossfeed refusals, the
  DSP load warning and a peak-safe switch that could not give the volumes
  back. The register page records the loopback word, and the example config
  shows `loopback` and Room EQ delay in milliseconds.

## 0.8.1 -- 2026-10-02

### Changed

- Every failure that closes the backend connection raises `ReceivePortError`,
  a failed send included; it was a plain `OSError`. A send timeout carries
  `ETIMEDOUT`. Refusals that leave the connection usable remain `OSError`.
- The text of `--status` says `none` for a desk without a profile or
  configured serial, where it said `unknown`. The JSON is unchanged.

### Documentation

- 0.8.0 changed six signatures of the root API: `apply_routing()`,
  `verify_routing()` and `verify_and_repair()` take a connected backend
  control object instead of OSC ports, `verify_routing()` no longer returns
  `None`, `verify_and_repair()` returns a result, `VerifyResult` gained
  `invalid`, and `switch_profile()`/`restore_main()` take the new control
  object as `backend`. The 0.8.0 notes did not mention this; `UPGRADING.md`
  now lists them.
- Troubleshooting, the example config, the README and `--help` no longer
  describe UDP ports: `[osc]` is explained as legacy, the backend check looks
  for the control socket, and `--diff`/`--snapshot` work with the mixer open.
  The fader section describes remembered output volume, the status results
  are tabulated, and new journal messages are listed.
- The README states the config search order and the remaining options, and
  that every stereo output pair gets a PipeWire sink.
- The backend control contract covers the refused WRITE forms, the answer
  for an unknown address, the connection limits and disconnect rules, the
  desk's retry and keepalive timing, and how a slow MIDI write ends a lease.
- The release artifacts page describes the four verification records and
  how each is tied to the tagged files, and how the repository archive
  attached later is authenticated.
- `CONTRIBUTING.md` names `shellcheck` as a requirement of `make check`, the
  README explains why the packages declare the Unlicense, and comments no
  longer describe UDP sockets or an installer that enables the service.
- The installation guide says how to move a source installation's system
  files aside before installing the Arch package, which pacman otherwise
  refuses; the repository page says what an expired APT `Release` means.
- The architecture page follows one profile switch through the modules and
  states the layering, `constants` and `process` correctly. The feature table
  no longer claims an `autoset` option and lists the backend functions the
  desk cannot set yet. The numeric contract describes sweep schema 3.

### Fixed

- `switch_profile()`, `restore_main()`, `load_profile()`,
  `describe_profiles()` and `effective_config()` called without a config path
  use the config that discovery finds, as the command line does.
  `restore_main()` used to apply the empty default desk and report success,
  `switch_profile()` validated against the defaults and never remembered the
  profile. A restore with no config anywhere is now refused, and a restore
  is named after the config file it applies.
- A config, profile or active-profile marker behind a directory that cannot
  be searched is a configuration error that names the file (a warning for
  the marker) on every Python version. Before Python 3.14 it was a traceback,
  and on SIGHUP it ended the session without stopping the backend.
- A lock file that cannot be opened is reported as that, not as another
  writer holding the device lock for 30 seconds. The wait for the lock ends
  when the service is stopped.
- A stop during the start no longer fails the start with exit 1, and a
  backend that exits during the start is reported through its own exit
  status (exit 0 after an unplug), not as a failed start or as a stop.
- A reload that ends early reports `reconcile skipped` only when nothing was
  sent, and `reconcile incomplete` otherwise. The start-up verifier tells a
  repair it refused, an unfinished backend operation and a stop apart from a
  lost connection; a stop is no longer logged as an error.
- A refused write no longer prints `[Errno None]`.
- The desk sends a keepalive every second instead of every two, which keeps
  it three seconds inside the backend's idle limit instead of one. A lease
  request from a connection that may not hold one is reported as that.
- `uninstall.sh` refuses to run while a native package is installed, and
  points to `oscmix-setup --migrate-source`; it used to stop and disable the
  package's service and remove the system files the package owns. Without a
  reachable user manager it now removes the service's enable links and, for
  the account's own home and not as root, the system files; it left both
  behind.
- A package installation keeps its own files when another package tool is
  also installed: every available package database is asked whether it owns
  a system file, not only the first one found.
- The installer keeps one backup per replaced file instead of adding one on
  every upgrade, `uninstall.sh` removes them with the files, and a source build
  removes the build directories of earlier builds.
- The Debian package byte-compiles its runtime in `/usr/lib/oscmix-desk`; its
  `py3compile` call named no directory and compiled nothing.
- Backend peer credentials are read as unsigned uid and gid.
- `--list-profiles` counts channel settings, not sections.
- Tests that bind Unix sockets no longer fail when `TMPDIR` is long.

### Internal

- The release workflow refuses software and hardware evidence recorded
  against another backend patch series, and hashes `patches/`, `service/`
  and `desktop/` with the other installation files. Changes there now also
  trigger the distribution workflow.
- Upgrade and rollback checks start from 0.8.0, which is also added to the
  installer upgrade test.
- The backend protocol's request, event, status, role and source numbers are
  named once, in `oscmix_desk.protocol`, and a test compares them with the
  backend's `control.h`.

## 0.8.0 -- 2026-09-29

### Changed

- Repair and later reload/resume checks keep every remembered value (volume,
  mute, phase) after a session's first application, even when the device does
  not report it. A new session and an explicit profile or `--no-profile`
  selection still write the declared starting values. `[pin] input.stereo` and
  `output.stereo` choose the policy of route links.
- The desk and the upstream GTK mixer share one backend over a local control
  socket. Both receive device reports, and a desk operation holds the backend
  until its read-back is done, so mixer edits cannot interleave with it. The
  old UDP-only backend is refused; backend, ALSA bridge and GTK mixer are built
  from a fixed patch series and must be upgraded together.
- `--status --json` reports schema 2: the control socket replaces the removed
  receive-port section.
- Playback link flags are backend state, not device state: they are written
  on every apply, like the playback matrix, and no longer awaited or counted
  as verified.
- Resume reloads wait until the user services have been thawed after sleep.

### Fixed

- A later contradictory or invalid report revokes an earlier confirmation,
  including at the end of an OSC bundle; a wrong or unconfirmed link stops the
  writes that depend on it.
- A malformed OSC delivery invalidates the operation instead of confirming a
  partial prefix.
- Lost MIDI input or a MIDI hangup ends the backend operation before further
  reports or writes are used. The ALSA bridge asks for the largest sequencer
  input pool; the default one overflowed during device refreshes.
- Input-mix reports are withheld until all their dependencies were observed.
- An invalid nested channel number is a configuration error, also on reload.
- PipeWire target names containing quotes or backslashes are encoded exactly.
- Native reloads wait until the session can handle SIGHUP.

### Added

- OpenRC (Alpine) and runit (Void) supervision, a NixOS package and module,
  and Fedora Silverblue installation by RPM layering.
- Native packages for Debian 13 and Ubuntu 26.04.
- Signed APT and RPM repositories with a subscription helper that refuses
  expired or revoked signing keys.

## 0.7.3 -- 2026-09-24

### Added

- `oscmix-session --status [--json]`: a read-only diagnosis of configuration,
  installation, device, backend, playback mode and mixer.
- `--dry-run --profile NAME` names previously declared routes the target
  profile leaves undeclared and the link changes it causes.
- Verification summaries separate matching values, kept remembered values,
  differing pinned values, missing reports and unreportable settings.
- Optional `oscmix-desk-gtk` packages with the upstream GTK mixer.

### Fixed

- The latest report in a read-back window decides a register's result.
- The launcher checks the GTK executable, schema and connection before
  starting a service and reuses a matching manual session.
- The GTK mixer builds with the selected C compiler (openSUSE Leap 16).

## 0.7.2 -- 2026-09-24

### Added

- `install.sh --check` (read-only preflight) and `--manual` foreground mode;
  source and native installations share one payload.
- `oscmix-setup` for explicit per-user setup, migration from a source
  installation and recovery; activation stays opt-in.

### Fixed

- The active USB playback mode of the UCX II is checked before writing and
  before every apply phase; an idle stream is reported as unvalidated.

## 0.7.1 -- 2026-09-23

### Fixed

- Mono routes unlink both the source and the destination pair.
- `level = -65` keeps digital mute on unlinked stereo routes.
- Values are compared in their register encoding; non-finite and fractional
  integer values are refused; exports keep sub-tenth precision.
- The installer compares `HOME` and `XDG_CONFIG_HOME` before touching the
  service.

### Documentation

- The UCX II's front headphones are outputs 7/8. Room EQ delay is in OSC units,
  not seconds.

## 0.7.0 -- 2026-09-22

### Changed

- Releases carry a reproducible source archive, checksums and a GitHub build
  attestation.
- A profile that names another interface or port is refused.
- A desk is validated for the interface `--device` names.
- A dry run shows its plan without the interface.
- A start reports a firmware that differs from the measured one.

### Fixed

- A switch that fails part of the way reports what was and was not written.
- A stale backend is only signalled through a pidfd after its identity is
  checked again.
- An interrupted installation completes when run again.

## 0.6.11 -- 2026-09-19

- A receive port that cannot be bound is no longer reported as busy.
- A profile is validated for the desk's device.
- A running session does not apply a desk that names another machine.
- `--device` and `--osc-port` are refused with profile actions.
- `--pipewire-sinks` tolerates PipeWire objects without properties.

## 0.6.10 -- 2026-09-17

- A second session no longer stops the running session's backend.
- Switching the profile of another desk does not reload the unit.
- Conflicting actions and `--profile ''` are refused; section order in a
  config no longer matters.
- Ctrl-C and other reachable errors exit with a message, not a traceback.
- A USB device the kernel has not authorized is named at start.
- Route names with quotes work in generated PipeWire sinks; a relative
  `XDG_CONFIG_HOME` is ignored.

## 0.6.9 -- 2026-09-16

- The interface (serial, sequencer client, lock) is resolved once, and a
  switch writes only to that interface's backend.
- `[device] serial` selects among identical interfaces.
- A start that cannot take the device lock fails. The lock directory
  `/run/oscmix-desk` belongs to the group `audio`: **add the desk's user to
  `audio`** when upgrading. Symlinks and FIFOs at the lock path are refused.
- An uninstall in a scratch home leaves the system files alone.

## Earlier releases

Releases before 0.6.9 are described in their release notes on GitHub.
