"""The suite in two parts, as CI runs it: the window tests and the rest.

A window test starts the desktop app's window through app_window and
skips where the toolkit's test backend is missing (``app_window.REASON``);
it gets the marker ``window``. Those tests take nearly all of the suite's
time, so CI runs them once, on one Python version, cut into shards by
file: the files go, longest first, each to the shard with the least time
so far, by the seconds each took in the last measurement
(``tests/data/window-seconds.json``). Every other job runs ``-m "not
window"`` with ``OSCMIX_NO_WINDOWS=1``, under which a window refuses to
start, so a window test without the marker fails there instead of hiding
in the wrong part.
"""

import json
from pathlib import Path

import pytest
from app_window import REASON

TABLE = Path(__file__).parent / "data" / "window-seconds.json"
#: Set by the jobs that run the suite without its window tests.
NO_WINDOWS = "OSCMIX_NO_WINDOWS"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--window-shard", default="", metavar="K/N",
                     help="run only the window tests of shard K of N")


def configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "window: starts the desktop app's window; CI runs these in a job of its own")


def is_window_test(item: pytest.Item) -> bool:
    return any(mark.kwargs.get("reason") == REASON for mark in item.iter_markers("skipif"))


def shard(text: str) -> tuple[int, int]:
    """``K/N`` as two numbers, K of N counted from 1."""
    number, _, count = text.partition("/")
    if not (number.isdigit() and count.isdigit() and 1 <= int(number) <= int(count)):
        raise pytest.UsageError("--window-shard wants K/N with 1 <= K <= N, not %r" % text)
    return int(number), int(count)


def assign(seconds: dict[str, float], count: int) -> list[list[str]]:
    """The files of every shard: longest first, each to the shard with the
    least time so far (the first of equals)."""
    shards: list[list[str]] = [[] for _ in range(count)]
    totals = [0.0] * count
    for name in sorted(seconds, key=lambda name: (-seconds[name], name)):
        index = min(range(count), key=lambda index: (totals[index], index))
        shards[index].append(name)
        totals[index] += seconds[name]
    return shards


def measured() -> dict[str, float]:
    return dict(json.loads(TABLE.read_text())["seconds"])


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        if is_window_test(item):
            item.add_marker(pytest.mark.window)
    wanted = config.getoption("window_shard")
    if not wanted:
        return
    number, count = shard(wanted)
    seconds = measured()
    unknown = sorted({item.path.name for item in items if is_window_test(item)} - set(seconds))
    if unknown:
        raise pytest.UsageError("no measured seconds in %s for %s" % (TABLE.name, unknown))
    mine = set(assign(seconds, count)[number - 1])
    kept = [item for item in items if is_window_test(item) and item.path.name in mine]
    chosen = set(kept)
    config.hook.pytest_deselected(items=[item for item in items if item not in chosen])
    items[:] = kept
