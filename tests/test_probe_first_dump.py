"""A probe gives the device back to the second dump it takes, not to the first."""

import importlib.util

from support import repo_file

from oscmix_desk.protocol import Source

GAIN = ("/input/1/gain", "f", (12.0,))
#: The device's first word on a recorder value, which only a fresh backend passes on.
FIRST_WORD = ("/durec/numfiles", "i", (0,))


def probe_loopback():
    spec = importlib.util.spec_from_file_location("probe_loopback_first",
                                                  repo_file("scripts", "probe-loopback.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Backend:
    """Answers each dump it is asked for with the next of its dumps."""

    def __init__(self, *dumps):
        self.dumps, self.asked = dumps, 0

    def request_dump(self):
        self.asked += 1

    def observations(self, _connection, _timeout):
        for path, tags, args in self.dumps[self.asked - 1]:
            yield path, tags, args, Source.DEVICE, 0


def test_the_first_dump_of_a_fresh_backend_is_not_what_the_probe_gives_back_to(monkeypatch):
    loop = probe_loopback()
    backend = Backend([FIRST_WORD, GAIN], [GAIN], [GAIN])
    monkeypatch.setattr(loop, "observations", backend.observations)
    monkeypatch.setattr(loop, "READ_SECONDS", 0.02)
    first = loop.first_dump(backend)
    assert (first, backend.asked) == ({"/input/1/gain": ("f", (12.0,))}, 2)
    assert loop.compare(first, loop.snapshot(backend)) == {"missing": [], "changed": [],
                                                            "new": []}
