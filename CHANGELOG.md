# Changelog

## Unreleased

### Added

- The start of a desktop app, a mixer window of oscmix-desk's own, in the new package
  `oscmix_desk_app`. It is drawn with [Slint](https://slint.dev) 1.19.1 through its
  Python API (pinned in `requirements-app.txt`; Slint calls the Python API a beta and
  versions the Python package of the release 1.19.1b1). So far the window shows a desk of example
  data and talks to no interface: three rows of channel strips with gain and pan knobs,
  mute, solo and phase keys, level meters with a held peak, and faders whose scale runs
  from +6 dB to silence over the whole way of the cap. Knobs and faders take a drag, the
  wheel, arrow keys and a double-click. From a checkout:
  `PYTHONPATH=src python3 -m oscmix_desk_app --demo`.
- The window's toolbar and side column. Inputs and playback channels have a send and a pan
  to every output; the toolbar chooses the output the mix is made for, and a click on an
  output strip's name does the same. Every change is a step that Undo takes back and Redo
  does again, and a drag or a run of wheel clicks is one step. The side column holds eight
  snapshots of the mix, four mute, solo and fader groups each (the faders of an active
  group move together and keep their distances), six layouts that hide channels, and the
  view options for the RMS bars and for two rows. Strips grow narrower before a row has
  to scroll, and a name shrinks before it is cut. In a low window the fader comes first:
  a strip shows its knobs only where they leave the fader a way as long as its cap (and
  on a wide strip the height of the three panel keys beside it), and the numbers of the
  scale stand at least 11 px apart, the unity mark and the two ends before the others.
- The panels beside a channel strip, opened by three keys at the strip: settings,
  equalizer and dynamics. The equalizer panel draws the curve of the three bands and the
  low cut with the formulas of oscmix-gtk; a band is set by its knobs or by its handle on
  the curve (drag, arrow keys, the wheel for its width, a double-click for 0 dB), the low
  cut by its tab, and a list holds four presets. The dynamics panel draws the transfer
  line with a handle per threshold, a point for the signal on it, and the knobs of
  compressor, expander and auto level. The settings panel holds a channel's switches
  (AutoSet, Hi-Z, M/S, phase, loopback, Room EQ), its gain, FX send or return, volume
  calibration, balance and room delay, its reference level, crossfeed and name. The 48V
  key asks before it switches, and phantom power stays out of undo and out of the
  snapshots. Ranges and names are those of the service's device table. A lamp on each
  key tells whether the equalizer or the dynamics are on.
- A row that is wider than its room moves by a wheel that turns sideways, by Shift and
  the wheel, and by a bar at its lower edge, which is faint until the pointer is over the
  row. The effects panel and the control room stand at the right of their rows while the
  strips move beside them. A panel that opens out of sight comes into view; where the
  window is too narrow to show it whole beside the control room, the control room moves
  with the strips.
- The effects panel at the end of the playback row: the reverb and the echo, each with
  its switch, its type and its knobs. The reverb shows the values its type uses, as both
  upstream interfaces do: five of them and the volume in a high panel, two and the volume
  in a low one; an effect that is off shows its knobs dimmed. The echo's delay and
  volume, both widths and the reverb's smoothness keep the ranges of the service's device
  table; the other ranges are those of the controls of oscmix-gtk and the web interface.
- The control room panel at the end of the output row: the volume of the main out and of
  the phones as knobs with the marks of a fader's scale, the list that chooses the main
  out, and the keys Dim, Recall, Mono and Mute enable. A volume knob is the fader of its
  output, so the faders grouped with it follow, and Recall sets the main out to the
  recall volume and is lit while it stands there. The strips of the main out and of the
  phones are marked MAIN and PH. An undo step keeps effects and control room; a snapshot
  keeps the effects and leaves the control room as it is.
- Speaker B, Ext. input, Mute FX and Talkback in the control room panel: four things the
  interface does not have and the app does through the mixer, as TotalMix FX does on its
  side. Speaker B plays the main mix on a second pair of speakers and silences the main
  out; the output chosen as that pair is silent while the key is off. Whoever makes a
  mix for that pair is told that it is not heard. Ext. input lets one input take the
  place of the main mix, at a gain of its own. Mute FX takes reverb and echo from the
  main out. Talkback sends one input to the phones, lowers everything else there and
  takes the effects' return from them meanwhile. The device window gives each its place
  (an output to Speaker B, an input to the external input and to talkback) and holds the
  gain and how far talkback lowers. A key that lacks something stands dimmed and says
  what it needs in the status bar. The strips of the two speaker pairs are marked MAIN
  and SPK B, the silent one in outline. The mix as it was set stays untouched; with no
  interface connected the four change what the app would send, and the example's meters
  do not follow them.
- The matrix, a second view beside the mixer, chosen in the toolbar: every send of every
  input and playback channel to every output in a cell of its own. A click chooses a
  cell, the wheel steps its level by half a decibel, a double-click switches it between
  0 dB and off, and the arrow keys move the choice. A bar above the matrix holds the
  chosen cell's level and pan as knobs and three keys: 0 dB, off, and the same level to
  every output. A click on a column's head makes the mix for that output and shows it in
  the mixer. A cell and a fader show the same send; a fader group ties faders in the
  mixer and does not reach into the matrix. A row of the mixer that was moved sideways
  stands where it stood after a look at the matrix.
- Windows over the mixer, opened by keys at the right end of the toolbar and moved by
  their title: a press brings a window to the front, and its key brings it there when it
  lies under another. The effects window holds every value of the reverb and the echo
  (the Edit key of the effects panel opens it too); a value the reverb's type does not
  use keeps its place and waits dimmed, and two lists show which inputs send to the
  effects and which outputs take them back. The device window holds the control room's
  settings: the main out, how far Dim reduces and the volume Recall returns to. The
  preferences hold how long a meter holds its peak (1, 2, 5 or 10 seconds), the RMS bars,
  and which output carries the phones. Started before an interface, the app keeps them
  between two runs (`~/.config/oscmix-desk/app/preferences.json`, or under `XDG_CONFIG_HOME`):
  the meters' look, the hidden playback row and the record view for the app, and for each
  interface the
  phones' output and what Speaker B, the external input and talkback are given. The four
  switches themselves start off. For each interface the file also keeps what its desk has
  beside the mix (`keptdesk.py`): the names given to channels, the hidden channels and the
  six layouts, the groups' members and the snapshots, each channel by where its strip
  begins. A snapshot comes back only to a desk whose channels are linked as they were, and
  only with the digest of its text; a name comes back without a write, as the interface's
  own. Whether a group is on starts off.
- The Room EQ window: the nine bands of an output's room correction, with the output
  chosen in a row of keys. The curve carries a handle per band (drag, arrow keys, the
  wheel for its width, a double-click for 0 dB), and a grid holds each band's type, gain,
  frequency and width as knobs, beside the delay. Ranges and types are those of the
  service's device table. The window counts the channels in use: the interface corrects
  sixteen at most, and the switch of a further output waits until one is switched off.
- A menu bar above the toolbar: File, Edit, View, Desk, Mixer, Device, Window and Help. A line
  shows its key and whether it is chosen, and waits dimmed while it cannot be done; Undo
  and Redo say what they would do; the Window menu lists the open windows. An open menu
  takes the arrow keys, Return and Escape.
- Keys for the whole window, taken when no control wants them: Ctrl+Z, Ctrl+Shift+Z and
  Ctrl+Y for undo and redo, X for mixer and matrix, Ctrl+1 to Ctrl+8 for the snapshots,
  Ctrl+C and Ctrl+V for a channel's settings, F2 to rename the selected channel, Ctrl+, for
  the preferences, F11 for the full screen, Ctrl+W and Escape to close a window, Ctrl+Q to
  quit. With a strip selected in the mixer, M and S mute and solo it, the arrow keys left
  and right select its neighbour, and up and down move its fader. A control that has the
  keyboard keeps its own keys, and typing in a field stays typing. Help lists them all.
- New commands for the selected channel: copy and paste its equalizer, low cut, dynamics
  and auto level, switch those three off at once, and hide the channel.
- A menu on every strip, asked for with the right button anywhere on the strip: rename,
  the channel's panels (a check marks an open one), solo and mute, its mute, solo and
  fader groups as a line of four keys each, hide, copy, paste and reset of its settings,
  and "Show in matrix", which chooses the channel's send in the matrix. The press selects
  the strip and changes nothing else: on an output it leaves the mix where it is. The
  menu stands where the pointer asked for it, takes the arrow keys, Return and Escape,
  and goes with a press beside it.
- A status bar at the window's foot: the interface (none is connected so far), the last
  thing the app did where the window does not show it by itself, and a note that the
  values are example data. It says what an undo or a redo took back, which snapshot or
  layout was recalled or stored, what was copied, pasted, reset or hidden, and why a
  command did nothing ("Select a channel first", "Nothing to undo"). A new message
  stands out for a moment. Until the app has said something the bar says `Ready`, and
  only where the app is: before an interface that has been read, and on the example desk.
- The app's tests run without a display: the window is drawn into memory by Slint's
  development binary, and the tests read its elements and pixels and send it pointer and
  key events through that binary's local interface (`tests/app_window.py`).
- The desktop app talks to the interface. Started without `--demo` it connects to the
  backend the service runs, as a client of its own kind beside the desk and the GTK mixer
  (`oscmix_desk.guiclient`: writes single values without a lease, is refused while a desk
  operation owns the interface, and is told the interface's state after every operation).
  It builds its desk from what the interface reports (linked channels become one strip,
  which keeps the input gain of each of its channels: a turn moves both by the same amount),
  writes what a hand changes, value by value and only the newest of a control that is
  still moving, takes in what the interface or another program changes, shows the
  interface's meters, and says in the status bar which interface it stands before or why
  there is none (the interface is not found, or it is found and `oscmix.service` is not
  running), with a lamp that is red without an interface, amber while it is read or
  set by a desk operation, and green when the app is ready. The app writes nothing at the
  connection: until the interface is read the bar marks the desk in the window `Not read
  yet`, and it says when the first read took the place of what a hand had set. F5 (Device
  menu) reads the interface again. Solo and what the app does in
  the control room reach the interface as
  levels of the mix and are taken back when the app closes or is asked to end. For an app
  that is killed, a note on disk holds what stands in the mix's place, and the next start
  puts the kept mix back where the interface still holds the app's values. Tried on
  one UCX II: the window showed what the interface reported, and a mute and a volume
  step on one pair reached the interface within a few hundredths of a second and were
  taken back by Undo. The playback mix and the names, which the interface never reports,
  start as the app assumes them.
- The device window shows what the interface says of itself, in three cards beside the
  control room's: the clock (source, sample rate, word clock out, termination and single
  speed), the hardware options (optical out, SPDIF format, class-compliant mode and mix,
  standalone ARC and MIDI, lock keys, remap keys) and the DSP (version and load). The
  lines follow the interface; the app sets none of them, and a value the interface has
  not said reads `Not reported`.
- The side column has a recorder section: what the interface says of its recorder
  (DURec). Its state with a lamp (red while it records, green while it plays, amber
  while it is paused), the time, a bar for the position in the file that plays, the
  chosen file with its length, sample rate and channels, the medium's free and whole
  space, and the load of its USB connection or, once there are some, its errors. Without
  a medium only the state is said. Before the interface has said a state the section
  reads `Not reported`. Before the backend of 0.10.2, which lacks patch 0021, that is so
  for an app started after the recorder last changed.
- Six keys stand under what the recorder says: the file before and the file after, stop,
  play or pause, record and delete. The keys of play and record are lit while the
  recorder plays, is paused or records. A key that can do nothing now stands dimmed and
  says in the status bar what it lacks (no medium, a recording to stop first, no other
  file). Ending a recording and deleting a file are asked about first, in the room of
  the state and the keys, and the command goes out only while it is still the one that
  was asked about. A command is no step of the history: the interface cannot take one
  back, and what the section shows afterwards is what the interface reports. A command
  goes out at once or not at all: it does not wait for an interface that is gone, being
  read or held by a desk operation. The choice of a file is taken by every backend.
  Play, stop, record and delete need a backend that passes them on to the interface and
  says so at a refresh (`/durec/commands`). The backend of this tree does (patch 0022);
  before the backend of 0.10.2 the four stand dimmed and say so. The interface records
  the channels marked for recording (the record view below): with none marked a record
  starts nothing on the interface, so the record key stands dimmed then and says so. On
  the example desk the recorder answers the keys by itself.
- A window lists the files on the recorder's medium, opened by the key `Files` in the
  recorder's heading or from the Device menu: a line a file with its number, its name,
  its length, sample rate and channels, the chosen one marked by a lamp. A press on a
  line asks the recorder for that file while the recorder stands still; while it plays
  or records the other lines stand dimmed and the window says why. A list of more than
  twelve files shows twelve lines around the chosen file and moves by the wheel and by a
  bar at its right; it follows the chosen file until a hand moves it, and again once the
  file before or after is asked for. Under the list the window says the play mode and
  the file that comes next, as the interface reports them. Without a medium the list
  says so.
- The record view, switched by the key `Rec view` in the recorder's heading or by a line
  of the View menu: every input and output has a `REC` key under its mute, solo and phase
  keys, red while the channel is marked for the interface's recorder
  (`/input/<n>/record`, `/output/<n>/record`; the key of a pair marks both channels).
  A mark is no step of the history and no part of a snapshot; a mark the interface
  reports is shown, and nothing is written at a connection. In the record view the rows
  of inputs and outputs are a line of keys higher than the playback row, so the faders
  of all three rows keep one length and their way in the smallest window. The app keeps
  the view between two runs.
- The stereo link, from the app: the key `Stereo` at the head of a strip's settings links
  the channel with the one beside it or parts the pair (`/input/<n>/stereo`,
  `/playback/<n>/stereo`, `/output/<n>/stereo`). The app writes the link, reads the
  interface anew and builds its desk from what the interface says then; a link the
  interface does not take is said in the status bar. A link is no step of the history,
  and the steps before it and the snapshots end with the desk they were of; groups,
  layouts, hidden channels, open panels, the selection, the output the mix is made for
  and the control room's places go with their channels. It is refused, with the reason,
  while a solo or a control room key of the app is on and for the outputs the control
  room works on. The example desk answers a link as an interface would.
- The phase of each side of a pair: the settings of a pair of inputs or outputs have the
  keys `Phase L` and `Phase R` (`/input/<n>/phase` and `/output/<n>/phase` of that
  channel alone), and what the interface reports of either channel is shown. The key at
  the strip turns both sides (off where either is on) and is lit on one half while only
  that side is turned. A snapshot keeps both.
- The meter of a pair has a bar for each of its channels in the room of one, each with
  its channel's peak and RMS level. The line of the held peak and the number above are
  the strip's: the higher of the two. Until now a pair showed the louder channel in one
  bar.
- A value can be typed. A click on the level below a fader opens it as a field, as
  Return, a digit or a sign does on a fader that has the keyboard, and a knob that has
  the keyboard opens a field on its disc the same way: gain and pan, the knobs of a
  channel's panels, of the effects, of the control room, of the device window and of the
  bar above the matrix. The text is read as the app writes its own values (`-12,5`,
  `+3 dB`, `2.8k`, `L30`, `-inf`). A level is taken to a tenth of a decibel, finer than
  the wheel's half, a knob's value is laid on its range and its steps, and each is one
  step of the history. Return on the value as it stood, Escape and a click elsewhere set
  nothing; a text that names no value is said in the status bar. The window of keys
  lists both.
- The desktop app has its command, `oscmix-desk-app` (`bin/oscmix-desk-app`: from a
  checkout it runs with the Slint of the Python that starts it), a desktop entry named
  "oscmix-desk" like the window (described as "Fireface Mixer"), and a payload for a
  package: `scripts/stage-app.py` assembles the app, the command, the
  entry and Slint's published wheel for the machine, taken from a local file and
  accepted only with the hash pinned in `packaging/slint-wheels.json`. The app and its
  packages are built and tested for x86-64 only; the aarch64 wheel stays pinned, unused.
- The desktop app has an About window (Help, About oscmix-desk): its version and its
  toolkit's (Slint's release and its Python package's version), the copyright line, the
  contributors of oscmix-desk, the GNU General Public License's terms and that the
  program comes with no warranty, the parts under other licenses (oscmix with its
  contributors, Slint, Archivo) and where the license texts are. Bots are not named.
- The desktop app starts no service by itself, as the launcher of earlier releases did.
  Where the interface is found and `oscmix.service` is enabled and stopped, the status
  bar offers a key "Start service" (and the Device menu a line "Start oscmix.service")
  that starts it; the app then finds its backend at once. A service with a command or
  an environment of its own, one of another desk, and an OpenRC or runit service are
  never offered.
- The desktop app brings its own font, Archivo (SIL Open Font License 1.1), and draws
  every text with it, where it took the system's font before. The system's libraries
  still draw the letters, so small texts stand a little differently from one
  distribution to the next. The payload for a package carries the font and its license.
- The payload for a package of the desktop app carries the notices of its toolkit,
  `Slint-NOTICES.txt`: Slint's own notice (a package takes Slint under the GPL, version
  3), the licenses of the files in Slint that are under another one, of the code inside
  its binary that its list of components does not name, and of every component, each
  text once. `scripts/slint-notices.py` writes them from inputs that are each taken only
  with a known hash, and the payload refuses notices that were not written for the
  components its wheel names.
