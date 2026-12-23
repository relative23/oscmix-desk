"""What a later operation may write: the rules of the plan, each by one small desk.

test_playback_mute.py and test_autoset_ownership.py prove the whole operations before a
scripted device. Here every rule stands alone, with the desk that tells it from its neighbour.
"""

import pytest

from oscmix_desk import reconcile
from oscmix_desk.autogain import retained_gains
from oscmix_desk.model import ChannelSetting, Config, Route
from oscmix_desk.reconcile import ApplyIntent, Write, WriteReason
from oscmix_desk.registers import PIN

PINNED = {("playback", "mute"): PIN}


def mutes(left, value):
    return tuple(ChannelSetting("playback", channel, "mute", value)
                 for channel in (left, left + 1))


def paths(writes):
    return [write.path for write in writes]


def flags(**given):
    """Reports of input flags: ``autoset_1=0`` is /input/1/autoset 0."""
    return {"/input/%s/%s" % tuple(reversed(name.split("_"))): ("i", (value,))
            for name, value in given.items()}


def test_an_unmute_is_framed_by_its_own_pair():
    """Pair 5/6: muted visibly, its whole matrix written, then released. A blind plan has read
    nothing, so it calls nothing unreadable either."""
    routes = tuple(Route("out%d" % out, playback=(5, 6), output=(out, out + 1), level=-65.0)
                   for out in range(1, 21, 2))
    config = Config(channels=mutes(5, 0), routes=routes, policies=PINNED)
    plan = reconcile.application_plan(config, ApplyIntent.INITIAL)
    assert plan.messages()[:2] == (("/playback/5/mute", "i", (1,)),
                                   ("/playback/6/mute", "i", (1,)))
    assert plan.messages()[-2:] == (("/playback/5/mute", "i", (0,)),
                                    ("/playback/6/mute", "i", (0,)))
    assert plan.unverifiable == ()


def test_an_unmute_needs_the_routes_of_either_channel_of_the_pair():
    """Two mono channels: leaving out one write of the right one alone refuses the unmute too."""
    routes = tuple(Route("%d to %d" % (source, out), playback=(source,), output=(out,),
                         level=-65.0) for source in (1, 2) for out in range(1, 21))
    config = Config(channels=mutes(1, 0), routes=routes, policies=PINNED)
    assert len(reconcile.application_plan(config, ApplyIntent.INITIAL).mix()) == 40
    with pytest.raises(ValueError, match="playback 1/2 unmute cannot bypass"):
        reconcile.application_plan(config, ApplyIntent.INITIAL, ("/mix/4/playback/2",))


#: Mute of playback 1/2 stays the device's; beside it a route of each of its channels and one
#: of another pair.
MUTED = Config(channels=mutes(1, 1), routes=(
    Route("left", playback=(1,), output=(1,)),
    Route("right", playback=(2,), output=(5,)),
    Route("other", playback=(3, 4), output=(3, 4))))


def test_a_kept_mute_protects_what_plays_its_pair_and_no_other_route():
    protected = reconcile.protected_entries(
        MUTED, ("/playback/1/mute",), ("/output/1/stereo", "/output/3/stereo"))
    assert protected == ("/mix/1/playback/1", "/mix/5/playback/2", "/output/5/stereo",
                         "/playback/1/mute", "/playback/1/stereo", "/playback/2/mute",
                         "/playback/2/stereo")


def test_a_route_beside_a_kept_mute_waits_for_its_output_link():
    """Unconfirmed, the output's link could touch the unknown columns; confirmed, the route is
    written like any other."""
    assert paths(reconcile.application_plan(MUTED, ApplyIntent.RECONCILE).mix()) == []
    links = ("/output/3/stereo",)
    plan = reconcile.application_plan(MUTED, ApplyIntent.RECONCILE, confirmed=links)
    assert paths(plan.mix()) == ["/mix/3/playback/3"]
    assert reconcile.retention_problem(MUTED, plan.mix(), ("/playback/1/mute",), links) is None


def test_a_matrix_repair_repeats_no_confirmed_link_and_names_what_it_kept():
    routes = tuple(Route("out%d" % out, playback=(1, 2), output=(out, out + 1), level=-65.0)
                   for out in range(1, 21, 2))
    config = Config(channels=(*mutes(1, 0), ChannelSetting("input", 1, "gain", 6.0)),
                    routes=routes, policies=PINNED)
    links = tuple(entry.path for entry in reconcile.desired(config)
                  if entry.phase is reconcile.Phase.LINK)
    repeated = reconcile.matrix_repair_plan(config, links[1:], observed=flags(autoset_1=1))
    assert paths(repeated.links()) == [links[0]], "the one link nobody confirmed"
    assert "/input/1/gain" in repeated.retained, "AutoSet is on: the gain is the device's"
    off = flags(autoset_1=0, autoset_2=0, stereo_1=0)
    assert "/input/1/gain" not in reconcile.matrix_repair_plan(
        config, links, observed=off).retained


@pytest.mark.parametrize(("source", "confirmed", "written"), [
    ((1, 2), (), []), ((1,), (), ["/input/2/gain"]),
    ((1, 2), ("/input/1/stereo",), ["/input/2/gain"])])
def test_a_planned_link_gives_the_partner_s_gain_to_autoset(source, confirmed, written):
    """AutoSet runs on input 1. Only a link this plan is going to write puts input 2 under it:
    not a declared split, nor a link already as declared, where the device's word counts."""
    config = Config(channels=(ChannelSetting("input", 1, "autoset", 1),
                              ChannelSetting("input", 2, "gain", 9.0)),
                    routes=(Route("in", input=source, output=(1, 2)),))
    plan = reconcile.application_plan(config, ApplyIntent.RECONCILE, confirmed=confirmed,
                                      observed=flags(autoset_1=1, autoset_2=0, stereo_1=0))
    assert [path for path in paths(plan.writes) if path.endswith("/gain")] == written


def test_an_unreported_link_is_not_taken_for_mono():
    """The desk says split and an earlier read agreed; the read this operation rests on did not
    report the link. A gain could then reach the partner the device keeps."""
    config = Config(channels=(ChannelSetting("input", 1, "gain", 6.0),
                              ChannelSetting("input", 1, "stereo", 0)), policies=PINNED)
    gain = (Write("/input/1/gain", "f", (6.0,), reconcile.Phase.CHANNEL, WriteReason.MISMATCHED),)
    kept, confirmed = ("/input/2/gain",), ("/input/1/stereo",)
    assert reconcile.retention_problem(config, gain, kept, confirmed, observed={}) == (
        "write /input/1/gain could change retained stereo partner /input/2/gain")
    assert reconcile.retention_problem(config, gain, kept, confirmed,
                                       observed=flags(stereo_1=0)) is None


@pytest.mark.parametrize(("routes", "kept"), [
    ((), []),
    ((Route("mix", playback=(1, 2), output=(1, 2)), Route("in", input=(3, 4), output=(5, 6))),
     ["/input/3/gain", "/input/4/gain"]),
])
def test_a_routed_input_pair_is_watched_for_autoset_wherever_its_route_stands(routes, kept):
    assert sorted(retained_gains(Config(routes=routes))) == kept
