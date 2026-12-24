# Runtime status and the mixer window

These commands work in source and native installations.

```sh
oscmix-session --status
oscmix-session --status --json
```

Status reads configuration, procfs, installed files, the desk's records beside
the device lock and service-manager metadata, and asks the desktop app's
command for its version and its toolkit's (`oscmix-desk-app --version`, which
opens no window and loads no toolkit).
It sends no OSC request, binds no socket, opens no audio stream,
starts no service and writes no files. It works while the interface is
disconnected or the desktop app is open. Installer preflight
and `oscmix-setup --check` still diagnose their installation tasks.

The displayed profile is the configuration selected for this invocation.
A stale profile marker is reported separately from the fallback main desk.
Neither a stored profile name nor an active/ready service establishes what
the device currently holds. `verification` is always `not-performed`.
Use `--diff` when you want a hardware read-back.

## JSON schema 3

Top-level fields are `schema_version`, `desk_version`, `read_only`,
`configuration_valid`, `verification`, `sections` and `note`. Consumers
should check `schema_version`, tolerate additional fields and use state
fields rather than parse explanatory text. Unknown values are `null`;
unknown/unavailable observations have an explicit state and a detail.

| Section | Meaning |
| --- | --- |
| `installation` | Running Python/package path, entry point, resolved backend file/hash, native metadata and, under `maintenance`, the markers of an unfinished change: `service` (host service), `core` (the service's package) and `app` (the desktop app's package) |
| `configuration` | Main and selected file, stored/effective profile, device selector, legacy port fields and, under `remote`, what `[remote]` asks for (`listen`, `clients`, `phantom`, `meters`, or `null` when it is off); `loaded`, `fallback` or `invalid` |
| `service` | Independent systemd or registered OpenRC/runit observation: `observed`, `unavailable` or `unknown`; never a verification result |
| `backend` | Exact interface/ALSA-client association: `ready`, `absent`, `conflict` or `unknown`; PID only when identified |
| `backend.running_file` | Kernel executable reference/hash for an identified backend; comparison with the resolved file, or an explicit read failure |
| `playback` | `observed`, `idle`, `unobserved`, `unsupported`, `unknown` or `not-applicable`, with available mode fields |
| `backend.endpoint` | Selected per-device Unix control socket path; status does not connect or reserve it |
| `playback_matrix` | The tracked playback matrix: `known`, `re-established`, `unknown` or `not-applicable`, with `summary`, `evidence`, `detail` and `note`; never a verification result |
| `connect_check` | The last connect check: `matched`, `mismatched`, `incomplete` or `not-checked`, with `at`, `compared`, the `mismatched` cells, `unreported`, `invalid` and whether it is `current` for the running backend |
| `desktop` | The desktop app: its `command`, its `version` and its `toolkit`'s version as the command says them, and a `problem` (the app is not installed, it is of another version than this service, it does not find its toolkit, its answer is not understood), or `null` when none |

Schema 3 describes the desktop app in `desktop` (`command`, `version`,
`toolkit`, `problem`) where schema 2 described the upstream GTK mixer
(`binary`, `connection`, `problem`), and names the maintenance markers
`service`, `core` and `app` where schema 2 had `service`, `core` and `gtk`.
The text form says `problem: none` where nothing is wrong; it said `unknown`.
Schema 2 removed schema 1's `receive_port` section: the desk and a mixer
window no longer compete for a UDP reply socket. `configuration.send_port` and
`receive_port` remain accepted configuration data for compatibility; they do
not select the coordinated endpoint. Native host registration can supply
`service.manager`.

`ready` means that procfs associates the listening control endpoint with the
selected interface, backend and exclusive ALSA bridge. This is a momentary
inspection, not a protocol handshake or reservation. File hashes
and package metadata describe software identity, not successful hardware
tests. A service observation and a manual backend observation remain separate;
status does not infer supervision from a process merely existing.

Exit 0 means the status report was produced with a valid effective config,
including a main config used because the stored profile does not load
(`fallback`). An absent device or optional GUI is still a useful status
report. Exit 2 indicates invalid configuration; `--status --json` still
prints its diagnosis. An `--osc-port` outside 1..65535 is also exit 2, with
an error line instead of a report. Conflicting CLI actions are usage errors.
`--json` requires `--status`.

In the text output, `none` for `stored_profile`, `effective_profile` or
`configured_serial` means there is none; `unknown` elsewhere means it could
not be determined. The JSON uses `null` for both.

## The playback matrix and the connect check