- The desktop app has a package, `oscmix-desk-app`, in DEB, RPM and Arch form:
  `scripts/build-package.py --with-app --slint-wheel FILE` builds it beside the
  service's. It needs the service's package of exactly its version and revision, asks
  for the libraries the toolkit's native module opens for a window on Wayland and on X11
  (those for drawing through the graphics card are recommended, on Arch the small one
  that finds a driver is needed), and holds the toolkit's files exactly as the pinned
  wheel does: a package tool that strips or rewrites one stops the build. It takes the
  place of the GTK companion: it replaces an older `oscmix-desk-gtk` (DEB `Breaks` and
  `Replaces`, RPM `Obsoletes`, Arch `conflicts` and `replaces`), because both hold the
  application's icon. Installing it starts nothing. The signed package repositories
  are made of the service's package, the app's and the repository client; no published
  repository holds the app's package yet.
- The app's package has a maintenance marker of its own,
  `/var/lib/oscmix-desk/app-package-update`, and changes only while no desktop app
  runs. A running service does not keep it from changing, and its marker does not keep
  the service from starting. The service's package in turn is not changed while the app
  runs: `oscmix-desk-app` counts as a mixer process for it. The app does not start while
  its own marker or the service's stands, and names it: from files half replaced it
  would write to the interface. The app's package never gets ahead of its service: where
  the service's package refuses a change of both because a mixer runs, RPM and pacman
  leave both packages as they were (the app's RPM asks for the service of its build
  before it goes on, and pacman asks the service's hook first, so that the app's has
  set no marker), and `dpkg` leaves the app's package unpacked and unconfigured with its
  marker standing.
