"""PipeWire named-sink generation (--pipewire-sinks)."""

import json
import shutil
import subprocess

import pytest

from oscmix_desk import cli, pipewire
from oscmix_desk.model import Config, Route


def _sink_info(device_name, target=None, dump_text=None):
    """The two steps `--pipewire-sinks` takes, as one: read, then search."""
    objects = pipewire.pw_dump_objects(dump_text)
    return None if objects is None else pipewire.find_sink(objects,
                                                          device_name, target)


def make_config(session_mod, routes):
    return session_mod.Config(routes=tuple(routes))


def test_position_fallback_mapping(session_mod):
    assert pipewire.pipewire_positions((1, 2)) == ["FL", "FR"]
    assert pipewire.pipewire_positions((5, 6)) == ["FC", "LFE"]
    assert pipewire.pipewire_positions((7, 8)) == ["SL", "SR"]


def test_position_fallback_rejects_channels_above_eight(session_mod):
    with pytest.raises(session_mod.ConfigError):
        pipewire.pipewire_positions((9, 10))


def test_positions_follow_the_sink_layout_when_known(session_mod):
    # Pro-audio/Direct profile: 20 channels labeled AUX0..AUX19.
    aux = ["AUX%d" % i for i in range(20)]
    assert pipewire.pipewire_positions((5, 6), aux) == ["AUX4", "AUX5"]
    assert pipewire.pipewire_positions((19, 20), aux) == ["AUX18", "AUX19"]
    with pytest.raises(session_mod.ConfigError):
        pipewire.pipewire_positions((21,), aux)


def test_parse_positions_from_spa_json_string(pipewire_mod):
    assert pipewire_mod._parse_positions("[ AUX0, AUX1 ]") == ["AUX0", "AUX1"]
    assert pipewire_mod._parse_positions(["FL", "FR"]) == ["FL", "FR"]
    assert pipewire_mod._parse_positions("") is None
    assert pipewire_mod._parse_positions(None) is None


def test_generated_conf_contains_sink_per_pair_route(session_mod):
    routes = [
        session_mod.Route(name="sub", playback=(3,), output=(7,)),  # mono: skipped
        session_mod.Route(name="monitors", playback=(5, 6), output=(5, 6)),
    ]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="alsa_output.fireface"
    )
    assert conf.count("libpipewire-module-loopback") == 1
    assert 'node.description = "monitors"' in conf
    assert 'node.name = "oscmix.monitors"' in conf
    assert "audio.position = [ FC LFE ]" in conf
    assert 'target.object = "alsa_output.fireface"' in conf
    assert "media.class = Audio/Sink" in conf


def test_node_names_are_sanitized(session_mod):
    routes = [session_mod.Route(name="krk monitors!", playback=(5, 6),
                                output=(5, 6))]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="t"
    )
    assert 'node.name = "oscmix.krk_monitors_"' in conf
    assert 'node.description = "krk monitors!"' in conf


def test_non_identity_route_gets_a_note(session_mod):
    routes = [session_mod.Route(name="krk", playback=(1, 2), output=(5, 6))]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="t"
    )
    assert "playback = 5/6" in conf
    assert "output = 5/6" in conf
    assert "NOTE" in conf


def test_identity_route_needs_no_note(session_mod):
    routes = [session_mod.Route(name="krk", playback=(5, 6), output=(5, 6))]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="t"
    )
    assert "NOTE" not in conf


def test_missing_target_produces_fixme_placeholder(session_mod):
    routes = [session_mod.Route(name="m", playback=(1, 2), output=(1, 2))]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target=None
    )
    assert "FIXME" in conf


def test_no_pair_routes_is_a_config_error(session_mod):
    with pytest.raises(session_mod.ConfigError):
        session_mod.generate_pipewire_conf(make_config(session_mod, []), "t")


PW_DUMP = json.dumps([
    {"info": {"props": {"media.class": "Audio/Source",
                        "node.name": "mic"}}},
    {"info": {"props": {"media.class": "Audio/Sink",
                        "node.name": "alsa_output.pci-hdmi",
                        "node.description": "HDMI Audio",
                        "audio.position": "[ FL, FR ]"}}},
    {"info": {"props": {
        "media.class": "Audio/Sink",
        "node.name": "alsa_output.usb-RME_Fireface_UCX_II-00.Direct__sink",
        "node.description": "Fireface UCX II Direct",
        "audio.position": "[ AUX0, AUX1, AUX2, AUX3 ]"}}},
    {"id": 99},  # object without info/props
])


