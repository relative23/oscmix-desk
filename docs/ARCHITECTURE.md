# Architecture

How oscmix-desk is built, in the present tense.

`tests/test_architecture.py` checks the runtime module inventory against this
page and enforces the dependency rules.

## The system it sits in

Four layers have to cooperate for audio to work; oscmix-desk owns the
glue between them:

```
┌──────────────────────────────────────────────────────────────┐
│ 1  USB / kernel                                              │
│    snd-usb-audio registers the Fireface as an ALSA card and  │
│    MIDI device (class compliant, no custom driver).          │
├──────────────────────────────────────────────────────────────┤
│ 2  udev (udev/90-rme-fireface.rules)                         │
│    On hotplug: disables USB autosuspend for the device and   │
│    asks the user's systemd instance to start oscmix.service  │
│    (SYSTEMD_USER_WANTS). On removal the backend exits with   │
│    its device and the session exits 0; the tagged remove     │
│    event lets the user manager retire its device unit.       │
├──────────────────────────────────────────────────────────────┤
│ 3  backend (systemd/oscmix.service → bin/oscmix-session)     │
│    Discovers the ALSA sequencer client, runs                 │
│    `alsaseqio -x <client>:1 oscmix -c <socket>`, applies     │
│    routing.conf through the coordinated owner.              │
├──────────────────────────────────────────────────────────────┤
│ 4  frontend (desktop entry → oscmix-desk-app)                │
│    The desktop app finds that same owner by the exact device │
│    and backend identity and connects as a mixer window.      │
└──────────────────────────────────────────────────────────────┘
```

## The shape of the whole thing

The same declarations feed two pure decisions: observation comparison and
write selection for the chosen operation intent.

```
routing.conf ──config──▶ Config
                           │
                    reconcile.desired()
                           ▼
                        Entry[]           what the file asks for
                           │
         ┌─────────────────┴───────────────────┐
         ▼                                     ▼
 application_plan(intent)            reconcile.plan(entries, seen)
         │                                     ▲             │
         ▼                                     │             ▼
 routing.apply_routing()              backend observations   --diff
 AutoSet-off → confirmation → links → barrier → matrix → settings → AutoSet-on
         │
         ▼
 verification → permitted PIN repair
```

`--dump-config` runs the middle of it backwards: device state in,
`routing.conf` out. `--snapshot` stops one step earlier and prints
`seen{}` verbatim, which is the only view that includes registers a
config cannot express.

**The reconciler is pure.** No socket, no clock, no device. That is what
lets it be tested against recorded dumps instead of hardware, and it is
why the register model is data rather than code.

## The modules

Layered: each may import only from those below it, enforced as an
acyclic graph.