- The window says its application id, `oscmix-desk-app`, the name of its desktop entry:
  a desktop shows the window and the entry as one application (the window had no class
  before). The entry names it as `StartupWMClass` for X11.
- `oscmix-desk-app --version` prints two lines, the app's version (the service's, whose
  build it is a part of) and its toolkit's as the installed record names it, or
  `Slint not found`. It answers before anything else: no window, no toolkit loaded, no
  display needed, also while a package is being replaced.
- `./install.sh` installs the desktop app with a source installation, after the service:
  the app and its toolkit beside the service's runtime, the command
  `~/.local/bin/oscmix-desk-app`, the menu entry with the command's full path, the icon
  and the licence texts (`scripts/install-app.py`). The toolkit is the Slint wheel that
  `packaging/slint-wheels.json` pins, taken only with its hash: downloaded from PyPI once
  and kept in `~/.cache/oscmix-desk`, or given with `--slint-wheel FILE`.
  `--without-app` leaves the app out. An app that cannot be installed leaves the rest
  installed, ends the installer with status 1 and takes an earlier installation's app
  away, as `--without-app` does: it would load the new service's modules.
  `uninstall.sh` removes the app and the cached wheel. `oscmix-session --status` names
  the installer beside the package where the app is missing.
- Every release offers the source of the Slint that the desktop app's packages hold, as
  the asset `slint-<version>-source.tar`: Slint's source archive from PyPI, the 495
  crates of crates.io that the wheels' lists of components name, and the source of the
  code built into Slint's binary beyond its crates (Skia as `skia-bindings` 0.157.0 builds
  it, rust-skia's fork at the tag `m157.2`, with Wuffs and the Vulkan Memory Allocator at
  the revisions its `DEPS` pins), each taken only with the hash the project pins, with a
  README and their `SHA256SUMS`, in a tar whose bytes depend on these inputs alone
  (`scripts/slint-source.py`, a step of the release workflow).
  `COPYRIGHT` says where it is.
