"""The desktop app's start of a stopped service: which service it may start,
and how it starts it.

The start goes through ``process._systemctl``, the place the autouse
fixture of conftest.py stubs, so no test reaches the machine's user manager.
"""

import pytest
from support import signed

from oscmix_desk import diagnostics, process
from oscmix_desk_app import link


def test_a_start_resets_a_failed_unit_and_does_not_wait_for_it(monkeypatch):
    asked = []

    def systemctl(*verb):
        asked.append(verb)
        return 0

    monkeypatch.setattr(process, "_systemctl", systemctl)
    assert process.start_service() is True
    assert asked == [("reset-failed", "oscmix.service"),
                     ("start", "--no-block", "oscmix.service")]


def test_a_start_systemd_did_not_take_is_said(monkeypatch):
    def systemctl(*verb):
        return 0 if verb[0] == "reset-failed" else 5

    monkeypatch.setattr(process, "_systemctl", systemctl)
    assert process.start_service() is False


@pytest.mark.parametrize(("report", "problem", "startable"), [
    ({"state": "observed", "LoadState": "loaded"}, None, True),
    ({"state": "observed", "LoadState": "loaded"}, "service is not enabled", False),
    # A supervisor of OpenRC or runit starts its desk again by itself.
    ({"manager": "openrc", "ActiveState": "active"}, None, False),
    ({"manager": "runit", "ActiveState": "active"}, None, False),
])
def test_the_app_may_start_only_what_the_check_allows_under_systemd(
        monkeypatch, tmp_path, report, problem, startable):
    asked = []
    monkeypatch.setattr(link, "service_status", signed(diagnostics.service_status, report))

    def check(config_path, service):
        asked.append((config_path, service))
        return problem

    monkeypatch.setattr(link, "service_start_problem", check)
    assert link.startable(tmp_path / "routing.conf") is startable
    if "manager" not in report:
        assert asked == [(tmp_path / "routing.conf", report)]
