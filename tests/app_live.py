"""Start the app's window behind a control socket a test names.

Run as a script by ``app_window.live``. The window, the session, the
line and the connection are the app's own; only the look for the backend
is left out, which reads the machine's process table and the user's
configuration. The backend behind the socket is a scripted peer or the
built backend with simulated MIDI.

With ``OSCMIX_TEST_SERVICE`` naming a file, the interface is there and its
service enabled and stopped until that file exists; the app's start of the
service makes the file, and the test puts the backend behind the socket.
The machine's own user manager is never asked.

GitHub is never asked either. With ``OSCMIX_TEST_RELEASE`` naming a file, the
latest release is the one it holds and every question is a line of the file
beside it, ``<name>.asked``; without, a question fails as it does without a
network.

The size is one such as ``1600x1000``, or ``kept`` for the one the window was
left with.

With ``OSCMIX_TEST_UPDATE`` set, a press can install a release, as on a
system with the project's repository. What it starts is the test's: the
first ``systemd-run`` on its ``PATH``.
"""

import os
import sys
from pathlib import Path


def main(arguments: list[str]) -> int:
    endpoint, holder, size = arguments
    from oscmix_desk.guiclient import GuiControl
    from oscmix_desk.protocol import Source
    from oscmix_desk_app import startup, updatekeys, updates
    from oscmix_desk_app.__main__ import as_left, live
    from oscmix_desk_app.link import Connection, Link, NotRunning

    stopped = os.environ.get("OSCMIX_TEST_SERVICE", "")

    def connect(should_stop) -> Connection:
        if stopped and not Path(stopped).exists():
            raise NotRunning("Fireface UCX II found, but oscmix.service is not running", True)
        # What connect_gui asks for: the meters too.
        return GuiControl(Path(endpoint), int(holder), expected_uid=os.getuid(),
                          sources=Source.DEVICE | Source.DERIVED | Source.METERS,
                          should_stop=should_stop)

    refusal = startup.display_refusal(os.environ)
    if refusal:
        print(refusal, file=sys.stderr)
        return 1
    def start() -> bool:
        if stopped:
            Path(stopped).touch()
        return bool(stopped)

    latest = os.environ.get("OSCMIX_TEST_RELEASE", "")

    def ask() -> "updates.Release":
        if not latest:
            raise OSError("no network in a test")
        with open(latest + ".asked", "a") as asked:
            asked.write("asked\n")
        return updates.answered("%s/releases/tag/v%s" % (updates.PROJECT,
                                                         Path(latest).read_text().strip()))

    updates.ask = ask
    if os.environ.get("OSCMIX_TEST_UPDATE"):
        updatekeys.way = lambda package, newer: updates.Way(
            updates.BY_REPOSITORY, ("the line for a terminal",), updates.REPOSITORY)
        updatekeys.possible = bool
    live(Link(connect, retry=0.1, starter=start),
         as_left(None if size == "kept" else startup.window_size(size)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
