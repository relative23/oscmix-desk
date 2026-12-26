# Troubleshooting

Work through the layers in order -- each one has a quick check. For releases
before 0.8.0, use the documentation of that release tag.

## 1. Is the device on the bus?

```sh
grep -l 2a39 /sys/bus/usb/devices/*/idVendor   # any hit = connected
cat /proc/asound/cards                          # ALSA card registered?
```

No hit: cable/power/port problem, or USB autosuspend put the device to
sleep. The shipped udev rule sets `power/control=on` for the device; verify
with:

```sh
cat /sys/bus/usb/devices/<dev>/power/control    # should print "on"
```

On systems where the Fireface is connected through an ASMedia ASM4242
controller (`1b21:2426`), the same rule also disables runtime power
management for that controller. This avoids a failed xHCI runtime suspend
leaving its ports unable to enumerate the interface. Verify with the PCI
address reported by `lspci -Dnn`:

```sh
cat /sys/bus/pci/devices/0000:<bus>:00.0/power/control  # should print "on"
```

If `power/runtime_status` already says `error`, changing the policy cannot
repair the controller retroactively. Move the Fireface to a non-USB4 port or
cold-boot once; the rule prevents the same runtime suspend on later boots.

## 2. Is the MIDI control port there?

```sh
cat /proc/asound/seq/clients | grep -A3 Fireface
```

Expected: a client with two ports. Port 0 is regular MIDI, **port 1 is the
SysEx control port** oscmix needs. If the file does not exist, `snd-seq`
is not loaded (`sudo modprobe snd_seq`; oscmix-session normally triggers
this automatically by opening `/dev/snd/seq`).

## 3. Is the backend running?

```sh
oscmix-session --status
systemctl --user status oscmix.service
journalctl --user -u oscmix.service -e --no-pager
oscmix-session --dry-run        # inspect config/device and preview planned writes
```