The UCX II reports its playback matrix to no client, in class-compliant or USB
mode, in any state tested: USB captures, hardware tests and static analysis of
its firmware agree on that (2026-09-28 to 2026-11-06). TotalMix FX does not read
it back either and keeps its own copy (measured on an iPad on 2026-11-04 and on
Windows with RME's driver on 2026-11-06). The desk does the same: it keeps what
it wrote, and `playback_matrix.summary` is one of:

| Summary | Evidence | What it rests on | What it does not prove |
| --- | --- | --- | --- |
| `known (CC Mix preset <name>)` | static | Since the interface appeared, the device reported CC Mode on and a CC Mix preset (`6ch + phones`, `8ch`, `20ch`), and nobody noted a playback write since. In those modes the firmware routes playback by a fixed table of its own. | It is a reading of the firmware, not a read-back or a measurement. A playback write that nobody noted, or by another host, is not excluded. |
| `re-established by the desk` | write record | Since the interface appeared, the desk wrote every playback register it declares, the latest recorded write of each holds the declared value, and the device reported CC Mix `TotalMix App`. | Never that the hardware holds the values. A write that nobody noted, the front panel and another host are not visible; undeclared playback cells are not covered. |
| `unknown` | none | Anything else; `detail` says why: no running backend, the interface re-appeared since the writes or nothing was applied yet, another writer's latest write differs, for example a fader moved in the desktop app, the CC mode was not reported, or playback was written in a preset mode, where its effect is not established. | -- |

"Since the interface appeared" means since the running backend process started,
read from procfs: the backend exits when its interface goes away. The writes
come from every user's write journals beside the device lock: the desk's
(`<interface>.written.<uid>.json`), the desktop app's
(`<interface>.app.<uid>.json`) and the OSC remote control's
(`<interface>.remote.<uid>.json`). The CC Mode and CC Mix reports any writing
desk operation saw are kept beside it in `<interface>.seen.<uid>.json`.

`connect_check` is the comparison a start makes before its first write, for
the input routes it declares: the device's reported input mix against the
declared values, within TotalMix FX's tolerances (0.07 dB, pan 0.007 of full
scale). Each `mismatched` entry names the route, the path, the device value and
the declared value (`level_db` is `-inf` for a silent cell). The start then
applied the desk as it always does; the check never refuses or asks. `current`
is false for a check recorded before the running backend started.

## Opening the mixer window

Run `oscmix-desk-app` or use its menu entry, "oscmix-desk" (described as
"Fireface Mixer"; a search for RME, Fireface or TotalMix finds it too). The command
comes with the package `oscmix-desk-app`; a checkout runs it as
`bin/oscmix-desk-app` ([guide](DESKTOP-APP.md#install-and-start)).
`oscmix-desk-app --version` says its version and its toolkit's without opening
a window; `--status` reports the same under `desktop`.

The app does not start while a maintenance marker of the service's package or
of its own stands, and names the marker. It finds the backend of the configured
interface as the desk does, by the exact backend socket, process and device
serial, and it starts no service by itself. Without a backend its status bar
says which of the two everyday reasons holds: the interface is not found, or it
is found and `oscmix.service` does not run. Where that service is enabled and
stopped, the bar offers a key "Start service" (also in the Device menu), which
starts it with `systemctl --user start --no-block`; a session with a command or
environment of its own, another desk's configuration, or an OpenRC or runit
service is never offered. A backend that appears later is found by the app
itself. Start the desk with `oscmix-session` in a terminal, or
explicitly enable automatic operation using the installation guide; for
registered OpenRC/runit installations the administrator starts the service.

The upstream GTK mixer and its launcher `oscmix-launch`, which the releases up
to 0.10.2 installed, are gone. The launcher started an enabled default service
when no backend ran; the app does not.

## Read-back while using the mixer

The app can remain open during `--diff`, a profile switch or selective reload.
Each consumer receives its own subscription. The backend coordinates refresh
windows and bounds waiting; unavailable or damaged feedback is reported as
failure rather than permission to write blindly.

A desk write operation holds one lease through application, verification and
repair. The app keeps receiving observations and meters during that lease; a
change made in its window meanwhile waits and goes out when the operation has
ended, and the app reads the interface's state afresh. Closing the app is
necessary for software replacement, not ordinary desk read-back.

To restore PIN values while retaining REMEMBER settings, use
`systemctl --user reload oscmix.service`, or `oscmix-service reload` for a
registered OpenRC/runit service. A manually supervised session accepts SIGHUP
on its session PID. An explicit `--profile NAME` or `--no-profile` reapplies
declared starting values and verifies them strictly. Later reconcile retains
every REMEMBER value even without feedback; link or stereo-partner dependencies
can still refuse a write that would change it indirectly.

A disconnected or replaced backend invalidates the connection. Inspect the
reported sent/pending paths and use a new explicit operation after recovery;
there is no automatic write replay or hardware rollback. The playback mix
matrix is never reported by the device and stays unverified. The control
connection is described in [the backend control protocol](BACKEND-CONTROL.md).
