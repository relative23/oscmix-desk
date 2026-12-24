"""The desk and the interface, kept the same.

On the window thread, ``tick`` reads reports and updates the board,
``flush`` writes changes and ``levels`` reads the meters.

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
(``wire.never_said``) starts as it was written last, where the service or
the app kept that (``written``), and else as the app assumes it; it is
looked up again when a desk operation is over. A value that had not gone
out when the line was lost goes out when it stands again.

On first read the app can restore a mix a crash cut off (``_put_back``).
"""

import time
from collections.abc import Callable, Iterable, Mapping

from . import device, pairs, recorder, reports, wire
from . import standins as notes
from .board import Board
from .link import SERVICE, Event, Line
from .mixer import Channel
from .preferences import Preferences
from .readback import HOLD, ReadBack
from .values import SILENT
from .wire import Args, Value
from .written import Written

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
RELINKED = "The interface links its channels in another way: the desk was read anew"
CHANGED = "Changed at the interface: the steps before it cannot be taken back"
REPLACED = "The interface was read: its state took the place of what was set before"
PUT_BACK = ("The app last ended while a solo or a control room key was on: "
            "the mix kept under it was put back")
UNNOTED = "No note is kept of what a solo stands in place of: %s"
UNKEPT = "The preferences cannot be kept: %s"


def _widths(strips: Iterable[Channel]) -> list[tuple[str, int]]:
    """How a desk's channels are linked: every strip's row and width."""
    return [(strip.row, strip.width) for strip in strips]