- The Nix package holds the desktop app on x86-64, with its menu entry: the Slint wheel
  the project pins is fetched by its hash and staged as for the other packages, only the
  toolkit's library is patched (to its libraries and to the window libraries it opens
  itself), and the session's wrapper names the app for `--status`. The package's argument
  `withApp = false` leaves the app out.
- The desktop app shows the desk: a window "Desk" (a key in the toolbar, and the Desk
  menu) holds the desk the service applies, routing.conf or the remembered profile, with
  its file, against what the interface has reported. Every register the desk declares
  stands in a line with the desk's value, the interface's and its state, in the order an
  apply writes (links, mix matrix, channel and global state), as `oscmix-session --diff`
  judges it: it matches, it differs and AutoSet, REMEMBER or PIN keeps the difference, it
  is missing from the reports, or the interface never reports it and every apply writes
  it again. A filter keeps what differs, what AutoSet keeps, what is never reported or
  what the desk pins; the line under the pointer says what follows from its state. The
  window reads the files again when one of them changes and looks at the interface's
  reports once a second while it is open; a remembered profile that does not load, or a
  desk that cannot be read, is said there. Looking writes nothing. With `--demo` it holds
  an example desk against the example interface, with one profile to switch to.
- The Desk window switches desks and reloads the service: a chooser lists routing.conf and
  every profile, the one in effect marked; the key `Switch` runs the service's own switch
  (`--profile NAME`, or `--no-profile` for routing.conf: the interface's lock, every value
  of the desk written and read back, the choice remembered and handed to the running
  service), and `Reload service` has the running service read its desk again and write
  what it pins. Each asks first and says what the interface holds against that desk now;
  the operation runs beside the window, and what it came to stays under the keys in the
  command line's words, with a lamp: green as asked, amber with something to know (a value
  not confirmed, the choice not remembered or not for good, a refused reload), red when
  nothing or only part was written. No desk is switched while a solo or a control room key
  of the app stands in the mix's place. `Read again` reads the interface again.
