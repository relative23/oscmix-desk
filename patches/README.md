# Upstream patches and the coordinated backend series

`backend-series.json` is the reproducible backend of this release: full base
commit, protocol and SHA-256 for each patch applied by
`scripts/prepare-backend.py`. The installer and the package builds prepare and
verify this exact series. Patch 0003 extends the existing backend and the ALSA
bridge; 0004-0019 refine it, 0020 keeps upstream's DURec
file list handling from ending the backend, 0021 says the recorder's state
again at a refresh, and 0022 sends the recorder's commands to the device. The
series is carried locally; no
upstream acceptance is claimed. Its software contract is
[documented here](../docs/BACKEND-CONTROL.md).

The series changes no file of upstream's GTK mixer (`gtk/`), which no
installation builds any more. What it changed there up to release 0.10.2 is
kept, unapplied, in [`retired/`](#retired-what-the-series-changed-in-upstreams-gtk-mixer);
the numbers 0007 and 0015 are therefore missing from the series.

Changes to [michaelforney/oscmix][oscmix] that this project would like to
see, kept here so the reasoning survives whether or not they are
accepted, and so the measurement that justifies each one is in the
repository rather than in a pull request thread.

**These files carry oscmix's code and changes offered to it.** A diff
quotes the lines it changes, so the surrounding context here is Michael
Forney's work under [ISC][isc], the licence oscmix ships. The changes
themselves are offered under the same ISC licence ([LICENSE](LICENSE) in
this directory), so that oscmix can take them as they are. The rest of
this repository is under the GNU General Public License, version 3 or
later, and that does not extend to this directory; a backend built with
these patches stays under oscmix's licence.

[isc]: https://github.com/michaelforney/oscmix/blob/master/LICENSE

The base pin is `89ed835ecf8118a21d1d451be7d71944fa5ec384` ("oscmix: Use output index for
loopback", [#38][i38], [#39][pr39], merged 2026-11-04). It differs from the previous pin
`f2fdd5ec78338848754aad32cc07f3440de63395` in one line of `setoutputloopback`, which no patch of
this series touches: patches 0003-0014 apply to it unchanged, and the changed line is measured
([evidence](../tests/data/loopback-output-index-ucx2.json)). The refresh dump was recorded
again at the new pin. Patches 0017-0019 (0.10.0) change the path that writes playback mute,
so playback mute was recorded again with this series
([evidence](../tests/data/playback-mute-wire-ucx2.json)), as were phase, output loopback and
the refresh echo, each before and after the patches
([evidence](../tests/test_backend_measurements.py)). Patch 0020 (0.10.2) changes only the
DURec file list handlers and `fatal()`, and only where the backend exited before; those
measurements carry to the series with it by a source proof instead of being taken again
([proof](../tests/series_carry.py), [record](../tests/data/series-carry-forward-0020.json)).
Patch 0021 changes what the backend tells its clients of the recorder and nothing it writes
to the device; the measurements carry on over it the same way, without a measurement of
their own ([record](../tests/data/series-carry-forward-0021.json)).
Patch 0022 lets play, stop, record and delete of the recorder reach the device, which no
carried measurement asked for, and adds a write to the device in one new function that only
a record calls. The measurements carry on over it by a third link of the proof
([record](../tests/data/series-carry-forward-0022.json)); what the commands do on the
device was measured with the series that adds them
([evidence](../tests/data/durec-commands-ucx2.json),
[held by](../tests/test_durec_measurement.py)).
The earlier pin `55802a6ab865e551540ee9ad5081b8ae3276f8ca` is the base of
the historical patches below. Patch 0001 is not in the applied series;
the output-link barrier is retained. **Patch 0002 was merged upstream as
`55802a6` and is kept only as a record**; applying it now would conflict
with the fix it asked for.

---

## 0001 -- update our view of output stereo on write

**Status:** offered as [michaelforney/oscmix#31][pr31] on 2026-08-17.

[pr31]: https://github.com/michaelforney/oscmix/pull/31
[i38]: https://github.com/michaelforney/oscmix/issues/38
[pr39]: https://github.com/michaelforney/oscmix/pull/39

### What it changes

`{"stereo", OUTPUT_STEREO, .set=setbool, ...}` becomes
`.set=setoutputstereo`, a 28-line function that updates `outputs[].stereo`
before forwarding the register -- exactly what `setinputstereo()` already
does for inputs.

**Nothing changes on the wire.** `setval()` still forwards the register
unchanged; only oscmix's own view is corrected at the point of the write.
That is what makes this a consistency fix rather than a design change.

### Why it matters here

`setlevel()` reads `out->stereo` to decide whether a `/mix` write
addresses one channel or the pair. Unpatched, that flag only changes when
the *device* echoes the register back over MIDI. A `/mix` arriving in
between takes the unlinked branch, writes `mix[0]` and never touches
`mix[1]` -- the pair's right channel is left alone.

That was the original **every even output silent** defect. The historical
workaround used three constants --
`LINK_ECHO_TIMEOUT`, `LINK_SETTLE` and `LINK_SYNC_BLIND_DELAY` -- along
with the two-phase apply and the barrier between the phases.
The series retains the output-link barrier and bounded verification;
the old GUI-held-receiver blind delay no longer applies.

### The measurement

Two attempts at demonstrating this through audio failed, and both
failures are worth recording because they are why the third approach was
chosen:

1. Played a tone into `oscmix.krk-monitors`, which feeds **playback 5/6**,
   while writing a mix from playback 1. The signal path carried nothing
   and the -56 dB of crosstalk read as a pass.
2. Fixed the sink, but the race was masked: writing `mix[0]` only does
   not *clear* `mix[1]`, so the value left by the preceding control
   measurement kept the right channel audible.

Audio is a consequence of the bug, and consequences can be masked. The
third approach observes the mechanism itself -- `fprintf` of
`out->stereo` inside `setlevel()`, then `/output/5/stereo=1` immediately
followed by `/mix/5/playback/1`, on a Fireface UCX II:

```
unpatched:  PROBE setlevel out=5 stereo=0     <- pair just linked, view stale
patched:    PROBE setlevel out=5 stereo=1
```

The instrumentation is not part of the patch.

### What acceptance would allow here

Not a deletion, and not immediately. The order is fixed: **bump the pin, measure on hardware, then** remove
`LINK_ECHO_TIMEOUT`, `LINK_SETTLE` and `LINK_SYNC_BLIND_DELAY`. Doing it
the other way round would delete the workaround for a fix this project
has not yet shipped against.

[oscmix]: https://github.com/michaelforney/oscmix

## 0002 -- Room EQ register folding (**merged upstream, do not apply**)

**Status:** fixed by michaelforney as `55802a6 ffucxii: Fix regtoctl for
room EQ`, and [#32][32] is closed. The pin moved to that commit; this
section stays because the measurement behind it is the reason the fix
exists, and because a patch file with no story is a patch nobody can
review later.


`device_ffucxii.c` recombines the per-output Room EQ offset with `|`
against a base (`0x35D0`) whose low five bits are already `0x10`. For
offsets 16..31 the bit collides and the address lands 16 registers
lower, folding the upper half of each output's block onto its own lower
half.

Reported as [michaelforney/oscmix#32][32]. Filed with a measurement
rather than a description, because this symptom has already been
mistaken once: a client that keeps the *first* reported value sees every
Room EQ gain at 0.0 dB, one that keeps the *last* sees +30 and +40 dB at
50 Hz. Both readings are half of a double report.

Measured on a UCX II (serial 12345678) against the pinned revision, one
`/refresh` before and after:

| | unpatched | patched |
|---|---|---|
| registers in the dump | 1932 | 2252 |
| paths reported twice with conflicting values | 260 | 0 |
| band 6-9 registers visible | 0 | 140 |

`2252 - 1932 = 320` -- exactly the 16 aliased offsets on each of the 20
outputs.

**Not applied as a separate patch:** the base pin includes the upstream fix.
The text and measurement above record the historical investigation. The
current register model does include supported Room EQ settings; see the
[feature inventory](../docs/FEATURE-SURFACE.md).

[32]: https://github.com/michaelforney/oscmix/issues/32

## 0003 -- coordinated backend

The base of the series. The backend serves the ODK1 control socket (`control.c`): roles, the
operation lease, observation subscriptions by origin and refresh windows, as
[the backend control protocol](../docs/BACKEND-CONTROL.md) specifies. The ALSA bridge gains
`-x`, which holds the interface's sequencer port exclusively. A mixer window connects through
the same socket in the GTK role, so desk operations and mixer edits do not interleave. Up to
release 0.10.2 the patch also made upstream's GTK mixer such a client instead of one with its
own UDP ports; that part is [retired](#retired-what-the-series-changed-in-upstreams-gtk-mixer),
and the patch was named `0003-coordinated-backend-and-gtk.patch` then.

**Status:** this project's coordination layer; not offered upstream.

## 0004 -- require complete input mix observations

A compound input-matrix report, level and pan of a pair, is computed from several registers.
Commands change the backend's mix cache too, so the backend now publishes such a report only
when the device itself reported every register it needs -- the stereo flags and the mix cells --
since the last command or refresh, which reset those observations. Before, a value a command had
just set could stand in for one the device never reported.

**Status:** carried with the coordinated series; not offered upstream.

## 0005 -- identify the exact backend build

`oscmix` and `alsaseqio` answer `--control-version` (`ODK1`) and `--desk-build-id`
(the digest of this patch series) before they open MIDI, ALSA or a session. The
installer and the packages use it to refuse a mixed or unpatched build;
it identifies a build, it is not a signature on the executable. Up to release 0.10.2
the patch gave `oscmix-gtk` the same two answers
([retired](#retired-what-the-series-changed-in-upstreams-gtk-mixer)); it was named
`0005-identify-the-exact-backend-and-gtk-build.patch` then.

**Status:** carried with the coordinated series; not offered upstream.

## 0006 -- terminate after known MIDI input loss

The inherited ALSA bridge continued after `snd_seq_event_input()` reported
`-ENOSPC`, despite the lost events and cleared input FIFO. A fault-injection
probe compiling the actual prepared read loop reproduces a subsequent read
after that error, without opening ALSA or USB devices. Patch 0006 ends the
bridge on the error. The backend handles MIDI hangup/error before buffered
input or waiting writes: a second real-process regression reproduces a write
when `POLLIN` and `POLLHUP` arrive together. Both boundaries invalidate connected
observations and leases. There is no new transport, retry queue or device
command. The exact series identity changes; earlier hardware measurements do
not qualify this build.

## 0007 -- keep GTK connection notifications out of the observation stream (retired)

No longer in the series: the patch changed `gtk/mixer.c` alone
([retired](#retired-what-the-series-changed-in-upstreams-gtk-mixer)). What follows is what
it did in the releases up to 0.10.2.

The real GTK mixer could fall behind continuous device and meter reports and
be disconnected as a slow consumer during refresh. Every observation notified
the global `writable` and `status` properties, which are bound to the window's
sensitivity and header. Patch 0007 confines those notifications to control
replies and events. Value and meter bindings still receive every observation;
malformed input and disconnects still invalidate the connection.

A display-free test ran the actual GTK mixer object against the actual C
backend with simulated MIDI (it went with the patch). All 101 requested value
updates arrived; the old code also emitted 202 unnecessary global notifications.
Real GTK replay of the captured continuous device traffic reproduced the
slow-consumer failure and passed with this correction. Queue limits, refresh
windows, protocol and device commands were unchanged.

## 0008 -- drain writable queues before declaring overflow

The coordinator checked an already full userspace queue before attempting to
send its contents again. A consumer that had resumed reading could therefore
be disconnected on the next delivery despite available kernel send capacity.
Patch 0008 drains the old queue before applying the existing overflow checks.
The usual post-enqueue drain remains; the packet and byte bounds do not change.

A socket-pair regression compiles the actual coordinator, fills its kernel
and userspace queues, resumes the reader and publishes the next packet. The
prior code disconnects the writable reader; the correction preserves every
packet in order. The same test then stops reading again and verifies that the
unchanged bound still disconnects the stalled peer. No hardware is opened by
this test; combined GTK and hardware load qualification remains separate.

## 0009 -- size the bounded queue for measured device bursts

The real UCX continued to overflow the original 32-packet queue while GTK
briefly changed its window sensitivity. A recorded refresh has 541 complete
MIDI frames in 150 ms and 814 in one second. A system-call trace of the real
GTK found a roughly 132 ms reception pause after its busy event; untraced
hardware runs also fail. These timings describe those probes, including the
trace overhead, rather than a guaranteed upper bound on GUI latency.

The queue now accepts up to 1024 packets, still capped at 256 KiB of complete
wire data per consumer. Variable-length packet allocations replace the fixed
8192-byte slots, keeping retained data and bookkeeping bounded. Every packet
is freed on successful delivery or disconnect. A failed allocation terminates
that consumer. No report is coalesced, discarded or turned into cached read-back.

The actual coordinator's socket-pair test retains and delivers an 814-packet
burst in order, then separately verifies packet overflow, byte overflow and
allocation-failure cleanup. The former code fails the burst case. The real
backend's stalled-client test now sends 4096 reports, beyond the new bound,
and still requires that another writer can proceed. Combined GTK, hardware
and platform qualification must identify this new series.

## 0010 -- give the sequencer input the largest pool

The bridge left its sequencer client at ALSA's default input pool of 200
events. A refresh delivers up to 541 MIDI frames in 150 ms; on a UCX II,
refreshes with every CPU busy used up to 138 cells, and the overflow that
patch 0006 turns into a stopped backend happened twice within two minutes. Patch 0010
asks the kernel for 2000 cells, its maximum, before the port exists. A
refused request is reported and the default stays in effect; lost input
still ends the bridge.

A probe compiles the actual prepared bridge with the ALSA calls before the
first port substituted and records the requested pool size. The former
code does not request one. No hardware is opened by the test.


## 0011 -- reconstruct stereo pan at silence and both endpoints

The previous reconstruction divided by a silent stereo leg at +100 pan and
could derive an invalid volume/width. Use the stronger leg for reconstruction,
define silence explicitly, and use exact zeros at the mono endpoints. A mono
output observation does not replace the input's stereo width.

## 0012 -- re-establish playback mute from complete columns

Playback mute has no physical register reporter. ON/OFF writes all cells in
the affected cached playback column(s), including zeros and repeated requests.
Validate mappings, bounds and finite coefficients before submission and change
flags only after the synchronous MIDI write. Encode each register word
separately in the RME seven-bit format. Setter errors propagate as INVALID.
The MIDI writer applies one absolute two-second deadline across partial writes,
EINTR and EAGAIN. A transport error may still leave hardware partially written.

## 0013 -- publish mix coefficients and metadata together

A single mix command prepares at most eight register words: coefficients and
the physical input DB/PAN metadata. Submit them in one bounded MIDI frame
while retaining word order, values and successful cache behavior. The desired
cache is never DEVICE readback; one host frame does not prove an atomic audio
transition.

`tests/backend_mixer.py` compiles full prepared translation units with only
sinks or system calls replaced. It checks actual mixer callbacks, both pan
aliases and all feedback orders, complete playback columns, invalid mappings,
partial submission and absolute write deadlines. The normal CI backend job
runs these beside the process-level tests.

## 0014 -- observe canonical stereo silence from fresh dB floors

A complete fresh stereo mix is still reconstructed from the fresh dB and pan
metadata of both input partners and the observed links. One narrow derivation
is added for two actively linked stereo pairs: when both partners' last fresh dB
values are at or below -650, all four link flags are fresh since the last
command or REFRESH, and all four physical coefficients are finite and exactly
zero, the level calculation reports canonical silence (volume `-inf`, width 100)
whatever the two pan registers hold.

A new `mix_observed` bit (value 4) witnesses the latest fresh dB floor. The dB
bit (1) and the pan bit (2) stay separate, pan never creates the floor witness,
and a new non-silent dB value clears it. The existing command, REFRESH and
link-change resets clear all bits. A cached zero, a missing partner dB, mono or
mixed forms, stale links, non-finite coefficients and pan-only reports get no
extra publication. The native cache invariant (finite, between 0 and 2) is
checked before the arithmetic, and a refusal invalidates that compound's
observations without repairing any coefficient.

The canonical report keeps the DEVICE origin of the register path that produced
it and proves no actual pan register value. The decoder may still attempt
physical MIDI output, so no claim of zero physical writes is made.

## 0015 -- bind GTK's High Damp control to the backend's node (retired)

No longer in the series: the patch changed `gtk/main.c` alone
([retired](#retired-what-the-series-changed-in-upstreams-gtk-mixer)). What follows is what
it did in the releases up to 0.10.2.

GTK bound its High Damp slider to `/reverb/damp`, a path the backend does not declare; the
backend's node is `/reverb/highdamp` (register 0x300A, in Hz). The slider therefore neither showed
nor set the value. The patch changed that one binding. The slider's range, 2000 to 20000 Hz,
already matched what the device reports (18000 Hz in the write sweep). A test in
`tests/backend_writes.py` checked that every reverb path GTK bound was a node the backend
declares; it went with the patch.

**Status:** an upstream GTK fix; not offered upstream yet. Its text is kept in `retired/`.

## 0016 -- let the lease owner's WRITE renew the idle time

Only BEGIN and KEEPALIVE renewed the lease's five-second idle time. A WRITE can block in the MIDI
writer for up to two seconds per call (0012), and the desk sends its next KEEPALIVE only after
the WRITE is acknowledged, so a healthy owner could lose its lease to MIDI backpressure. After the
command, a WRITE from the lease owner now sets the idle deadline as a KEEPALIVE does. The
90-second hard limit is unchanged, and a refused WRITE (another client, a stale token) renews
nothing. The idle check still runs before queued requests are read, so MIDI work ahead of a
request (the meter timer) still counts against the idle time; the desk's one-second heartbeat
stays. A WRITE whose acknowledgement takes longer than the desk's two-second wait still ends the
connection: that takes a MIDI bridge stalled for about two seconds, which the backend itself
treats as fatal within one call. `tests/backend_writes.py` covers both cases; against the
previous build the renewal case fails.

**Status:** part of the coordinated backend (patch 0003's `control.c`); nothing to offer upstream.

## 0017 -- write a coefficient of exactly 0.5 in the x8 form

A coefficient word holds a 15-bit two's complement in bits 0-14 and a x8 range flag in bit 15
(TotalMix FX on Windows writes 0x9000 for 1, 0x8800 for 0.5 and 0xF000 for -1). `mixlevelvalue`
compressed only values above 0.5, so 0.5 itself went out as 0x4000, which that format reads as
-0.5. Measured through output loopback on 2026-11-07: a cell at -6.0206 dB (coefficient 0.5)
turned the signal around, -6.1 and -6.0 dB did not; with the patch none does. A stereo input
on an unlinked output reaches 0.5 at 0 dB. `tests/backend_mixer/playback_mute.c` encodes the
device format independently.

**Status:** an upstream fix; not offered yet.

## 0018 -- apply phase to the mix coefficients

The UCX II's phase registers (`0x0007` on an input, `0x0508` on an output) change nothing in
the signal: through output loopback the polarity stayed the same on all 20 outputs and inputs
1-4 with the switch on (2026-11-07). TotalMix FX sets the register and negates every non-zero
cell of the channel's row or column, because the device lacks a phase capability. The patch
does the same: a cell is negative when exactly one of its input and output has phase on; a
phase change from a client or a device report writes the channel's cached non-zero cells again
with their sign, leaving muted inputs to their unmute and never writing a cell the backend has
not learned. Playback channels have no phase. Measured the same way with the patch: every
output and input 1-4 inverted, and back with the switch off. `tests/backend_mixer/mix_phase.c`
covers the encoding, both switches, both on, mute and device reports.

**Status:** an upstream change; not offered yet.

## 0019 -- do not write back mix reports that confirm the cache

`newmix()` wrote every reported input cell back as a coefficient, so each refresh sent 800
words and rounded every cell to the report's 0.1 dB (a cell written at -3.05 dB came back at
-3.1 dB). A report whose word is the one the cache would publish now confirms the cache and
writes nothing; any other report, such as another client's change, is taken and written as
before. A DB report at or below the -65 dB floor confirms only silence, as before it made such
a cell exactly zero. Measured with a usbmon capture: 800 words per refresh before, 8 after;
the 8 are silent cells the device reports with a pan, which a zero coefficient cannot hold.
`tests/backend_mixer/mix_geometry.c` checks both: foreign reports adopted in any order,
confirming ones leaving the cache bit-exact.

**Status:** an upstream change; not offered yet.

## 0020 -- keep running on DURec file list reports

The UCX II reports its DURec file list in signed 16-bit registers. `resizedurecfiles()` took
`realloc(list, 0)`, which frees the list and may return NULL, for running out of memory, and
a negative count or index became a huge size: the backend exited through `fatal(NULL)`. That
printed "Invalid argument" whatever had failed, because `vfprintf` refuses a null format with
EINVAL. The service restarted after it on 2026-11-11 (twice), 11-13 and 11-15. A count of
zero now empties the list, a negative count is ignored, a negative index selects no file, and
a list that cannot grow keeps the one the device last described. `fatal()` prints the error it
was called for. For every report the backend survived before, it does the same as before:
`tests/backend_mixer/durec_files.c` replays the reports that ended it and the ones that did
not.

**Status:** an upstream defect (`resizedurecfiles` in `oscmix.c` and `fatal` in `util.c`, both
unchanged at `89ed835`); not reported yet.

## 0021 -- say the recorder's state again at a refresh

The UCX II reports a DURec register when it changes, and the handlers pass a report on only
where it differs from the backend's cache. That cache began at zero, and a refresh said
nothing of the recorder. So a first report of zero reached no client: a recorder without a
medium (status 0, "No Media"), a list without files, a time of zero. And a client that
connected after the recorder last changed learned nothing of it until the next change. The
cache now begins as unknown, so the first report of every register is passed on, and a
refresh says again what the device has reported: the state and the position, the time, the
USB load and errors, the medium's whole and free space, the length of the file list, the
chosen and the next file, the play mode, the record time, and every file the device has
described. What it has not reported is not said. The file list goes out sixteen files a
delivery, since one delivery carries 8192 bytes and a longer one ends the backend, and 1050
files at most, some 146 KiB, since a client whose queue of 256 KiB is full is disconnected.
A refresh writes to the device the one word it wrote before, and
`tests/backend_mixer/durec_refresh.c` holds its bytes.

**Status:** an upstream change; not offered yet.

## 0022 -- send the recorder's commands to the device

Upstream's table of addresses names `/durec/play`, `/durec/stop`, `/durec/record` and
`/durec/delete` without the control each writes to, so a message to one of them found no
register and wrote nothing. They now name the controls upstream's device table already has:
play, stop and record write their word to `DUREC_CONTROL` (0x3E9A), delete to `DUREC_DELETE`
(0x3E9B). The words are the ones upstream wrote down: 0x8123 for play, 0x8122 for record,
0x8000 with a file's place in the list for delete. Stop has two: 0x8120 ends a recording,
and a recorder that plays or is paused takes 0x8121, so stop sends 0x8120 while the device
reports that it records or has not reported a state, and 0x8121 otherwise.

The device stamps a recording with a clock of its own, which only the host sets. A record
therefore writes the host's local time first: hour and minute as `hour << 8 | minute` to
0x3E08, the date as `year % 100 << 9 | month << 5 | day` to 0x3E09 (two new controls,
`RTC_TIME` and `RTC_DATE`, added after every control there was). Where the host cannot tell
the time or the device has no register for one of the two, neither is written and the
record goes out alone. A delete is sent only for a file of the list the device has
reported, since the word names a place and not a file.

A client cannot tell from the addresses whether a command reaches the device, so a refresh
says `/durec/commands 1` first where the device has a register for the commands and one for
delete. A refresh writes to the device the one word it wrote before.
`tests/backend_mixer/durec_commands.c` holds the words of every command.

Upstream's GTK mixer binds four buttons to these addresses, which did nothing before.
With the patch they would act as upstream wrote them: Stop, Play and Record at once, and
Delete sends the place of the file chosen in its list without asking first (read in
`gtk/main.c`, not tried; the backend refuses a place outside the reported list, as when no
file is chosen). No installation builds that mixer any more.

Measured on a UCX II (DSP version 36) with this series on 2026-12-07, the desktop app's
keys pressed before a FAT32 medium with two inputs marked for recording
([record](../tests/data/durec-commands-ucx2.json)): the device answers record with
`Recording` and counts the seconds, the stop word 0x8120 ends the take and the take stands
in the file list, a chosen file plays on 0x8123 and stops on 0x8121, and a delete takes the
file off the list. Afterwards the device read as before in each of 2251 values. Not
measured: whether the clock words set the device's clock right (the takes were deleted
before their time stamps were read), pause, and whether anything was heard.

**Status:** an upstream change; not offered yet.

## Retired: what the series changed in upstream's GTK mixer

Up to release 0.10.2 this project shipped upstream's GTK mixer, and the series patched it.
The mixer window is the project's own desktop app now, no installation builds the GTK
mixer, and since 2026-12-11 the series changes no file under `gtk/`. A prepared tree holds
that folder as upstream has it; unpatched, the mixer in it does not speak the coordinated
backend's control socket, and every build of this project says `GTK=n`.

The folder `retired/` keeps what was taken out, under the same licence as the patches
here. None of it is applied:

| File in `retired/` | What it is |
|---|---|
| `0003-coordinated-backend-and-gtk.gtk-sections.patch` | the parts of patch 0003 for `gtk/Makefile`, `gtk/main.c`, `gtk/mixer.c`, `gtk/mixer.h` and `gtk/oscmix.ui`: the mixer as a client of the control socket |
| `0005-identify-the-exact-backend-and-gtk-build.gtk-sections.patch` | the part of patch 0005 for `gtk/main.c`: the mixer's `--control-version` and `--desk-build-id` |
| `0007-notify-gtk-connection-changes-only.patch` | patch 0007 whole |
| `0015-bind-gtk-high-damp-to-the-backend-node.patch` | patch 0015 whole |

They are kept for two reasons. The measurements taken with the series before stay tied to
it: put together with these files, the patches of today's series are the patches of that
series, each by its hash, and `tests/series_carry.py` holds the series to that. And 0007
and 0015 mend upstream's mixer by themselves and can still be offered there.

The backend and the bridge are built from files outside `gtk/`, and both series prepare
every one of them the same but for the header that holds the series' id. Built from the two
series on 2026-12-11, `oscmix` and `alsaseqio` were the same bytes once the id was
exchanged (linked without the build-id note; with it, the note's 20 bytes follow the id).