def test_sink_info_finds_fireface_with_positions(session_mod):
    info = _sink_info("Fireface UCX II", dump_text=PW_DUMP)
    assert info == (
        "alsa_output.usb-RME_Fireface_UCX_II-00.Direct__sink",
        ["AUX0", "AUX1", "AUX2", "AUX3"],
    )


def test_sink_info_looks_up_explicit_target(session_mod):
    info = _sink_info("whatever", target="alsa_output.pci-hdmi",
                                    dump_text=PW_DUMP)
    assert info == ("alsa_output.pci-hdmi", ["FL", "FR"])


def test_sink_info_returns_none_without_match(session_mod):
    assert _sink_info(
        "Babyface", dump_text=json.dumps([])) is None
    assert _sink_info("X", dump_text="not json") is None
    # Not a list of objects is "could not be asked", not "no such sink":
    # the CLI words the two differently (0.6.10).
    for unreadable in ("", "not json", "{}", "null", "3"):
        assert pipewire.pw_dump_objects(unreadable) is None, unreadable
    assert pipewire.pw_dump_objects("[]") == []
    assert pipewire.pw_dump_objects('[1, {"id": 2}]') == [{"id": 2}]
    assert _sink_info("X", target="missing-node",
                                    dump_text=PW_DUMP) is None


def test_generate_uses_sink_layout_for_positions(session_mod):
    routes = [session_mod.Route(name="krk", playback=(5, 6), output=(5, 6))]
    aux = ["AUX%d" % i for i in range(20)]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="t", sink_positions=aux
    )
    assert "audio.position = [ AUX4 AUX5 ]" in conf


def test_routes_sharing_an_output_pair_produce_one_sink(session_mod):
    # Typical setup: a default-sink route (1/2 -> 5/6) plus the identity
    # route for the named sink (5/6 -> 5/6). One sink, first name wins,
    # and the identity route silences the NOTE.
    routes = [
        session_mod.Route(name="monitors", playback=(1, 2), output=(5, 6)),
        session_mod.Route(name="monitors-direct", playback=(5, 6),
                          output=(5, 6)),
    ]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="t"
    )
    assert conf.count("libpipewire-module-loopback") == 1
    assert 'node.description = "monitors"' in conf
    # The identity route exists, so no missing-identity warning...
    assert "identity route in routing.conf" not in conf
    # ...only the informational note about the folded duplicate route.
    assert "'monitors-direct' also targets outputs 5/6" in conf


def test_colliding_route_names_are_reported_not_silent(session_mod):
    # Two differently named routes onto the same output pair: one sink,
    # but the generated file must say which route was folded away.
    routes = [
        session_mod.Route(name="monitors", playback=(1, 2), output=(5, 6)),
        session_mod.Route(name="studio", playback=(5, 6), output=(5, 6)),
    ]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="t"
    )
    assert conf.count("libpipewire-module-loopback") == 1
    assert "'studio' also targets outputs 5/6" in conf
    assert "named after route 'monitors'" in conf


def test_a_quote_in_a_route_name_does_not_break_the_conf(session_mod):
    """routing.conf accepts the name; the conf quoted it raw (0.6.9)."""
    routes = [session_mod.Route(name='the "big" room', playback=(1, 2),
                                output=(1, 2))]
    conf = session_mod.generate_pipewire_conf(
        make_config(session_mod, routes), target="alsa_output.fireface")
    assert 'node.description = "the \\"big\\" room"' in conf
    assert 'node.name = "oscmix.the__big__room"' in conf


@pytest.mark.parametrize("target", [
    'alsa_output."studio"', r'alsa_output.\the-room', 'alsa_output.Ä\tB\nC',
])
def test_target_names_round_trip_through_the_generated_quoted_value(target):
    config = Config(routes=(Route(name='room', playback=(1, 2), output=(1, 2)),))
    text = pipewire.generate_pipewire_conf(config, target)
    line, = [line for line in text.splitlines() if 'target.object =' in line]
    assert json.loads(line.split('=', 1)[1]) == target


