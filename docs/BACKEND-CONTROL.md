# Coordinated backend wire contract (ODK1)

The local protocol between the patched oscmix backend, the desk and a mixer
window: the desktop app (`oscmix_desk/guiclient.py`), in the GUI role. It uses
one Linux `AF_UNIX/SOCK_SEQPACKET` connection; each packet contains one frame.
It is not an additional hardware protocol.

All integers are unsigned big-endian. The 24-byte header is:

| Bytes | Meaning |
| --- | --- |
| 0–3 | ASCII `ODK1` |
| 4–7 | Kind |
| 8–11 | Request number |
| 12–15 | Role (HELLO), result code (replies), lease or window state (events 16 and 18), observation origin (event 17) |
| 16–23 | Lease generation; observation sequence or window number for those events |
| 24 onward | Kind-specific payload, at most 8192 bytes |

The backend serves at most 16 connections, and closes one that has not sent
HELLO within three seconds. A client starts request numbering at 1 and
increases it by exactly one. Zero, replay, gaps, wrap, bad framing, excess
payload, a second HELLO, a nonzero code on any request but HELLO and a payload
on any request but WRITE disconnect it.
There is no automatic reconnection or replay. Replies set bit `0x80000000`
on the request kind and retain its number. Events have request number zero.
An observation sequence may have gaps because subscriptions select origins;
gaps alone do not prove loss.

## Requests

| Kind | Name | Code and payload |
| --- | --- | --- |
| 1 | HELLO | Role: 1 desk, 2 GUI, 3 reader. Payload: 32-bit origin mask (1, 2, 4 or their union). Required first. |
| 2 | BEGIN | Acquire an operation lease or return busy (1). Only the desk role may hold one; GUI and readers get 6. No payload. |
| 3 | END | Release this connection's lease, using its current generation. |
| 4 | KEEPALIVE | Renew the five-second inactivity limit. The 90-second total limit remains fixed. The lease owner's WRITE renews it too (patch 0016). |
| 5 | WRITE | One literal OSC message, using the lease generation or the GUI's last observed free generation. Refused with 2: bundles, address patterns (`*?[]{}`) or non-printable characters, addresses starting with `/refresh` or `/register`, type tags other than `i`, `f` and `s`, and non-finite floats. |
| 6 | REFRESH | Request a new hardware refresh receive window. No payload. |

Code is zero except on HELLO. Replies normally have no payload. A successful
HELLO contains 16 random epoch bytes, the actual server PID (32 bits),
implementation version 1 (32 bits), and its NUL-terminated MIDI device name.
Compare the PID with kernel `SO_PEERCRED` and the externally resolved
backend/bridge/interface identity. The name is not authentication. A changed
connection invalidates all prior observations.

Result codes: 0 processed, 1 busy or stale generation, 2 invalid command,
6 no matching ownership or a role that cannot hold a lease. Codes 3–5 are
reserved; expiry, shutdown and overflow close the connection. A processing
acknowledgement is not hardware read-back. A WRITE to an address that no
backend node handles is also answered 0: the reply says the message was parsed
and dispatched, not that a register exists or changed. If an acknowledgement
is lost, a submitted write may already have reached the device.

Edits of the GUI role are never queued for later execution. During a desk
operation they are rejected. Release advances the generation so an old edit also fails
when the backend becomes free. Readers cannot write or acquire leases.
The desktop app and the service's [OSC remote control](OSC-REMOTE.md) are clients
of the GUI role and are held to the same rule by the backend; each keeps a refused
edit itself and sends its newest value once the lease event says the interface is
free. A REFRESH from that role that
cannot run at once is remembered by the backend and run after the operation.
Every connection learns the lease state right after HELLO and on each change
(event 16); with `[desk] enforce = watch` the service keeps one reader that
subscribes to device reports only and judges none that arrive while a lease
is held, since those belong to the operation holding it.

## Timing

The desk retries a busy BEGIN for up to 30 seconds and a busy REFRESH for up
to 12, waits two seconds for each acknowledgement, and sends a KEEPALIVE
every second while it holds a lease, also while it stores its write journal
and device record: a helper thread writes those, since an fsync that stalls
for some seconds would otherwise outlast the idle limit (from 0.10.1).

The lease owner's WRITE renews the five-second idle limit once its command has
run, so a WRITE the MIDI side holds up no longer ends the lease (patch 0016); a
refused WRITE renews nothing. The backend still checks the idle limit before it
handles the next request, so MIDI work ahead of that request, such as the meter
timer's, counts against it. The backend itself exits when one MIDI write is
not finished within two seconds. A desk that gets no
acknowledgement within two seconds closes the connection. Each of these ends
the operation, and the write in flight counts as possibly sent.

