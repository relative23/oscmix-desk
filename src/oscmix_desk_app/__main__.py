"""Start the desktop app: ``python -m oscmix_desk_app``, or with
``--demo`` for a desk of example data."""

import argparse
import os
import signal
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from . import opening, standins, startup, windowsize

if TYPE_CHECKING:
    from .link import Link
    from .screens import Opening


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="oscmix-desk-app",
        description="The mixer window of oscmix-desk for the Fireface UCX II.")
    parser.add_argument("--demo", action="store_true",
                        help="show a desk of example data; no interface is needed or touched")
    parser.add_argument("--demo-time", type=float, metavar="SECONDS",
                        help="hold the example signal at this moment, for a still picture")
    parser.add_argument("--size", type=startup.window_size, metavar="WIDTHxHEIGHT",
                        help="the size the window opens with, such as 1440x900, in place of "
                             "the one that fits the screen")
    parser.add_argument("--version", action="store_true",
                        help="print the app's version and its toolkit's; no window is opened")
    options = parser.parse_args(arguments)
    if options.version:
        from .link import VERSION

        print(startup.version_text(VERSION))
        return 0
    if options.demo_time is not None and not options.demo:
        parser.error("--demo-time holds the example signal: it needs --demo")
    refusal = startup.maintenance_refusal() or startup.display_refusal(os.environ)
    if refusal:
        print("oscmix-desk-app: %s" % refusal, file=sys.stderr)
        return 1
    startup.choose_backend(os.environ)
    # Before the toolkit is loaded: it reads the scale it draws at then.
    if options.demo:
        _example(opening.chosen(os.environ, options.size), options.demo_time)
    else:
        opened = as_left(options.size)
        from .link import Link

        live(Link(), opened)
    return 0


def as_left(size: tuple[int, int] | None) -> "Opening":
    """The opening as the window was left, or with a size that was asked for."""
    return opening.chosen(os.environ, size, windowsize.kept(_left()))


def _left() -> Path:
    """The file that says how the window was left."""
    return standins.directory(os.environ) / windowsize.FILE


def _example(opened: "Opening", still: float | None) -> None:
    """The window with a desk of example data."""
    # The toolkit first: the board reads desks with the service's code.
    from .adapter import MixerWindow  # isort: skip
    from . import demo
    from .link import VERSION

    if still is None:
        window = MixerWindow(demo.demo_board(), demo.demo_levels, version=VERSION)
    else:
        window = MixerWindow(demo.demo_board(), demo.demo_levels, clock=lambda: still,
                             version=VERSION)
    window.open_at(opened.width, opened.height, opened.held, most=opened.most)
    window.run()


def live(line: "Link", opened: "Opening") -> None:
    """The window with the desk of the interface behind a line. Until
    the interface has been read the desk is one as it leaves the factory,
    and nothing is written. When the window closes, what the app does
    itself ends on the interface and the writes that wait go out; a
    request to end the process closes the window, so it ends the same way.
    How a hand left the window is kept for the next one."""
    from . import installing, preferences, reports, updates
    from .adapter import MixerWindow
    from .board import Board
    from .deskops import ServiceDesks
    from .link import VERSION
    from .session import Session
    from .written import Written

    board = Board(reports.desk({}))
    board.desks = ServiceDesks()
    # What the interface never says is known from who wrote it last.
    written = Written(line.took)
    board.desk_took, board.desk_written = line.took, written.known
    kept = preferences.Preferences(preferences.location(os.environ))
    kept.apply_view(board)
    state = standins.directory(os.environ)
    board.lookout = updates.Lookout(VERSION, state / "updates.json", board.updates_wanted,
                                    updates.ask)
    board.installer = installing.Installer(state / "updated.json",
                                           installing.fetched_into(os.environ))
    board.follow_update(state / "updated.json")
    session = Session(board, line, noted=standins.Notes(state),
                      kept=kept, written=written)
    before = windowsize.kept(_left())
    standing = windowsize.Watch(before, opened.pixel, opened.whole)
    window = MixerWindow(board, session.levels, session=session, version=VERSION)
    window.open_at(opened.width, opened.height, opened.held, opened.maximized, opened.most)
    window.follow(standing)
    for request in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(request, lambda *_: window.close())
    line.start()
    try:
        window.run()
    finally:
        session.leave()
        line.stop()
        session.ended()
        if standing.left() != before:
            windowsize.keep(_left(), standing.left())


if __name__ == "__main__":
    sys.exit(main())