Registered OpenRC/runit installations use `oscmix-service status` and their
native service logs in place of the systemd commands above. See the
[host integration guide](INSTALLATION.md#alpineopenrc-and-voidrunit).

Common findings in the journal:

- `configuration error: ...` -- routing.conf problem; the message names
  the section and option. The service deliberately does **not** restart
  until you fix it and run `systemctl --user restart oscmix.service`.
- `USB device ... connected but no ALSA sequencer client` -- kernel/driver
  problem, see step 2.
- `USB device ... connected but the kernel has not authorized it` -- the
  interface is plugged in and `authorized` reads 0 in sysfs: USBGuard or
  another policy holds it back. The unit retries every half minute and
  comes up by itself once the device is allowed.
- `device 2a39:3fd9 not connected; nothing to do` -- normal when the unit
  is off; the udev rule starts the service again on plug-in.
- `routing verified against device state under PIN/REMEMBER policy` -- no
  remaining repair problem was found within the observation window.
  The summary separates matching values, deliberately retained REMEMBER
  differences, differing PIN values, missing prompt reports, other values
  not observed, and settings the backend cannot report. It does not assert
  complete device/config equality. `READY=1` only signals service readiness;
  the background read-back may still be running.
- `backend disconnected; observations invalid`, `backend acknowledgement
  timed out` or `invalid OSC delivery; observations invalid` -- the connected
  operation lost usable feedback. It does not reconnect or continue with a
  blind write. Inspect the backend/service error and the operation's submitted
  and pending paths before a new explicit operation. A lost acknowledgement
  can leave a submitted write applied; it is not evidence that nothing changed.
- `no fresh backend refresh window available` -- the bounded wait for a new
  window expired. Let the current operation finish and inspect status before
  retrying. No mixer window owns an exclusive reply socket in this version.
- `no register model for '<name>': its N route(s) are written as given`
  -- `[device] name` is not an interface this project has a register
  table or channel map for, so the routes' channel numbers are not
  checked against the hardware. Expected on an interface this project
  has never seen (the 802 is checked against upstream's channel map and
  does not warn); a typo in the name looks the same.
- `the interface reports USB release X, and the register table for
  '<name>' was recorded on 3.01` -- the firmware on the box is not the
  one this project was measured against. Nothing is refused and every
  register is still read back; if something that used to verify stops
  doing so after a firmware update, this line is the first thing to
  mention in a report, with `oscmix-session --snapshot`.
- `configuration error: ... channel N does not exist on a <B>` with
  `--device <B>` on the command line -- the desk is validated for the
  interface it is sent to, and this one does not fit it: the file names
  another model and routes to channels `<B>` does not have. Exit 2,
  nothing written. (0.6.11 validated for the file's device and warned
  that `--device` had replaced the name afterwards.)
- `no active UCX II hardware playback stream is observable` -- the PCM is stopped or absent, so the desk can check
  register addresses but cannot validate a live USB mode. This is normal
  at boot before playback starts; it is not evidence of a 48-kHz stream.
- `route ... needs playback ... but ... carries playback 1..N` or
  `failed the measured audio-transfer checks` -- choose an available
  playback channel or a measured hardware stream. Check the UCX II's
  `/proc/asound/cardN/stream0` and `pcm0p/sub0/hw_params`; a PipeWire client's
  requested rate can differ from the hardware rate. See the
  [per-mode table](FEATURE-SURFACE.md#hardware-boundary).
- `cannot validate the active USB playback mode` or `USB playback mode
  or identity changed during the apply` -- let the stream settle, then
  retry. A refusal before the first write changes nothing; a later
  refusal reports the writes already sent. The profile marker does not
  advance. The desk never changes the clock to make a route fit.
- `the desk now in effect is for another backend or interface -- ...`
  with `Status: running; reconcile skipped` -- `routing.conf`, or the
  active profile, now resolves to another device name, USB ID or serial
  than this session runs with, and a restart with the same command
  line would go there; the line says which, and what to do. A running
  session keeps its backend, so the desk was **not** applied. For
  `routing.conf`: `systemctl --user restart oscmix.service` follows it.
- A partial profile apply with exit 1 lists paths submitted before failure
  and paths still pending. The marker remains at the previous desk, but that
  does not roll back hardware. A requested reload can restore that desk's PIN
  values; it preserves REMEMBER even without feedback. To deliberately restore
  its declared starting values, explicitly select the previous profile or
  `--no-profile` after fixing the cause. A refusal before any submission exits
  2 and leaves the hardware untouched.
- `profile '<name>' names another backend or interface than
  .../routing.conf -- <what differs>` -- a profile is the desk, not the
  machine, so one whose `[device]` names another model, USB ID or serial
  than the main config is refused: a switch to it exits
  2 and writes nothing, a listing shows it as broken, and if it is
  still the active profile, compatibility mode warns and falls back to the
  main config. With `--strict`, an unusable selection is refused instead;
  a running session keeps its previous configuration. A profile made with
  `--dump-config` restates device settings; omit `[device]` to inherit them
  from the main config. Legacy `[osc]` ports remain parsed and validated
  but no longer select a machine or prevent a profile switch or reload.
  A desk for another device needs its own main config selected with
  `--config`. Profile selections are per config filename; see the
  [0.9.0 marker migration](UPGRADING.md#upgrading-to-090).
- `unconfirmed after retry: ...` -- PIN values remain mismatched or lack
  expected feedback. Inspect the per-register result and backend/device
  identity. A GUI label or working audio does not confirm every register.
- `the device lock is not available (<reason>); not applying routing` --
  the start could not take the lock and fails, so systemd retries. The
  reason is the lock's own: another writer still holding it after 30 s, or
  a lock file or directory this process cannot use (see the lock refusals
  below). Until 0.8.1 every case read as another writer holding it.
- `connect check: the device's input mix differs from the desk in N of M
  route cell(s) ...; the desk overwrites them now`, followed by one `connect
  check: route '<name>' /mix/<out>/input/<in>: device <value>, desk <value>`
  per cell -- before its first write, a start with input routes compared the
  device's input mix with the desk, within TotalMix FX's tolerances (0.07 dB,
  pan 0.007 of full scale). A warning, not a failure: the device held another
  monitoring mix than the desk declares -- the desk changed since the last
  start, or the mix was changed while the desk was not running (the front
  panel, TotalMix FX on another host, the desktop app) -- and the start applied
  the desk anyway.
  `--status` shows the last check under `connect_check`. `could not be read`
  means the comparison was skipped; the start went on without it.
- `stop requested during the start; routing not completed (...)` or `the
  backend exited during the start; ...` -- a warning, not a failed start:
  the stop, or the backend's own exit (an unplug, most often), is reported
  next and decides the exit code.
- `verifier did not repair the routing: ...` -- the read-back found a
  difference, and the repair stopped itself before its remaining writes: a
  remembered value it could not keep, a link it could not trust, or a
  playback mode that changed. The line lists any link writes that went out
  first. The backend connection was fine.
- `verifier read the routing back, but its backend operation did not end
  cleanly (...)` -- the result above it stands; only the end of the lease
  was not acknowledged.
- `the config declares Room EQ on N output channels (...); the device runs it
  on at most 16`, or `Crossfeed on N stereo outputs (...); ... at most 4` -- a
  configuration error, exit 2: past those limits the device reports the effect
  on but does not run it. Turn it off on enough outputs; Room EQ on either
  channel of a linked pair counts both. A profile switch that would leave too
  many on is refused with `this apply would leave ...` and writes nothing. A
  start, repair or reload instead logs `...; not switching on <paths> now, so
  the rest of the desk applies` and leaves those switch-ons to the device.
- `the device reports a DSP load of N%: some of the Room EQ, Crossfeed and
  other effects it reports on do not run` -- a read-back warning. At double and
  quad speed the same effects cost more (Room EQ on 16 channels reads 110 at
  96 kHz), and the device keeps their flags on. Turn effects off or lower the
  sample rate.
- `peak-safe: outputs <list> stay at -65 dB until the next apply (...)` -- a
  `[desk] peak-safe` switch failed and the volumes could not be given back
  either, usually because the backend connection was lost. Those outputs stay
  quiet: fix the cause and switch again, or set the faders in the mixer.

- `no link change reported within ...` -- the window was silent. This is
  expected for an unchanged link but does not prove its value.
- `link state contradicted` or `fresh link confirmation required` -- known
  wrong links prevent dependent writes. A repair must obtain new confirmation;
  waiting longer without reports cannot override that refusal.
- `mix matrix re-applied against the synchronized link state` -- the
  routing was re-established after the device's register sync. This is
  a write result, not playback-matrix read-back; see below.

The foreground apply writes links, waits at the link barrier, then writes
the matrix. The verifier's completed observation window can permit a PIN
repair or mix reapply. It never writes from the middle of a delivery, and
malformed deliveries, contradictions or transport failures cannot authorize
blind continuation. Input-matrix feedback and the unreadable playback
matrix have different meanings; see [the protocol guide](OSC-PROTOCOL.md).
The device reports its playback matrix to no client, and TotalMix FX keeps
its own copy as well; `--status` says whether it is known from a CC Mix
preset, re-established by the desk, or unknown
([runtime status](STATUS.md#the-playback-matrix-and-the-connect-check)).

The desktop app has its own subscription and may remain open. A change made
in its window during a desk lease waits and goes out, with its newest value,
once the lease has ended; nothing is replayed after a lost connection. The old
`OSCMIX_LINK_SYNC_DELAY` workaround for a GUI-held UDP receiver no longer
applies.

`systemctl --user status oscmix.service` also shows a `Status:` line:
`applying routing`, `verifying routing`, `reconciling (SIGHUP)`,
`reconciling (watch)`, or `running; <result> at HH:MM:SS` with one of these
results:

| Result | Meaning |
|---|---|
| `verifier finished` | the start-up read-back and any repair completed |
| `verifier incomplete` | registers stayed unconfirmed after the one repair, or a link was contradicted; the journal names them |
| `verifier failed` | the read-back, the repair or the end of the backend operation failed; the journal says which |
| `reconciled` | a reload, or the watcher (`[desk] enforce = watch`), re-read the desk and applied it |
| `reconcile skipped` | a reload stood down before sending anything: the device lock or lease was held elsewhere, the start-up verifier was still running, the config no longer parses, the backend could not be reached, or the plan refused to write |
| `reconcile incomplete` | a reload sent writes and then ended early; the journal lists what was sent and what was pending |

"Verifier failed" does not erase the initial application or certify its
values. The status line describes activity, not ownership or a complete
hardware snapshot.
The unit takes the same file lock a switch takes. It is named after the
interface and lives in `/run/oscmix-desk/`, independent of the environment,
the user or the config directory, so a profile switch right after a replug
waits for the start-up verifier's lock and says so. Past `SWITCH_LOCK_WAIT`
(30 s) it refuses and writes nothing. Both the unit and a switch read the desk
*inside* that lock, so whichever gets it first, the other applies what was
committed rather than what it read earlier.

A start that cannot take the lock fails instead of reporting ready, and
systemd tries again after a few seconds. Four refusals name their cause in
the journal and on the command line:

```
cannot open the device lock at /run/oscmix-desk/2a39-3fd9-12345678.lock:
  Permission denied; /run/oscmix-desk belongs to group audio
```

The user is not in `audio`: `sudo usermod -aG audio $USER`, then log out
of every session or reboot, so that the user manager itself starts again
with the new group. A new terminal is not enough, and with lingering
enabled neither is a single logout. `/run/oscmix-desk is read-only for this process` comes from a unit
whose sandbox applies and whose `ReadWritePaths` does not name the
directory -- an edited or outdated `oscmix.service`; reinstall it. `it is a symbolic link` or `it is not a regular file` means
something other than a lock sits at that path; it is not this user's to
remove, and a reboot clears `/run`.

```
2 interfaces match 'Fireface UCX II' and [device] serial does not say
  which one this desk is for: Fireface UCX II (12345678) (client 24), ...
```

Set `serial` under `[device]` to the number printed on the box -- the
same number that appears in brackets here. The service exits with code 2
for this, and systemd does not restart it on its own; a replug or the
next login starts it again, and it exits 2 again until the serial is set.

```
backend drives another interface
endpoint belongs to an incompatible program
```

A command could not associate the selected Unix endpoint with the exact
interface and exclusive ALSA bridge. Inspect `oscmix-session --status --json`
and the process identity; do not replace the socket to bypass the refusal.
The endpoint is selected by device identity rather than configurable UDP ports.

```
backend pid 4712 belongs to running oscmix-session pid 4711;
  stop that session explicitly before starting another
```

Two sessions were started for one interface: the unit and `oscmix-session`
by hand, or two by hand. Since 0.6.10 the newcomer exits 2 and the
running one keeps its desk (until then each terminated the other's
backend in turn). If the newcomer was the unit, `RestartPreventExitStatus`
keeps it down until the next plug-in event or `systemctl --user start
oscmix.service`; stop the manual session first.

## 4. Is the backend's control socket there?

```sh
oscmix-session --status         # under "backend:": state ready, pid, endpoint
ss -xlp | grep oscmix-desk      # u_seq LISTEN ... <interface>.control, "oscmix"
```

The backend listens on a local socket in `/run/oscmix-desk/` (or the runtime
directory), named after the interface. Since 0.8.0 there is no UDP port to
check, unless `[remote]` in routing.conf turns on the
[OSC remote control](OSC-REMOTE.md); section 14 covers that one.

## 5. Sound on the wrong outputs / no sound

PipeWire maps the 8 analog outputs as 7.1 surround; stereo audio goes to
channels FL/FR = outputs 1/2. If your speakers are on other outputs, route
them in `~/.config/oscmix/routing.conf`:

```ini
[route:monitors]
playback = 1/2
output = 5/6      # wherever your speakers are connected
```

then `systemctl --user restart oscmix.service`. The routing happens in the
device's hardware mixer, so it works the same under PipeWire, PulseAudio
and JACK.

**Before guessing, ask the device.** `oscmix-session --diff` compares
every register the device reports against your config and prints exactly
what differs -- exit 0 means the desk matches, exit 3 names each
mismatched register with both values. If something changed a fader or a
link behind your back (a mixer GUI, another client), this is the
fastest way to see it, and `systemctl --user reload oscmix.service`
re-applies the config without a restart. `oscmix-session --snapshot`
prints the complete register state -- all of it, including what a
config cannot express -- which is what to save before and after an
experiment. Both read through the backend's control socket, so the mixer GUI
can stay open; a GUI edit during the read is part of what they see.

## 6. Service does not start on hotplug

```sh
udevadm test --action=add $(udevadm info -q path -n /dev/bus/usb/00X/00Y) 2>&1 \
  | grep -i systemd_user_wants
```

If nothing matches, re-install the udev rule:

```sh
sudo install -m 644 udev/90-rme-fireface.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
```

Note that hotplug start requires a running systemd *user* session (i.e.
you are logged in). Before login the service cannot run; it is also pulled
in via `default.target` at login, which covers the boot-with-device-on
case.

## 7. The mixer window does not open

The mixer window is the desktop app. Ask without opening a window:

```sh
oscmix-session --status      # the section "desktop"
oscmix-desk-app --version    # two lines: the app's version, its toolkit's
```

- `oscmix-desk-app is not installed` -- the package `oscmix-desk-app` brings
  the command, and so does `./install.sh` unless it was given `--without-app`
  or could not get the toolkit's wheel ([installation](INSTALLATION.md)).
- `the desktop app is of version X, this service of Y` -- install the
  service's and the app's package from one build.
- `the desktop app does not find its toolkit, Slint` (`Slint not found` in the
  command's answer) -- install the app's package again; from a checkout,
  install `requirements-app.txt` into the environment that runs it.
- Started from a terminal, the app says why it does not start: `no display`
  outside a desktop session, or `the installation is being changed, or a
  change was left unfinished` with the marker's path while a package is being
  replaced or a replacement stopped halfway (finish or repair the package).
- A window that opens and says `Fireface UCX II not found` or `found, but
  oscmix.service is not running` in its status bar is working: see sections 1
  and 2. The app starts no service by itself; where `oscmix.service` is enabled
  and stopped, its key "Start service" in the status bar starts it.

The upstream GTK mixer `oscmix-gtk` and its launcher `oscmix-launch` are no
longer installed ([upgrading](UPGRADING.md#upgrading-to-0110)).

## 8. Backend and ALSA journal messages

The lines below come from the backend or ALSA. They have different effects;
none certifies that hardware still equals the configuration. A fresh `--diff`
can inspect reportable state, while playback-matrix state remains unknown.

- `snd_seq_event_input: No space left on device` -- the ALSA sequencer
  input pool overflowed and events were dropped; ALSA flushes the input
  FIFO on this error, so what was queued at that moment is gone.
  In the 0.8.0 series, `alsaseqio` terminates so the backend invalidates all
  connected observations and leases. Older versions logged this and kept
  reading. A dropped register could include a link contradiction; continued
  meter traffic would not make that observation window reliable again.
  The kernel counts the damage in `/proc/asound/seq/clients` under the
  client's `Input pool` (`Alloc failures`). The bridge asks for 2000 cells,
  the kernel's maximum; with the former default of 200, refreshes on a busy
  host used up to 138 of them and overflowed now and then. If `Pool size` shows
  200, the running bridge is an older build. Check the backend identity and
  the surrounding journal before retrying a failed operation.
- `control: operation lease expired`, with the desk operation then failing
  with `backend send failed: [Errno 32] Broken pipe` or `backend connection is
  no longer valid` (`profile 'NAME' applied; it cannot be verified: ...`) --
  the desk holding the operation lease sent nothing for five seconds, so the
  backend ended the lease and closed its connection. What was written before
  stands, unconfirmed: check with `oscmix-session --diff` or switch again. The
  desk sends a KEEPALIVE every second; before 0.10.1 it sent none while it
  stored its write journal, so a disk that stalled for some seconds there ended
  the lease (seen once in CI, 2026-11-14).
- `control: disconnecting slow consumer` -- a client did not read the
  backend's replies and observations in time: its socket was full and 1024
  more packets, or 256 KiB of them, were queued for it.
  The backend closed that connection, and an operation on it failed like the
  case above. A heavily loaded desktop can make the desktop app that client;
  it says in its status bar that the connection was lost and looks for the
  backend again.
- `ignoring unknown sysex packet (mfr=200d ...)` -- the device sends a
  vendor SysEx that oscmix does not decode. Ignored by design.
- `unexpected enum value -1` -- a register reports a value outside its
  declared enum; `/controlroom/mainout` reports -1 for "no main out".
  The pinned build prefixes this warning with the OSC address.
- `Invalid argument` followed by `ERROR: backend exited with status 1`
  and `Scheduled restart job`, before 0.10.2 -- the backend ended on a
  DURec file list report of the UCX II: a count of zero after a file
  index, or a negative count or index. The unit restarted it 3 s later
  (`Restart=on-failure`, `RestartSec=3`), and the restart re-applied the
  routing and read it back like any start, so the journal shows `routing
  verified against device state` right after. The message said nothing
  about the cause: the backend's `fatal(NULL)` printed `Invalid argument`
  whatever had failed. Seen here after hours of quiet running, on
  2026-08-30 and five times from 2026-11-11 to 11-16; patch 0020 (0.10.2)
  keeps the backend running. A backend that still exits names its error
  since then; keep the lines around it, and check `oscmix-session --diff`
  after the restart.

**If the enum warning appears *without* an OSC address, an old backend
binary is running.** Builds before upstream `05621e5` print the bare
message. Check what the service actually started:

```sh
journalctl --user -u oscmix.service --no-pager | grep "INFO: starting:" | tail -1
```

For a source installation it should name the selected `~/.local/bin/`
backend and bridge; native and Nix installations use their own recorded
payload paths. Inspect `--status --json` for the resolved and running binary
hashes before removing any old installation. The session prefers `~/.local/bin`
even when the systemd user
manager's PATH lacks it, which is how the stale copy won once: measured
2026-08-26, the first hotplug start after boot ran a February build for
six hours.

## 9. Named sinks silent, Fireface missing from the sink list

Symptom: sound settings offer only HDMI/onboard outputs; the `oscmix.*`
sinks may still be listed but play into nothing; `verify-hardware`
fails every route with "tone only 0.0 dB above what was already
playing" or the response column reads `-/-`.

Check the card's PipeWire profile:

```sh
wpctl status   # Settings -> no Fireface under Sinks
pw-dump | grep -A2 alsa_card.usb-RME   # active_profile
```

`active_profile=off` with only `off` and `pro-audio` on offer means a
system update changed the ALSA UCM profiles. Measured 2026-08-27: an
`alsa-ucm-conf` upgrade retired the `Direct`/`HiFi` profiles this
device used; WirePlumber's stored choice (`Direct`) no longer existed,
so it fell back to `off` at the next boot -- no sink node, and the
loopback sinks' `target.object` named a node that was gone.

`--pipewire-sinks` ending with `channel 7 exceeds the 6 channels of the target
sink` or `holds only some channels of the interface` means the card is on its
HiFi profile, which a later `alsa-ucm-conf` brought back (seen 2026-12-14): it
splits the card into one sink per connector, and no single one has every
channel. Up to 0.10.2 the generator took the first of them whatever channels it
held, so a sink for playback 1/2 could end on the AES output. Generate the file
again after the change below.

The recovery, in this order:

```sh
pactl list short cards             # the name of the Fireface's card
pactl set-card-profile <card-name> pro-audio    # kept by WirePlumber
sleep 5                            # let the sink node publish its layout
oscmix-session --pipewire-sinks > ~/.config/pipewire/pipewire.conf.d/oscmix-sinks.conf
systemctl --user restart pipewire wireplumber pipewire-pulse
```

The `sleep` is not decoration: regenerating in the first seconds after
the profile switch found the sink with no channel layout yet, and the
generator fell back to 7.1 surround position names (`FC`, `LFE`) that
do not exist on the device's `AUX0..AUX19` map -- two of three sinks
silent, with everything looking installed. The generator's log line
says which case you got: `(20-channel channel layout)` is right,
`(unknown channel layout)` means regenerate once the sink is up.

The backend and `routing.conf` are not involved: the mixer state was
intact throughout, this is purely the desktop-audio path into playback
channels.

## 10. Routing verified, still no sound: the level never reaches the device

Symptom: the journal says `routing verified against device state`,
`oscmix-session --diff` says the device matches the config, the mixer
GUI's playback meters barely move, and every output is quiet or silent.
Moving a fader in the GUI seems to do nothing, or something strange.

The routing is fine. The signal is being attenuated *before* it reaches
the interface, in PipeWire, and the trap is the scale: `wpctl` shows a
slider position, and PipeWire maps that position to gain with a cubic
curve. A control at 0.40 is not -8 dB, it is -24 dB. Several of them sit
in series between a player and the device:

| control | shown | actual |
|---|---|---|
| the application's stream (Spotify, a browser) | 0.53 | -16.4 dB |
| the named sink from `--pipewire-sinks` (`oscmix.main-out`) | 0.42 | -22.6 dB |
| the Fireface's own sink (`Fireface UCX II ... Pro`) | 0.40 | -23.9 dB |

Measured 2026-09-05: those three controls, each looking "about half",
added up to 63 dB, and the device's playback meter read -65 dBFS with
music at full level in the player. Every hardware output then sat that
far down before its own fader was even counted. The mixer's fader
behaved exactly as written -- checked against the device's meters to
0.1 dB -- but with the signal 65 dB down its whole audible range was
squeezed into the top few dB, which is what "further down is sometimes
louder" feels like.

Read the actual gains rather than the slider positions:

```sh
pw-dump | python3 -c '
import json, math, sys
for o in json.load(sys.stdin):
    i = o.get("info") or {}; p = i.get("props") or {}
    if p.get("media.class") not in ("Audio/Sink", "Stream/Output/Audio"): continue
    for prm in (i.get("params") or {}).get("Props") or []:
        v = prm.get("channelVolumes")
        if v: print("%-60s %6.1f dB" % (p.get("node.name") or p.get("application.name"), 20*math.log10(max(v[0], 1e-9))))'
```

`channelVolumes` are linear amplitude, so the dB above is the real
attenuation. Bring the chain to 0 dB in an order that cannot get loud:
first the PipeWire controls, while the hardware output faders are still
down, then the output faders in the mixer, by ear. On an audio interface
the digital path belongs at unity; listening level is what the hardware
faders are for.

## 11. A fader moves back by itself after a replug or restart

Symptom: an output fader set in the mixer GUI returns to a fixed value
after the interface is replugged or the service restarts.

That is a route with a `volume =` line. Output volume is *remembered*
(README, *Who wins: pin and remember*): the declared value is the starting
value of every new session, and a replug or a restart starts one. A reload,
including the one the resume hook sends after a suspend, keeps the fader
where it is. Nothing is drifting; the config is doing what it says. If the
fader is one you set by hand, delete the `volume =` line from that route;
the session then never writes that register. `[pin] output.volume = pin`
does the opposite: reloads and resumes restore the declared value too.

A profile, by contrast, survives all of this: the switch
remembers it beside `routing.conf`, and starts and reloads apply the
remembered profile. If the desk came back as `routing.conf` anyway,
the journal's start line says why -- the marker names a profile that
no longer loads -- and `--no-profile` or fixing the file ends it. See
*Profiles* in the README.

## 12. A setting jumps back a moment after it is changed

Symptom: a gain, link or monitoring level changed on the front panel, in
TotalMix or in the mixer GUI returns to its old value about two seconds
later, while the service runs.

That is `[desk] enforce = watch` in `routing.conf`. The session then watches
the reports that reach it -- front-panel and link changes, which the
device announces itself, and every value of a state dump another client
asks for, such as
the desktop app when it connects -- and reconciles when one contradicts a
value the desk pins; the journal says `watch: the device changed <path>, which the desk
pins; reconciling`. Only pinned values come back: remembered ones (output
faders by default), the cells a `[desk] base` writes and gains AutoSet owns
stay where they are put. To change a pinned value for good, change the
config and reload; to keep changing one by hand, remember it
(`[pin] <family>.<option> = remember`) or remove `enforce = watch`.

A register the device itself keeps setting back -- a DSP limit, a sample
rate that switches effects off -- is re-asserted three times within a
minute and then left to the device until the desk changes or a reload:
`watch: the device set <path> back 3 times within 60s`. A desk with
`enforce = apply` (the default) never watches. Turning watch on needs a
reload (up to 0.11.0 a restart of the service). Turning it off needs neither:
the session reads the config again before it acts on a report, and then ends
watching (`watch: the desk in effect no longer asks for enforce = watch;
watching ends`).

## 13. A change is gone after the interface was switched off

Symptom: a value changed in the mixer GUI or on the front panel has its
earlier value again after the interface was switched off and on.

The interface stores its settings by itself, a few seconds after the last
change: its firmware writes them about 5.4 s after the last change (static
analysis of the firmware, 2026-11-06; the delay was not timed on the device).
A value stored that way survived a cold power cycle in a test the same day.
Switching off sooner can lose the last change, so wait about ten seconds
after the last change before switching the interface off.

What the config declares does not depend on this: the desk writes it as its
pin and remember rules say (README, *Who wins: pin and remember*), and it
re-establishes the playback matrix at every start. A value changed by hand
exists only in the device, so it is the one at risk.

## 14. A tablet or program does not reach the mixer over OSC

```sh
oscmix-session --status | grep -A8 remote:                  # what routing.conf asks for
journalctl --user -u oscmix.service -g remote: -n 20        # what the service did
ss -ulnp | grep 7222                                        # the open port
```

| Journal line | What to do |
| --- | --- |
| no `remote:` line at all | `[remote] enabled = true` is missing, or the service was not reloaded after the edit |
| `cannot listen at ...` | Another program holds the port (a standalone oscmix does), or this computer does not have the address yet. The service tries again every two seconds. |
| `a packet from ... was dropped` | The tablet has another address than `clients` names |
| `... refused: ... out of range` | The control sends another scale, often 0 to 1 or 0 to 127. Set its range to the one in the [address table](OSC-REMOTE.md#addresses). |
| `... refused: phantom power is off limits` | `phantom = true` allows it; read [who can work the mixer](OSC-REMOTE.md#who-can-work-the-mixer) first |
| `taking OSC at ...` and nothing after it | The packets do not arrive: check the host address and port on the tablet, and the firewall |

If the mixer follows but the tablet shows nothing, its receiving port is not
the one in `clients` (8222 unless you name another).

## 15. `Update now` did not install the new version

The window `Updates` says why, and `~/.local/state/oscmix-desk/app/update.log` holds what
the package tool said. Where the answer begins with `Nothing was changed`, the mixer and
the service went on with the version they have.

- `the password was not given` -- press the key again and answer the system's dialog.
- `the system does not let you install packages` -- your account has no such right. Ask
  whoever administers the computer.
- `the new version could not be downloaded` -- on Arch the packages come from the
  release's page. Check the network and press again.
- `the project's key did not sign these files, do not install them`, or `is not the file
  the project signed` -- the files are damaged, or they are not the project's. Do not
  install them by hand either. If it happens again,
  [report it](https://github.com/relative23/oscmix-desk/issues).
- `apt-get ended with 100`, or `dnf` or `zypper` with another number -- the package tool
  refused, for example because another program was installing at the same time or the
  signed index could not be checked. The log has its words.
- `oscmix.service did not stop` -- stop it with `systemctl --user stop oscmix.service`
  and press again.

If the computer was switched off during the change, the app says that the installation is
being changed or was left unfinished. Install the service's and the app's package of one
version again with your package tool, then run `systemctl --user start oscmix.service`.
Your desk, the profiles and what the app keeps are not touched by an update.