- The Desk window compares two desks and checks the desk's files: keys in the list's title
  change its page. `Compare` holds two desks against each other without the device, as
  `--diff-profile` does (by default the desk in effect against the one chosen to switch
  to, each side chosen in a list): every register they set differently, under the apply's
  three parts, with both values and what a switch from the first to the second does with
  it, a change of policy included. `Check` runs the service's own check of `--check`
  (routing.conf, every profile and the stored selection, strictly, offline) whenever one
  of the files changed, and lists the files it found valid with a green lamp, or says why
  it refused with a red one. The Desk menu has a line for each of the window's pages.
  Neither page writes anything.
- The Desk window acts on a line: a press chooses it, and two keys under the list act on
  it after a question. `Use desk` sets the desk's value on the interface through the app's
  own line, as a hand at the strip would, both channels of a pair; it is one step that Undo
  takes back. `Save live` writes the interface's value into the file that declares the
  register (routing.conf or the profile in effect) as the value of that one line: spaces,
  comment and line end stay, a link is followed to its file, its mode is kept, and the
  file is replaced whole or not at all. Before the file changes the edited desk is loaded
  and must hold the interface's value and nothing else new; a file changed meanwhile is
  left alone. The running service uses the value once it reads its desk again. A line the
  key cannot act on says why: the interface holds the value already, it never reported
  one, AutoSet owns the gain, a link is the Stereo key's, or a route or the desk's base
  makes the value. Neither key acts while a solo or a control room key of the app is on.
  `oscmix_desk.deskedit.save_live` is the service's part.
- The Desk window keeps the interface as a profile: `Save as profile…` (in the window, or a
  line of the Desk menu) asks for a name, proposes one of the day (`captured-2026-12-12`,
  then `-2`, `-3`), and saves what the interface holds as the profile `--capture NAME`
  makes, through the service's own save (no file replaced, the new file loaded as a profile
  before it is linked). The values are the reports the app heard since its last read, with
  no second read. The playback sends, which the interface never reports, come from the
  service's write journal and from what the backend took from the app since it stands at
  that interface, per register the later write; the backend's playback links count as they
  stand. A name the service refuses keeps the field, with the reason. The outcome names
  what the profile leaves out: input cells of the mix no route can say, which a switch to
  it silences (its base is `clear-inputs`), and the playback when neither wrote a send. No
  profile is made while a solo or a control room key of the app is on, before the
  interface was read, or while an operation sets it. `oscmix_desk.reads.capture_of` is the
  service's part.
