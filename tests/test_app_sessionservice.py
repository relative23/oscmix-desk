"""The session and a stopped service: the bar offers to start it only
while the line says the app may, and a start says what it did."""

import pytest
from app_session import Scene

from oscmix_desk_app import panels
from oscmix_desk_app.link import Event

WORDS = "Fireface UCX II found, but oscmix.service is not running"


@pytest.fixture
def scene():
    return Scene()


def test_the_bar_offers_the_start_only_while_the_line_says_the_app_may(scene):
    assert scene.board.startable is False
    scene.line.events.append(Event("absent", WORDS, (1,)))
    scene.session.tick()
    assert scene.board.interface == "No interface: " + WORDS
    assert panels.status_view(scene.board)["startable"] is True
    scene.line.events.append(Event("absent", WORDS))
    scene.session.tick()
    assert panels.status_view(scene.board)["startable"] is False
    # Once the line stands there is nothing to start.
    scene.line.events.append(Event("absent", WORDS, (1,)))
    scene.connect()
    assert scene.board.startable is False


def test_a_start_is_asked_of_the_line_and_said(scene):
    scene.session.start_service()
    assert scene.line.started == 0
    scene.line.events.append(Event("absent", WORDS, (1,)))
    scene.session.tick()
    scene.session.start_service()
    assert scene.line.started == 1
    assert scene.board.message == "Starting oscmix.service"
    scene.line.starts = False
    scene.session.start_service()
    assert scene.line.started == 2
    assert scene.board.message == "oscmix.service did not start: see its journal"
