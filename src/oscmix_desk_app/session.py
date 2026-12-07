"""The desk and the interface, kept the same.

A session stands between the board and the line to the interface, in the
window's thread. ``tick`` takes what the line has to tell: it builds the
desk once the interface has been read, takes later reports into the
mixer and says in the status bar how things stand. ``flush`` follows
every request of a hand: what the mixer holds now and the interface does
not is written, value by value. ``levels`` reads the meters.

What a report is worth is decided by four rules.

- A value the app wrote is still settling for a while after it went out:
  a report of it in that time speaks of an older state or is its echo,
  and is passed over, so a fader in the hand is not pulled back.
- A report that says again what its path said last is no news, unless
  the app wrote there since. That keeps a pair whose two channels differ
  on the interface, and a value the app shows rounded, from looking new
  every time the interface is read.
- A report that says what the app wrote or knew last is no news either.
  That is how a solo and what the app does in the control room, which
  reach the interface as levels of the mix, are not taken for the mix as
  it is kept.
- Everything else is taken into the mixer. If the mix as it is kept
  reads another way afterwards, the interface has said something new:
  the steps of the history end there, because taking one back would undo
  what the interface or another program did.

Nothing is written when a desk is built from an interface: the app
starts from what the interface holds. What the interface never reports
(the playback channels' sends, the names, loopback) starts as the app
assumes it and is written when a hand changes it. A value that had not
gone out when the line was lost goes out when it stands again.

The one thing written at a first read is what an app that was killed
left undone. While a solo or a key of the control room stands in the
mix's place on the interface, the kept values are noted on disk
(``standins.py``). The next app to read the interface finds the note and
puts back each kept value where the interface still holds what the app
had put there, and where it never says the value; a value somebody has
set since stays. Nothing here knows the toolkit.
"""

import time
from collections.abc import Callable, Iterable, Mapping
from typing import Protocol

from . import device, recorder, reports, wire
from . import standins as notes
from .board import Board
from .link import Event
from .mixer import Channel
from .preferences import Preferences
from .values import SILENT
from .wire import Args, Value

#: Seconds after a value went out in which a report of it is an echo.
HOLD = 0.5
#: Until when a value that was asked for and has not gone out is settling.
NEVER = float("inf")
#: An interface has been read when it has said how every channel is
#: linked and then nothing for this long; or, at the latest, after
#: PATIENCE seconds, with whatever it said.
QUIET = 0.3
PATIENCE = 5.0
FLAGS = tuple("/%s/%d/stereo" % (row, channel)
              for row in ("input", "playback", "output")
              for channel in range(1, wire.CHANNELS + 1))
#: How far a reported level of the mix may lie from the one written and
#: still be the same: the interface keeps a cell as tenths of a dB per
#: side, and a pan as a whole number that the two sides give back.
MIX_LEVEL, MIX_PAN = 0.051, 1
#: The same for every other number, which arrives as a 32-bit float.
FLOAT = 0.0005
RELINKED = "The interface links its channels in another way: the desk was read anew"
CHANGED = "Changed at the interface: the steps before it cannot be taken back"
REPLACED = "The interface was read: its state took the place of what was set before"
PUT_BACK = ("The app last ended while a solo or a control room key was on: "
            "the mix kept under it was put back")
UNNOTED = "No note is kept of what a solo stands in place of: %s"
UNKEPT = "The preferences cannot be kept: %s"


class Line(Protocol):
    """What a session needs of the line to the interface: the Link."""

    def write(self, path: str, tags: str, args: Args) -> None: ...

    def read(self) -> None: ...

    def take(self) -> list[Event]: ...

    def level(self, path: str) -> tuple[float, float] | None: ...


def _same(path: str, known: Args, said: Args) -> bool:
    """Whether a report says what the app knows already. A list's choice
    is reported with its word after it, and silence in the mix as minus
    infinity."""
    mix = path.startswith("/mix/")
    for place, (mine, theirs) in enumerate(zip(known, said, strict=False)):
        if isinstance(mine, str) or isinstance(theirs, str):
            if mine != theirs:
                return False
            continue
        heard = max(float(theirs), wire.FLOOR) if mix and place == 0 else float(theirs)
        if mix:
            allowed = MIX_PAN if place else MIX_LEVEL
        else:
            allowed = FLOAT if isinstance(mine, float) else 0.0
        if abs(float(mine) - heard) > allowed:
            return False
    return True


