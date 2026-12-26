"""The board's part for a newer release: the notice, the window's words, and
the two switches, the app's own and routing.conf's. No window is involved
and GitHub is not asked."""

import json
from pathlib import Path

import pytest
from support import short_directory, signed

from oscmix_desk.marker import remember_active_profile
from oscmix_desk_app import updatekeys, updates
from oscmix_desk_app.commands import Commands
from oscmix_desk_app.demo import demo_board
from oscmix_desk_app.deskops import ServiceDesks
from oscmix_desk_app.panels import status_view
from oscmix_desk_app.preferences import Preferences
from oscmix_desk_app.updates import Look, Lookout, ask
from oscmix_desk_app.windowviews import preferences_window

#: Where the app's files lie in a checkout.
HERE = Path("/home/me/oscmix-desk/src/oscmix_desk_app")
NOON = 1_800_000_000.0
SENTENCE = "This is version 0.12.1. GitHub was asked on "


def board(text="", latest=None):
    """The example desk with a routing.conf of this text, None for no file,
    and a lookout that knows this release."""
    folder = short_directory()
    path = None if text is None else folder / "routing.conf"
    if path is not None:
        path.write_text(text)
    app = demo_board()
    app.desks = ServiceDesks(lambda: path)
    app.lookout = Lookout("0.12.1", folder / "updates.json", app.updates_wanted,
                          signed(ask, (0, 13, 0)), lambda: NOON)
    if latest is not None:
        app.lookout.look = Look(NOON, latest)
    return app


@pytest.mark.parametrize(("text", "switch", "wanted", "held"), [
    ("", True, True, ""), ("", False, False, ""), (None, True, True, ""),
    ("[app]\nupdates = on\n", True, True, ""), ("[app]\nupdates = on\n", False, False, ""),
    ("[app]\nupdates = off\n", True, False, "routing.conf switches this off"),
    ("[app]\nupdates = off\n[route:x]\n", True, False, "routing.conf cannot be read")])
def test_the_app_looks_by_itself_only_while_neither_side_says_no(text, switch, wanted, held):
    app = board(text)
    if not switch:
        app.switch_option("updates")
    assert app.updates_wanted() is wanted
    for latest in (None, Look(NOON, (0, 13, 0))):
        app.lookout.look = latest
        view = app.updates_view(HERE)
        assert view["on"] is wanted
        assert view["held"].startswith(held)
        assert bool(view["held"]) is bool(held)
        shown = preferences_window(app)
        assert (shown["updates_on"], shown["updates_held"]) == (wanted, view["held"])


def test_a_profile_in_effect_does_not_hide_what_routing_conf_says(monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(short_directory()))
    app = board("[app]\nupdates = off\n")
    folder = app.desks._find().parent
    (folder / "profiles").mkdir()
    (folder / "profiles" / "late.conf").write_text("[output:3]\nvolume = -30.0\n")
    remember_active_profile("late", folder / "routing.conf")
    assert app.desks.current().name == "late"
    assert app.updates_wanted() is False


def test_the_app_s_switch_is_kept_between_two_runs():
    path = short_directory() / "preferences.json"
    first = board()
    kept = Preferences(path)
    kept.apply_view(first)
    first.switch_option("updates")
    kept.keep(first)
    assert json.loads(path.read_text())["view"]["check_for_updates"] is False
    second = board()
    assert second.check_for_updates is True
    Preferences(path).apply_view(second)
    assert second.check_for_updates is False


def test_a_newer_release_is_named_in_the_bar_and_the_window_says_how_it_gets_here():
    app = board(latest=(0, 13, 0))
    assert status_view(app)["update"] == "Version 0.13.0 is available"
    view = app.updates_view(HERE)
    assert (view["newer"], view["headline"]) == (True, "Version 0.13.0 is available")
    assert view["detail"].startswith(SENTENCE)
    assert [(link["label"], link["address"]) for link in view["links"]] == [
        ("What is new", "https://github.com/relative23/oscmix-desk/releases/tag/v0.13.0"),
        ("Before you update",
         "https://github.com/relative23/oscmix-desk/blob/v0.13.0/docs/UPGRADING.md")]
    assert view["links"][0]["text"] == "github.com/relative23/oscmix-desk/releases/tag/v0.13.0"
    assert "check out v0.13.0" in view["how"]
    assert view["commands"] == ""


def test_the_lines_for_a_terminal_stand_one_below_the_other(monkeypatch):
    lines = signed(updates.way, updates.Way("Do this.", ("a", "b")))
    monkeypatch.setattr(updatekeys, "way", lines)
    view = board(latest=(0, 13, 0)).updates_view(HERE)
    assert (view["how"], view["commands"]) == ("Do this.", "a\nb")


@pytest.mark.parametrize(("latest", "failed", "headline", "said"), [
    ((0, 12, 1), False, "You have the latest version", SENTENCE),
    ((0, 12, 1), True, "GitHub could not be asked", SENTENCE),
    (None, True, "GitHub could not be asked", "This is version 0.12.1."),
    (None, False, "Not checked yet", "This is version 0.12.1.")])
def test_without_a_newer_release_the_window_says_how_things_stand(latest, failed, headline, said):
    app = board(latest=latest)
    app.lookout.failed = failed
    view = app.updates_view(HERE)
    assert (view["newer"], view["headline"], view["links"]) == (False, headline, [])
    assert view["detail"].startswith(said)
    assert view["detail"] == view["detail"].strip()
    assert status_view(app)["update"] == ""


def test_the_key_asks_whatever_the_switches_say():
    app = board("[app]\nupdates = off\n")
    app.ask_updates()
    assert app.lookout.asking is True
    assert app.updates_view(HERE)["asking"] is True


def test_the_example_desk_asks_nothing():
    app = demo_board()
    app.ask_updates()
    view = app.updates_view(HERE)
    assert (view["headline"], view["on"], view["asking"], bool(view["held"])) == (
        "This is the example desk", False, False, True)
    assert status_view(app)["update"] == ""


def test_the_help_menu_checks_at_once_and_shows_the_window():
    app = board("[app]\nupdates = off\n")
    commands = Commands(app)
    [line] = [item for item in commands.menus()[-1]["items"]
              if item["label"] == "Check for updates\u2026"]
    commands.run(line["command"], line["argument"])
    assert app.windows == ["updates"]
    assert app.lookout.asking is True


def test_copying_is_said():
    app = board(latest=(0, 13, 0))
    app.copied_updates()
    assert status_view(app)["message"].startswith("The commands are copied")
