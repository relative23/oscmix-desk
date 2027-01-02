# The desktop app

`oscmix-desk-app` is the mixer window of oscmix-desk. It is drawn with
[Slint](https://slint.dev), talks to the same backend as the service, and can stay
open while the desk works.

![The mixer connected to a simulated Fireface UCX II at 48 kHz with all 32 channel strips visible and some marked by a colour](img/oscmix-desk-app.png)

[Watch the tour (1:55)](../README.md#mixer-tour) or
[follow the steps in the demo](../README.md#try-it-without-hardware).
The tour shows the app on a simulated interface with example signals. Its music
was produced for the film and is not a recording of the interface. The
result it cites at the end comes from a separate power-cycle test on a
Fireface UCX II.

## Install and start

The package `oscmix-desk-app` installs it beside the service's package, and
`./install.sh` beside a source installation ([installation](INSTALLATION.md)). It is
built and tested for x86-64. Start it from the menu ("oscmix-desk") or in a terminal:

```sh
oscmix-desk-app                    # the interface of this desk
oscmix-desk-app --demo             # example data, no interface
oscmix-desk-app --size 1440x900    # a window size for this run
oscmix-desk-app --version          # the app's version and its toolkit's
```

From a checkout, with the toolkit in an environment of its own:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-app.txt
.venv/bin/python bin/oscmix-desk-app --demo
```

The service and the command line do not need the app. They stay on the Python
standard library.

## The window

- **Mixer.** Three rows of channel strips: inputs, playback channels and outputs, with
  gain and pan, mute, solo, phase, a meter and a fader. A pair's meter has a bar for
  each channel. The toolbar chooses the output the mix is made for; a click on an
  output's name does the same.
- **Channel panels.** Three keys on a strip open its settings, its equalizer and its
  dynamics beside it. Curves are set by their handles or by the knobs.
- **Effects and control room.** They stand at the right end of their rows: reverb and
  echo, the main and the phones volume, Dim, Recall, Mono and Mute enable.
- **Matrix.** The second view, with every send of the inputs and the playback channels
  to every output.
- **Side column.** Eight snapshots of the mix, four mute, solo and fader groups each,
  six layouts that hide channels, view options and the interface's recorder.
- **Windows.** Desk, Effects, Room EQ, Device and Preferences open by keys in the
  toolbar, the rest by the menus: the desk's settings and files, the recorder's files, the
  list of keys and the About window. About says the version, who made the app and the
  licenses, and opens the project's GitHub page and its issues, where to ask for support.

Knobs and faders take a drag, the wheel, the arrow keys (on a knob with Shift in fine
steps) and a double-click, which resets them. A value can be typed: a click on the level below a
fader opens it as a field, and so do Return or a digit on a knob or a fader that has the
keyboard (`-12,5`, `2.8k`, `L30`, `-inf`). Return sets the value, Escape keeps the old
one. The right button on a strip opens its menu. Undo takes back a change of the mix, a
whole drag at a time. Help lists the keys for the whole window.

When a newer version is out, a blue key at the foot of the window says so
([more](#a-newer-version)).

48 V asks before it switches, and phantom power stays out of undo and out of the
snapshots.

### Size

The window opens in a size that fits the screen. The app asks the desktop how much room
there is beside its bars, on Wayland and on X11, and takes about 1700 x 1000 pixels on
Full HD and up to 1940 x 1300 on a larger screen. On a small laptop it takes nearly the
whole screen, and draws the picture a little smaller where that shows a desk of stereo
pairs from end to end (on 1366 x 768 and 1440 x 900).

Once you make the window another size or maximize it, it opens that way the next time. On
a screen with less room it takes what fits, and the size you gave it stays kept for the
larger one. A window you close in full screen (F11) opens as it was before that. Hyprland
does not tell the app whether a window is maximized: there it opens in the size it had.
`--size` counts for one run. The app keeps this in
`~/.local/state/oscmix-desk/app/window.json` (or under `XDG_STATE_HOME`). Without that file
the window opens in the size that fits the screen again.

The height of the window sets the size of everything in it; its width only shows more
strips or fewer. A strip, the panels at the right and the side column so keep their shape
in every window. From 926 to 1259 pixels of height everything has its full size, and the
faders take what the window adds. A higher window draws everything larger, a lower one
everything smaller, down to seven eighths. Below that the fader comes first: a strip
leaves out its knobs before its fader loses its way, and the scale keeps only the numbers
that have room. By hand the window can be as small as 840 x 672.

A row that is wider than the window moves by a sideways wheel, by Shift and the wheel, and
by the bar at its foot. Two rows (View menu) give the faders more length.

On X11, monitor dimensions can lag behind a screen resize. The app ignores
monitors that extend beyond the root window and uses the X screen size if
none of the reported monitors fit.

The app brings its own font, Archivo. The system's libraries still draw the letters, so
small texts look a little different from one distribution to the next.

## The connection to the interface

The app connects to the backend that the service runs for the interface, as a client
beside the desk. It builds its desk from what the interface reports, writes what a hand
changes, follows every report and shows the interface's meters. The interface reports a
change at its front panel by itself, but not a value another program sets, a tablet at the
[OSC remote control](OSC-REMOTE.md) included: the window shows that after the next read
(F5). While a desk operation owns the interface (a start, a reload, a
profile switch), the app's changes wait and go out afterwards.

The status bar says which interface the app stands before, or why there is none. Its
lamp is red without an interface, amber while the interface is read or set by a desk
operation, and green when the app is ready. The app looks again by itself. It starts no
service on its own: where `oscmix.service` is enabled and stopped, the key "Start
service" in the status bar (or a line of the Device menu) starts it.

- **Nothing is written at the connection**, with one exception: where an app that was
  killed left a solo or a control room key on the interface, the next start puts the
  kept mix back (see below). The read itself is the backend's refresh, in which the
  backend writes back, at the level reported, the mix cells it has not confirmed. F5
  asks for that read again.
- **Until the interface has been read** the window shows a desk as the app assumes it,
  and the status bar says `Not read yet`. What a hand sets there is written nowhere; the
  first read takes its place, and the bar says so.
- **The interface never reports its playback mix, a channel's name or an output's
  loopback.** The app shows what was written last, by the service, the app or a program
  that uses the [OSC remote control](OSC-REMOTE.md). They note it until the computer is
  switched off. Where nobody noted a value, the app assumes one (playback sends silent) and
  writes it only when a hand changes it. About the playback mix it asks first (see
  below).
- **A change made elsewhere ends the steps Undo could take back**, because taking one
  back would undo what the interface or another program did.

### The playback channels at a new interface

When the app has read an interface and nobody has noted a playback send, it asks what the
playback channels shall do. Until then the faders show them as off, whatever the interface
plays, and nothing is written.

- `Leave as it is` writes nothing.
- `Playback 1:1` plays each playback channel on the output of the same number at 0 dB and
  switches every other playback send off.
- `All off` switches every playback send off.

The last two write every playback send, 400 cells at most, and leave the inputs and the
outputs' volumes alone. Undo takes them back only where the sends were known before.

The app asks once for each interface and keeps the answer. Closed without an answer, the
window comes again at the next start. A line of the Device menu, `Playback channels`, opens
it at any time. When the service sets playback sends while the question stands, the
question goes away.

To have playback 1:1 at every start, let the desk say it: choose `Playback 1:1` as the
`Base` in the [desk's settings](#the-desks-settings), or write `base = straight-playback`
in the `[desk]` section of its file.

### Pairs

Linked channels are one strip, and what a hand sets on it goes to both. Where the two
differ on the interface, the strip shows the first, and nothing is evened out until a
hand touches that value. Two values stay each channel's own:

- The input gain. The knob shows the first channel's and names the second's beneath it
  where it differs (`R 0 dB`). A turn moves both by the same amount, a double-click
  brings both to zero.
- The phase. A pair's settings have a key for each side (`Phase L`, `Phase R`). The key
  on the strip turns both, and is lit on one half while only that side is turned.

The key `Stereo` in a strip's settings links the channel with the one beside it or parts
the pair. The interface holds the link: the app writes it, reads the interface anew and
builds its desk from the answer, so the strips change a moment after the press. Groups,
layouts, hidden channels and open panels go with their channels. Undo steps and
snapshots end there, because they belong to the desk before. A link cannot be changed
while a solo or one of the app's control room keys is on, and the main out, the phones'
output and the second pair of speakers stay pairs.

### Colours

A right press on a strip opens its menu. Its line `Colour` marks the channel in grey, red,
orange, yellow, green, blue or pink; the crossed field takes the mark away. The strip wears
the colour, its name the strongest. A pair has one colour, that of its first channel.

A desk file can state the same with `colour = blue` in an `[input:N]`, `[playback:N]` or
`[output:N]` section. The app reads it from the desk in effect and follows it when the file
is saved or another profile takes over. A colour chosen in the app comes before the file's.
It counts for the desk it was chosen in: where a profile states another colour, the strip
wears that one, and your choice is back when the desk is.

The interface knows no colours. A mark is no step for Undo and no part of a snapshot, and a
desk saved from the interface (`Save as profile…`, `--capture`, `--dump-config`) has none.

### Direct monitoring

Right-click a single input strip and choose **Monitor on Phones 7/8**. A check
mark means this send is already on. The command toggles the send and selects
the front headphone jack as the mix to edit. The microphone goes straight
through the interface, centered at -12 dB. The input fader now sets how much
of that microphone you hear. If you turn the send off and back on in this
desk, the app remembers a quieter level. Undo restores the previous level and pan.

Use **Stereo** to separate a linked input first or to link the headphone pair.
End solo and control room overrides first. The command leaves the speaker mix,
input gain, phantom power and output levels alone. Check existing sends to
speakers separately before opening a microphone.

The change is live. A restart or reload can restore pinned routes. To keep it,
edit the active desk in **Desk files** (see the [route example](../README.md#desktop-app))
or use **Save as profile…** to capture the whole interface and switch to the new
profile. After a headphone send changes, the app requests a fresh reading.
Capture waits for that report. If the interface does not answer, use **Read again**.
Review the playback routes before switching.

### What the app does for the interface

Solo, Speaker B, the external input, Mute FX and talkback are no functions of the
interface. The app makes them through the mix, and the Device window says which output
or input each of them uses. The mix as it was set stays untouched, and the app writes it
back when it closes or is asked to end.

A process that is killed cannot do that. So the app notes on disk what stands in the
mix's place before the value goes out (`~/.local/state/oscmix-desk/app/`, or under
`XDG_STATE_HOME`). The next start puts each kept value back where the interface still
holds the app's value, and where the interface never reports the value (the playback
mix). A value somebody has set since stays. A second window of the app on the same
interface keeps no note and puts nothing back.

### Clock and hardware options

The Device window shows what the interface says of itself: the clock, the options of the
box (optical out, SPDIF format, class-compliant mode, standalone, the keys) and the DSP.
The clock source, the word clock switches and the options have a list or a switch each.
The sample rate, the class-compliant mode and the DSP are only shown: the rate follows
the clock and the stream, and the mode is chosen at the interface. A value the interface
has not said reads `Not reported` and cannot be set.

A change acts at once and Undo does not take it back. Another clock source, SPDIF at the
optical output and a class-compliant mix other than `TotalMix App` can stop or change the
sound, so the app asks first. After a change it reads the interface again and shows what
the interface says.

What `routing.conf` or a profile sets in `[clock]` and `[hardware]` comes back when the
service applies the desk again. The [Desk settings window](#the-desks-settings) changes
it there, and `Save live` in the Desk window writes the interface's value over a value
the desk declares already.

## The desk in the app

The Desk window (the key `Desk`, or the Desk menu) holds the desk in effect,
`routing.conf` or the remembered profile, against what the interface reports. Every
register it declares has a line with the desk's value, the interface's, and how they
stand to each other, judged as `oscmix-session --diff` judges it:

- it matches;
- it differs, and AutoSet, REMEMBER (until the next start or a switch) or PIN (a reload
  writes it again) keeps the difference;
- it is missing from the reports;
- the interface never reports it. The line then shows what was written last and whether that
  is the desk's value, or a dash where nobody noted a write. Either way the service writes
  the desk's value again, a pinned one with every apply and a remembered one at a start or a
  switch.

The window follows the files and the interface while it is open. Looking writes nothing.
The interface does not say a value back that a program wrote, so while the window is open
the app reads it again after a change of yours, at most every ten seconds.

| Key | What it does |
| --- | --- |
| `Switch` | uses the desk chosen beside it, as `--profile NAME` or `--no-profile` does |
| `Reload service` | asks the running service to read its desk again and write what it pins |
| `Read again` | reads the interface again |
| `Save as profile…` | keeps what the interface holds as a new profile, as `--capture NAME` does |
| `Use desk` | sets the desk's value of the chosen line on the interface; Undo takes it back |
| `Save live` | writes the interface's value of the chosen line into the desk's file, that value and nothing else; for a send or a volume, into the route that makes it |
| `Add` | shows what the interface holds and the desk does not say, and adds what you choose to the desk's file |
| `Compare` | holds two desks against each other without the device, as `--diff-profile` does |
| `Check` | checks `routing.conf`, every profile and the stored selection, as `--check` does |

What writes asks first, and the outcome stays in the window in the command line's words:
green as asked, amber with something to know, red when nothing or only part was written.
None of it runs while a solo or a control room key of the app is on. The running service
uses a changed file once it reads its desk again (`Reload service`). The green
“Reload requested” message confirms that the request went through. Applying the desk
can take several more seconds. On systemd, check `systemctl --user status oscmix.service`
for a new “reconciled at” time, then choose `Read again` to compare the values.

`Save live` changes a value the file has already: a key's, or the level, pan and volume of a
route. Of a value the interface never reports it takes the one that was written last. A
value made by the desk's base or by a mirror is changed in the file by hand, and a link by
the strip's `Stereo` key.

`Add` is for what the file does not have yet. `Set in this app` lists what you changed since
the app connected, with one line that stands for all of it; the other keys list the routes,
the inputs, the outputs and everything else the interface holds. Press a line, or the head
of a section, then `Add`. A send becomes a route of its own, a value becomes a key in its
section, and what the file says already stays as it is, comments included. A send that no
route of this desk can say is counted under the list and not offered, for example one whose
channels the desk links and the interface does not. A name you gave a channel becomes the
`name` key of its section, a recorder mark the `record` key and a play track the `playchan`
key. The file takes no name with
a `#` or `;` after a space, since a comment begins there.

`Save as profile…` names what the profile leaves out: an input cell of the mix that
no route can say (pan, balance or the pairing of the channels), which a switch to that
profile silences, and the playback sends, names and loopback that nobody noted a write of.

### The desk's settings

The Desk settings window (Desk menu) is the form for what a desk file says beside the mix.
Nothing of it needs an editor, and nothing of it is kept anywhere but in the file.

| Page | What it sets |
| --- | --- |
| Desk | the base beneath the routes, the clock and the hardware options of `routing.conf` or a profile |
| Pins | who keeps each kind of value after the start, the desk (`pin`) or the mixer (`remember`) |
| Mirrors | an output that sends what another one sends |
| Remote control | [OSC over UDP](OSC-REMOTE.md): on or off, where it listens, the clients, 48 V, the meters |
| Service | watching the interface, quiet switches, which interface the service looks for, and whether the app checks for updates |

The last two pages belong to `routing.conf`, the others also to a profile, which is chosen
at the top. A setting changes one line of the file's text and leaves every comment where it
is. `Not set` takes the line away. The form and the Desk files window work on the same text,
so a change in one stands in the other at once, and `Check`, `Save` and `Revert` mean the
same in both. A saved setting takes effect at the next start or with `Reload service`,
which asks first. 48 V by a client asks before it can be switched on.

### The desk's files

The Desk files window shows `routing.conf` and every profile as text to edit. `Check`
says whether the edited file loads, and whether every profile still loads on an edited
`routing.conf`. `Save` (Ctrl+S) asks the same and then replaces the file whole. A save is
refused, and the edit kept, when a desk would load worse than before or when another
program changed the file meanwhile. `Quit` (Ctrl+Q) stops once to name an edit that is
not saved. A close by the desktop, such as the title bar's key, does not, and the edit is
lost. The list's last line, `Interface as config`, is the text `--dump-config` writes, to
read and copy.

`Rename…` and `Remove…` under the list are for the profiles. A renamed profile that is the
desk in effect stays it. No file is replaced. A removed profile leaves every list, and its
file stays beside the others as `NAME.conf.removed`: give it its old name back to use it
again, or delete it yourself. The desk in effect cannot be removed, and a file with an edit
that is not saved is neither renamed nor removed.

Where there is no `routing.conf` yet, `Create routing.conf` makes one in
`~/.config/oscmix/` (or under `XDG_CONFIG_HOME`). It names the interface and sets nothing, so
the `Add` page can fill it with what the interface holds. A service that ran without a file
uses the new one once it is started again.

## The recorder

The side column shows the interface's recorder (DURec) as the interface reports it: its
state, the time, the chosen file, the medium's free space and the load or the errors of
its USB connection. Six keys stand under it: the file before and after, stop, play or
pause, record and delete. A key that can do nothing now stands dimmed and says what it
lacks. Ending a recording and deleting a file are asked about first. A command cannot be
undone.

The interface records the channels that are marked. The record view (the key `Rec view`,
or the View menu) gives every input and output a `REC` key that sets the mark, for both
channels of a pair. With no channel marked a record starts nothing on the interface, so
the record key stands dimmed. A record first sets the interface's clock to the
computer's local time.

A channel's settings have a `Play track` knob: the track of a take the recorder plays on
that input or output, 1 to 60, or `off`. A linked pair holds one track, plays it and the
one after it, and reads `5/6`. As with a mark, Undo does not take it back. The outputs
ADAT 7/8 of a UCX II played a take this way in a measurement on 26 December 2026. What an
input plays has not been measured: ADAT 7/8 had no signal, and its meters stayed silent.

The key `Files` opens the list of the medium's files. A press on a line chooses that
file while the recorder stands still.

Play, stop, record and delete need the backend of 0.11.0 or later (patch 0022). Before
an older one those four stand dimmed, and the section may read `Not reported` until the
recorder's state changes.

## A newer version

At its start and then once a day the app asks github.com for the latest release of
oscmix-desk. If that one is newer than the app, a blue key at the right of the status bar
says `Version … is available`. It opens the window `Updates`: what is new, what to read
before the update, and the way this installation gets it. `Check for updates…` in the Help
menu opens the same window and checks at once.

| Installed from | What the window offers |
| --- | --- |
| the project's package repository | `Update now`; it takes the packages from that repository with `apt`, `dnf` or `zypper` |
| Arch packages | `Update now`; it takes the two packages from the release's page |
| a downloaded DEB or RPM, Silverblue | what to do, in words, and how to check the files you download |
| Nix, source | what to do, in words |

`Update now` fetches and checks the new version while the mixer still works. Your system
asks for your password. Then the app closes, the mixer service stops, the packages are
changed, and both start again; the service applies your desk as at every start. Without the
password nothing changes. The app that comes back shows the window again, with the version
that is installed or the reason why it is not. After a failure the window also shows the
commands for a terminal, and `~/.local/state/oscmix-desk/app/update.log` holds what the
package tool said. A service that was stopped before the update stays stopped.

The key needs systemd and polkit (`pkexec`), which the desktops of these systems bring;
without them the window shows the commands instead, and `Copy the commands` puts them on the
clipboard. On Arch they run the same check as the key: put the two packages,
`SHA256SUMS-arch` and `SHA256SUMS-arch.asc` in one folder, and only files the project
signed are installed. What is checked before a package is installed is in the
[security model](SECURITY-MODEL.md#installing-a-newer-release).

Nothing is installed without that press. The question whether there is a newer version is
one request without a body: GitHub sees the computer's address and that it was
`oscmix-desk-app`, and nothing about the interface, the desk or the version in use. A
release counts, a tag without one does not.
Without a network nothing is said in the status bar, the window says that GitHub could not
be asked, and the app tries again after an hour. The time and the answer are kept in
`~/.local/state/oscmix-desk/app/updates.json`. The example desk (`--demo`) asks nothing.

This is on as shipped. `Check for updates automatically`, in the Preferences and in the
window itself, switches it off, and so does `routing.conf`:

```ini
[app]
updates = off
```

The page `Service` of the [desk's settings](#the-desks-settings) sets that line too, and a
profile cannot hold it. `Check for updates…` and the key `Check now` ask once, whatever the
switches say.

## What the app keeps

In `~/.config/oscmix-desk/app/preferences.json` (or under `XDG_CONFIG_HOME`), written
when something in it changes:

- for the app: the peak hold, the RMS bars, the hidden playback row, the record view, and
  whether it checks for updates;
- for each interface: the outputs and inputs given to the phones, Speaker B, the external
  input and talkback with their levels, the names given to channels and their colours, the
  hidden channels and the layouts, the members of the groups, and the snapshots.

How you left the window is kept in a file of its own ([Size](#size)).

A channel is kept by where its strip begins, so it follows a link made elsewhere. A snapshot
comes back only to a desk whose channels are linked as they were. The app writes no name
when it connects. To give the names to the interface at every start, put them into the
desk's file, with the page `Add` of the [Desk window](#the-desk-in-the-app). The four
control room switches, and whether a group is on, start off. One thing follows from a kept
second pair of speakers: it rests again as soon as the interface has been read, so a mix of
its own on that pair is silenced then and comes back when the app closes. The example desk
(`--demo`) keeps nothing.

## What was tried

On one UCX II, with the backend of this release: the read of the whole desk, a mute, a
level, a recording mark, the link of an input pair, the phase of one side, a switch to a
profile and back, and the recorder's record, play, stop, file choice and delete. The
interface confirmed each value at a read, and a read after each session differed from the
one before in no value.

On 2026-12-20 the input menu muted and restored a single mic on Phones 7/8.
With one mixer window open on Hyprland, a second window running headless requested
a reload of the active service. The service reconciled in the same process.
All 2241 comparable device settings and 20 playback link declarations matched
the readings before the reload.

On 2026-12-24 the Device window set the lock of the interface's keys and took it back; the
interface reported both values. With 0.12.0 in the place of 0.11.0 the desk in use here
changed none of the 2241 values.

On 2026-12-26 an output pair played the track of a take it was given and the one after it.
On 2026-12-27 the play track of a linked input and output pair was set in the app to 5, to
12 and off, and a desk file set that of the input pair; both channels reported each value.
The question at a new interface came once, and `Leave as it is` wrote nothing. All 2241
values were the same afterwards.

The same day 0.12.1 took the place of 0.12.0 on a computer in daily use, and the interface
was switched off and on again. The service ended with it and started by itself. The desk
loaded as it was, and none of the 2241 values had changed.

On 2027-01-02 0.12.2 took the place of 0.12.1 on the same computer, and the interface was
switched off and on once more. Again none of the 2241 values had changed, and all five
playback routes of the desk carried a test tone before anything was started by hand.

As of 2027-01-02 the link of an output or a playback pair, the recorder's pause,
and solo and the control room keys by ear remain untested on the interface. The app is
tested on x86-64 in GNOME, KDE Plasma and Xfce sessions, and was opened on Hyprland.

## License

The app is under the GNU General Public License, version 3 or later, like the rest of
oscmix-desk. It takes Slint under the GPL's version 3 and brings Archivo under the SIL
Open Font License. Its package carries the notices of Slint's components, and every
release offers that Slint's source beside its packages
([release artifacts](RELEASE-ARTIFACTS.md)).