- The desktop app edits the desk's files: a window `Desk files` (from the Desk menu, or by
  a press on a file of the Desk window's `Check` page) lists routing.conf and every profile
  and shows a file's text. `Check` asks the service what an edit would do, `Save` (Ctrl+S)
  asks the same and replaces the file whole, through a link to its file and with its mode
  and its line ends kept, and `Revert` shows the file on disk and keeps the edit for one
  press more. Refused is an edit with which a desk loads worse than before, one of the
  profiles on routing.conf included, and any save over a file that changed since it was
  opened; a desk that was broken before is named and refuses nothing. Each file keeps its
  edit while another is shown, a file not edited follows the disk, and `Quit` names an
  edit that is not saved once before it ends the app (a close by the desktop cannot be
  asked about). The list's last line shows the interface as the config `--dump-config`
  writes, of what the app heard since its last read, on request with the writes of the
  service and the app, to read and copy. `oscmix_desk.deskfiles` and
  `oscmix_desk.reads.export_of` are the service's parts.

### Fixed

- The desktop app's window took about three quarters of a processor core while its meters
  moved (71 % with the example desk on a 3840x2160 screen at scale 1.6): every change of a
  meter has the whole window drawn again. The meters are written thirty times a second
  instead of 62.5, the number above a meter no longer stands in its strip's layout, and
  the parts of a strip that do not move with the signal, the side column and the panels
  at the rows' ends are kept as pictures and drawn as such. Measured the same way: 12 %.
- The Nix package builds again. Its source hash still belonged to the oscmix revision
  of 0.8.1, while the patch series moved to `89ed835` with 0.9.0: `nix-build
  packaging/nix` of the releases 0.9.0 to 0.10.2 stops with a hash mismatch. The package
  now names the revision its hash belongs to and refuses to evaluate when the series
  names another, and a test of the ordinary suite holds the two together.
- In a row too wide for the window, a drag on a knob moved the row instead of turning the
  knob. A row no longer moves with a dragged pointer.
- The right button dragged a knob, a fader, a window, a handle of the Room EQ and a row's
  bar along as the left one does. Only the left button moves them now.
- The backend tells a program that connects how the interface's recorder (DURec) stands
  (patch 0021). The interface reports a recorder value when it changes, and the backend
  passed a report on only where it differed from what it held, beginning at zero: a
  recorder without a medium was never told at all, and a program that connected after the
  recorder last changed learned nothing of it until the next change. The first report of
  each value is now passed on, and a refresh says again what the interface has reported,
  the file list sixteen files a delivery and 1050 files at most. A refresh writes to the
  interface what it wrote before. The installer builds the backend with the patch, and
  native packages of core and GTK are upgraded together.
- The backend passes the recorder's commands on to the interface (patch 0022). Its
  addresses `/durec/play`, `/durec/stop`, `/durec/record` and `/durec/delete` named no
  register, so a message to one of them wrote nothing. They now write the words to the
  recorder's two command registers: play, record, a stop that ends a recording or a plain
  stop by the state the interface reports, and a delete only for a file of the reported
  list. A record first sets the interface's clock to the computer's local time, which
  the interface stamps a recording with. At a refresh the backend says
  `/durec/commands 1`, so that a program can tell whether its commands arrive. The GTK
  mixer's four recorder buttons send these commands and did nothing before. With this
  backend they act, and its Delete deletes the chosen file without asking.
- A package's file modes followed the umask of whoever built it. Under 077 `dpkg-deb`
  refused the build ("control directory has bad permissions"), and the RPM and the Arch
  package were built with folders and files that only root may open; under 0 `dpkg-deb`
  refused as well. `scripts/build-package.py` now builds under the umask 022 whatever
  the shell's is: built under 0, 022 and 077, the packages are the same bytes (Debian
  13, Fedora 45, Arch).
- In the desktop app as a package runs it, what is as wide as a text kept the width
  of the text the window started with. The status bar cut a sentence that came later
  ("No interface: Fireface UCX II not four" for a missing interface whose answer took
  more than a moment), and a strip showed a new name in the size and beside the group
  mark of the old one. The toolkit's Skia renderer forgets what it measured of the
  texts before the window had a surface, and nothing told the layout of a later
  text. The window now has every text measured anew once it has its size. The package
  qualification shows the installed app with texts changed before and after its
  window is there, and passes only when both screens are the same.

### Changed

