# oscmix-desk

[![CI](https://github.com/relative23/oscmix-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/relative23/oscmix-desk/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)

**Your RME Fireface UCX II, described in a text file.** Write down what the
desk should look like -- routing, faders, EQ, dynamics, reverb, the clock --
and oscmix-desk applies it whenever the interface is plugged in or the
machine boots, then reads the state back from the device.

It builds on [oscmix] by Michael Forney, which speaks the Fireface's MIDI
SysEx protocol and provides a GTK mixer similar to TotalMix FX. oscmix-desk
adds the declarative desk, profiles, verification and the Linux integration.

The latest release is **0.10.2**.

## Features

| | |
|---|---|
| `routing.conf` | routes with level and pan, faders, per-channel state, FX send and return, EQ, room EQ, dynamics, low cut, auto level, crossfeed, reverb, echo, control room, clock, output mirrors and loopback |
| `--diff` | what an apply would change, without changing it |
| `--dump-config` | the reported device state exported as config; `--include-written` adds the playback routes desk last wrote, marked unconfirmed |
| `--snapshot` | every register the device reports |
| `--status [--json]` | read-only diagnosis of installation, device, backend and mixer |
| profiles | named alternatives, switched in one operation with a stated outcome; `--capture NAME` saves the current desk as one, `--diff-profile A B` compares two without the device |
| `[pin]` | per-option choice whether the config or the mixer wins after the first write |
| `[desk]` | `base` makes a desk the whole matrix (TotalMix "Reset Mix", DAW mode); `enforce = watch` reconciles when a report contradicts a pinned value; `peak-safe = true` quiets a switch |
| `--pipewire-sinks` | named outputs ("Monitors", "Headphones") in the desktop's sound settings |
| service integration | systemd user service, udev hotplug and resume; OpenRC, runit, NixOS and Fedora Silverblue |
| mixer | the desktop app, a mixer window of its own (in development), can stay open; desk operations and mixer edits do not interleave |

## Requirements

- Linux with ALSA; a Fireface UCX II in class-compliant mode
- Python 3.12 or newer (standard library only)
  CI covers 3.12 through 3.15.
- To build the backend: `git`, `make`, a C compiler, `pkg-config` and the ALSA
  headers

```sh
sudo apt install build-essential git pkg-config libasound2-dev  # Debian/Ubuntu
sudo dnf install gcc make git pkgconf-pkg-config alsa-lib-devel # Fedora
sudo pacman -S --needed base-devel git alsa-lib                 # Arch
```

## Install

From a [verified source release](docs/RELEASE-ARTIFACTS.md):

```sh
./install.sh --check
./install.sh
~/.local/bin/oscmix-session --dry-run --timeout 0
```

The first installation does not start anything. Review `~/.config/oscmix/routing.conf`,
then enable automatic operation with `./install.sh --no-build --enable`.
From 0.9.0, `./install.sh --disable` stops automatic operation and blocks
hotplug starts while keeping the installed desk.
Native packages, signed package repositories, OpenRC/runit, NixOS and
Silverblue are covered in the [installation guide](docs/INSTALLATION.md).
Read the [upgrade notes](docs/UPGRADING.md) before upgrading an existing desk.

The installer also installs the mixer window, the
[desktop app](#desktop-app-in-development), with its menu entry. Its toolkit is the
Slint wheel that `packaging/slint-wheels.json` pins by hash: downloaded from PyPI once
(about 40 MB, kept in `~/.cache/oscmix-desk`), or given as a file with
`--slint-wheel FILE`. `--without-app` leaves the app out. Releases up to 0.10.2 built
the GTK mixer of oscmix and installed it with a launcher (`oscmix-launch`) and a menu
entry; the installer no longer does, and an upgrade removes all of them.

The user running the desk must be in the `audio` group.

## Configure

Edit `~/.config/oscmix/routing.conf`:

```ini
[route:main-out]          # rear line outputs 1/2
playback = 1/2
output = 1/2

[route:monitors]          # speakers on rear outputs 5/6
playback = 1/2
output = 5/6
level = 0.0               # mix gain in dB (0 = unity, -65 = mute)

[input:3]
gain = 12.0
hi-z = true

[eq:input:3]
enabled = true
band1freq = 80
band1gain = -3.0
band1type = Low Shelf

[clock]
source = Internal
```

Apply with `systemctl --user restart oscmix.service`. Values are checked
against the device's bounds before anything is sent. The shipped
[example](config/routing.conf.example) documents every section.

A config is a **partial** desired state: omitting a route does not mute it.
The UCX II's front headphones are outputs 7/8.

The config is the first of: `--config FILE`, `$OSCMIX_CONFIG`,
`$XDG_CONFIG_HOME/oscmix/routing.conf` (or `~/.config/oscmix/routing.conf`),
`/etc/oscmix/routing.conf`. Profiles live in `profiles/` beside it. Other
options: `--device NAME` and `--timeout SECONDS` for the interface search,
`--dry-run` to print what would be sent, `--pipewire-target NODE` for
`--pipewire-sinks` when auto-detection picks the wrong node, and `--verbose`
for debug logging. `--version` prints the runtime version. `--osc-port` is
still accepted from old unit files and selects nothing.

`--strict` refuses unknown or unsupported sections and an unusable active
profile instead of ignoring them or choosing another desk.
`oscmix-session --check` strictly validates the main config, all profiles
and the stored selection offline, with no device access. See
[the upgrade notes](docs/UPGRADING.md#upgrading-to-090).

`fx = -30.0` sets the FX send in `[input:N]` and the FX return in
`[output:N]`. The range is -65..0 dB; the
backend rounds to 0.1 dB. Omitted FX is left alone. Declared values are
written on initial application or explicit profile selection, then
remembered unless `[pin] input.fx = pin` or `output.fx = pin` overrides it.

Output sections also accept `pan = -25` for output balance, using integers
from -100 to 100. DEVICE feedback is verifiable. Balance is written on
initial application or explicit profile selection and remembered later;
`[pin] output.pan = pin` enables repair to the declared value. Linked
partners follow an output-pan change. This is separate from route pan.

Input sections accept `msproc = true` or `false` for M/S processing,
with verifiable DEVICE feedback. The starting value is remembered;
`[pin] input.msproc = pin` enables later repair. Linked partners follow
an M/S change; unlinked inputs 13/14 were measured independently.
These measurements confirm the register flags and restoration; they
do not qualify acoustic M/S decoding or cold-start completeness.

UCX II inputs 1–4 accept `autoset = true` or `false`. The flag is remembered
after its initial value. Later repair preserves gains owned by declared or
live AutoSet, including linked partners; missing dependency feedback also
withholds gain writes. Explicit `input.gain = pin` conflicts with declared
AutoSet-on for an affected gain and is refused before device access.
An initial or explicit gain change requires fresh AutoSet-off feedback.
Declared `autoset = false` is written and read back first; AutoSet-on is
written after gains. An already active, omitted AutoSet is never disabled
implicitly. Measurements cover warm linked flags and restoration, without
testing overload-driven gain reduction or acoustic protection.

`[output:N] loopback = on` makes capture channel N carry output N instead of
input N, taken after Room EQ and before the output fader; the device never
reports it, so it stays unverified. Room EQ delay is set in milliseconds,
`[roomeq:output:N] delay = 2.5 ms`, from 0 to 42 ms, the device's range.
Room EQ runs on at most 16 output channels and Crossfeed on at most 4 stereo
outputs: a config that declares more is refused when it loads.

### Who wins: pin and remember

Every setting is either **pinned** -- the config wins and is re-sent if the
device disagrees -- or **remembered** -- written at the start of a session,
after which the mixer wins. Routing, channel links, `reflevel`, `gain`,
`hi-z` and `volumecal` are pinned; `volume`, `mute`, `phase`, `fx`, output
`pan`, `msproc`, `autoset` and `loopback` are remembered. Override per
option:

```ini
[pin]
output.volume = pin
input.gain = remember
```

Pinning does not snap a value back while you work: the device reports
changes only when asked, so the desk insists during its read-back after a
start, a reload or a resume. Remembered values are never reset by those
later checks. The playback mix matrix is re-established on each start: the
UCX II reports it to no client in any state tested, and TotalMix FX does not
read it back either but keeps its own copy. The desk keeps what it wrote, and
`--status` says whether the matrix is known from a CC Mix preset,
re-established by the desk, or unknown.
`[desk] enforce = watch` in routing.conf goes one step further and
reconciles as soon as a report that contradicts a pinned value arrives -- a
change at the front panel or a link change, which the device announces
itself, or any value in a state dump another client asks for.

## Profiles

Profiles are variants of `routing.conf` in `~/.config/oscmix/profiles/`:

```sh
oscmix-session --list-profiles
oscmix-session --profile tracking
oscmix-session --dry-run --profile tracking   # preview, writes nothing
oscmix-session --no-profile                   # back to routing.conf
```

A switch validates the whole profile before writing and reports one of:
applied and verified, applied with settings the backend cannot report,
refused (nothing written), or written in part (with the paths). The active
profile is remembered and applied again after a restart, replug or resume.
Leave `[osc]` and `[device]` out of profiles; they come from `routing.conf`.

## Named outputs (PipeWire)

```sh
mkdir -p ~/.config/pipewire/pipewire.conf.d
oscmix-session --pipewire-sinks > ~/.config/pipewire/pipewire.conf.d/oscmix-sinks.conf
systemctl --user restart pipewire wireplumber
```

One sink per stereo output pair, named after the first route that targets
it -- any route with a two-channel `output`, an input-monitoring route
included. The sink plays into the device's playback channels with that
pair's numbers, so it is heard only where a route sends them to the pair
(`playback = output`); the generated file names each pair that lacks one.

## Troubleshooting

```sh
systemctl --user status oscmix.service
journalctl --user -u oscmix.service -e
oscmix-session --status
```

See [troubleshooting](docs/TROUBLESHOOTING.md) and
[status and the mixer](docs/STATUS.md).

## Desktop app (in development)

![The desktop app with its example desk](docs/img/oscmix-desk-app.png)

A mixer window of oscmix-desk's own is being built in `src/oscmix_desk_app/` with
[Slint](https://slint.dev): channel strips in three rows, a toolbar with undo and the
output the mix is made for, snapshots, groups and layouts, the interface's recorder as it
reports it, panels for a channel's
settings, equalizer and dynamics, panels for the reverb and the echo and for the control
room (Speaker B, the external input, Mute FX and talkback are done by the app, since the
interface has none of them), a matrix of every send, windows for the effects, the room
correction, the device, the preferences and the recorder's files, a window that holds
the desk the service applies against what the interface reports (see below), a menu bar
with keys for the commands, a
menu on every strip (right button) and a status bar. The window opens in a size that
fits the screen: the app asks the desktop how much room it has beside the bars, on
Wayland and on X11, and takes about 1700 x 1000 pixels on Full HD, up to 1940 x 1300 on
a larger screen, and on a small laptop nearly all of it, with the picture drawn a little
smaller (12 % on 1366 x 768) so that nothing is cut off. `--size 1440x900` asks for a
size of its own, and by hand the window can be as small as 960 x 768. In a low window
the fader comes first: a strip leaves out its knobs before its fader would have less way
than its cap is long, and the scale beside it keeps only the numbers that have room. A
row that is wider than the window moves by a sideways wheel, by Shift and the wheel, and
by the bar at its foot; the effects and the control room stay in view at the right. Two
rows (View menu) give every strip more height. A value can be typed: a click on the
level below a fader opens it as a field, and Return or a digit on a knob or a fader that
has the keyboard opens one there (`-12,5`, `2.8k`, `L30`, `-inf`; Return sets it, Escape
keeps the old value). The package `oscmix-desk-app` installs it beside the service's
package, and `./install.sh` beside a source installation; no release carries it yet.
From a checkout:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-app.txt
.venv/bin/python bin/oscmix-desk-app          # the interface of this desk
.venv/bin/python bin/oscmix-desk-app --demo   # example data, no interface
```

`oscmix-desk-app` is the command the package installs, with the exactly pinned Slint
beside the app and the notices of Slint's components among its licenses. The package is
built with the service's (`scripts/build-package.py --with-app`, see
[Installation](docs/INSTALLATION.md#building-a-native-artifact)) and needs exactly that
one beside it. It asks for the libraries the toolkit opens for a window, and it takes
the place of the GTK companion `oscmix-desk-gtk` of the releases up to 0.10.2, which an
upgrade to service and app replaces (with APT by a transitional package of that name,
which needs the app and can be removed afterwards). The
window carries the application's name `oscmix-desk-app`, so a desktop knows it and its
entry in the menu as one. The app brings its own font, Archivo, and draws every text with
it, whatever fonts a system has. The system's libraries still draw the letters, so small
texts stand a little differently from one distribution to the next.

Started plainly it connects to the backend the service runs for the interface, as a
client beside the desk. It reads the interface and builds its
desk from what it reports, writes what a hand changes, follows what the interface or
another program changes, shows the interface's meters (a pair's two channels as two bars
in one meter), and waits while a desk operation
(a start, a reload, a profile switch) owns the interface; its changes go out afterwards.
The app writes nothing when it connects, with one exception: where an app that was killed
left a solo or a control room key on the interface, the next start puts the kept mix back
(see below). The read it asks for is the backend's refresh,
in which the backend itself writes back, at the level reported, every mix cell the
interface reports and the backend has not confirmed. F5 (Device menu) asks for that read
once more: what the interface holds and the app did not know shows afterwards. The status
bar says which interface
it stands before, or why there is none (the interface is not found: not connected, switched
off or not in class-compliant mode; or it is found and `oscmix.service` is not running); the
app looks again by itself. The app starts no service on its own: where `oscmix.service` is
enabled and stopped, a key "Start service" in the status bar (and a line of the Device menu)
starts it, and the app finds its backend at once. The lamp beside it is red
without an interface, amber while the interface is read or set by a desk operation, and
green when the app is ready.

The Desk window (the toolbar's key `Desk`, or the Desk menu) shows the desk in effect:
routing.conf or the remembered profile, with its file. Every register it declares stands in
a line with the desk's value, the interface's and how the interface holds it, judged as
`oscmix-session --diff` judges it: it matches; it differs, and AutoSet, REMEMBER (until the
next start or a switch) or PIN (a reload writes it again) keeps the difference; it is
missing from the reports; or the interface never reports it, so every apply writes it
again. Filters keep what differs, what AutoSet keeps, what is never reported and what the
desk pins. The window follows the files and the interface while it is open; looking
writes nothing. Under the facts, `Switch` uses the desk chosen beside it as `oscmix-session
--profile NAME` (or `--no-profile`) does, `Reload service` has the running service read its
desk again, and `Read again` reads the interface again. The first two ask first, with what
the interface holds against that desk now, and what they came to stays under the keys in
the command line's words, with a lamp: green as asked, amber with something to know, red
when nothing or only part was written. No desk is switched while a solo or a control room
key of the app is on. The keys in the list's title change its page: `Compare` holds two
desks against each other as `oscmix-session --diff-profile` does, without the device,
each register they set differently in a line with what a switch from the first to the
second does with it (writes the second value, writes one the first left alone, leaves the
first standing, or holds the same value under another policy); `Check` checks
routing.conf, every profile and the stored selection as `oscmix-session --check` does and
lists the files it found valid, or says why it refused. The Desk menu opens the window at
either page. A press on a line of the first page chooses it, and two keys under the list act
on it: `Use desk` sets the desk's value on the interface through the app, as a hand would
(one step that Undo takes back); `Save live` writes the interface's value into the desk's
file, in place of the value on that line and nothing else, and the running service uses it
once it reads its desk again (`Reload service`). Both ask first. A value made by a route or
by the desk's base is changed in the file by hand (the Desk files window below), and a link
by a strip's `Stereo` key.
`Save as profile…` beside the facts (or the Desk menu) keeps what the interface holds as a
new profile, as `oscmix-session --capture NAME` does: every value it reports, AutoSet's
gains as comments, and the playback sends the interface never reports as the service or the
app wrote them last. It asks for a name (one of the day is proposed), replaces no file, and
the chooser then holds the new profile, ready to switch to. What the profile leaves out is
said: an input cell of the mix that no route can say (pan, balance or the pairing of the
channels), which a switch to that profile silences, and the playback sends when neither
the service nor the app wrote one. No profile is made while a solo or a control room key of
the app is on, or before the interface was read.

The Desk files window (a line of the Desk menu, or a press on a file of the `Check` page)
shows routing.conf and every profile as text, to edit: `Check` says whether the edited file
loads and whether every profile still loads on an edited routing.conf, `Save` (or Ctrl+S)
asks the same and then replaces the file whole, and `Revert` shows the file on disk again
and keeps the edit for `Restore edit`. A save is refused, and the edit kept, when a desk
would load worse than before or when another program changed the file meanwhile; the running
service uses a saved file once it reads its desk again. An edit stays while another file is
shown or the window is shut, and `Quit` (Ctrl+Q) stops once to name one that is not saved. A
close by the desktop, such as the title bar's key, does not: such an edit is lost. The
list's last line, `Interface as config`, is the text `oscmix-session --dump-config` writes,
of what the app heard, on request with the writes as `--include-written` adds them, to read
and copy.

What to know before using it on a real interface:

- Until the interface has been read the window shows a desk as the app assumes it, and
  the status bar marks it `Not read yet`. What a hand sets there is written nowhere; the
  first read takes its place, and the bar says so.
- The interface never reports its playback mix or a channel's name. The app starts both
  as it assumes them (playback sends silent) and writes them only when a hand changes them.
- Linked channels are one strip. What a hand sets on it is written to both channels; where
  the two differ on the interface the strip shows the first, and nothing is evened out
  until a hand touches that value. An input gain is the exception, because the interface
  keeps one per channel in a linked pair too (a UCX II was read with 45 dB and 0 dB in one
  pair): the strip's knob shows the first channel's gain and names the second's beneath it
  where it differs (`R 0 dB`, in the settings too), a turn moves both by the same amount,
  and a double-click brings both to zero. The phase is each channel's own as well: a pair's settings have a
  key for each side (`Phase L`, `Phase R`), and the key at the strip turns both and is lit
  on one half while only that side is turned.
- The key `Stereo` in a strip's settings links the channel with the one beside it (an odd
  channel with the next), or parts the pair. The link is the interface's to hold: the app
  writes it, reads the interface anew and builds its desk from what the interface says
  then, so the strips change a moment after the press. A link is no step of the history;
  the steps before it and the snapshots end there, because they were of the desk before,
  while groups, layouts, hidden channels and open panels go with their channels. No link
  is changed while a solo or one of the app's control room keys is on, and the main out,
  the phones' output and the second pair of speakers stay pairs. After a link of playback
  channels the sends of the strips that changed start silent, as every playback send the
  interface never reports. It has not been tried on an interface.
- Solo, Speaker B, the external input, Mute FX and talkback are done by the app: they
  reach the interface as levels of the mix. When the app closes, or is asked to end, it
  writes the mix back as it is kept. A process that is killed cannot do that, so the app
  notes on disk what stands in the mix's place (`~/.local/state/oscmix-desk/app/`, or
  under `XDG_STATE_HOME`), before the value goes out. The next start reads the interface,
  finds the note and puts each kept value back where the interface still holds what the
  app had put there, and where the interface never says the value (the playback mix); the
  status bar says so. A value somebody has set since stays, and when every value the
  interface can be asked for was set anew, nothing is put back. A second window of the app
  on the same interface keeps no note and puts nothing back.
- The app keeps its preferences between two runs in
  `~/.config/oscmix-desk/app/preferences.json` (or under `XDG_CONFIG_HOME`): for itself the
  peak hold, the RMS bars, whether the playback row is hidden and the record view; for
  each interface the
  output of the phones, the second pair of speakers, the inputs of the external input and
  of talkback, the external input's gain and talkback's dim, and what its desk has beside
  the mix: the names given to channels, the hidden channels and the six layouts, the
  members of the groups and the snapshots. The file is written when one of them changes.
  A channel is kept by where its strip begins, so it follows a link made elsewhere; a
  snapshot comes back only to a desk whose channels are linked as they were and only as
  the app wrote it. A kept name is taken as the interface's own: the interface never
  reports its names, and the app writes none of them when it connects. The four switches
  and whether a group is on are not kept and start off. One thing follows: a
  second pair of speakers that was kept rests again as soon as the interface has been
  read, so a mix of its own on that pair is silenced then, without a hand asking, and
  comes back when the app closes. The example desk (`--demo`) keeps nothing.
- A change at the interface ends the steps Undo could take back: taking one back would
  undo what the interface or another program did.
- It has been tried on one UCX II: the window showed what the interface reported, and a
  mute and a volume step on one pair reached the interface and were taken back by Undo.
  Meters with a signal, long runs and a second mixer window beside it were not tried.
- The device window shows what the interface says of itself: its clock (source, sample
  rate, the three word clock switches), the options of the box (optical out, SPDIF
  format, class-compliant mode and mix, standalone ARC and MIDI, the keys) and its DSP
  (version, load). The app sets none of them: they describe the installation, and
  `routing.conf` does, in `[clock]` and `[hardware]`. A value the interface has not said
  reads `Not reported`.
- The side column shows the interface's recorder (DURec) as the interface reports it: its
  state, the time, the chosen file with its length, sample rate and channels, the
  medium's free space and the load or the errors of its USB connection. Six keys stand
  under it: the file before and the file after, stop, play or pause, record and delete.
  A key that can do nothing now stands dimmed and says what it lacks; ending a recording
  and deleting a file are asked about first; a command cannot be undone, and what it did
  is what the interface reports afterwards. The choice of a file is taken by every
  backend. Play, stop, record and delete need a backend that passes them on to the
  interface and says so (`/durec/commands`): the backend of this tree does (patch 0022),
  the backend of 0.10.2 does not, so before that one those four stand dimmed. A record
  first sets the interface's clock to the computer's local time. The interface records
  the channels marked for recording. The record view (the key `Rec view` in the
  recorder's heading, or the View menu) gives every input and output a `REC` key that
  sets the mark, for both channels of a pair; a mark is no step of the history and no
  part of a snapshot. With no channel marked a record starts nothing on the interface,
  so the record key stands dimmed then and says so. A window lists the files of the
  medium (the key `Files` in the recorder's heading, or the Device menu) with each file's
  length, sample rate and channels, and says in what order the interface plays; a press
  on a line chooses that file while the recorder stands still. The interface reports
  its recorder only when something changes; the backend of this tree tells an app that
  connects how the recorder stands (patch 0021). The backend of 0.10.2 does not: before it
  an app started after the last change reads `Not reported` until the recorder's state
  changes again.

The service and the command line do not need the app: they stay on the standard library.

## Other Fireface models

Only the UCX II is supported. The pinned backend cannot operate a Fireface
802; its entry here only validates channel numbers.

## Documentation

- [Installation](docs/INSTALLATION.md), [upgrading](docs/UPGRADING.md),
  [package repositories](docs/PACKAGE-REPOSITORIES.md), [Silverblue](docs/SILVERBLUE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md), [status and the mixer](docs/STATUS.md),
  [security model](docs/SECURITY-MODEL.md), [verifying releases](docs/RELEASE-ARTIFACTS.md)
- [Architecture](docs/ARCHITECTURE.md), [OSC interface](docs/OSC-PROTOCOL.md),
  [backend control protocol](docs/BACKEND-CONTROL.md),
  [numeric values](docs/NUMERIC-CONTRACT.md), [register addresses](docs/register-addresses.md),
  [feature layers](docs/FEATURE-SURFACE.md)
- [Contributing](CONTRIBUTING.md) and the [changelog](CHANGELOG.md)

## Uninstall

```sh
./uninstall.sh          # keeps ~/.config/oscmix
./uninstall.sh --purge  # removes the config too
```

## Credits and license

The protocol work is done by [oscmix] (ISC license). oscmix-desk is free
software under the GNU General Public License, version 3 or (at your option)
any later version, and comes without any warranty: the notice is in
[COPYRIGHT](COPYRIGHT), the license in [LICENSE](LICENSE). Releases up to
0.10.2 were published under the MIT license and stay under it. The changes to
oscmix in [`patches/`](patches/README.md) are offered under ISC, oscmix's own
license, so that oscmix can take them. The backend and mixer built from oscmix
include its `intpack.h`, which is under the Unlicense, so the packages
declare GPL-3.0-or-later, ISC and Unlicense. The desktop app's font, Archivo, is
under the SIL Open Font License 1.1
([OFL.txt](src/oscmix_desk_app/ui/fonts/OFL.txt)). A package of the desktop app
holds the Slint toolkit, which it takes under the GNU General Public License,
version 3; the notices of Slint, of its components and of the code inside its
binary are in [packaging/slint-notices.txt](packaging/slint-notices.txt). Every
release that ships the app offers that Slint's source beside its packages, as the
asset `slint-<version>-source.tar` ([release artifacts](docs/RELEASE-ARTIFACTS.md)).

[oscmix]: https://github.com/michaelforney/oscmix
