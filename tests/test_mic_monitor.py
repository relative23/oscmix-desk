"""One independent hardware input, one stereo destination."""

import pytest
from support import routing_conf

from oscmix_desk import dump, reconcile, verify
from oscmix_desk.config import load_config
from oscmix_desk.devices import UCX2
from oscmix_desk.errors import ConfigError
from oscmix_desk.model import Config, Route


def test_headphone_mix_and_speaker_mute_do_not_split_output_pairs(tmp_path):
    desk = load_config(routing_conf(tmp_path, """[route:speakers]
playback = 1/2
output = 1/2
[route:quiet]
input = 1
output = 1/2
level = -65
[route:phones]
input = 1
output = 7/8
level = -12
"""))
    assert verify.expected_registers(desk) == {
        "/playback/1/stereo": ("i", (1,)), "/input/1/stereo": ("i", (0,)),
        "/output/1/stereo": ("i", (1,)), "/output/7/stereo": ("i", (1,)),
        "/mix/1/playback/1": ("fi", (0., 0)), "/mix/1/input/1": ("fi", (-65., 0)),
        "/mix/7/input/1": ("fi", (-12., 0)),
    }


@pytest.mark.parametrize(("ch", "pan"), [(1, 0), (2, 0), (1, -35), (2, 100)])
def test_capture_and_restore_each_mono_mic_without_folding_the_second(tmp_path, ch, pan):
    seen = {"/input/1/stereo": (0,), "/input/2/stereo": (0,),
            "/output/7/stereo": (1,), "/output/8/stereo": (1,),
            f"/mix/7/input/{ch}": (-12., pan)}
    routes = dump.routes_from_observed(seen, UCX2)
    assert len(routes) == 1
    text = dump.render_config(Config(routes=routes), UCX2)
    desk = load_config(routing_conf(tmp_path, text))
    route, = desk.routes
    assert route.input == (ch,)
    assert route.output == (7, 8)
    assert reconcile.link_messages(route) == [
        ("/input/1/stereo", "i", (0,)), ("/output/7/stereo", "i", (1,))]
    assert reconcile.mix_messages(route) == [(f"/mix/7/input/{ch}", "fi", (-12., pan))]


@pytest.mark.parametrize(("route", "reason"), [
    ("input = 1\noutput = 7/8\nstereo = false", "linked odd/even"),
    ("input = 1\noutput = 6/7", "linked odd/even"),
    ("input = 1\noutput = 7/10", "linked odd/even"),
    ("input = 1\noutput = 7/8\n[route:other]\ninput = 1/2\noutput = 1/2", "disagree"),
])
def test_monitoring_does_not_relax_other_topologies(tmp_path, route, reason):
    with pytest.raises(ConfigError, match=reason):
        load_config(routing_conf(tmp_path, "[route:test]\n" + route + "\n"))


def test_split_mono_to_stereo_is_invalid_for_programmatic_desks_too():
    with pytest.raises(ValueError, match="linked"):
        Route(name="unsafe", input=(1,), output=(7, 8), stereo=False)
