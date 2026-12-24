"""What the write sweep's artifact does not hold: measured in a run of its own, or not yet.

What no hardware run has shown is named by path, so that a new option cannot join it unseen:
the names, which the device never reports, the record marks of every channel but the two
inputs the recorder's own measurement marked (2026-12-23), and every play track (2026-12-24).
"""

import json

from loopback_evidence import loopback_paths
from support import repo_file

UNMEASURED = {"/%s/%d/%s" % (family, channel, option)
              for family in ("input", "output") for channel in range(1, 21)
              for option in ("name", "record", "playchan")}
UNMEASURED -= {"/input/19/record", "/input/20/record"}


def measured_elsewhere():
    """The loopback flags, each shown through its own capture channel, and the inputs the
    recorder's trial marked and read back."""
    trial = json.loads(repo_file("tests", "data", "durec-commands-ucx2.json").read_text())
    return set(loopback_paths()) | set(trial["marked_for_recording"]["paths"])