def _widths(strips: Iterable[Channel]) -> list[tuple[str, int]]:
    """How a desk's channels are linked: every strip's row and width."""
    return [(strip.row, strip.width) for strip in strips]


class Session:
    """One board, kept the same as the interface behind a line."""

    def __init__(self, board: Board, line: Line, clock: Callable[[], float] = time.monotonic,
                 noted: notes.Notes | None = None, kept: Preferences | None = None) -> None:
        self.board = board
        self._line = line
        self._clock = clock
        #: What the app keeps between two runs, where it keeps anything.
        self._kept = kept
        #: Where the app notes what stands in the mix's place; what the
        #: note holds now, and what stands there by the app's doing.
        self._notes = noted
        self._noted: dict[str, notes.Standin] = {}
        self._instead: dict[str, notes.Standin] = {}
        #: "absent", "reading" or "ready"; and whether a desk operation
        #: owns the interface.
        self.state = "absent"
        self.busy = False
        self._name = self._device = ""
        self._why = "looking for the backend"
        #: Everything the interface said since the line stands, and the
        #: last word of every path the app has not written since.
        self._seen: dict[str, Args] = {}
        self._heard: dict[str, Args] = {}
        #: What the interface holds as far as the app knows: written or reported.
        self._sent: dict[str, Value] = {}
        #: The values that are settling, and until when; and every path
        #: the app wrote since its desk was built.
        self._held: dict[str, float] = {}
        self._wrote: set[str] = set()
        self._loaded = False
        self._since = self._last = 0.0
        self._say()

    # -- what the line tells ---------------------------------------------

    def tick(self) -> bool:
        """Take what happened on the line. True when the board shows
        something else afterwards."""
        now = self._clock()
        events = self._line.take()
        fresh: list[tuple[str, Args]] = []
        reshaped = told = False
        shown = (self.board.interface, self.board.presence, self.board.device,
                 self.board.recorder)
        for event in events:
            if event.kind == "absent":
                self.state, self.busy, self._why = "absent", False, event.path
                self._lost()
            elif event.kind == "connected":
                self.state, self.busy = "reading", False
                self._device = event.path
                self._name = event.path.split(" (")[0]
                self._seen = {}
                self._since = self._last = now
            elif event.kind in ("busy", "free"):
                self.busy = event.kind == "busy"
            elif event.kind == "wrote":
                self._went(event, now)
            elif event.kind == "refused":
                self._held.pop(event.path, None)
                self.board.say("The interface did not take %s" % event.path)
                told = True
            elif event.kind == "report":
                self._seen[recorder.place(event.path, event.args)] = event.args
                if self.state == "reading":
                    self._last = now
                elif reports.reshapes(self.board.mixer, event.path, event.args):
                    reshaped = True
                elif self._worth(event.path, event.args, now):
                    fresh.append((event.path, event.args))
        read = self.state == "reading" and self._read(now)
        if read:
            self._take_desk(now)
        elif reshaped:
            self._build(RELINKED)
        elif fresh:
            self._take(fresh)
        self._settle()
        self._say()
        # What an interface keeps saying and the board shows nowhere (its
        # dynamics meters, some hundred a second) is no reason to draw.
        return reshaped or told or bool(fresh) or shown != (
            self.board.interface, self.board.presence, self.board.device,
            self.board.recorder)

    def _went(self, event: Event, now: float) -> None:
        """A value went out. Of a control that still moves only its last
        value settles."""
        known = self._sent.get(event.path)
        if event.path in self._held and known is not None and known.args == event.args:
            self._held[event.path] = now + HOLD

    def _lost(self) -> None:
        """The line is gone, and with it what had not gone out. Of those
        values the app knows nothing any more: no report is weighed
        against them, and they are written when the line stands again."""
        for path, until in self._held.items():
            if until == NEVER:
                self._sent.pop(path, None)
        self._seen = {}

    def _read(self, now: float) -> bool:
        """Whether the interface has said its state."""
        if now - self._since >= PATIENCE:
            return True
        return now - self._last >= QUIET and all(flag in self._seen for flag in FLAGS)

    def _worth(self, path: str, args: Args, now: float) -> bool:
        """Whether a report may be news: not of a value that is settling,
        not what its path said last, and not what the app knows."""
        if self._held.get(path, 0.0) > now:
            return False
        again = self._heard.get(path) == args
        self._heard[path] = args
        known = self._sent.get(path)
        return not again and known is not None and not _same(path, known.args, args)

    def _take(self, fresh: list[tuple[str, Args]]) -> None:
        """Take reports into the mixer. Where the mix as it is kept reads
        another way afterwards, the interface holds that now, the history
        ends, and what the app does itself is written again where the
        news went over it."""
        mixer = self.board.mixer
        before = wire.render(mixer, plain=True)
        reports.fill(mixer, dict(fresh))
        after = wire.render(mixer, plain=True)
        news = [path for path, value in after.items() if before.get(path) != value]
        if not news:
            return
        for path in news:
            self._sent[path] = after[path]
        if self.board.history.undo_label or self.board.history.redo_label:
            self.board.say(CHANGED)
        self.board.history.clear()
        self.flush()

    def _take_desk(self, now: float) -> None:
        """The interface has been read: build the desk from it, or, after
        a line that was lost, take in what changed meanwhile and write
        what a hand changed."""
        self.state = "ready"
        mixer = self.board.mixer
        if not self._loaded or _widths(mixer.channels()) != _widths(wire.strips(self._seen)):
            # What a hand set on the assumed desk is not the interface's and
            # is not written: the first read takes its place, and says so.
            lost = REPLACED if self.board.history.undo_label else ""
            first = not self._loaded
            self._build(RELINKED if self._loaded else lost)
            if first:
                self._put_back()
            return
        self._take([(path, args) for path, args in self._seen.items()
                    if self._worth(path, args, now)])
        self.flush()

    def _build(self, message: str) -> None:
        """Build the desk the interface has. A desk that stood before
        hands on what the interface never says and what the app wrote
        since; whatever of that the interface does not hold is written."""
        mixer = reports.desk(self._seen)
        # The interface holds what it said, and the rest as the app assumes it.
        held = wire.render(mixer, plain=True)
        if self._loaded:
            old = self.board.mixer
            reports.carry(old, mixer)
            kept = wire.render(old, plain=True)
            reports.fill(mixer, {path: kept[path].args for path in kept if path in self._wrote})
            # What the app sent is what the interface holds of those values.
            held.update({path: self._sent[path] for path in self._wrote
                         if path in self._sent and path in held})
        if self._kept is not None:
            # The places of the control room's own doing are the app's to know.
            self._kept.apply_room(mixer, self._device)
        self.board.load(mixer)
        self._loaded = True
        # A value on its way out goes on settling where the new desk has it too.
        self._held = {path: until for path, until in self._held.items() if path in held}
        # What the interface said to this desk is said: only another word is news.
        self._heard = {path: args for path, args in self._seen.items()
                       if path not in self._wrote}
        self._sent = held
        self._wrote &= held.keys()
        if message:
            self.board.say(message)
        self.flush()

    def _say(self) -> None:
        """How things stand, for the status bar and its lamp, and what
        the interface says of itself and of its recorder."""
        waiting = self.state == "reading" or self.busy
        self.board.unread = not self._loaded
        self.board.device = device.said(self._seen)
        self.board.recorder = recorder.said(self._seen)
        self.board.presence = "absent" if self.state == "absent" else (
            "waiting" if waiting else "ready")
        if self.state == "absent":
            self.board.interface = "No interface: %s" % self._why
        elif self.state == "reading":
            self.board.interface = "%s: reading its state" % self._name
        elif self.busy:
            self.board.interface = "%s: a desk operation is setting it, changes wait" % self._name
        else:
            rate = device.rate(self.board.device)
            self.board.interface = "%s \u00b7 %s" % (self._name, rate) if rate else self._name

    # -- what the window asks --------------------------------------------

    def flush(self) -> None:
        """Write what the mixer holds and the interface does not. What
        goes out in the mix's place is noted before it goes. And what
        the app keeps between two runs is kept: the window's look always,
        the control room's places once they are an interface's."""
        if self._kept is not None:
            try:
                self._kept.keep(self.board, self._device if self._loaded else "")
            except OSError as exc:
                self._kept = None
                self.board.say(UNKEPT % (exc.strerror or exc))
        # A command of the recorder goes out now or never: it does not wait
        # for an interface that is gone, being read or held by the desk.
        orders, self.board.orders = self.board.orders, []
        if self.state != "ready":
            return
        self._instead = {path: notes.Standin(now.tags, kept.args, now.args)
                         for path, (kept, now) in wire.instead(self.board.mixer).items()}
        self._note({**self._noted, **self._instead})
        self._write_all(wire.render(self.board.mixer))
        for order in orders if not self.busy else ():
            self._line.write(order.path, order.tags, order.args)
        self._settle()

    def read_again(self) -> None:
        """Ask the interface for its state once more. What it says then
        is weighed as every report is: only what the app does not know
        is news."""
        if self.state == "absent":
            self.board.say("No interface to read")
        elif self.state == "reading":
            self.board.say("The interface is being read")
        elif self.busy:
            self.board.say("The interface is read when the desk operation is over")
        else:
            self._line.read()
            self.board.say("Reading the interface again")

    def leave(self) -> None:
        """Before the app closes: what it does itself ends, so the
        interface is left with the mix as it is kept."""
        if self.state == "ready":
            self._instead = {}
            self._write_all(wire.render(self.board.mixer, plain=True))

    def ended(self) -> None:
        """After the line has ended: what still went out is on the
        interface, and noted no longer."""
        now = self._clock()
        for event in self._line.take():
            if event.kind == "wrote":
                self._went(event, now)
        self._settle()

    # -- what stands in the mix's place ----------------------------------

    def _note(self, standing: dict[str, notes.Standin]) -> None:
        """Keep on disk what stands on the interface in the mix's place."""
        if self._notes is None or standing == self._noted:
            return
        self._noted = standing
        try:
            self._notes.store(self._device, standing)
        except OSError as exc:
            self._unnoted(exc)

    def _unnoted(self, failure: OSError) -> None:
        """The note cannot be kept: the app goes on without one, and says so."""
        self._notes = None
        self.board.say(UNNOTED % (failure.strerror or failure))

    def _settle(self) -> None:
        """A kept value that is back on the interface is noted no longer."""
        self._note({path: entry for path, entry in self._noted.items()
                    if path in self._instead or self._held.get(path) == NEVER})

    def _put_back(self) -> None:
        """At the first read: finish what an app that was killed could
        not. A kept value goes back where the interface still holds what
        the app put there, and where it never says the value. Where it
        says another, somebody has set it since; and when it says another
        everywhere it can be asked, nothing is put back at all."""
        if self._notes is None:
            return
        try:
            mine = self._notes.claim(self._device)
        except OSError as exc:
            self._unnoted(exc)
            return
        if not mine:
            # Another window of the app keeps this interface's note.
            self._notes = None
            return
        left = self._notes.load(self._device)
        said = {path for path in left if path in self._seen}
        stands = {path for path in said if _same(path, left[path].standing, self._seen[path])}
        back = {path: entry for path, entry in left.items()
                if path in stands or (path not in said and (stands or not said))}
        # What is not put back goes from the note with the next look at it.
        self._noted = left
        if not back:
            return
        reports.fill(self.board.mixer, {path: entry.kept for path, entry in back.items()})
        self.board.say(PUT_BACK)
        self.flush()

    def _write_all(self, wanted: Mapping[str, Value]) -> None:
        for path, value in wanted.items():
            if self._sent.get(path) != value:
                self._sent[path] = value
                self._held[path] = NEVER
                self._wrote.add(path)
                self._heard.pop(path, None)
                self._line.write(path, value.tags, value.args)

    def levels(self, row: str, index: int, _seconds: float) -> tuple[float, float]:
        """The peak and the RMS level of a strip now: of a pair, the
        louder of its two channels."""
        strips = self.board.mixer.row(row)
        if not 0 <= index < len(strips):
            return SILENT, SILENT
        strip = strips[index]
        said = [self._line.level("/%s/%d/level" % (row, strip.first + side))
                for side in range(strip.width)]
        heard = [level for level in said if level is not None]
        if not heard:
            return SILENT, SILENT
        return max(peak for peak, _ in heard), max(rms for _, rms in heard)
