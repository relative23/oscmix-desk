"""A session without a line and without a window: the double of the line,
what an interface says of itself, and a scene with a clock of its own.
Shared by the tests of the session.
"""

from oscmix_desk_app.board import Board
from oscmix_desk_app.link import Event
from oscmix_desk_app.reports import desk
from oscmix_desk_app.session import Session

NAME = "Fireface UCX II (12345678)"


class Line:
    def __init__(self):
        self.events = []
        self.written = []
        self.meters = {}
        #: How often the interface was asked for its state once more.
        self.reads = 0
        #: What a start of the service answers, and how often one was asked.
        self.starts = True
        self.started = 0

    def write(self, path, tags, args):
        self.written.append((path, tags, args))

    def read(self):
        self.reads += 1

    def take(self):
        events, self.events = self.events, []
        return events

    def start_service(self):
        self.started += 1
        return self.starts

    def level(self, path):
        return self.meters.get(path)

    def say(self, reports):
        self.events += [Event("report", path, args) for path, args in reports.items()]

    def went(self):
        """Everything asked for goes out: the line says so."""
        self.events += [Event("wrote", path, args) for path, _tags, args in self.written]


def dump():
    """What an interface says of itself: four single inputs, pairs
    everywhere else, and a small mix."""
    said = {"/%s/%d/stereo" % (row, channel): (int(row != "input" or channel > 4),)
            for row in ("input", "output", "playback") for channel in range(1, 21)}
    said.update({
        "/input/1/gain": (30.0,), "/input/1/48v": (1,), "/input/3/hi-z": (1,),
        "/output/1/volume": (-12.0,), "/output/2/volume": (-12.0,),
        "/output/7/volume": (-18.0,), "/output/8/volume": (-18.0,),
        "/mix/1/input/1": (-6.0, 0), "/mix/1/input/3": (-9.0, 10), "/mix/7/input/1": (-3.0, 0),
        "/controlroom/mainout": (0, "1/2"), "/clock/samplerate": (48000,),
        "/reverb/type": (1, "Medium Room"),
    })
    return said


class Scene:
    def __init__(self, noted=None, kept=None, written=None):
        self.now = 0.0
        self.line = Line()
        self.board = Board(desk({}), clock=lambda: self.now)
        self.session = Session(self.board, self.line, clock=lambda: self.now, noted=noted,
                               kept=kept, written=written)

    def pass_time(self, seconds):
        self.now += seconds
        return self.session.tick()

    def connect(self, said=None):
        """The line stands and the interface has said its state."""
        self.line.events.append(Event("connected", NAME))
        self.line.say(dump() if said is None else said)
        self.session.tick()
        self.pass_time(0.3)

    def settle(self):
        """Everything asked for went out, and its echoes are over."""
        self.line.went()
        self.session.tick()
        self.pass_time(0.6)
        self.line.written.clear()
