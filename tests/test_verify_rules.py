"""What a read-back makes of the reports: whose value it is, what is missing, what still blocks.

test_verify_order.py and test_repair_guards.py prove the windows and the writes after them. These
hold the judgement in between, before a device that says exactly the given reports.
"""

import logging

import pytest
from backend_doubles import RecordingBackend

from oscmix_desk import verify
from oscmix_desk.backend import OSCMIX
from oscmix_desk.devices import UCX2
from oscmix_desk.model import ChannelSetting, Config, Route
from oscmix_desk.registers import PIN, REMEMBER

LOAD = "/hardware/dspload"


@pytest.fixture(autouse=True)
def short_windows(monkeypatch):
    monkeypatch.setattr(RecordingBackend, "traits", OSCMIX)
    monkeypatch.setattr(verify, "VERIFY_TIMEOUT", .002)
    monkeypatch.setattr(verify, "VERIFY_SETTLE", 0.)


def counted(caplog, word):
    """The number the journal's summary gives for ``word``."""
    (line,) = [record.getMessage() for record in caplog.records
               if "backend-unreportable" in record.getMessage()]
    return int(line.split(" " + word)[0].rsplit(" ", 1)[-1].lstrip("("))


def warnings(caplog):
    """Without the one about the playback stream, which hangs on the machine the test runs on."""
    return [record.getMessage() for record in caplog.records if record.levelname == "WARNING"
            and "stream is observable" not in record.getMessage()]


def test_a_link_still_to_be_made_gives_the_partner_s_gain_to_autoset(caplog):
    """The device reports two single inputs, AutoSet on the first. The desk links them, so the
    second one's gain is AutoSet's as well and its difference is nothing to repair."""
    config = Config(channels=(ChannelSetting("input", 2, "gain", 9.0),),
                    routes=(Route("in", input=(1, 2), output=(1, 2)),))
    flags = {"/input/1/autoset": 1, "/input/2/autoset": 0, "/input/1/stereo": 0}
    result = verify.VerifyResult(
        confirmed=["/output/1/stereo", "/mix/1/input/1"],
        mismatched=["/input/1/stereo", "/input/2/gain"], unobserved=[],
        latest={path: ("i", (value,)) for path, value in flags.items()})
    with caplog.at_level(logging.INFO):
        assert verify._report(result, config, UCX2, 1) == ["/input/1/stereo"]
    assert counted(caplog, "kept by REMEMBER") == 1
    assert counted(caplog, "differing PIN") == 1


def test_a_write_only_register_is_unreportable_and_not_missing(caplog):
    result = verify.VerifyResult(confirmed=[], mismatched=[], unobserved=["/playback/1/mute"])
    with caplog.at_level(logging.INFO):
        assert verify._report(result, Config(), UCX2, 1) == []
    assert counted(caplog, "backend-unreportable") == 1
    assert counted(caplog, "not observed") == 0


@pytest.mark.parametrize(("policy", "lost"), [(PIN, ["/output/5/stereo"]), (REMEMBER, [])])
def test_the_desk_s_own_policy_says_whether_a_lost_register_is_sent_again(policy, lost):
    result = verify.VerifyResult(confirmed=[], mismatched=[], unobserved=["/output/5/stereo"])
    assert verify._unconfirmed(result, UCX2, {("output", "stereo"): policy}) == lost


def answering(config, **changed):
    """A device that reports the desk's values, but for ``changed`` (None: says nothing)."""
    state = {path: (tags, args) for path, (tags, args) in verify.expected_registers(config).items()
             if not path.startswith("/playback/") and "/playback/" not in path}
    for name, value in changed.items():
        path = "/" + name.replace("_", "/")
        if value is None:
            del state[path]
        else:
            state[path] = ("f" if isinstance(value, float) else "i", (value,))
    return RecordingBackend(lambda _sent: [(path, *report) for path, report in state.items()])


PLAIN = Config(routes=(Route("main", playback=(1, 2), output=(1, 2)),))
#: A pinned fader the device does not take: every read shows it wrong.
STUBBORN = Config(channels=(ChannelSetting("output", 5, "volume", -6.0),), routes=PLAIN.routes,
                  policies={("output", "volume"): PIN})


def test_a_start_that_verifies_warns_of_nothing(caplog):
    """The playback link is never reported by a device, and that is no news."""
    with caplog.at_level(logging.INFO):
        assert verify.verify_and_repair(PLAIN, answering(PLAIN)) is True
    assert warnings(caplog) == []


@pytest.mark.parametrize("operation", ["start", "reconcile"])
def test_an_overloaded_dsp_is_said_once_from_the_device_s_own_report(operation, caplog):
    """Told at the first read; the read after a repair does not say it again."""
    backend = answering(STUBBORN, hardware_dspload=110, output_5_volume=-20.0)
    if operation == "start":
        assert verify.verify_and_repair(STUBBORN, backend) is False
        assert backend.dumps == 2
    else:
        assert verify.reconcile_now(STUBBORN, "SIGHUP", backend) is True
        assert backend.dumps == 1
    assert len([line for line in warnings(caplog) if "110" in line]) == 1


def test_the_last_attempt_ends_a_repair_that_does_not_help():
    backend = answering(STUBBORN, output_5_volume=-20.0)
    assert verify.verify_and_repair(STUBBORN, backend) is False
    assert backend.dumps == 2, "one repair, one look at it"


#: Playback 1/2 keeps its mute as the device has it, and nobody can read that one back.
MUTED = Config(
    channels=tuple(ChannelSetting("playback", ch, "mute", 1) for ch in (1, 2)),
    routes=(Route("in", input=(5, 6), output=(3, 4)), Route("main", playback=(1, 2),
                                                          output=(1, 2))),
    policies={("output", "stereo"): REMEMBER})


def test_a_kept_mute_blocks_no_route_whose_output_link_is_confirmed():
    """The input route's level drifted. Its output's link is as declared, so it was written."""
    config = Config(channels=MUTED.channels, routes=MUTED.routes)
    backend = answering(config)
    reports = {path: (tags, args) for path, tags, args in backend._reports(())}
    reports["/mix/3/input/5"] = ("fi", (-20.0, 0))
    drifted = RecordingBackend(lambda _sent: [(p, *r) for p, r in reports.items()])
    assert verify.reconcile_now(config, "SIGHUP", drifted) is True
    assert "/mix/3/input/5" in [path for path, _tags, _args in drifted.sent]


def test_what_the_desk_leaves_to_the_device_is_no_unresolved_state():
    """Both output links differ and are the device's by the desk's own word; the mix beneath one
    of them is confirmed. A kept mute then holds nothing back that is the desk's."""
    backend = answering(MUTED, output_1_stereo=0, output_3_stereo=0)
    assert verify.reconcile_now(MUTED, "SIGHUP", backend) is True
    assert backend.sent == []


@pytest.mark.parametrize(("autoset", "named"), [(0, False), (1, True)])
def test_a_reconcile_names_the_gain_it_leaves_only_where_autoset_has_it(autoset, named, caplog):
    config = Config(channels=(ChannelSetting("input", 1, "gain", 6.0),))
    reports = [("/input/1/gain", "f", (6.0,)), ("/input/1/autoset", "i", (autoset,)),
               ("/input/2/autoset", "i", (0,)), ("/input/1/stereo", "i", (0,))]
    with caplog.at_level(logging.INFO):
        assert verify.reconcile_now(config, "SIGHUP", RecordingBackend(lambda _s: reports)) is True
    (line,) = [record.getMessage() for record in caplog.records
               if "re-applying" in record.getMessage()]
    assert ("/input/1/gain" in line) is named