## Events

| Kind | Name | Code and payload |
| --- | --- | --- |
| 16 | Lease state | 0 free, 1 busy; current lease generation; no payload. |
| 17 | Observation | Origin 1 MIDI register handler, 2 command/cache handler, 4 meters; OSC delivery as payload. |
| 18 | Refresh window | 1 started, 0 ended; window number; no payload. |

Origin describes the backend path producing the report. It does not add
hardware generation tags, atomic snapshots or capabilities absent from the
register model. Input-mix reports are suppressed until their level, pan,
links and required stereo partner have been observed since the last
command/refresh.
A cached playback stereo flag is never hardware confirmation
merely because it arrived over this connection.

A refresh reply precedes its window-start event and resulting reports.
With a refresh the backend says by itself, as derived values, what it holds and the device
does not report again: every playback stereo flag and, since patch 0021, the recorder's
state as the device last reported it (the file list sixteen files a delivery and 1050 files
at most; nothing of what the device has not reported). Since patch 0022 it says
`/durec/commands 1` before that state where the device has registers for the recorder's
commands: play, stop, record and delete then reach the device, a record after the two
words that set the device's clock to the host's local time, a delete only for a file of
the reported list.
A refresh is not write-free on the wire. Upstream oscmix writes every input mix
cell the device reports back as the coefficient it derives from the report
(`newmix()` -> `setlevel()`): 800 words per refresh on a UCX II, each cell
rounded to the report's 0.1 dB. Since 0.10.0 (patch 0019) a report that says
what the backend's own cache would publish confirms the cache and is not
written back; any other report still is. Measured 2026-11-07 (usbmon): 800
words per refresh before, 8 after, and a cell written at -3.05 dB kept its
value instead of returning at -3.1 dB. The 8 are silent cells the device
reports with a pan: a zero coefficient holds no pan, so their zero is written
again.

The first refresh of a backend that has just started finds an empty cache, so it
writes every cell that is not silent. The device needs that: a UCX II that was
switched off and on reports its mix as before and passes none of it on until the
coefficients are written. Measured 2026-12-31 through output loopback: six outputs
digitally silent at their old reported levels, and one cell written at the level it
reported brought its pair back.

Only one ten-second window runs at a time. A desk retries busy requests within
its operation deadline before accepting a fresh window. GUI refresh requests
while busy coalesce into one pending request, dropped on disconnect. Window
end means elapsed receive time; it is not a complete-dump certificate.

Clients preserve delivery boundaries when deciding whether a confirmation
has survived all messages. Invalid or oversized deliveries cannot become
partial successful reads. Backend shutdown, MIDI EOF, blocked MIDI writes,
protocol loss and queue overflow invalidate the connection and its authority.
The ALSA bridge also terminates after reported input FIFO loss (`-ENOSPC`),
so a known gap cannot silently leave old observations or a writer lease valid.
An observed MIDI hangup/error takes precedence over buffered reports and queued
client writes, even when the pipe also reports readable tail data.

## Testing a backend build

The manifest pins the upstream commit and each patch's SHA-256. Preparation
exports that commit without using upstream worktree edits:

```sh
python3 scripts/prepare-backend.py --upstream /path/to/upstream-checkout \
    --destination /path/to/new-build
make -C /path/to/new-build 'CC=cc -std=c11' oscmix alsaseqio
OSCMIX_CONTROL_BINARY=/path/to/new-build/oscmix \
    python3 -m pytest tests/backend_control.py tests/backend_mixer.py tests/backend_writes.py \
        tests/backend_gui.py tests/backend_app.py tests/backend_remote.py
```

`tests/backend_gui.py` qualifies a mixer window's connection, and
`tests/backend_app.py` the desktop app's window in front of it (headless;
skipped without `slint` and `slint-dev` of `requirements-dev.txt`).
`tests/backend_remote.py` sends OSC packets to the service's
[remote control](OSC-REMOTE.md) in front of it.

`tests/package_app_backend.py` does the same for the installed desktop app and
the installed command line in a package qualification run: it starts
`oscmix-desk-app` by its command before `/usr/bin/oscmix` with simulated MIDI
and reads what reaches the interface, the colour of the lamp in the window's
status bar, and the window's texts and keys by the accessibility bus (it needs
the system Python's GI/AT-SPI packages for that). It runs only as an ordinary
user in a disposable container, under Xvfb and a private `dbus-run-session`;
with `--desktop` it runs inside a desktop session that
`tests/desktop_session.py` starts.
