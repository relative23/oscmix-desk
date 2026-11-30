"""Start the desktop app: ``python -m oscmix_desk_app --demo``."""

import argparse
import os
import sys

from . import startup


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="oscmix-desk-app",
        description="The mixer window of oscmix-desk for the Fireface UCX II.")
    parser.add_argument("--demo", action="store_true",
                        help="show a desk of example data; no interface is needed or touched")
    parser.add_argument("--demo-time", type=float, metavar="SECONDS",
                        help="hold the example signal at this moment, for a still picture")
    parser.add_argument("--size", type=startup.window_size, metavar="WIDTHxHEIGHT",
                        help="the size the window opens with, such as 1440x900")
    options = parser.parse_args(arguments)
    if not options.demo:
        parser.error("the window shows example data only so far: start it with --demo")
    refusal = startup.display_refusal(os.environ)
    if refusal:
        print("oscmix-desk-app: %s" % refusal, file=sys.stderr)
        return 1
    startup.choose_backend(os.environ)

    from . import demo
    from .adapter import MixerWindow

    still = options.demo_time
    if still is None:
        window = MixerWindow(demo.demo_board(), demo.demo_levels)
    else:
        window = MixerWindow(demo.demo_board(), demo.demo_levels, clock=lambda: still)
    if options.size:
        window.open_at(*options.size)
    window.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