@pytest.mark.parametrize("target", [
    'alsa_output.fireface', 'alsa_output."studio"', r'alsa_output.\the-room',
    'alsa_output.Ä\tB\nC',
])
@pytest.mark.parametrize('identity_route', [False, True])
def test_pipewire_reads_the_complete_generated_sink_configuration(
    tmp_path, target, identity_route,
):
    # pw-config only parses files: no daemon, backend or audio device is used.
    parser = shutil.which('pw-config')
    if parser is None:
        pytest.skip('pw-config is unavailable; CI installs pipewire-bin for this check')
    routes = [
        Route(name='mono', playback=(3,), output=(7,)),
        Route(name='Main \\ "room"', playback=(1, 2), output=(5, 6)),
    ]
    if identity_route:
        routes.append(Route(name='direct', playback=(5, 6), output=(5, 6)))
    config = Config(routes=tuple(routes))
    path = tmp_path / 'generated.conf'
    path.write_text(pipewire.generate_pipewire_conf(
        config, target, ['AUX%d' % n for n in range(20)]))
    result = subprocess.run(
        [parser, '-n', str(path), '-r', '-N', 'merge', 'context.modules'],
        check=True, text=True, capture_output=True, timeout=10,
        env={'HOME': str(tmp_path), 'XDG_CONFIG_HOME': str(tmp_path / 'config'),
             'XDG_CONFIG_DIRS': str(tmp_path / 'system'),
             'PIPEWIRE_CONFIG_DIR': str(tmp_path),
             'PIPEWIRE_CONFIG_OVERRIDE_DIR': str(tmp_path / 'overrides')})
    assert json.loads(result.stdout) == [{
        'name': 'libpipewire-module-loopback',
        'args': {
            'node.description': 'Main \\ "room"',
            'capture.props': {'node.name': 'oscmix.Main____room_',
                              'media.class': 'Audio/Sink',
                              'audio.position': ['FL', 'FR']},
            'playback.props': {'node.name': 'oscmix.Main____room_.out',
                               'audio.position': ['AUX4', 'AUX5'],
                               'target.object': target,
                               'stream.dont-remix': True, 'node.passive': True},
        },
    }]


def test_pw_dump_is_run_once_bounded_and_as_text(monkeypatch):
    """The call behind pw_dump_objects, with subprocess replaced: a hung
    PipeWire must not hang the CLI, and a failing pw-dump is "could not be
    read", never its partial output."""
    import subprocess

    seen = []

    def which(name):
        seen.append(name)
        return "/usr/bin/pw-dump"

    class Done:
        stdout = '[{"id": 7}]'

    def run(argv, **kw):
        assert argv == ["/usr/bin/pw-dump"]
        assert kw == {"capture_output": True, "text": True, "timeout": 10,
                      "check": True}
        return Done()

    monkeypatch.setattr(pipewire.shutil, "which", which)
    monkeypatch.setattr(pipewire.subprocess, "run", run)
    assert pipewire.pw_dump_objects() == [{"id": 7}]
    assert seen == ["pw-dump"]

    def failing(argv, **kw):
        raise subprocess.CalledProcessError(1, argv, output="[]")

    monkeypatch.setattr(pipewire.subprocess, "run", failing)
    assert pipewire.pw_dump_objects() is None
    monkeypatch.setattr(pipewire.shutil, "which", lambda name: None)
    assert pipewire.pw_dump_objects() is None


def test_objects_without_usable_properties_are_passed_over():
    """`{"info": null}` raised AttributeError out of `--pipewire-sinks`
    (0.6.11): pw-dump prints it for an object that went away."""
    import json

    sink = {"info": {"props": {"media.class": "Audio/Sink",
                               "node.name": "alsa_output.fireface",
                               "node.description": "Fireface UCX II"}}}
    odd = [{"info": None}, {"info": "gone"}, {"info": {"props": None}},
           {"info": {"props": ["not", "a", "mapping"]}}, {"id": 7}, {}]
    assert pipewire.find_sink(odd, "Fireface UCX II") is None
    assert pipewire.find_sink([*odd, sink], "Fireface UCX II") == (
        "alsa_output.fireface", None)
    assert _sink_info("Fireface UCX II",
                                 dump_text=json.dumps([*odd, sink])) == (
        "alsa_output.fireface", None)


