"""Change the installed version while the app is away, and bring it back.

A program of its own, started by the app's key "Update now" outside of
the app's process: the packages change only while neither the app nor the
service runs. It asks the system for the rights (pkexec, which shows the
password dialog), waits until everything is fetched and checked, ends the
app and stops the service, has the packages changed, and starts both
again. What came of it is noted for the app that starts then.

Until the app ends, it is told by lines on the standard output: ``ready``,
or the reason why nothing happens. Nothing here may be loaded late: the
files this runs from are replaced on the way.
"""

import argparse
import json
import os
import select
import signal
import subprocess
import sys
from pathlib import Path
from typing import IO

#: What runs as root, and the app this starts again.
HELPER = "/usr/lib/oscmix-desk/app-update"
APP = "/usr/bin/oscmix-desk-app"
SERVICE = "oscmix.service"
#: How long the app may take to end, in seconds: it takes back a solo first.
PATIENCE = 30.0
#: The end of pkexec when nobody gave the password, and when nobody may.
DISMISSED, REFUSED = 126, 127
#: The version of the note's format, and what the package tool said, beside it.
VERSION = 1
LOG = "update.log"

CANCELLED = "Nothing was changed: the password was not given."
FORBIDDEN = "Nothing was changed: the system does not let you install packages."
STUCK = "Nothing was changed: the app did not end in time."
HELD = "oscmix.service did not stop"


def say(line: str) -> None:
    """Tell the app, while there is one."""
    try:
        print(line, flush=True)
    except OSError:
        # The app has gone and nobody reads any more.
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115 -- open as long as this runs


def systemctl(*words: str) -> tuple[bool, str]:
    """Ask the user's service manager; whether it did, and what it said."""
    try:
        done = subprocess.run(["systemctl", "--user", *words], check=False,
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    return done.returncode == 0, done.stdout.strip()


def ended(app: int) -> bool:
    """End the app as a desktop would, and wait until it is gone. The app is
    named by a handle on its process: a number could be another's by now."""
    try:
        signal.pidfd_send_signal(app, signal.SIGTERM)
    except ProcessLookupError:
        return True
    return bool(select.select([app], [], [], PATIENCE)[0])


def note(path: Path, release: str, words: str) -> None:
    """What the app says when it is there again: why the release was not
    installed, no words where it was."""
    beside = path.with_suffix(".new")
    try:
        beside.write_text(json.dumps({"version": VERSION, "release": release,
                                      "installed": not words, "words": words}) + "\n")
        os.replace(beside, path)
    except OSError:
        # The app comes back without a word of it; the log has them.
        pass


def reason(log: Path) -> str:
    """Why the change ended early: what the packages' guard said of it, or
    else the helper's last word."""
    said = log.read_text(errors="replace")
    for who in ("oscmix-desk package: ", "oscmix-desk update: "):
        words = [line.partition(who)[2].strip() for line in said.splitlines() if who in line]
        if words:
            return words[-1]
    return "the helper ended without a word"


def empty(folder: Path) -> None:
    """Take away the packages the app fetched, and no other file."""
    for file in (*folder.glob("SHA256SUMS-arch*"), *folder.glob("oscmix-desk*.pkg.tar.zst")):
        file.unlink(missing_ok=True)


def tidy(folder: Path) -> None:
    empty(folder)
    try:
        folder.rmdir()
    except OSError:
        pass


def show(words: str) -> None:
    """Say it on the desktop while the app is away, where that can be."""
    try:
        subprocess.run(["notify-send", "--app-name=oscmix-desk", "--icon=oscmix", "oscmix-desk",
                        words], check=False, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


def ready(helper: "subprocess.Popen[str]", kept: IO[str]) -> bool:
    """Keep what the helper says until it has everything it needs; False
    where it ends before."""
    assert helper.stdout is not None  # noqa: S101 -- for the type checker: it is a pipe
    for line in helper.stdout:
        if line == "ready\n":
            return True
        kept.write(line)
        kept.flush()
    return False


def install(helper: "subprocess.Popen[str]", kept: IO[str], release: str) -> str:
    """The part without the app: stop the service, have the packages changed
    and start the service again. Why nothing was installed, or nothing."""
    assert helper.stdin is not None  # noqa: S101 -- for the type checker: it is a pipe
    active = systemctl("is-active", SERVICE)[1] in ("active", "activating", "reloading")
    try:
        if active and not systemctl("stop", SERVICE)[0]:
            return HELD
        show("Version %s is being installed. The app opens again when it is done." % release)
        helper.stdin.write("go\n")
        helper.stdin.close()
        # A second "ready" never comes: this reads on until the helper ends.
        ready(helper, kept)
        return "" if helper.wait() == 0 else reason(Path(kept.name))
    except OSError as failed:
        return str(failed)
    finally:
        systemctl("daemon-reload")
        if active:
            systemctl("start", "--no-block", SERVICE)


def change(options: argparse.Namespace, log: Path) -> bool:
    """The whole way. True where the app was ended, so that it has to be
    started again and reads what came of it."""
    app = os.pidfd_open(options.app)
    command = ["pkexec", HELPER, options.release]
    if options.folder is not None:
        command += ["--folder", str(options.folder)]
    with (open(log, "w") as kept,
          subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True) as helper):
        if not ready(helper, kept):
            code = helper.wait()
            say({DISMISSED: CANCELLED, REFUSED: FORBIDDEN}.get(
                code, "Nothing was changed: %s." % reason(log)))
            return False
        say("ready")
        if not ended(app):
            say(STUCK)
            return False
        words = install(helper, kept, options.release)
    note(options.note, options.release, words)
    return True


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Update oscmix-desk for its desktop app.")
    parser.add_argument("release")
    parser.add_argument("--app", type=int, required=True, help="the app's process")
    parser.add_argument("--note", type=Path, required=True, help="where the outcome is kept")
    parser.add_argument("--folder", type=Path, help="the packages, where they are files")
    options = parser.parse_args(arguments)
    os.chdir("/")
    options.note.parent.mkdir(parents=True, exist_ok=True)
    away = change(options, options.note.with_name(LOG))
    if options.folder is not None:
        tidy(options.folder)
    if away:
        # The app that read these words has gone.
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
        os.execv(APP, [APP])  # noqa: S606 -- the app takes this process's place
    return 0


if __name__ == "__main__":
    sys.exit(main())