| Module | What it owns |
|---|---|
| `constants` | every exit code and the session's timing constants, each with the measurement that produced it; the ODK1 client's queue limits and keepalive interval live in `backend`, the backend's clocks in `protocol` |
| `arguments` | the session's command-line grammar, shared by the CLI and inspection of the running service's selected config |
| `errors` | configuration, ambiguous-device and lock refusals; `BackendControlError` for failed coordinated backend operations (`ReceivePortError` remains an alias), and `WriteFailed` with submitted/pending paths |
| `log` | journal-shaped logging, no configuration |
| `osc` | encode and decode OSC messages; no I/O |
| `protocol` | the ODK1 wire values (request, event, status, role and source numbers, header layout), mirrored from `control.h` in patch 0003 and checked against it by a test |
| `registers` | what a register row and a device are -- path, tags, bounds, verification class, policy -- and the questions the parser, the reconciler and the verifier ask of a device's table |
| `names` | what the interface keeps of a channel's name, eleven characters of plain ASCII, and how a file spells one; every writer of a name asks here |
| `numeric` | finite values, OSC representation and the pinned backend’s scalar encodings; parameter-specific comparisons and lossless decimal formatting |
| `devices` | the tables themselves: the UCX II's rows and channel map, the 802's channel map, and which of them a config names |
| `model` | a desk as data with validated level/balance claims on linked route aliases: routes, channel and global settings, device identity, `Overrides` (`CommandLine` remains an alias) and two retained legacy OSC ports; only device name, USB ID and serial select the machine |
| `playback` | pure validation of unreadable playback-mute ownership: both adjacent flags must agree; unmute explicitly owns both complete matrix columns, including zero cells; no I/O or inferred DEVICE original |
| `journal` | what was last written per register of one interface, beside its device lock (`/run/oscmix-desk/<key>.written.<uid>.json`, one per user in the sticky directory; readers merge the latest write per register): every write the backend acknowledged, stored after each apply and at the end, atomically, under the lock (a write whose arguments do not match its type tags is refused, never stored cut short); read with suspicion, never the reason an operation fails, never proof the hardware holds the value. The desktop app (`.app.`) and `remote` (`.remote.`) keep a file of their own there, without the lock, of what the interface never reports; every reader takes the latest write of all three |
| `seen` | what desk read that the journal cannot say, beside it (`<key>.seen.<uid>.json`, same rules): the last CC Mode and CC Mix reports a writing operation saw, and the last connect check |
| `base` | `[desk] base`: the matrix beneath the routes (`clear-inputs`, `clear-submixes`, `straight-playback`, `daw`; `keep` by default). Silent cells for every register no route writes, one per channel where no route declares the pair's link (the backend folds an even channel onto a linked pair), compared only where the device reports them; straight playback as routes of the base, linking only pairs the desk sets alike and never an input. Planning marks both so they are written on an explicit apply and REMEMBERed afterwards |
| `colours` | `colour =` in an input, playback or output section: the word the desktop app marks the channel by, one of seven, held against the device's channels when the config loads. It is `Config.colours` and nothing else: no register, no setting, so no plan, comparison, dump or capture knows of it |
| `mirrors` | `mirror =` in an output section: every route of the source output declared again for the mirror, without its output volume, when the config loads (manual 27.3); refuses mismatched widths, chains, shared targets and mirror targets with routes of their own |
| `limits` | the manual's cross-channel DSP limits (Room EQ on at most 16 outputs, Crossfeed on at most 4 stereo outputs on the UCX II): a config's own declarations at load, and an apply's writes over every other output's observed state before the first write; a plan that switches nothing on is never counted |
| `autogain` | pure AutoSet/gain ownership by input and stereo pair, typed dependency values and shared declaration validation; no transport or gain-policy change for other inputs |
| `paths` | where a desk is looked for: the config, `profiles/` beside it, and what a profile name is |
| `sections` | the sections the register table declares -- channels, families, globals -- refusing unsettable values; strict mode rejects unknown or unsupported sections, compatibility mode warns and ignores them |
| `config` | parse `routing.conf` into a `Config`: `[osc]`, routes and pins here, `[device]`, `[desk]`, `[app]` and `[remote]` through the modules named after them, the rest through `sections`; unreadable or invalid files raise `ConfigError` |
| `notices` | what there is to say about a desk before it is written or shown |
| `discovery` | find the device and resolve serial, sequencer client and lock key from one answer; USB presence and executable selection |
| `notify` | `sd_notify`, so `Type=notify` means "the routing is applied" |
| `reconcile` | `desired` / `observed` / `plan`: what should be written, in what order, and why |
| `observation` | latest decoded classification for a fixed expectation set and one observation window; matches are revocable, and no observation performs a write |
| `dump` | the other direction: what the device reports, recovered as routes and settings and rendered as a `routing.conf` |
| `conftext` | options of a desk file set, added or taken out in its text, every other byte kept; reads lines as the config parser does and loads nothing |
| `deskedit` | set one value of a desk file to what the device reports: the section and key that declare a register, the value spelled as `dump` spells it, the line changed in place (spaces, comment, line end kept), the edited desk loaded and held against the device's value before the file is replaced whole; a route's or a base's value is refused |
| `deskadd` | the other half of `deskedit`: list what the device holds (and what was written where it reports nothing) that no key or route of a desk says, spelled as `dump` spells it; write some of it into the file, each key into its section; give a route the level, pan or volume its sends were moved to. The edited desk must set what was added and be the same desk otherwise, but for outputs that mirror a changed one |
| `deskfolder` | the files of the desk's folder: a first routing.conf that sets nothing, written where the search looks first and only where it finds none; a profile given another name, which the remembered selection takes over between the new name's appearance and the old one's end; a profile put away as `NAME.conf.removed`, which no list takes for one. No file is replaced and none is deleted |
| `deskfiles` | a desk file opened, checked and saved as text: an edit is held against the files as they stand (the edited desk must load, and no desk may load worse than before; an edit of routing.conf is held against every profile), and a save puts the checked text in the file's place in one rename, unless it changed since it was opened |
| `backend` | checked ODK1 connections, bounded leases/queues and provenance; shared read-only identity from `diagnostics` before connecting |
| `guiclient` | a mixer window's kind of checked connection: the GUI role, which writes single values with the free generation, takes BUSY as a refusal that leaves the connection usable and never holds a lease; used by the desktop app and by the service's `remote` |
| `streams` | observe the exact interface's active ALSA/USB playback mode and enforce measured playback limits before write phases; no PCM or clock changes |
| `diagnostics` | read-only socket, exact backend/bridge/device identity and service inspection, shared by commands, status and the desktop app; never opens the control protocol |
| `hostservice` | root-owned OpenRC/runit registration, exact native-supervisor child identity, persistent maintenance fences and pidfd-scoped reload; no device transport or alternate supervision loop |
| `desktop` | ask the installed desktop app's command for its version and its toolkit's (`oscmix-desk-app --version`: no window, no toolkit, no connection) and say what is wrong: not installed, another version than the service, no toolkit |
| `playstate` | the playback matrix the device never reports, as status states it: `known (CC Mix preset <name>)` (static evidence), `re-established by the desk` (a write record since the running backend started) or `unknown`, from the journals, the `seen` records and the backend's start time in procfs; never a hardware confirmation |
| `status` | versioned read-only runtime report for source and native installations, including the playback matrix state and the last connect check; no OSC requests or service activation |
| `preview` | compare two partial desk declarations for omitted matrix paths and changed link requirements |
| `routing` | send explicit mute-on, link, mix, calibration, channel and mute-off phases, with fresh prerequisite barriers before links/mix/unmute; coordinated writes do not imply an atomic or acoustically qualified transition |
| `verify` | read the device back and say confirmed, mismatched or unverifiable |
| `connectcheck` | the connect check: before a start's first write, one refresh compares the device's input mix for the declared input routes with the desk, within TotalMix FX's tolerances (0.07 dB, pan 0.007 of full scale); a difference is logged and recorded, never a refusal or a prompt; the same refresh supplies the AutoSet observation the apply would otherwise read itself |
| `process` | the supervise loop (reload requests, `SIGTERM` then `SIGKILL` on stop); the unit's process and `systemctl` calls; associating the listening control inode with its executable and exclusive ALSA bridge, and ending an orphaned backend |
| `pipewire` | generate named virtual sinks from the same config |
| `locking` | the desk file lock and shared device endpoint path: location, permissions and bounded acquisition; backend leases additionally coordinate a mixer window |
| `marker` | which profile is in effect for each config file, persisted atomically beside it; `routing.conf` retains the legacy marker name |
| `outcome` | the five `OutcomeState` results of a switch, with immutable paths, separate mismatched/missing/invalid feedback and validated persistence and service reload facts |
| `profiles` | honour maintenance fences, then switch to `profiles/<name>.conf` under that lock: validate, write, check, finish the backend operation and persist the selection; hand over to the matching service, report exact outcomes and preserve the previous marker on incomplete operations |
| `desk` | one coordinated operation: pin the interface, own the device lock and checked connection, take one write lease for apply/verify/repair, keep it alive while a helper thread stores the write journal and device record, acknowledge its end and release resources on every path; readers use the same connection lifetime without a writer lock or lease |
| `reload` | a desk read again by a running session -- under the lock at the start, and on `SIGHUP` or a watch request -- kept for the machine the session runs on, or refused as a desk for somewhere else |
| `session` | the service lifecycle: wait for the device, start and stop the backend, apply, signal ready, verify, watch, shut down |
| `deviceconf` | the `[device]` section: which interface a desk is for, by name, USB ID and serial number |
| `deskconf` | the `[desk]` section: `base` for the desk, `enforce` and `peak-safe` for how the session keeps any desk (routing.conf's alone, inherited by every profile) |
| `remoteconf` | the `[remote]` section: where the session takes OSC over UDP and for which addresses (routing.conf's alone, inherited by every profile) |
| `appconf` | the `[app]` section: what the desktop app may do by itself, today whether it looks for a newer release (routing.conf's alone, inherited by every profile; the service only reads it) |
| `prechecks` | what an apply reads and refuses before it writes: AutoSet gain ownership, the input links mix writes depend on, the DSP limits, and the output volumes a peak-safe switch gives back |
| `peaksafe` | `[desk] peak-safe`: an explicit apply sets every output it changes to the explicit zero first and gives each its declared, else reported, volume back last, on every path out |
| `watch` | `[desk] enforce = watch`: one reader connection, opened before the start's apply, that judges device reports arriving outside every lease against the desk in effect -- only what a reconcile would write and the device reports -- and asks supervise for that reconcile; it never writes, and leaves a register the device keeps setting back to the device |
| `remotecommands` | what a client of the OSC remote control may ask for: its address held against the device's table, its value against the register's range, the number's type made the register's; no I/O |
| `remote` | `[remote]`: a thread of the session that takes OSC over UDP from the named clients, passes the values on over a connection in the GUI role (one at a time, the newest per address, waiting while an operation owns the interface) and sends the interface's reports to every client in bundles of one packet; what no read brings back goes into a journal of its own, once a second at most; losing the port, the network or the backend never ends the session |
| `reads` | the three actions that read the device and write nothing: `--snapshot`, `--diff`, `--dump-config`, and the text of `--capture`; the last two also of a reading the desktop app heard, with the app's own writes (`export_of`, `capture_of`) |
| `cli` | one action per invocation and the exit-code mapping, including a switch's device, persistence and service reload facts |
| `__init__` | the supported surface -- read a config, open a Desk operation, switch profiles, the errors and outcomes -- including `Policy` and the optional profile-backend type `Control`; the only module that re-exports |

## One profile switch, end to end

`oscmix-session --profile tracking`, module by module. The start and a
reload run the same middle part (steps 3 to 8) with their own intent.

1. `cli.main` parses the command line, finds the config
   (`paths.discover_config_path`) and refuses during an unfinished package
   update (`hostservice.maintenance_problem`).
2. `profiles.switch_profile` parses and validates the whole profile onto the
   main config's machine settings (`config`, `sections`, `devices`) and
   checks the maintenance fence for Python callers too. A refusal here has
   written nothing and takes no lock. With `strict=True`, unknown or
   unsupported sections in the main config and target are refusals.
3. `desk.Desk` resolves the interface (`discovery.resolve_device`): its serial,
   sequencer client and lock key. A session retains its already pinned identity.
4. The operation takes `locking.device_lock`, the file lock every writer of
   that interface takes. Start and SIGHUP re-read their selected desk inside it,
   retaining the validation mode selected by the session's startup arguments.
5. The operation calls `backend.connect_backend`, identifying the backend through
   `diagnostics.backend_status` (`process`, `discovery`), connects, checks the
   kernel peer credentials and says HELLO as the desk (`protocol`).
   Entering connects; the first apply, verify or repair takes the lease
   (`Control.begin`). All methods share it.
6. `Desk.apply` delegates to `routing.apply_routing`, which asks
   `reconcile.application_plan` what to write
   for the intent (`reconcile.ApplyIntent`: explicit, repair or reconcile,
   which decides PIN and REMEMBER), refuses a plan that would lose a value it
   must keep (`retention_problem`), one that would exceed a DSP limit of the
   device (`limits.dsp_problem`) or a changed playback mode
   (`streams.PlaybackGuard`), then sends links, waits at the link barrier
   for device reports (`await_link_echo`), and sends the mix and channel
   state.
7. `Desk.verify` delegates to `verify.verify_routing`, which requests a refresh
   and compares the device-origin
   reports (`observation`, `numeric`) with the expected registers, giving a
   `VerifyResult`.
8. The operation acknowledges `Control.finish` and closes the connection;
   only then does `marker.remember_active_profile` record the switch, still
   holding the file lock. Every exit releases the connection and lock.
   A failed write disconnects without replaying or committing a marker.
9. `profiles` asks `process.reload_service` to hand the selection to the
   running service after releasing the lock, if it runs the matching config.
   A partial write retains the previous selection and requests its PIN
   reconciliation; an uncommitted complete write requests no reload.
   `Outcome.reload_failed` retains any reload failure beside the write facts.
   The result becomes the exit code in `cli`, which sends no second reload.

At start, `session` runs steps 3 to 6 before `READY=1` and step 7 in a
background thread with a repair (`verify.verify_and_repair`); a SIGHUP runs
them in `reload` with the reconcile intent, which keeps remembered values.
The start's step 6 first runs the connect check (`connectcheck`): with input
routes declared, one refresh compares the device's input mix with the desk
and records the result beside the journal (`seen`); the apply then proceeds
unchanged.
An unusable desk found by a strict startup re-read refuses with exit 2 before
any writes or readiness. On SIGHUP it skips the reconcile and keeps the
session running. Default compatibility still permits startup fallback.
Read commands use the same operation as a subscriber with no writer lock or
write lease, so they can observe while another operation holds ownership.

`--check` stops at parsing: it strictly validates the main file, every
profile and the stored selection without a device lock, connection, marker
change or service reload. It returns 0 after the complete check, or 2 for the
first failure, including an unreadable profile directory. Explicit profile
selection/restore validates its target directly so it can recover a broken
active selection; its preview uses the same target validation and a
compatibility reference for the previous declared desk.

## The register model is data

`devices.py` declares every register as a row of the shape `registers.py`
defines: path template, OSC type
tags, which channels have it on which device, how it verifies, what a
config may set it to, its bounds and unit, and who wins after the first
write.

Two consequences run through everything else:

- **A config can set exactly what declares a value domain.** Phantom
  power has none, so no `routing.conf` can reach it. That is one rule in
  one place instead of a list of exceptions in the parser, and it is why
  this page names no families: what a config can reach is a property of
  the table, and the table moves when the pin does.
- **The wire type comes from the declared tag**, never from the Python
  value. A `,f` written to a register that reads integers is accepted,
  dropped, and changes nothing.

The table itself is exempt from mutation testing and checked against
recorded device dumps instead.

## Who wins: pin and remember

Every settable register carries a policy. `REMEMBER` is the default: initial
session application and explicit desk selection write its declared starting
value. Repair and later reconcile preserve it regardless of feedback. `PIN`
authorizes restoration subject to device, playback and link-dependency checks.
The pure `application_plan` selects writes from the operation intent;
observation classification remains separate. Retained values are not counted
as confirmations. Indirect link/partner changes are checked before writing.

PIN is enforced at the enumerated startup, repair and reload/resume
operations. Device reports outside those windows trigger a reconcile only
with `[desk] enforce = watch` (`watch`): once they rest, through the same
reload path, and at most three times a minute for one register -- never a
continuous loop.

## The two-phase apply

Channel links are written before the mix matrix, with a barrier between
them. Sending both in one burst silences every even output, because
oscmix only learns a pair is linked when the device echoes the change
back over MIDI, and a `/mix` write that overtakes that echo is evaluated
against the stale flag.

The barrier waits for device-origin reports on the operation connection.
A mixer window has its own subscription and cannot take away the desk receive path.
A quiet device can time out without confirmation; connection failure cannot
be translated into silence or a blind write.
A contradicted link, cancellation or receive error stops dependent writes
with exact sent/pending paths. Background link sync uses the completed verifier
result; no internal observation callback writes inside an OSC delivery.
The pure OSC decoder validates a whole delivery before exposing a report.
Truncated bundles or undecodable messages invalidate the connection rather
than allowing a valid prefix to authorize writes.

## The two seams

**`backend`** is the only module that opens a device-control socket.
`notify` separately sends systemd readiness datagrams. Everything above the
control boundary
borrows the operation owner's `Control` connection. The owner takes the file
lock, connects to the checked kernel peer and acquires a backend lease, then
keeps both across every write, observation and repair. Routing and verification
never select a transport, reconnect or acquire another lease. Profile switch
and main-desk restore use one activation path; the acknowledged operation end
precedes marker persistence under the still-held file lock. Disconnect/failed
completion leaves that marker unchanged.

The connection filters backend-derived cache reports out of hardware
observations and preserves each decoded delivery until its consumer finishes
it. Read actions carry the connected serial and epoch into their result;
they do not resolve snapshot identity again after the read. Their observed
values replace earlier reports, rather than retaining the first report.
Status remains file/procfs/service inspection and opens no control connection.
The dependency graph is acyclic: `backend` may call read-only `diagnostics`,
which uses `process`, `discovery` and pure runtime-path selection from `locking`.
Neither diagnosis nor planning imports a command that writes hardware.

**`devices`** owns the device register and channel declarations. The
`registers.Device` model keeps them out of transport and planning code;
`streams` separately owns the measured UCX-II playback-capacity checks.
Only the UCX II has a register table. The 802 has a channel map but no
register table or hardware qualification; adding declarations alone would
not establish backend support for another interface.

### Exit codes

| Code | Meaning | systemd reaction |
|---|---|---|
| 0 | device absent, clean shutdown, or clean backend exit | none |
| 1 | runtime failure; from the command line also a switch whose write gave out part of the way | restart after 3 s (max 5 per 2 min) |
| 2 | a configuration the unit cannot run: a routing.conf error, two interfaces and no `[device] serial`, or a conflicting device owner; from the command line also a usage error or a refused switch | **no** restart (`RestartPreventExitStatus=2`) |
| 3 | `--diff`: the device and config disagree; profile selection: writes completed but read-back reported differing or invalid values | never seen; the service runs no flag |
| 4 | a switch reached the device but could not be recorded | never seen; flags only |
| 5 | the unit is running and refused the reload | never seen; flags only |
| 130 | interrupted (Ctrl-C) before the backend ran | never seen; systemd stops with SIGTERM |

`diff(1)` returns 1 for "differing" and that is not available here,
because 1 already means a failure. A caller has to be able to tell *the
desk drifted* from *the backend never answered*: conflating them makes a
monitoring check report healthy silence while the backend is down.

## The desktop app

A second package, `src/oscmix_desk_app/`, holds the mixer window. It shows the interface
behind the service's backend, or a desk of example data. What it does for a user is in
the [guide to the desktop app](DESKTOP-APP.md); this is how it is built.

- **The boundary.** Nothing in `oscmix_desk` imports the app or its toolkit, so the
  service and the command line keep running on the standard library alone. Inside the app
  only `adapter.py` imports the toolkit ([Slint](https://slint.dev) 1.19.1, through its
  Python API, whose package Slint versions 1.19.1b1 while it calls that API a beta; pinned
  in `requirements-app.txt`), and only seven modules import the service: `link.py` the
  checked connection, the desk's configuration, the reading of what the backend delivers
  and the time stamp of a write journal, `written.py` the write journals, `deskstate.py`
  what reads a desk (which desk is in effect, the plan an apply writes by, the rules of
  who keeps a difference), `deskfacts.py` what the settings windows need to know of a
  desk's options, `deskextras.py` what a desk does not say, `deskexample.py` the example
  desk's files, and `deskops.py` the operations on the desks (a switch, the switch back to
  routing.conf, a reload, a line saved or added, a setting written, a profile renamed or
  removed, the interface kept as a profile or shown as a config, a file's text opened,
  checked and saved, and their outcome), module by module as
  `tests/test_app_architecture.py` lists them. That test holds all three rules.
- **The interface behind the window.** Four modules stand between the board and the
  backend, and each does one thing. `wire.py` says the mixer as the values the interface
  takes (`render`: a path and its arguments per value). A strip is one channel or a linked
  pair, and a pair's values are said for both of its channels: the interface keeps them
  per channel and carries a write over to the partner for some values only. An input gain
  is each channel's own (`gain_offset`, how far the second channel's lies above the
  first's), so a turn of the strip's knob moves both and evens nothing out. So is the
  phase (`phase_right` is the second channel's): the pair's key turns both sides, the
  settings panel has a key for each. `reports.py`
  puts a report of the interface where the mixer keeps that value (`absorb`; either
  channel of a pair speaks for the strip, because the interface tells a change of a pair
  by its partner channel) and builds the mixer of an interface from everything it said
  (`desk`: linked channels are one strip, and where the two differ the first one speaks,
  except for the gain and the phase, which each keeps).
  Both are pure and are each other's inverse, which a test holds for every value. `link.py` is a thread with one connection in the GUI role
  (`oscmix_desk/guiclient.py`, no second implementation of the protocol): it looks for the
  backend until there is one (where none is, it asks the service's `backend_status` and
  says the two everyday reasons in a user's words: the interface is not found, or it is
  and `oscmix.service` is not running; in the second case it tells whether the app may start
  that service, which the service's `service_start_problem` decides: an enabled default
  session of this desk under systemd. `Link.start_service` starts it through
  `process.start_service`, `systemctl --user start --no-block`, and looks for the backend at
  once), asks it to read the interface, hands reports and meters on,
  and writes one value at a time, of a path asked twice only the newer value; while a desk
  operation owns the interface the writes wait. A real interface reports without a pause
  (its dynamics meters, some hundred a second): the line takes such news in batches, and a
  value asked meanwhile ends the batch, so it goes out at once. The window never waits for it.
  `session.py` runs in the window's thread and keeps the two the same: after every request
  of a hand it writes what `render` says now and the interface does not hold (`flush`),
  and every frame it takes what the line has to tell (`tick`), asking for a new picture
  only when the board shows something else afterwards. A report is weighed by four
  rules: of a value that is still settling after the app wrote it, it is an echo and
  passed over; saying again what its path said last, it is no news (so a value the app
  shows rounded, or a pair whose channels differ, does not look new at every reading);
  saying what the app wrote or knew last, it is no news either, which is how a solo and
  the control room's own doing are not taken for the kept mix; anything else is taken
  into the mixer, and if the kept mix reads another way afterwards the history ends
  there. Nothing is written when a desk is built (the read itself is the backend's
  refresh, in which the backend writes back the mix cells it has not confirmed). What the
  interface never reports (the
  playback sends, names, loopback) starts as it was written last: `written.py` reads the
  service's journals and the app's own, keeps what the app writes there, and reads them
  again half a second after a desk operation and at every F5. Where nobody noted a write it
  starts as assumed, and it is handed on when the channels are linked another way and the
  desk is built anew. A value that had not gone out when
  the line was lost goes out when it stands again. Before the first desk is built the board
  is marked `unread` (the bar's tag), and a first read that replaces what a hand had set
  says so. `read_again` (F5) asks the line for the
  interface's state once more; what it says is weighed by the same rules as every report.
  On the way out `leave` writes the mix
  as it is kept, so what the app did itself does not stay on the interface. For an app that
  is killed, `standins.py` keeps a note in the user's state folder, one file for each
  interface: before a value goes out in the mix's place (`wire.instead` says which), the
  session notes the kept value and the one standing there, and it drops an entry once the
  kept value went out again (`ended` does that for the last writes after `leave`). At the
  first read of a later start `_put_back` writes a kept value back where the interface
  still reports the noted stand-in and where it never reports the value; if every value
  it does report differs, nothing is put back. The note's lock (`flock`, released by the
  kernel however the process ends) belongs to one app: a second window neither notes nor
  puts back.
- **Who decides what.** `values.py` holds the laws between a level and a place on a control
  and the wording of numbers; `mixer.py` holds the channels, their sends to every output and
  what a control may ask of them, and says how a strip reads afterwards. `board.py` is the
  one object the window talks to: the mixer with its history (`history.py`: undo and redo,
  one step per gesture), groups, snapshots, layouts and view options; what a hand asks of
  the effects, the control room, the matrix and the windows is written in `boardparts.py`,
  what it asks of the recorder in `recorderkeys.py` and what it types into a fader's
  level or a knob in `typed.py`,
  as classes the board inherits from. A typed text is read where the value's law lives
  (`values.typed_number`, `typed_level` and `typed_pan`, `knobs.typed` for a knob of a
  table); the window only hands the text on (`ui/typein.slint` is the field, opened by
  the knob, or by the strip for its fader's level). `panels.py` says what the toolbar and the side column
  show, and `meters.py` what every meter shows frame by frame: a bar for each channel of the strip and the strip's held peak. The window's files (`ui/*.slint`) draw that
  and ask for changes through one global (`ui/actions.slint`); they change nothing
  themselves. The window is drawn again whenever something it shows changes, and with
  Slint's Skia renderer always as a whole, so a moving meter costs a picture of the whole
  window: the meters are written thirty times a second (`adapter.METERS`), the parts of a
  strip that do not move with the signal, the side column and the panels at the rows' ends
  carry `cache-rendering-hint` (the renderer keeps a picture of each and draws that until
  something in it changes), and the number above a meter is laid over its room from
  outside the strip's layout (`MeterColumn` in `ui/meter.slint`), because a text in the
  layout that changes with every frame made the layout, and with it every kept picture,
  anew. Colours and measures live in `ui/tokens.slint` alone. Room is shared the
  same way: `mixer.scale_marks` says from which length of a fader's way each number of
  the scale stands (11 px from every number before it in the order unity, the two ends,
  the rest), and the fader only compares that with its own way; what depends on the
  window's own measures is decided in the window: a strip (`ui/strip.slint`) shows its
  knobs only where they leave the fader the height of the three panel keys beside it.
  A row (`ui/row.slint`) is wider than its room where its strips do not fit, or where
  panels stand open beside them. Its strips then move under a Flickable that takes no
  drag; the panel at the row's end lies outside it and stands at the right. It moves with
  the strips only while a panel stands open that has no room beside it. A wheel that turns
  sideways moves the row whatever lies under it: every control that takes the wheel for
  its value asks `Wheel.sideways` (`ui/wheel.slint`) and leaves such a turn to the row,
  as a fader does with Shift held. A knob takes Shift and the wheel as its fine step.
- **One scale for the window.** Every measure in `ui/*.slint` is told in `rem`, a pixel of
  the design, and `ui/scale.slint` says how many pixels of the window that is. It goes by
  the window's height, so a strip (100 rem), the panels at the rows' ends and the side
  column (220 rem each) keep their shape in every window and the width only shows more
  strips or fewer. Before, a strip took its width from the window's and was 88 to 128 px
  wide at a height of 205 to 669. Three facts of the toolkit stand behind the unit:
  `transform-scale` enlarges the pictures `cache-rendering-hint` keeps and blurs them, the
  toolkit's own scale is read once at its start, and texts, lists and inner windows follow
  `default-font-size` by themselves. A global cannot turn a rem into a length, so globals
  type their measures `relative-font-size`. What must stand on whole pixels of the screen
  is rounded with `1phx`: the way from strip to strip, the lines of a plot. A picture that
  repeats keeps its own size, so the meters have a tile for each size of their segments
  (`ui/img/segments-*.svg`). `tests/test_app_scaleui.py` holds the sizes,
  `tests/test_app_sizesui.py` looks into the strips over the whole range, and
  `tests/test_app_architecture.py` refuses a measure written in `px`.
- **The desk in the window.** `deskstate.py` finds routing.conf as the service's command
  line does from the same session, asks `profiles.effective_config` which desk is in
  effect, and reads the files again only when one of them (routing.conf, the profiles'
  marker, a profile) was written since (`DeskFiles`). It judges the desk against what the
  session has heard from the interface with the service's own `reconcile.desired` and
  `reconcile.plan`, the comparison `--diff` prints, and says who keeps a difference
  (`autogain.retained_gains` for AutoSet, `reconcile.policy_for` for REMEMBER and PIN).
  `deskkeys.py` is the board's part: while the desk's window is open the board looks
  again once a second (`watch_desk`, by the time that passes, not by the example's held
  moment), and a filter and the list's first line are kept there. `deskview.py` says what
  the window shows, fourteen lines at a time under heads for the apply's three parts.
  Three more pages of the window hold two desks against each other, the check of the files,
  and what the interface holds and the desk does not say: `deskstate.compare` reads a desk as the service's `profiles.compare_desks` does
  (`reconcile.desired`, the value as written, the policy by `policy_for` or REMEMBER for
  a base), and `DeskFiles.check` calls the service's `profiles.check_configurations`, the
  check of `--check`, again only when a file changed; `deskpages.py` says what the two
  pages show. Looking writes nothing.
- **The desk's operations.** `deskops.py` calls the service's own `profiles.switch_profile`,
  `profiles.restore_main` and `process.reload_service`, as the command line does, and
  turns an `Outcome` into its line (`Outcome.describe`) and how it stands, by the command
  line's exit codes, with what the backend can never report counted as confirmed. A
  switch reads the interface back for seconds, so an operation runs on a thread of its own
  (`Job`) and the board takes its outcome at the next look (`DeskRequests._ended`), even
  with the window shut; the window's own line to the backend waits while the operation
  holds the interface, as for any other writer. Before either the board asks, with the
  judgement of that desk against what the session has heard, and it refuses while a solo
  or a control room key of the app stands in the mix's place, since the app would put back
  what stood there over the new desk. `ExampleDesks` (`deskexample.py`) gives `--demo`
  routing.conf and one profile, has the service's functions work on their texts in a folder
  of the moment, and writes nothing of the user's.
- **A line of the desk.** `deskline.py` says what the two keys under the list can do with
  a chosen line: `writes` tries the desk's value on a copy of the mixer (`reports.absorb`,
  the way a report is taken in) and names what the app would write, and the refusals are
  fixed sentences by the line's state. `Use desk` is a step of the board's history like a
  hand's, so the session writes it at its next flush and Undo takes it back, but for a
  channel's name, which is no step of the history. `Save live` is
  an operation of the desk (`Job`) that calls the service's `deskedit.save_live` with the
  value the interface reported. A send or an output's volume that a route makes goes into
  that route: `deskstate.route_move` says which of its keys would change
  (`deskadd.follow`), and `deskadd.save_route` writes them. Of what the interface never
  reports, the value written last counts (`Written.known`).
- **What the desk does not say.** `deskextras.py` is the board's part of the page `Add`.
  It lists `deskadd.undeclared` of what the session has heard and of what was written last
  where the interface reports nothing, by filters and by the sections of the file, again
  only where the desk or a value it can hold changed. The first filter keeps what the
  backend took from this app (`Link.took`). The key adds what the chosen line stands for
  by `deskadd.add_live`, as a `Job`.
- **Reading back.** The interface says nothing of a value a program wrote until it is read,
  so the app's picture of it would be the one from before. `readback.py` keeps what went out
  and was not said since. While the Desk or the Desk files window is open, or a value waits
  to be confirmed, the session asks for one read once the last value has settled; until the
  answer nothing is saved from the interface into a file (`Board.unheard`). A value the
  interface does not say within twenty seconds is not waited for any longer.
- **The interface as a profile.** `deskcapture.py` is the board's part of the key `Save as
  profile…`: why it cannot ask now, a name of the day no desk has (`proposed`), the name
  field and the save. A save takes no time worth a thread and runs at once:
  `deskops.captured` hands the service's `reads.capture_of` the reports the session heard
  since its last read (`Board.heard`, the interface's name in `Board.heard_from`), what
  was written last (`Written.known`: the journals and what the backend took from the app
  since, `Link.took`), the names the strips have by hand where nobody noted a write, and
  the backend's playback links as they stand now. `capture_of` makes of them the profile
  `--capture` makes of a fresh read: per register the device never reports, the latest
  write. The service's `profiles.save_capture` stores it. What the service warns of
  meanwhile is kept for the window and not printed (`_told`); the outcome names the input
  cells of the mix the profile leaves out, which its base `clear-inputs` silences at a
  switch. `ui/deskacts.slint` holds the window's keys, the question, the name field and
  the outcome; `ExampleDesks` keeps a captured profile among its texts.
- **The desk's files as text.** `deskeditor.py` is the board's part of the window `Desk
  files`: the list, and per file (`Kept`) the text as it was opened, the text a hand made
  of it, the edit the last `Revert` put away and the service's last word. A file without an
  edit is read again when its inode, size or time changed, looked at once a second while
  the window is open. The service judges and writes (`deskfiles.check_edit`, `save_edit`):
  it writes the edited text beside the file, loads every desk the file is part of before
  and after, strictly, in part or not at all, and refuses what loads worse. `may_leave`
  holds up the Quit command once; the toolkit's Python API has no word for a window the
  desktop closes, so that close is not asked about. The interface as a config is
  `reads.export_of`, what `--dump-config` prints. `ui/editor.slint` is the text itself. A
  turn that grows tells it to take another text, so what a hand types is never written
  over by a draw. It keeps every key from the app's shortcuts but those that close or end
  something, since a text that is only read passes letters on, and they would act on the
  mixer.
- **The files of the desk's folder.** `deskfolderkeys.py` is the board's part for the keys
  under that list: it asks for a profile's new name or before a profile is put away, holds
  a file with an unsaved edit back, and takes the kept text, the choices of the Desk window
  and the list along. The service does it (`deskfolder.rename_profile`, `remove_profile`,
  `create_main`); what it refuses stays under the list with the question open. The example
  lays its texts out in a folder of the moment for the same calls.
- **The desk's settings as a form.** `settingsform.py` names the lines of the window `Desk
  settings` by the option each stands for, reads them out of a file's text and says what a
  choice changes there; `deskfacts.py` is its view of the service's tables (the options of
  the clock and the hardware, the keys of `[pin]`, the outputs), so a line can offer only
  what the service takes, and a test loads every choice with the service's own loader.
  `desksettings.py` is the board's part. It keeps no draft: it changes the text
  `deskeditor.py` keeps (`conftext.with_options`), so both windows show one edit, and the
  three keys are the same requests.
- **A channel's panels.** `processing.py` holds a channel's equalizer, low cut, dynamics,
  auto level and settings as values that never change (a change makes a new one, so an
  undo step and a snapshot keep them by holding on to them), and one table with the range,
  the steps and the wording of every knob; ranges and names are those of
  `oscmix_desk/devices.py`. `knobs.py` holds the laws such a row follows: how a knob turns,
  steps and reads. `curves.py` is the mathematics of the two plots, with the
  equalizer's formulas of oscmix-gtk. `handles.py` turns a move of a handle in a plot into
  the values it sets. `channelviews.py` says what each panel shows: a curve is a path in a
  box of fixed shape and a handle's place a part of its plot, so no number depends on the
  size the window draws at. A panel that opens is put into the window's list at its place
  and the open ones keep their elements (`Rows` in `adapter.py`), so only the new one asks
  its row to bring it into view. Phantom power and a channel's name are no part of the mix:
  no undo step and no snapshot touches them.
- **The effects and the control room.** They belong to the whole desk, not to a channel:
  `effects.py` holds the reverb and the echo with a table of their knobs, `controlroom.py`
  the main out, the phones and the switches the interface holds. Both are part of what an
  undo step keeps. A snapshot keeps the effects and leaves the control room as it is: how a
  room listens is no part of a mix. The service's device table declares a range for five
  of the effects' sixteen values; the others take the ranges of the controls of both
  upstream interfaces, read from their sources. A volume knob of the control room is the
  fader of its output: it asks as the fader does, so grouped faders follow.
  `quickviews.py` says what the two panels show, which stand at the end of the playback
  and the output row.
- **What the app does itself in the control room.** Speaker B, the external input, Mute FX
  and talkback are no settings of the interface. `controlroom.py` keeps their switches and
  what each is given; `monitoring.py` says what follows from them. The mix a hand has set
  stays as it is kept, and `monitoring.feeds` tells what every output carries now: the
  channels that reach it with level and pan, and the level of the effects' return. That
  list, not the kept mix, is what `wire.render` sends to an interface; a solo is part of
  it, as silence on every other channel. A switch
  that lacks something (an output for Speaker B, an input to talk back with) is at work
  only once it has it, and `monitoring.needs` words what is missing for the hand that
  pressed its key.
- **The matrix.** The window shows the mixer or the matrix. `matrix.py` holds what a hand
  may do to a cell, `matrixviews.py` what the matrix shows. A cell and a strip are two views
  of one send: the mixer keeps every send in one place (`Mixer.send`, `Mixer.set_send`), and
  the strips show those to the output the mix is made for. The window draws the cells from
  one list, line after line, and one area takes the pointer for all of them, so a cell stays
  the same element while its value changes.
- **The windows.** The effects, the room correction, the device, the preferences, the
  recorder's files, the desk, its settings and its files, the question about the playback
  channels, the list of keys and About open as windows inside the main window (`ui/window.slint`, `ui/windows.slint`), over
  everything between the toolbar and the status bar.
  The board keeps which of them are open and in what order; where a window stands is the
  window's own business. `windowviews.py` says what each shows. A control that stands in a
  panel and in a window is the same value twice, with the same name. What the preferences
  hold is no part of the mix and no step of the history, except the output of the phones,
  which belongs to the control room. `preferences.py` keeps them between two runs in one
  file of the user's configuration folder: the window's look for the app, and for each
  interface the places of the control room's own doing, each as the channel its strip
  begins at. The entry point gives the board its look before the window opens; the
  session gives every desk it builds from an interface that interface's places
  (`apply_room`, so they also outlast a desk read anew) and writes the file at `flush`
  when the board says something else than the file. A value in the file that the app
  could not have written is passed over, one by one. `keptdesk.py` keeps beside them what
  an interface's desk has outside the mix: given names, hidden channels, layouts, the
  groups' members and the snapshots. The session gives it at the interface's first read
  (`apply_desk`); the names before it takes what the interface holds (`apply_names`), so
  a kept name is the interface's own and goes out at no connection. A channel is kept by
  its row and the channel its strip begins at. A snapshot is kept as its record's fields,
  with the strips of its desk and the digest of the slots' text, and given back only to a
  desk with the same strips and with that digest; reading it checks every value for the
  kind its field names (`_built`). `keep` compares the board's part with the one it wrote
  last, so a flush with nothing new encodes nothing.
- **The playback mix nobody knows.** `playbackmix.py` asks what the playback channels shall
  do. The session looks at the notes of who wrote what half a second after the first read
  and again when a desk operation is over, and hands their paths to `meet_playback`: with no
  playback send among them the board opens the window, once in a run and only where no
  answer is kept for the interface (`keptdesk.py`); with one, a question still open is taken
  back. The half second leaves the service its turn, which sets its desk at the same moment.
  `lay` sets every send from an answer. `Session.flush` then takes what it believed the
  interface to hold of them out of its view (`still_held`), so each one is written, also one
  the app showed that way already. The answer is a step of the history only where the sends
  were known; elsewhere the history ends, as a step back would write a guess.
- **The colours of the strips.** `colours.py` holds two maps by row and first channel: what
  a hand chose in the strip's menu (`Board.chosen`, kept by `keptdesk.py`) and what the desk
  in effect states (`Board.stated`, `Config.colours`). The file is looked at once a second
  from the window's tick; while it stays as it is, that is a look at its time and size. A choice is noted with
  the word the file had then and counts only while the file has it, so another desk wears
  its own colours and the choice returns with the first. Colours are no part of the mix,
  the history or a snapshot. `Theme.marked` and `Theme.marked-plate` make the ground of a
  strip and the plate of its name from the seven tones in `Theme.marks`, dark enough that
  every text on them keeps a contrast of 4.5 to 1.
- **What the interface says of itself.** Its clock, the options of the box and its DSP
  are no part of the mixer: `device.py` names them (path, word, how the value reads), the
  session hands the board what the interface reported of them at every look
  (`Board.device`), and the device window shows a line for each (`ui/devicefacts.slint`).
  A value that was not reported, or is none of its path's, reads `Not reported`: unknown
  is not off, and it has no control. A test holds the lists of words, and which of them
  can be set, against the service's table. `optionkeys.py` is the board's part for a
  hand: it asks first where the sound can stop (`device.question`) and puts the value
  among `Board.orders`, so it goes out at once or never, as a command of the recorder
  does, and is no step of the history. The backend does not say a written register
  again. The session therefore shows the value it wrote, asks for the interface's state
  half a second later, and shows what that says; until then the board names it
  unconfirmed and keeps no profile.
- **The recorder.** `recorder.py` reads what the interface says of its recorder
  (`/durec/...`). The four reports that describe a file of the medium's list share their
  path and carry the file's place as their first argument, so the session keeps them by
  path and place (`recorder.place`) beside everything else it has heard, and hands the
  board the recorder's part at every look (`Board.recorder`). `recorder.view` turns that
  into the words of the side column's section (`ui/recorder.slint`), which `panels.py`
  passes on. The backend reads the interface's 16-bit words signed: a time above 32767 s
  and a space from 2048 GB on arrive negative and are put right here. The interface
  reports a recorder value when it changes, and the
  backend passes it on only where it differs from the one it holds. At a refresh, which the
  app asks for when it connects and when it reads the interface again, the backend says the
  recorder's state again from what it holds (patch 0021). Before a backend without that
  patch an app that connects after the last change learns nothing until the next one.
- **The recorder's keys.** `transport.py` says of each of the six keys what it lacks
  before it can do anything (`lacks`), what is asked before its command goes out
  (`question`: ending a recording, deleting a file) and the command itself (`order`: an
  OSC message and the words for the status bar). `recorderkeys.py` is the board's part:
  a press says what the key lacks, asks, or puts the command among `Board.orders`; an
  answer sends the command only while it is still the one that was asked about (the same
  file, still recording). The session takes the orders at every flush and writes them, or
  drops them where the interface is not ready: a command goes out now or never. It keeps
  nothing of a command, so no report is weighed against one and nothing of it is undone.
  The choice of a file (`/durec/file`) is taken by every backend. Play, stop, record and
  delete reach the interface only through a backend that gives them a register; such a
  backend says `/durec/commands 1` at a refresh, and before one that does not the four
  keys lack it. The backend of this tree says it (patch 0022); the backend of 0.10.2 does
  not. The interface records the channels marked for recording: with none marked a
  record starts nothing, so the record key lacks a mark then (`lacks(..., marked)`). On
  the example desk
  `transport.answered` stands in for the interface, so that the keys can be tried there.
- **The stereo link.** How its channels are linked is the interface's to hold, and the
  meaning of a cell of the mix depends on it, so the app predicts nothing: `pairs.py`
  says what a strip's `Stereo` key asks (`change`: a pair is parted, a single channel is
  linked with the single one beside it, an odd channel with the next), `LinkRequests` in
  `boardparts.py` refuses it while a solo or a control room key of the app is on (what
  stands in the mix's place would be read as the mix) and for an output the control room
  works on, and leaves the request on the board (`relink`). `Session.flush` writes it
  after every value that waits, as `/<row>/<first channel>/stereo`, and ends the history.
  When the line says the link went out, the session takes what it knew of the two
  channels' cells out of its view (`pairs.stale`), asks for the interface's state and
  waits until every link was said again (or for its patience). Then the desk is built
  from the reports as at any change of the links (`_build`), with two things more: the
  values the app wrote to those cells are not handed on (`pairs.forget`), and where an
  output rests as the second pair of speakers its kept mix is, as the example would read
  it after the change, because the interface holds silence there. A link the interface
  did not take leaves the desk, puts back what was known and is said. `Board.reshape`
  takes the new desk and carries what stood on a strip to the strips that have its
  channels now (`pairs.places`): groups, layouts, hidden channels, open panels, the
  selection and the output the mix is made for; `reports.carry` does the same for a name
  that was given and for the control room's places. The snapshots and the history end
  with the desk they were of. On the example desk `pairs.answered` stands in for the
  interface: a pair's send goes to both channels, hard left and right into a pair of
  outputs, and of two channels' sends the louder is the pair's.
- **The record view.** A channel keeps the mark the recorder takes it by
  (`Channel.record`). Like phantom power it is no part of a kept mix: `Mixer.press` with
  `record` sets it for an input or an output and never for a playback channel, and
  `Board.press` hands that key to `recorderkeys.py` (`mark`), which makes no step of the
  history. `wire.py` writes the mark as `/input/<n>/record` and `/output/<n>/record` for
  every channel of a strip, and `reports.py` takes it as every switch of a pair: either
  channel's word is the strip's, and where the two differ at once the first one speaks.
  The service's register table holds both, so a desk can declare a mark (`record =`), and
  `tests/backend_app.py` holds their registers before the built backend. `Board.record_view` is an option beside the RMS
  bars and the two rows (`switch_option("record-view")`, a line of the View menu, the
  key in the recorder's heading, kept by `preferences.py`); while it is on,
  `panels.strip_views` gives every input and output `record_shown`, and
  `ui/strip.slint` draws a `REC` key under the strip's keys. That key costs a strip 26
  rem of height, which the playback row has no use for: `ui/app.slint` gives the rows of
  inputs and outputs a preferred height that is higher by it, so the layout leaves the
  three rows' faders one length. The track the recorder plays on a channel (`Channel.play`,
  `processing.Play`) is kept beside the mark and like it: outside the history and a kept
  mix, `/input/<n>/playchan` and `/output/<n>/playchan` in the service's table (`playchan =`).
  A linked pair holds one value at the interface: written to either channel, both report it,
  and the pair plays that track and the next. So both channels are written with the same
  number, and two different ones in a row end as either of them.
- **The recorder's files.** A medium may hold more than a thousand files, so their window
  (`ui/fileswindow.slint`) is handed only the lines that show: `recorderfiles.py` says
  which twelve those are (around the chosen file while the list follows it, from
  `Board.files_first` once a hand has moved the list by wheel or bar), how each reads, and
  what the interface says of the order of play. Without a medium the list is empty,
  whatever the interface still says of the last one. A press on a line is
  `transport.choice`: the command that chooses the file, or the words why nothing is
  asked. It goes the way of the keys' commands.
- **Menus and keys.** `commands.py` holds every command once: its word, its key, whether it
  can be done now, and what it does to the board. The menu bar, the keys and the window
  that lists the keys are built from it, so they cannot disagree. A key reaches it only
  when no control wanted it: the window's own scope is the last to be asked, so a knob
  that has the keyboard keeps its arrow keys and a text field its letters. The two
  commands that reach beyond the board (leaving the app, the full screen) are told to the
  adapter.
- **A newer release.** `updates.py` asks GitHub where its page of the latest release leads,
  with one `HEAD` request on a thread of its own, follows nothing and takes three numbers
  from the address (`updates.answered`). A `Lookout` says when a look is due, a day after
  the last answer and an hour after a failure, and keeps the answer in the state folder
  beside the stand-ins, so a second start within a day asks nothing. `updates.way` tells
  from the files of the system how this installation gets a release, and its commands are
  the app's own words with the three numbers in them. `updatekeys.py` is the board's part:
  the key in the status bar, the lines of the window (`ui/updatewindow.slint`), and who may
  forbid the look, the app's switch or `[app] updates` of the desk's file. A file that
  cannot be read forbids it too. The adapter's timer asks the lookout; the example desk has
  none. The window tests put a file in GitHub's place (`tests/app_live.py`).
- **Installing it.** `Update now` crosses three processes, because a package cannot be
  changed while its programs run. `installing.py` is the app's: it fetches the files of a
  release for pacman (`updates.Way.tool` says who needs them) and starts `updaterun.py` in
  a systemd scope of its own, so that it outlives the app. `updaterun.py` runs as the user
  with the system's Python and imports nothing of the app, whose files are about to be
  replaced. It starts `packaging/app-update` as root through `pkexec` and waits for its
  word `ready`: until then everything is fetched and checked with the mixer still working,
  and an end costs nothing. Then it ends the app, stops the service and answers `go`. The
  helper changes the packages. Afterwards the service starts again if it ran, a note in the
  state folder says what came of it, and the app takes the runner's place; its first look
  at the note (`installing.outcome`) removes it and opens the window. The helper and its
  polkit action are only in the packages (`package_app.updater`), so a source or Nix
  installation has no key. It shares the check of a signature with the repositories' client
  (`packaging/repository/verify.py`).
- **About.** The window the Help menu opens shows the notices the GNU General Public
  License asks an interactive program to show: the version and the toolkit's, the
  copyright line of `COPYRIGHT` (a test holds the two the same), the licence's terms and
  that there is no warranty, the parts under other licences, and the folder with the
  licence texts (`about.py`: `<prefix>/share/licenses/oscmix-desk-app` for an installed
  app, the project's folder for a checkout). It names the contributors too: those of
  oscmix-desk under the copyright line, those of oscmix with the backend's part, each
  person once in the order of the first commit and bots not at all. A test holds the
  first list to the project's history (it needs the whole history, not a shallow clone);
  the second was read from oscmix's history at the revision `install.sh` builds, and a
  test holds that revision to the pin, so another pin asks for the names again. The
  toolkit is named by Slint's release, with the Python package's own version after it
  (`Slint 1.19.1 (Python package 1.19.1b1)`); `--version` keeps the package's version
  alone. `about.py` breaks the lines itself, so the window has no text to wrap. The
  version is the service's: the entry point hands it to the window, because only `link.py`
  imports the service. Beside the lines stands who made it, with the relative23 logo
  (`ui/img/relative23.svg`, the owner's file unchanged; `COPYRIGHT` says what it may be
  used for). The project's page and its issues are the two addresses the app opens:
  the toolkit hands them to the desktop's browser (`Platform.open-url`: `$BROWSER`, then
  `xdg-open`), and the status bar says whether there was one. The window tests' backend
  only notes an address, so the package lifecycle check presses both in the installed app
  with a browser that writes down what it is given, and without any
  (`tests/package_app_about.py`).
- **A strip's menu.** It is one more menu of the same table (`Commands.strip_menu`), made
  for the selected channel and drawn by the list the menu bar uses (`MenuList` in
  `ui/menubar.slint`); a line of small keys is one kind of line more. A touch area takes
  the press of every button, so a right press on a knob never reaches the strip around
  it: every control of a strip passes its right press up, and the strip asks with the
  place in the window. The board selects the channel, the adapter tells the window where
  to open the list. The list was opened by a press, so it stays through the release and
  goes when a line is chosen or a press falls beside it.
- **The status bar.** The board says in words what it did where the window does not show
  it by itself, and why a command did nothing (`Board.say`); a control that shows its own
  change says nothing. `panels.py` says what the bar shows (`ui/statusbar.slint`). A
  count goes with the words, so the same words said again are news again. Until
  something was said the bar says `Ready` where the app is ready (before a read
  interface, and on the example desk) and nothing where it is not. The session
  keeps the bar's first field: the interface's name (without its serial number) and
  sample rate, that it is being read, that a desk operation is setting it, or why there
  is none, in the service's own words. The lamp before it says the same at a glance: red
  without an interface, amber while it is read or set by a desk operation, green when
  the app stands before it.
- **The room correction.** `roomeq.py` holds an output's nine bands with a knob table of
  its own (the ranges and types of `oscmix_desk/devices.py`), the curve they make and what
  a handle does; `roomviews.py` says what its window shows. Its knobs, type keys and
  handles ask as an equalizer's do, so they are steps of the history like those. Whether a
  correction is on, and its delay, stay settings of the channel. The mixer refuses a
  switch that would correct more than the sixteen channels the interface has room for
  (`oscmix_desk/limits.py`).
- **Starting.** `startup.py` settles the display before the toolkit is loaded: without a
  Wayland or X11 display Slint would draw straight on the console's screen, so the app
  refuses to start there and names its window backend. On Wayland it also tells NVIDIA's
  driver not to wait for the screen (`__GL_SYNC_TO_VBLANK=0`): the driver held the whole app
  until its first picture was shown, which on a workspace nobody sees is never. Once the
  window stands the word is taken back, so that a browser the app opens does not get it.
  Started plainly the window opens
  at once with a desk as the interface leaves the factory, and the line looks for the
  backend beside it; `--demo` starts the example desk and no line. `--version` answers
  before all of that and loads nothing: the app's version, which is the service's, and
  its toolkit's as the installed record names it (`startup.version_text`), the two lines
  `--status` reads. A request to end the
  process (`SIGINT`, `SIGTERM`, `SIGHUP`) closes the window, so the app leaves the
  interface as it does on Quit.
- **The size the window opens with.** The toolkit's Python API tells neither the screen's
  size nor the window's, so `opening.py` asks the desktop itself, before the toolkit is
  loaded, and `screens.py` makes the size of the answer (rules and numbers only, no
  desktop). On Wayland, `waylandscreen.py` speaks the protocol over the socket and asks with
  two surfaces that never get a picture, so nothing of it is seen: one of the layer shell,
  anchored to all four edges, which Hyprland and sway answer with the room their bars leave,
  and a window, which GNOME and KDE tell the room in their bounds. KDE answers the first with
  its whole screen, so the smaller of both answers counts. Where the whole screen is all a
  desktop names, room is left for a bar: KDE and Xfce show theirs a second after the login,
  and an app that starts with them would open under it. On X11, `x11screen.py` asks for
  the monitor under the pointer, the window manager's work area and the scale by the rules
  the toolkit uses. No answer within half a second (or a fixed `SLINT_SCALE_FACTOR`, a
  backend that is not a window) leaves 1700 x 1000. Where even the smallest window is too
  large, or a little less shows whole rows, the picture is made smaller through
  `SLINT_SCALE_FACTOR`, which the toolkit reads once at its start. A desktop's own rule
  for new windows would still shrink the window, so for its first second the size is its
  smallest one too (`Opening.held`), and then it is let go to 840 x 672
  (`adapter.STANDS`). The width is held one pixel short: the toolkit
  makes the window as small as it can be before it can draw, and the texts are measured
  anew only when the width changes after that (see the app's font, below). A window that is
  first shown later than its first second, on a hidden workspace, opens as the desktop says.
- **The window as it was left.** `windowsize.py` follows the size and the state the window
  tells (`stands-width`, `stands-height`, `stands-maximized` and `fills-screen` in
  `ui/app.slint`), from the moment it stands, and writes `window.json` beside the app's
  notes when a hand changed one of them. The size is kept in the desktop's pixels
  (`Opening.pixel`), so it holds where the picture is drawn smaller. `screens.again` makes
  the next opening of it. A maximized window does not say what size it goes back to, so the
  last one before that is kept; one that was told less than half a second before the state
  belongs to the state. Hyprland calls every window maximized, so the word counts only in a
  run that asked for it or once the window has stood without it; until then its sizes count
  as a hand's. Omarchy opens every floating window in 1100 x 760: one that opens larger than
  it was left is told that this is the largest it can be, until it stands
  (`MixerWindow._look`). Two things are X11's alone:
  its desktops pass over the wish to maximize a window that is not there yet, so it is asked
  again until the window stands, and the toolkit does not say that a desktop's own key has
  the window fill the screen, so a size that is a whole screen's (`Room.whole`) is no hand's.
- **The command and the payload.** `bin/oscmix-desk-app` is the app's entry point, as
  `bin/oscmix-session` is the service's: beside `src/` in a checkout it runs with the
  Slint of the Python that starts it, and in an installed tree it finds the app in
  `lib/oscmix-desk` and the toolkit in `lib/oscmix-desk/vendor`, which it puts before
  any other Slint that Python knows. `scripts/stage-app.py` assembles what a package
  of the app holds: the app's files (a file of a kind it does not know stops it, so
  nothing the window loads is left out silently), the command, the desktop entry
  `oscmix-desk-app.desktop` with the icon, and the toolkit. The app's font goes with
  the app's files and its licence with the package's licences. No distribution packages
  Slint's Python API, so the toolkit is Slint's published wheel for the machine. It is
  given as a local file, taken only when its SHA-256 is the one that
  `packaging/slint-wheels.json` pins for the machine (the version of
  `requirements-app.txt`), and its files are staged as they are, the package and its
  metadata and nothing else. The pins name an aarch64 wheel too, but the packages are
  built, tested and offered for x86-64 only. The stage uses no network and installs nothing.
- **The app in a source installation.** `install.sh` ends with `scripts/install-app.py`,
  which makes the same stage and puts its parts under the user's prefix: the app and the
  toolkit beside the service's runtime in `~/.local/lib/oscmix-desk`, the command
  beside the service's, the desktop entry with the command's full path (a desktop
  session's `PATH` need not hold `~/.local/bin`), the icon, and the licence texts in
  `~/.local/share/licenses/oscmix-desk-app`, the place the About window derives from the
  app's own. The wheel comes from `--slint-wheel FILE`, from the installer's cache, or
  from the address the pins name, and only the pinned hash lets it through. The app
  imports the service's modules from the folder it shares with them, so no app of an
  earlier installation stays beside a new service: one that cannot be installed, or
  one left out with `--without-app`, takes the earlier one away.
- **The app's package.** `scripts/build-package.py --with-app --slint-wheel FILE` makes
  the payload a package, `oscmix-desk-app`, beside the service's, in the same three
  formats and with the same record of what was built (`scripts/package_app.py`;
  installed, the record is `/usr/share/oscmix-desk/app-package.json` and names the
  wheel). The package needs the service's of exactly its version and revision, because
  the app talks through the service's own modules. What the toolkit's native module is
  linked against the package tools read from the module itself; what it opens by name
  only when a window is made, no tool can see, so the package names it: the libraries
  for a window on Wayland and on X11 are needed, the two for drawing through the
  graphics card are recommended (Arch knows no recommendation and needs the small
  library that finds a driver). The package holds every staged file as it was staged:
  the RPM is built without the distribution's post-processing, which would strip the
  module, and a build whose package differs from its stage in one file stops. It takes
  the place of the companion `oscmix-desk-gtk` of the releases up to 0.10.2, whose
  icon it also holds: an older companion is replaced (DEB `Breaks` and `Replaces`, RPM
  `Obsoletes`, Arch `conflicts` and `replaces`). For
  APT `scripts/package_transition.py` builds a transitional package of its name, at the
  app's version, that holds only its notice and needs the app of exactly that version,
  so that `apt upgrade` and `apt full-upgrade` change over by themselves. The old companion's own
  scripts take it away, and while it runs it keeps the service's package from changing.
  A signed repository is made of the service's
  package, the app's and the repository client (`scripts/build-repository.py`): an APT
  channel takes the transitional package only beside the app of exactly its version, an
  RPM channel takes no package of the companion's name, one that a channel already holds
  stays in its index, and a renewal signs again whatever a snapshot holds, also one from
  before the app.
- **The app's package and the maintenance markers.** The package has a marker of its
  own, `/var/lib/oscmix-desk/app-package-update`, set before its files change and
  cleared when it is configured or removed, by the same guard as the service's package
  (`packaging/package-guard --component app`). It waits only for a running desktop app,
  since nothing a service or a session runs from is in it, and neither the service nor
  the desk's commands read its marker: a half-installed window must not keep a desk
  from being applied. In the other direction a running app does keep the service's
  package from changing. The guard knows a running program by a
  word of its command line, and this package bears its program's name, which the
  command that installs or removes it names too: the word `oscmix-desk-app` therefore
  counts only as a process's own name or as a path to the program
  (`/usr/bin/oscmix-desk-app`), or `apt install oscmix-desk-app` would wait for
  itself. The app reads both markers before it
  loads anything (`startup.maintenance_refusal`): while the service's package or its
  own is being changed, or a change was left unfinished, it does not start and names
  the marker, because run from a mixture of two versions it would write to the
  interface. That covers a package unpacked beside a service of another version, which
  `dpkg` leaves unconfigured with its marker standing. The app is not compiled by its
  package; bytecode that a start as root left beside its files is removed with the
  package.
- **The app's package never gets ahead of its service.** The service's package refuses
  a change while a mixer runs, and the app's does not wait for a service. What then
  happens to a change of both differs by format. RPM goes on with the next package of
  a transaction after one was refused, and would install the new app beside the old
  service, whose guard then clears the app's marker: the app's RPM therefore asks for
  its service itself (`package-guard install --component app --service BUILD`) and
  goes on only when the service's own change is under way (its marker stands) or the
  installed service is of exactly its build, as `/usr/share/oscmix-desk/package.json`
  names it. RPM installs a required package first, so the question finds its answer.
  pacman asks every hook before it changes anything and stops at the first refusal:
  the service's hook is named to run before the app's, so that the app's has set no
  marker by then. `dpkg` has no fixed order and is asked nothing: it unpacks the app's
  package, leaves it unconfigured, and the standing marker keeps the app from starting.
- **The application's name.** The adapter tells the toolkit the application id
  `oscmix-desk-app` (`startup.APP_ID`) before the window is loaded, where alone it
  counts. It is the desktop entry's name, by which a Wayland desktop joins window and
  entry; the entry's `StartupWMClass` says the same for X11, where the id is the
  window's class.
- **The toolkit's notices.** Slint's wheel lists its components (a CycloneDX list in
  its metadata) and holds no licence text, so the payload carries one file with them,
  `Slint-NOTICES.txt`: Slint's own notice and the licence the package takes it under
  (the GPL, version 3), what Slint's map of its files' licences says of files under
  another licence or of another holder (icons, a font, its logo), the code inside the
  binary that the list does not name (Skia and what Skia is built with, as far as it is
  known), a line for every component with the texts its crate carries, and each
  distinct text once. `scripts/slint-notices.py` writes it from one folder of inputs
  and takes each only with a known hash: the wheels and Slint's source archive as
  `packaging/slint-wheels.json` pins them, every crate by the hash the wheels' lists
  state, and the further texts by the hashes in the pins, which also name where each
  input comes from (`--list` prints that; the script fetches nothing). The result is
  kept in the repository as `packaging/slint-notices.txt` with
  `packaging/slint-components.json`, the record of the components and of the text's
  hash. `scripts/stage-app.py` takes the notices only when the record names exactly the
  components the wheel's own list names for the machine and the text is the one that
  was written, so another Slint stops the stage until its notices are written.
- **The font.** The window names one font for every text, Archivo, and brings the file
  (`ui/fonts/Archivo.ttf`, imported by `ui/app.slint`, with its licence `OFL.txt`
  beside it). A text is then as wide on any system as it was measured here, which the
  strips and the tests of the window rely on. Slint draws a family it does not
  find with the system's font and says nothing, so `tests/test_app_font.py` holds the
  widths of the menu bar's words as Archivo sets them. A character Archivo lacks
  still comes from a font of the system. How the letters stand inside a text's width
  is the system's doing: the toolkit draws them with the system's FreeType and
  Fontconfig, and in the pictures of the package qualification the gaps between the
  words of small texts are narrower on Fedora 44 and Arch than on Debian 13.
  The font's name is bound to the window's width (`ui/app.slint`), which has every
  text measured anew once the window has its size. Slint 1.19.1 measures the texts
  for the window's first size before its Skia renderer, the one a package runs with,
  has a surface, and that renderer empties its text cache when it gets one: what was
  laid out from such a measure, a field as wide as its text, was never told of a
  later text. The development binary of the window tests draws every picture whole
  and does not show it, so the package qualification checks it on the installed app
  (`tests/package_app_late.py`).
- **Testing.** The plain modules are tested as functions. The window is tested as a running
  process on Slint's headless backend: `tests/app_window.py` reads the elements with their
  place, role, name and value, takes screenshots, and sends pointer and key events, so a
  test does what a hand does. With an interface behind it the window is tested twice:
  before a scripted backend that says what an interface says and keeps what the app
  writes (`tests/test_app_liveui.py`), and before the built backend with simulated MIDI,
  where a hand on a fader ends as a register on the MIDI side (`tests/backend_app.py`,
  beside `tests/backend_gui.py` for the connection alone). The package qualification adds
  the installed app, started by its command with the toolkit's own binary, before the
  installed backend with simulated MIDI (`tests/package_app_backend.py`): what reaches the
  interface while the app connects, stands by during operations of the command line and
  finds a new backend, the colour of the status bar's lamp on the screen, and the window
  as an assistive tool reads it (`tests/package_access.py`): the toolkit puts every
  control and the status bar's texts on the session's accessibility bus, so the check
  reads the bar's words and presses a key without a pointer. That reading does not
  depend on who draws the screen, and the check runs inside a GNOME, a KDE and an Xfce
  session as well (`tests/desktop_session.py`).

## Design constraints

- **Python, standard library only.** The app above is the one exception, in a package of
  its own that the service never loads. The original implementation was shell
  + inline Python. A single Python process gives testable pure functions,
  real signal handling and process supervision, and error messages that
  name the section/option at fault -- without adding a single dependency
  beyond what the shell version already needed.

- **User-owned state and explicit host integration.** The source installer
  puts its runtime in `~/.local`; native packages and NixOS use their managed
  system locations. Configuration, profiles and the active marker remain
  with the selected user. Root installs host activation/resume adapters and
  the shared runtime directory. A source install with `--no-udev` omits those
  host changes and uses the per-user runtime fallback. Installation
  and explicit hardware activation remain separate operations on every target.

- **The desktop app shares the read-only identity checks.** It uses the
  ordinary config lookup and backend inspection (`diagnostics.backend_status`,
  through its `link.py`) and its own maintenance fence, and it starts no
  service. `--status` in turn asks the app's command, never its code:
  `oscmix-desk-app --version` prints the app's version and its toolkit's from
  the installed record, before any refusal and without loading the toolkit,
  and `desktop` compares the version with the service's.

- **Routing lives in the config, not in code.** A new desk session applies
  its declared starting state through the backend. Later repair and reconcile
  preserve REMEMBER controls; explicit profile/main-desk application may
  deliberately restore the declared values.

- **udev remove matches `ENV{PRODUCT}`.** At remove time the sysfs
  attributes are already gone, so an `ATTR{idVendor}` match never fires.
  What ends the service on unplug is not this rule but the backend
  exiting with its device; the remove match is what lets the
  user manager retire the device unit it tagged on add.

- **Stale cleanup identifies the control owner.** The listening SEQPACKET
  inode in `/proc/net/unix` is associated with `/proc/<pid>/fd`, the executable
  and its exclusive ALSA bridge. Only this user's orphaned backend for the
  selected sequencer client and serial may be terminated. A pidfd pins the
  process and the association is checked again before signalling. A live desk,
  another device or uncertain ownership is a refusal. The backend handles
  abandoned socket files under its own owner lock; desk does not kill an old
  UDP session to make room.

- **One interface, resolved once.** `discovery.resolve_device` answers
  which interface a desk is for -- serial, sequencer client and lock key
  together -- and the service, a switch, a restore and a reconcile all
  use that one answer. `[device] serial` selects among identical
  interfaces; without it more than one candidate is refused, never
  guessed. A switch checks the control owner and exclusive ALSA bridge,
  connects to the matching kernel peer, and acquires the whole-operation
  lease while holding the device file lock. The shared runtime directory
  belongs to `root:audio`; filesystem access, process identity and operation
  ownership are distinct checks.

- **Named PipeWire sinks are generated, not hardcoded.**
  `oscmix-session --pipewire-sinks` derives one loopback sink per stereo
  output pair, named after the first route targeting that pair, an
  input-monitoring route included; mirrors and a base's routes get none. It
  auto-detects the Fireface sink node via `pw-dump` and takes only a sink
  whose channel N is the interface's channel N: on ALSA's HiFi profile the
  card is split into one sink per connector, and most of them hold others.

## Installed files

NixOS uses the same runtime and upstream patch series in one immutable store
output, built through the common preparation and payload functions. Its opt-in
module adapts the existing systemd user unit, udev rules and shared lock directory.
Deployment identity lives in a generation-owned file; the ordinary persistent
package fence protects changes of that identity. Configuration, profiles and
marker stay in the user's writable configuration directory. No additional
runtime manager or protocol implementation is introduced.

Silverblue layers the ordinary Fedora RPM pair into its immutable deployment.
The common systemd user service and setup opt-in remain the runtime interface.
Its RPM composition sandbox defers package-maintenance hooks; the operator uses
the common guard on the booted host before deployment changes and finishes the
persistent fence only after checking the new booted payload.

The source-installation layout is:

```
~/.local/bin/oscmix                  backend (built from upstream)
~/.local/bin/alsaseqio               ALSA sequencer bridge (built from upstream)
~/.local/bin/oscmix-session          backend supervisor (this project)
~/.local/lib/oscmix-desk/            the package (this project)
~/.local/share/oscmix-desk/backend-source.json       (what the backend was built from)
~/.config/oscmix/routing.conf        your routing (never overwritten)
~/.config/systemd/user/oscmix.service
/etc/udev/rules.d/90-rme-fireface.rules              (root)
/usr/lib/systemd/system-sleep/oscmix                 (root; queue resume work)
/usr/lib/systemd/system/oscmix-resume.service        (root; reload after user.slice thaws)
/usr/lib/tmpfiles.d/oscmix-desk.conf                 (root; /run/oscmix-desk, group audio)
```