def test_the_sink_is_found_by_the_desks_name_past_what_is_not_it():
    """Every sink in the tests was a Fireface, which the search accepts
    whatever the desk is called: the name itself could be compared in the
    wrong case, and a sink that is passed over could end the search
    (survivors of `find_sink`, 0.6.11)."""
    def sink(name, description):
        return {"info": {"props": {"media.class": "Audio/Sink",
                                   "node.name": name,
                                   "node.description": description}}}

    nameless = {"info": {"props": {"media.class": "Audio/Sink",
                                   "node.description": "Babyface Pro"}}}
    source = {"info": {"props": {"media.class": "Audio/Source",
                                 "node.name": "in.babyface",
                                 "node.description": "Babyface Pro"}}}
    objects = [nameless, source, sink("out.hdmi", "Built-in Audio"),
               sink("out.babyface", "BABYFACE Pro")]
    assert pipewire.find_sink(objects, "Babyface Pro") == ("out.babyface",
                                                           None)
    assert pipewire.find_sink(objects, "Fireface UCX II") is None
    assert pipewire.find_sink(objects, "nobody", "out.hdmi") == ("out.hdmi",
                                                                 None)
    assert pipewire.find_sink(objects, "nobody", "out.babyface") == (
        "out.babyface", None), "past a sink of another name"


def _split(connector, held, positions):
    """A sink of the HiFi profile as pw-dump said it of a UCX II on 2026-12-14."""
    return {"info": {"props": {
        "media.class": "Audio/Sink",
        "node.name": "alsa_output.usb-RME_Fireface_UCX_II.HiFi__%s__sink" % connector,
        "node.description": "Fireface UCX II " + connector,
        "api.alsa.split.position": held, "audio.position": positions}}}


AES = _split("SPDIF4", "[AUX10,AUX11]", "[ FL, FR ]")
PHONES = _split("Headphones", "[AUX6,AUX7]", "[ FL, FR ]")
LINE = _split("Line5", "[AUX0,AUX1,AUX2,AUX3,AUX4,AUX5]", "[ FL, FR, RL, RR, FC, LFE ]")


def test_a_sink_of_other_channels_is_not_taken_for_the_first_ones():
    """The HiFi profile's sink for playback 11/12 came first in pw-dump, and the named
    sink for playback 1/2 was pointed at it without a word (found 2026-12-14)."""
    name, positions = pipewire.find_sink([AES, PHONES, LINE], "Fireface UCX II")
    assert name == "alsa_output.usb-RME_Fireface_UCX_II.HiFi__Line5__sink"
    assert pipewire.pipewire_positions((5, 6), positions) == ["FC", "LFE"]


@pytest.mark.parametrize("target", [
    None, "alsa_output.usb-RME_Fireface_UCX_II.HiFi__SPDIF4__sink"])
def test_sinks_of_other_channels_only_are_refused_with_the_way_out(target, session_mod):
    with pytest.raises(session_mod.ConfigError) as refused:
        pipewire.find_sink([AES], "Fireface UCX II", target)
    assert "HiFi__SPDIF4__sink holds only some channels" in str(refused.value)
    assert "'pro-audio' profile" in str(refused.value)


def test_a_channel_past_the_sink_names_the_profile_that_has_it(session_mod):
    with pytest.raises(session_mod.ConfigError, match=r"channel 7 exceeds the 6 .*pro-audio"):
        pipewire.pipewire_positions((7, 8), ["FL", "FR", "RL", "RR", "FC", "LFE"])


def test_the_command_prints_nothing_for_a_part_of_the_interface(
        tmp_path, capsys, monkeypatch, caplog, session_mod):
    path = tmp_path / "routing.conf"
    path.write_text("[route:monitors]\nplayback = 1/2\noutput = 1/2\n")
    monkeypatch.setattr(cli, "pw_dump_objects", lambda: [AES])
    assert cli.main(["--config", str(path), "--pipewire-sinks"]) == session_mod.EXIT_CONFIG
    assert capsys.readouterr().out == "", "nothing that could be installed"
    assert "HiFi__SPDIF4__sink holds only some channels" in caplog.text


@pytest.mark.parametrize("property_name", [
    "node.name", "node.nick", "alsa.card_name", "node.description",
])
def test_sink_detection_accepts_each_identifying_property(property_name):
    props = {"media.class": "Audio/Sink", "node.name": "out.usb",
             "audio.position": ["AUX0", "AUX1"]}
    props[property_name] = "BABYFACE Pro"
    assert pipewire.find_sink([{"info": {"props": props}}], "Babyface Pro") == (
        props["node.name"], ["AUX0", "AUX1"])
