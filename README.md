# <img src="desktop/oscmix.svg" alt="" width="40" height="40" align="absmiddle"> oscmix-desk

[![CI](https://github.com/relative23/oscmix-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/relative23/oscmix-desk/actions/workflows/ci.yml)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)

**A native Linux mixer for the RME Fireface UCX II.** Build separate monitor
and headphone mixes, adjust the hardware DSP and have the service recall your
saved mix at boot or whenever you reconnect the interface.

**[Watch the tour (1:55)](#mixer-tour)** ·
**[Try it without hardware](#try-it-without-hardware)** ·
[Install for the UCX II](#install)

![Monitor mix at 48 kHz with 32 compact channel strips, those that belong together marked in one colour, active meters and a green Fireface UCX II connection indicator](docs/img/oscmix-desk-app.png)

## Mixer tour

https://github.com/user-attachments/assets/0a57ab6f-c4f4-436a-9c4c-b32da09916a3

The tour runs the real app on a simulated UCX II with example signals. It covers
separate headphone and monitor mixes, fader groups, channel colours, the routing
matrix, channel DSP, effects, Room EQ, the control room keys, snapshots, the USB
recorder, desk files and reconnecting the interface.

GitHub starts the video muted, so turn on its sound. The music follows what the desk
does on screen. It was produced for the film and is not a recording of the interface.

[Download the tour (MP4, 10 MB)](https://raw.githubusercontent.com/relative23/oscmix-desk/main/docs/img/oscmix-desk-tour.mp4)

## Try it without hardware

If you have the desktop app installed, start the demo with one command.

```sh
oscmix-desk-app --demo
```

The demo opens an example desk with simulated meters. It needs no service
and leaves any connected interface untouched.

<details>
<summary>Run the demo from source on x86-64 Linux with Python 3.12 or newer</summary>

On a Linux desktop with Git, Python and `venv`, install the app's toolkit in
a local virtual environment. No backend build or system installation is needed.

```sh
git clone --depth 1 https://github.com/relative23/oscmix-desk.git
cd oscmix-desk
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-app.txt
.venv/bin/python bin/oscmix-desk-app --demo
```

</details>

**Routing matrix.** Click **Phones** in the output row and lower the **Vocal Mic**
fader. **Guitar DI** moves with it because both belong to group **F1**.
Open **Matrix** and read across the first row. The headphone send changes
while the monitor send stays at −6 dB.

![Vocal Mic in the routing matrix, with Phones at −12.5 dB and Monitors at −6 dB](docs/img/oscmix-desk-matrix.png)

**Channel DSP.** Back in **Mixer**, click **EQ** and **D** on **Vocal Mic**.
Drag the green point to move the middle EQ band, then lower the compressor
threshold and watch the curve change.

![Vocal Mic, marked in orange, and its equalizer and dynamics panels with the middle band at 1.41 kHz and compressor threshold at −28 dB](docs/img/oscmix-desk-dsp.png)

## Automatic recall on reconnect

With a real UCX II and the [service enabled](#install), reconnecting the
interface starts the service and reapplies `routing.conf` or the
[active profile](#profiles). The mixer window can stay closed. Save changes
you want to keep in the [desk or a profile](docs/DESKTOP-APP.md#the-desk-in-the-app).

In the UCX II power-cycle test cited at the end of the tour, the service
started automatically and all 2,241 comparable device values matched their
pre-disconnect readings.

The latest release is **0.12.1**.

## Features

| | |
|---|---|
| `routing.conf` | routes with level and pan, faders, per-channel state, FX send and return, EQ, room EQ, dynamics, low cut, auto level, crossfeed, reverb, echo, control room, clock, output mirrors, loopback, channel names, recorder marks and play tracks, channel colours for the app |
| `--diff` | what an apply would change, without changing it |
| `--dump-config` | the reported device state exported as config; `--include-written` adds the playback routes, names and loopback that were written last, marked unconfirmed |
| `--snapshot` | every register the device reports |
| `--status [--json]` | read-only diagnosis of installation, device, backend and mixer |
| profiles | named alternatives, switched in one operation with a stated outcome; `--capture NAME` saves the current desk as one, `--diff-profile A B` compares two without the device |
| `[pin]` | per-option choice whether the config or the mixer wins after the first write |
| `[desk]` | `base` makes a desk the whole matrix (TotalMix "Reset Mix", DAW mode); `enforce = watch` reconciles when a report contradicts a pinned value; `peak-safe = true` quiets a switch |
| `[remote]` | a tablet with TouchOSC or your own program works the mixer over OSC with oscmix's addresses, off by default ([guide](docs/OSC-REMOTE.md)) |
| `[app]` | `updates = off` keeps the desktop app from asking GitHub for a newer release ([guide](docs/DESKTOP-APP.md#a-newer-version)) |
| `--pipewire-sinks` | named outputs ("Monitors", "Headphones") in the desktop's sound settings |
| service integration | systemd user service, udev hotplug and resume; OpenRC, runit, NixOS and Fedora Silverblue |
| desktop app | a mixer window with every send, EQ, dynamics, effects, meters and the recorder; compares, switches and edits desks, with a form for the clock, hardware options, pins, mirrors and remote control; says when a newer version is out and installs it at a press; can stay open while the service works |

## Requirements

These requirements apply to the service and its hardware backend.

- Linux with ALSA; a Fireface UCX II in class-compliant mode.
  Its MIDI IN and MIDI OUT stay free for other programs. Both are tested on a UCX II
  with a cable from one to the other, also while oscmix-desk changes settings.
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
On Debian and Ubuntu, upgrading the former GTK mixer installs the desktop app
through a [transitional package](docs/PACKAGE-REPOSITORIES.md).
Read the [upgrade notes](docs/UPGRADING.md) before upgrading an existing desk.

The installer also installs the [desktop app](#desktop-app) with its menu entry. The
app's toolkit is the Slint wheel that `packaging/slint-wheels.json` pins by hash:
downloaded from PyPI once (about 40 MB), or given as a file with `--slint-wheel FILE`.
`--without-app` leaves the app out.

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
`name = Guitar` in an input or output section names the channel at the interface,
in up to 11 plain ASCII characters, and `record = true` marks it for the
interface's recorder. `playchan = 5` plays track 5 of a take there, 0 none; on
a linked pair one line on either channel is enough, and the pair plays tracks 5
and 6. The interface reports the marks and the tracks, never the names, so a name
stays unverified as loopback does.

`colour = blue` in an input, playback or output section marks the channel in the desktop
app, in grey, red, orange, yellow, green, blue or pink. Nothing is written to the
interface for it.

Room EQ runs on at most 16 output channels and Crossfeed on at most 4 stereo
outputs: a config that declares more is refused when it loads.

### Who wins: pin and remember

Every setting is either **pinned** -- the config wins and is re-sent if the
device disagrees -- or **remembered** -- written at the start of a session,
after which the mixer wins. Routing, channel links, `reflevel`, `gain`,
`hi-z` and `volumecal` are pinned; `volume`, `mute`, `phase`, `fx`, output
`pan`, `msproc`, `autoset`, `loopback`, `name`, `record` and `playchan` are
remembered.
Override per option:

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
applied but read back with other values (with the paths), refused (nothing
written), or written in part (with the paths). The active
profile is remembered and applied again after a restart, replug or resume.
Leave `[osc]`, `[device]`, `[remote]` and `[app]` out of profiles; they come
from `routing.conf`.
The desktop app switches, saves, edits, renames and removes profiles too.

## Named outputs (PipeWire)

```sh
mkdir -p ~/.config/pipewire/pipewire.conf.d
oscmix-session --pipewire-sinks > ~/.config/pipewire/pipewire.conf.d/oscmix-sinks.conf
systemctl --user restart pipewire wireplumber
```

The interface's sound card needs its `pro-audio` profile for this, which shows
all channels as one device; the HiFi profile splits them by connector, and a
pair it keeps elsewhere is refused
([how to change it](docs/TROUBLESHOOTING.md#9-named-sinks-silent-fireface-missing-from-the-sink-list)).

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

## Desktop app

`oscmix-desk-app` is the mixer window, drawn with [Slint](https://slint.dev): three rows
of channel strips, panels for each channel's settings, equalizer and dynamics, the
effects, the control room, a matrix of every send, snapshots, groups, layouts and the
interface's recorder. On X11 the app checks that the reported monitor fits
inside the X screen before choosing the window size.

Run `oscmix-desk-app` for the connected interface or
[try the example desk](#try-it-without-hardware).

To hear one microphone in both ears, right-click its input strip and choose
**Monitor on Phones 7/8**. The app selects the headphone mix. Adjust the mic's
input fader there to set the listening level. Choose the same command to turn
it off. Other sends, input gain and output volumes stay where they were.

To start with the microphone centered in the headphones, add this route to
the active desk. It separates inputs 1 and 2 and links outputs 7 and 8.

```ini
[route:voice]
input = 1
output = 7/8
level = -12
```

Existing sends to speakers remain active unless you mute them separately.
See [direct monitoring](docs/DESKTOP-APP.md#direct-monitoring) for details.

It connects to the backend the service runs and builds its desk from what the interface
reports. It writes what a hand changes, and nothing at the connection but the mix an app
that was killed could not put back. While the service applies a desk, the app's changes
wait.

The Desk window holds the desk in effect against the interface, line by line. It
switches profiles, requests a service reload, compares two desks, saves the interface as a
profile, and writes a value set by hand into the desk's file. What the file does not say
yet, such as a new send, can be added to it from a list. A second window edits
`routing.conf` and the profiles as text and refuses an edit that would not load.

The [guide to the desktop app](docs/DESKTOP-APP.md) covers the window, what the app asks at a
new interface, what it keeps and what to know before using it on a real interface. The app
is built for x86-64. The service and the command line do not need it.

## Other Fireface models

Only the UCX II is supported. The pinned backend cannot operate a Fireface
802; its entry here only validates channel numbers.

## Documentation

- [Installation](docs/INSTALLATION.md), [upgrading](docs/UPGRADING.md),
  [package repositories](docs/PACKAGE-REPOSITORIES.md), [Silverblue](docs/SILVERBLUE.md)
- [Desktop app](docs/DESKTOP-APP.md), [OSC remote control](docs/OSC-REMOTE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md), [status and the mixer](docs/STATUS.md),
  [security model](docs/SECURITY-MODEL.md), [verifying releases](docs/RELEASE-ARTIFACTS.md)
- [Architecture](docs/ARCHITECTURE.md), [OSC interface](docs/OSC-PROTOCOL.md),
  [backend control protocol](docs/BACKEND-CONTROL.md),
  [numeric values](docs/NUMERIC-CONTRACT.md), [register addresses](docs/register-addresses.md),
  [feature layers](docs/FEATURE-SURFACE.md)
- [Contributing](CONTRIBUTING.md), [distribution builds](CONTRIBUTING.md#distribution-builds),
  [mutation tests](CONTRIBUTING.md#mutation-tests), [changelog](CHANGELOG.md)

## Uninstall

```sh
./uninstall.sh          # keeps ~/.config/oscmix
./uninstall.sh --purge  # removes the config too
```

## Credits and license

The [oscmix] backend by Michael Forney (ISC license) speaks the Fireface's
MIDI SysEx protocol. oscmix-desk is free
software under the GNU General Public License, version 3 or (at your option)
any later version, and comes without any warranty: the notice is in
[COPYRIGHT](COPYRIGHT), the license in [LICENSE](LICENSE). Releases up to
0.10.2 were published under the MIT license and stay under it. The changes to
oscmix in [`patches/`](patches/README.md) are offered under ISC, oscmix's own
license, so that oscmix can take them. The backend built from oscmix
includes its `intpack.h`, which is under the Unlicense, so the packages
declare GPL-3.0-or-later, ISC and Unlicense. The desktop app's font, Archivo, is
under the SIL Open Font License 1.1
([OFL.txt](src/oscmix_desk_app/ui/fonts/OFL.txt)). A package of the desktop app
holds the Slint toolkit, which it takes under the GNU General Public License,
version 3; the notices of Slint, of its components and of the code inside its
binary are in [packaging/slint-notices.txt](packaging/slint-notices.txt). Every
release that ships the app offers that Slint's source beside its packages, as the
asset `slint-<version>-source.tar` ([release artifacts](docs/RELEASE-ARTIFACTS.md)).

[oscmix]: https://github.com/michaelforney/oscmix