- The native packages hold no GTK mixer any more (`scripts/build-package.py` has no
  `--with-gtk`), and the backend of the packages is built without its GTK part. The
  desktop app's package takes the companion's place: installing the service's and the
  app's package in one step replaces an installed companion, whose own scripts still
  refuse while a mixer runs ([upgrading](docs/UPGRADING.md#the-gtk-companion-package-is-replaced-by-the-desktop-app)).
  For APT, `oscmix-desk-gtk` is built once more as a transitional package that needs
  the app and holds only its notice, so that `apt upgrade` brings the app by itself
  (`scripts/package_transition.py`); RPM and pacman need none.
  The package guard knows the service's and the app's package; a running `oscmix-gtk`
  still keeps the service's package from changing, and the unit and
  `oscmix-setup --enable` no longer look at the companion's marker
  `/var/lib/oscmix-desk/gtk-package-update`. A signed repository keeps the companion
  packages it holds; an APT repository takes the transitional package only beside the
  app of exactly its version.
- The upstream GTK mixer is gone from every kind of installation, and with it its
  launcher `oscmix-launch`, the menu entry `oscmix-gtk.desktop` and the module
  `oscmix_desk.launcher` (`launch_mixer` is no longer part of the package's surface).
  The mixer window is the desktop app. `install.sh` no longer builds `oscmix-gtk` and
  needs neither GTK's development files nor `glib-compile-schemas`; an upgrade of a
  source installation removes the mixer, the launcher, the menu entry with its icon and
  the settings schema that an earlier release installed; the desktop app takes the
  mixer's place there. Where the installer or `uninstall.sh` removes that mixer, the
  compiled schemas, the menu's database and the icon cache are made anew, and what
  their tools say is not passed on. The service's package no longer holds
  `/usr/bin/oscmix-launch`.
  The Nix package holds the service, the backend and the bridge; its argument and the
  module's option `withGtk` are gone. Unlike the launcher, the app starts no service by
  itself: its status bar says that `oscmix.service` is not running and offers a key that
  starts it while it is enabled. Nothing waits for the
  companion's marker any more, neither the host service of a source installation nor
  the NixOS unit
  ([upgrading](docs/UPGRADING.md#the-gtk-mixer-and-its-launcher-are-gone-everywhere)).
- The [Silverblue guide](docs/SILVERBLUE.md) and its two lifecycle scripts name the
  desktop app's package where the GTK companion stood, and say how a layered pair of a
  release up to 0.10.2 is replaced. With the app's package the five phases of
  `tests/silverblue_lifecycle.py` passed on Silverblue 45 in a virtual machine
  (2026-12-11, development packages, SELinux enforcing): installation, upgrade, rollback
  and removal, each after a reboot. The app's window was not opened there.
- The backend's patch series changes no file of upstream's GTK mixer any more. Patches
  0007 and 0015, which changed nothing but files under `gtk/`, are out of the series;
  0003 and 0005 lost their parts for those files and the words "and gtk" of their names.
  What was taken out is in Git's history
  ([patches](patches/README.md#retired-what-the-series-changed-in-upstreams-gtk-mixer)).
  The backend and the bridge are the programs they were, but for the series' id, which
  is new: an upgrade of a source installation builds them anew, as at every change of
  the series.
- What the desk says of other writers names the desktop app where it named the GTK
  mixer: the notes of the playback state in `--status`, the head of the written part of
  `--dump-config --include-written`, and the comments of the example configuration.
  `COPYRIGHT` no longer says that a mixer is built from oscmix.
- The [feature surface](docs/FEATURE-SURFACE.md) compares the desk with the backend and
  the desktop app; its third column described upstream's GTK mixer. The README shows
  the desktop app with its example desk, in the section about the app, instead of the
  GTK mixer at its head.
- `docs/img/social-preview.png`, the picture for the repository's social preview, shows
  the desktop app with a busy example desk instead of the GTK mixer and the project's
  former name.
- `oscmix-session --status --json` reports schema 3. `desktop` describes the desktop
  app as its command tells it (`command`, `version`, `toolkit`, `problem`: not
  installed, another version than this service, toolkit not found) where schema 2
  described the GTK mixer (`binary`, `connection`, `problem`), and
  `installation.maintenance` names the markers `service`, `core` and `app` where it
  had `service`, `core` and `gtk`. The text form says `problem: none` where nothing is
  wrong; it said `problem: unknown` ([status](docs/STATUS.md#json-schema-3)).
- The license. From this version on oscmix-desk is free software under the GNU General
  Public License, version 3 or (at your option) any later version; until now it was
  MIT. Releases up to 0.10.2 stay under MIT. The changes to oscmix in `patches/` are
  offered under ISC, oscmix's own license (`patches/LICENSE`), so that oscmix can take
  them, and the backend built with them stays under oscmix's license. The packages
  declare `GPL-3.0-or-later AND ISC AND Unlicense` and carry the notice `COPYRIGHT`
  beside the three texts (`LICENSE`, `oscmix-LICENSE`, `oscmix-patches-LICENSE`); the
  package of the repository integration declares `GPL-3.0-or-later`.
- The window is at least 768 pixels high, so that three rows still hold a panel's knobs
  above the status bar and the side column holds the recorder with its keys.
- The window opens in a size that fits the screen. The app asks the desktop for the room
  beside its bars (Wayland and X11) and takes 72 % of the screen's width and 77 % of its
  height, at least 1700 x 1000 pixels where they fit, so that the faders have a way of 90
  pixels beside their knobs, and at most 1940 x 1300. Where the screen is too small for that,
  the window takes nearly all of it and the picture is drawn smaller, down to 60 %. A desktop
  that gives new windows a size of its own (Hyprland with a window rule, for example) does not
  shrink it. `--size` asks for another size.
- At every size the parts of a strip stand inside it: the three panel keys stand beside the
  fader only where the strip has their width too, and the two plates of a strip with a role
  (`MAIN`, `SPK B`) stand closer together in a narrow one.
- The service and the command line are unchanged and still need nothing but the standard
  library. `requirements-dev.txt` now also installs the app's toolkit and its development
  binary, which need Python 3.12 or newer on x86-64 or ARM with glibc 2.35 or musl 1.2.

### Evidence

- The measurements of phase, a cell at 0.5, the refresh echo, playback mute and output
  loopback were taken again on a UCX II with the backend series this tree ships
  (2026-12-12): 24 phase cases, 20 loopback cases and all ten playback pairs passed, a
  refresh wrote four input coefficients back and never the one at 0.5, and every probe gave the
  interface back as it was. The source proofs that carried them from the series of 0.10.1
  over patches 0021 and 0022 and over the removal of the series' GTK parts are gone with
  `tests/series_carry.py`, its records and `patches/retired/`; the tests hold each record
  to the shipped series. `tests/backend_mixer/durec_refresh.c` holds the bytes a refresh
  writes to the one word it wrote before, and `tests/backend_mixer/durec_commands.c` the
  words of each command of the recorder; `tests/backend_app.py` shows, before the built
  backend with simulated MIDI, that an app which connects later reads the recorder, also
  with a list of 1050 files, and presses the app's recorder keys.
- Two faults of the hardware probes showed while the measurements were taken again, and are
  fixed. A probe gave the interface back to the first dump of a backend it had just started,
  which since patch 0021 can hold the device's first word on up to three recorder values that
  no later dump repeats: the phase probe reported a restoration it could not confirm. A probe
  now gives back to its second dump (`first_dump` in `scripts/probe-loopback.py`). And the
  playback-mute probe took a capture for one that misses the backend's start unless another
  program had written to the interface before; it asks when the capture's first record was
  taken (`usb_midi_words.opened`), and the record keeps that time as `opened`.
- What the commands do on the interface was measured with exactly this series on a UCX II
  (2026-12-13, `tests/data/durec-commands-ucx2.json`, held by
  `tests/test_durec_measurement.py`): the app's keys recorded two takes of two marked
  inputs onto a FAT32 medium, chose one in the list, played it and deleted both. The nine
  commands ended as their words, the interface answered each with the state the command
  asks for (the first record after 0.9 s, every other command within half a second), and a
  read afterwards differs from the read before in none of 2251 values. After the delete of
  the first of two files the second place was reported once more, so the list showed two
  files again for a third of a second. Not measured: whether the clock words set the
  interface's clock right, pause, and whether anything was heard.
- The package qualification shows the installed desktop app before the installed backend,
  with simulated MIDI in the interface's place (`tests/package_app_backend.py`). The app,
  started by its command, asks the interface for its state and writes nothing else. The
  installed command line applies two profiles while the app is connected, and the app
  adds nothing of its own. When the backend ends in the middle of an operation, the app
  finds the backend that takes its place by itself. The lamp in the status bar has the
  colour of waiting exactly while an operation holds the interface.
- The same check reads the installed app's window as an assistive tool does: the
  toolkit puts every control and the status bar's texts on the session's accessibility
  bus. The bar must say what the interface's state is, and a key pressed by that way
  while an operation holds the interface must be lit at once and reach the interface
  once, when the operation is over. On Ubuntu 24.04 the check also runs inside a GNOME
  and a KDE Plasma session on Wayland and an Xfce session on X11: the app takes the
  session's kind of display, and its lamp is on the screen the desktop draws.
- The package qualification upgrades an earlier release with its GTK companion to the
  service and the app, in a container of each package format: afterwards the companion
  is gone with its files and its marker and the configuration is as it was, and while
  an `oscmix-gtk` still runs the upgrade is refused and both older packages are whole.
  It also has the service's package refuse a change of service and app while a service
  runs, and holds what each format leaves behind. The repository qualification has
  `apt`, `dnf` and `zypper` install the service alone and then the app from signed
  repositories of the three packages, upgrade both, repair an upgrade that was killed,
  go back to the older pair and remove both.
- The package qualification asks the installed command line about the installed app, in
  a container of each of the seven targets: `oscmix-session --status --json` names
  the installed command (`/usr/bin/oscmix-desk-app`; root on Fedora and Arch finds the
  same file as `/usr/sbin/…`) with the package's version and the pinned toolkit's, says
  that the app is not installed where it is not, and reports the app's marker while its
  package stands unpacked beside a service of another version (DEB). CI no longer
  builds the GTK mixer and no longer runs a check of it (`tests/gtk_control.py` is
  removed with the launcher's tests); the installed app's check before the installed
  backend stands in its place since the package qualification runs it.
- The Nix package was built once in a container of the pinned NixOS 26.05 package set
  (2026-12-11): it holds the service, the backend and the bridge of the series and no
  mixer, its command line reports schema 3, and the module's unit evaluates without the
  companion's marker among its conditions. The NixOS lifecycle in a virtual machine was
  not run again.
- Both series, with and without the GTK parts, were prepared from the pinned upstream
  commit and built (2026-12-11): every file outside `gtk/` is prepared the same but for
  the header that holds the id, and `oscmix` and `alsaseqio` are the same bytes once the
  id is exchanged (linked without the build-id note). The two checks of the patched GTK
  mixer in the backend's qualification (`tests/gtk_notifications.c` and the reverb
  bindings in `tests/backend_writes.py`) went with their patches, and CI's backend job
  needs no GTK development files.
- CI's backend job installs `libfontconfig1`, which the desktop app's toolkit loads
  before it draws anything: without it the app's tests before the built backend could
  not start their window on a system that holds only the job's packages. A test holds
  the job's package list, and the tests the job runs and the C probes beside them to
  asking `pkg-config` for nothing. The job's commands were run in bare Ubuntu 24.04 and
  26.04 containers with those packages alone (2026-12-11): 99 tests pass in each.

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