class Session:
    """One board, kept the same as the interface behind a line."""

    def __init__(self, board: Board, line: Line, clock: Callable[[], float] = time.monotonic,
                 noted: notes.Notes | None = None, kept: Preferences | None = None,
                 written: Written | None = None) -> None:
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
        #: "absent", "reading" or "ready"; whether a desk operation owns it.
        self.state = "absent"
        self.busy = False
        self._name = self._device = ""
        self._why = "looking for the backend"
        #: Whether the line found the interface with its service enabled and stopped.
        self._startable = False
        #: Everything the interface said since the line stands, the last word of
        #: every path not written since, and what it holds as far as the app knows.
        self._seen: dict[str, Args] = {}
        self._heard: dict[str, Args] = {}
        self._sent: dict[str, Value] = {}
        #: The values that are settling, and until when; those the interface has
        #: not said since; every path written since the desk was built.
        self._held: dict[str, float] = {}
        self._back = ReadBack()
        self._wrote: set[str] = set()
        #: What was written last where the interface never says it, and when
        #: to look it up again after an operation of the desk.
        self._written = written or Written(dict, lambda: None)
        self._look = NEVER
        #: The link asked of the interface, with what was known of the cells
        #: it changes, until the interface has said whether it took it; and
        #: the links the interface is to say before it counts as read.
        self._link: tuple[pairs.Change, dict[str, Args]] | None = None
        self._awaited = set(FLAGS)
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
                self._startable = bool(event.args)
                self._lost()
            elif event.kind == "connected":
                self.state, self.busy = "reading", False
                self._device = event.path
                self._name = event.path.split(" (")[0]
                self._seen, self._back = {}, ReadBack()
                self._link, self._awaited = None, set(FLAGS)
                self._since = self._last = now
            elif event.kind in ("busy", "free"):
                self.busy = event.kind == "busy"
                self._look = NEVER if self.busy else now + HOLD
            elif event.kind == "wrote":
                self._went(event, now)
                if self._link is not None and event.path == self._link[0].path:
                    self._reread(self._link[0], now)
            elif event.kind == "refused":
                self._held.pop(event.path, None)
                self.board.unconfirmed.discard(event.path)
                if self._link is not None and event.path == self._link[0].path:
                    self._link = None
                self.board.say("The interface did not take %s" % event.path)
                told = True
            elif event.kind == "report":
                self._seen[recorder.place(event.path, event.args)] = event.args
                self._back.said(event.path, now)
                if (event.path in self.board.unconfirmed
                        and now >= self._held.get(event.path, NEVER)):
                    self.board.unconfirmed.remove(event.path)
                    told = True
                self._awaited.discard(event.path)
                if self.state == "reading":
                    self._last = now
                elif reports.reshapes(self.board.mixer, event.path, event.args):
                    reshaped = True
                elif self._worth(event.path, event.args, now):
                    fresh.append((event.path, event.args))
        looked = self.board.unconfirmed or self.board.looks_at_desk()
        if looked and self.state == "ready" and not self.busy and self._back.due(now):
            self._line.read()
        self.board.unheard = bool(self._back.waits)
        if now >= self._look and self.state == "ready" and not reshaped:
            self._look = NEVER
            written = self._last_written()
            told = self.board.meet_playback(written) or told
            fresh += [(path, args) for path, args in written.items()
                      if self._worth(path, args, now)]
        read = self.state == "reading" and self._read(now)
        if read:
            self._take_desk(now)
        elif reshaped:
            self._build(RELINKED)
        elif fresh:
            self._take(fresh)
        self._settle()
        self._written.keep(self._device, now)
        self._say()
        # What an interface keeps saying and the board shows nowhere (its
        # dynamics meters, some hundred a second) is no reason to draw.
        return reshaped or told or bool(fresh) or shown != (
            self.board.interface, self.board.presence, self.board.device,
            self.board.recorder)

    def _went(self, event: Event, now: float) -> None:
        """A value went out. Of a control that still moves only its last
        value settles. The interface is asked for an option it took."""
        known, option = self._sent.get(event.path), event.path in device.SETTABLE
        self._back.wrote(event.path, now)
        self._written.went(event.path)
        if option:
            self._seen[event.path] = device.reported(event.path, int(event.args[0]))
            self.board.unconfirmed.add(event.path)
        if option or (event.path in self._held and known is not None
                      and known.args == event.args):
            self._held[event.path] = now + HOLD

    def _lost(self) -> None:
        """Unsent values will be written again on reconnect."""
        self.board.unconfirmed.clear()
        for path, until in self._held.items():
            if until == NEVER:
                self._sent.pop(path, None)
        self._seen = {}

    def _read(self, now: float) -> bool:
        """Whether the interface has said its state."""
        if now - self._since >= PATIENCE:
            return True
        return now - self._last >= QUIET and not self._awaited

    def _reread(self, asked: pairs.Change, now: float) -> None:
        """The link the app asked for has gone out: the interface is read
        anew, and the desk is built from what it says then. Of the cells
        of the mix that the two channels have nothing is known till then."""
        self._link = asked, {path: self._seen.pop(path)
                             for path in pairs.stale(asked, self._seen)}
        self.state, self._awaited = "reading", set(FLAGS)
        self._since = self._last = now
        self._line.read()

    def _last_written(self) -> dict[str, Args]:
        """What was written last where the interface never says it."""
        return {path: args for path, (_tags, args, _at)
                in self._written.read(self._device).items()}

    def _worth(self, path: str, args: Args, now: float) -> bool:
        """Whether a report may be news: not of a value that is settling,
        not what its path said last, and not what the app knows."""
        if self._held.get(path, 0.0) > now:
            return False
        again = self._heard.get(path) == args
        self._heard[path] = args
        known = self._sent.get(path)
        return not again and known is not None and not reports.same(path, known.args, args)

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
        asked, before = self._link if self._link is not None else (None, {})
        self._link = None
        if not self._loaded or _widths(mixer.channels()) != _widths(wire.strips(self._seen)):
            # What a hand set on the assumed desk is not the interface's and
            # is not written: the first read takes its place, and says so.
            # So does the read that follows a link the app asked for.
            lost = REPLACED if self.board.history.undo_label else ""
            first = not self._loaded
            words, under = RELINKED if self._loaded else lost, {}
            if asked is not None:
                words = asked.done + (pairs.MEANWHILE if lost else "")
                under = pairs.forget(asked, mixer, self._wrote)
            self._build(words, under)
            if first:
                self._put_back()
                self._look = NEVER if self.busy else now + HOLD
            return
        # A link that was not taken leaves its cells what they were.
        self._seen = {**before, **self._seen}
        self._take([(path, args) for path, args in {**self._last_written(), **self._seen}.items()
                    if self._worth(path, args, now)])
        self.flush()
        if asked is not None:
            self.board.say(pairs.NOT_TAKEN)

    def _build(self, message: str, under: Mapping[str, Args] | None = None) -> None:
        """Build the desk the interface has. A desk that stood before
        hands on what the interface never says and what the app wrote
        since (``reports.again``); whatever of that the interface does not
        hold is written."""
        if self._loaded:
            mixer, held = reports.again(self.board.mixer, self._seen, self._wrote, self._sent,
                                        under or {})
        else:
            mixer = reports.desk(self._seen)
            if self._kept is not None:
                # The names the app gave, unless somebody wrote others since.
                self._kept.apply_names(mixer, self._device)
            # The interface holds what it said, what was written last where it
            # says nothing, and the rest as the app assumes it.
            reports.fill(mixer, self._last_written())
            held = wire.render(mixer, plain=True)
        if self._kept is not None:
            # The places of the control room's own doing are the app's to know.
            self._kept.apply_room(mixer, self._device)
        if self._loaded:
            if self.board.has_snapshots():
                message += pairs.SNAPSHOTS
            self.board.reshape(mixer)
        else:
            self.board.load(mixer)
            if self._kept is not None:
                self._kept.apply_desk(self.board, self._device)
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
        self.board.heard, self.board.heard_from = self._seen, self._device
        self.board.recorder = recorder.said(self._seen)
        self.board.presence = "absent" if self.state == "absent" else (
            "waiting" if waiting else "ready")
        self.board.startable = self.state == "absent" and self._startable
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
        # A command, an option and a link go out now or never: they do not
        # wait for an interface that is gone, being read or held by the desk.
        orders, self.board.orders = self.board.orders, []
        asked, self.board.relink = self.board.relink, None
        if self.state != "ready" or self._link is not None:
            # Nor is anything written beside a link on its way: the backend
            # learns an output's link only when the interface says it, and
            # a cell of the mix written before that is read the old way.
            return
        self._instead = {path: notes.Standin(now.tags, kept.args, now.args)
                         for path, (kept, now) in wire.instead(self.board.mixer).items()}
        self._note({**self._noted, **self._instead})
        self._sent = self.board.still_held(self._sent)
        self._write_all(wire.render(self.board.mixer))
        for order in orders if not self.busy else ():
            self._line.write(order.path, order.tags, order.args)
        if asked is not None and not self.busy:
            # The steps before a link end with it: the desk is another then.
            self._link = asked, {}
            self.board.history.clear()
            self._line.write(asked.path, "i", (int(asked.linked),))
        self._settle()

    def start_service(self) -> None:
        """Start the interface's service, where the line found it enabled
        and stopped; the line looks for its backend at once."""
        if self.board.startable:
            self.board.say("Starting %s" % SERVICE if self._line.start_service()
                           else "%s did not start: see its journal" % SERVICE)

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
            self._look = self._clock()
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
        self._written.keep(self._device, NEVER)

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
        """At the first read: finish what an app that was killed could not
        (``standins.left_standing``)."""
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
        # What is not put back goes from the note with the next look at it.
        self._noted = self._notes.load(self._device)
        back = notes.left_standing(self._noted, self._seen, reports.same)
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
                if path.startswith("/mix/7/input/") and path not in self._instead:
                    self.board.unconfirmed.add(path)
                self._wrote.add(path)
                self._heard.pop(path, None)
                self._line.write(path, value.tags, value.args)

    def levels(self, row: str, index: int, _seconds: float) -> tuple[float, ...]:
        """The peak and the RMS level of a strip now, and behind them those
        of a pair's second channel. A channel not heard of is silent."""
        strips = self.board.mixer.row(row)
        if not 0 <= index < len(strips):
            return SILENT, SILENT
        strip, said = strips[index], list[float]()
        for side in range(strip.width):
            said += self._line.level("/%s/%d/level" % (row, strip.first + side)) or (
                SILENT, SILENT)
        return tuple(said)
