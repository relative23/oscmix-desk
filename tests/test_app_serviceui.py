"""The status bar's key that starts a stopped service, in the app's window
without a display.

The interface is there and its service enabled and stopped (``app_live.py``
stands in for the user manager); a press starts it, and the backend that
comes is a scripted peer.
"""

import os

import pytest
from app_window import AVAILABLE, REASON, live
from control_peer import wait_for
from support import short_directory
from test_app_liveui import SAYS, Desk, reads

pytestmark = pytest.mark.skipif(not AVAILABLE, reason=REASON)

STOPPED = "No interface: Fireface UCX II found, but oscmix.service is not running"


def test_the_bar_starts_a_stopped_service_and_the_app_finds_its_backend():
    directory = short_directory()
    path, started = directory / "control", directory / "started"
    with live(path, os.getpid(), environment={"OSCMIX_TEST_SERVICE": str(started)}) as window:
        assert reads(window, "Interface", STOPPED)
        key = window.named("Start oscmix.service")
        assert started.exists() is False
        window.click(key)
        wait_for(started.exists)
        assert window.named("Status message").value == "Starting oscmix.service"
        backend = Desk(path)
        try:
            assert reads(window, "Interface", "Fireface UCX II · 48 kHz")
            # With the line standing there is nothing left to start.
            assert window.has("Start oscmix.service") is False
            assert backend.written() == []
        finally:
            backend.close()


def test_without_a_service_to_start_the_bar_offers_none():
    path = short_directory() / "control"
    with live(path, os.getpid()) as window:
        wait_for(lambda: window.named("Interface").value.startswith("No interface: "),
                 timeout=SAYS)
        assert window.has("Start oscmix.service") is False
