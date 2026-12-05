"""Start the app's window behind a control socket a test names.

Run as a script by ``app_window.live``. The window, the session, the
line and the connection are the app's own; only the look for the backend
is left out, which reads the machine's process table and the user's
configuration. The backend behind the socket is a scripted peer or the
built backend with simulated MIDI.
"""

import os
import sys
from pathlib import Path


def main(arguments: list[str]) -> int:
    endpoint, holder, size = arguments
    from oscmix_desk.guiclient import GuiControl
    from oscmix_desk.protocol import Source
    from oscmix_desk_app import startup
    from oscmix_desk_app.__main__ import live
    from oscmix_desk_app.link import Connection, Link

    def connect(should_stop) -> Connection:
        # What connect_gui asks for: the meters too.
        return GuiControl(Path(endpoint), int(holder), expected_uid=os.getuid(),
                          sources=Source.DEVICE | Source.DERIVED | Source.METERS,
                          should_stop=should_stop)

    refusal = startup.display_refusal(os.environ)
    if refusal:
        print(refusal, file=sys.stderr)
        return 1
    live(Link(connect, retry=0.1), startup.window_size(size))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
