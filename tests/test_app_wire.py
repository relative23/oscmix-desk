"""The desk in the interface's words: the strips an interface has, and
every value of the mixer as a path with its arguments. No window and no
socket is involved.
"""

from dataclasses import replace

import pytest

from oscmix_desk.devices import LEVEL_MAX, LEVEL_MIN, UCX2
from oscmix_desk.registers import register_at
from oscmix_desk_app import controlroom, demo, effects, processing, wire
from oscmix_desk_app.mixer import Mixer
from oscmix_desk_app.values import SILENT
from oscmix_desk_app.wire import Value

INPUTS = ["Mic 1", "Mic 2", "Inst 3", "Inst 4", "Analog 5/6", "Analog 7/8", "SPDIF", "AES",
          "ADAT 1/2", "ADAT 3/4", "ADAT 5/6", "ADAT 7/8"]
OUTPUTS = ["Analog 1/2", "Analog 3/4", "Analog 5/6", "Phones 7/8", "SPDIF", "AES",
           "ADAT 1/2", "ADAT 3/4", "ADAT 5/6", "ADAT 7/8"]
PLAYBACK = ["Playback 1/2", "Playback 3/4", "Playback 5/6", "Playback 7/8", "Playback 9/10",
            "Playback 11/12", "Playback 13/14", "Playback 15/16", "Playback 17/18",
            "Playback 19/20"]
#: Paths the interface takes and never reports.
OFF = Value("fi", (-65.0, 0))


def names(channels, row):
    return [channel.name for channel in channels if channel.row == row]


def flag(on):
    return Value("i", (int(on),))


@pytest.fixture
def mixer():
    return demo.demo_mixer()


def test_an_interface_that_says_nothing_has_its_strips_as_they_leave_the_factory():
    channels = wire.strips({})
    assert names(channels, "input") == INPUTS
    assert names(channels, "playback") == PLAYBACK
    assert names(channels, "output") == OUTPUTS
    assert [channel.width for channel in channels if channel.row == "input"] == [1] * 4 + [2] * 8
    assert {channel.width for channel in channels if channel.row != "input"} == {2}
    assert [channel.index for channel in channels if channel.row == "output"] == list(range(10))
    assert {channel.kind for channel in channels if channel.row == "playback"} == {"Playback"}
    assert [channel.kind for channel in channels if channel.row == "input"] == [
        "Mic", "Mic", "Inst", "Inst", "Line", "Line", "SPDIF", "AES", "ADAT", "ADAT", "ADAT",
        "ADAT"]
    assert [channel.kind for channel in channels if channel.row == "output"] == [
        "Analog", "Analog", "Analog", "Phones", "SPDIF", "AES", "ADAT", "ADAT", "ADAT", "ADAT"]


def test_two_channels_are_one_strip_where_the_interface_links_them():
    channels = wire.strips({
        "/input/1/stereo": (1,), "/input/2/stereo": (1,), "/input/5/stereo": (0,),
        "/input/6/stereo": (0,), "/input/13/stereo": (0,), "/output/1/stereo": (0,),
        "/output/7/stereo": (0,), "/output/9/stereo": (0,), "/playback/3/stereo": (0,)})
    assert names(channels, "input") == [
        "Mic 1/2", "Inst 3", "Inst 4", "Analog 5", "Analog 6", "Analog 7/8", "SPDIF", "AES",
        "ADAT 1", "ADAT 2", "ADAT 3/4", "ADAT 5/6", "ADAT 7/8"]
    assert names(channels, "output")[:8] == [
        "Analog 1", "Analog 2", "Analog 3/4", "Analog 5/6", "Phones 7", "Phones 8", "SPDIF L",
        "SPDIF R"]
    assert names(channels, "playback")[:4] == [
        "Playback 1/2", "Playback 3", "Playback 4", "Playback 5/6"]
    assert [channel.width for channel in channels if channel.row == "input"][:5] == [
        2, 1, 1, 1, 1]


def test_a_strip_has_what_its_channels_have():
    channels = {(c.row, c.name): c for c in wire.strips({})}
    mic, inst = channels["input", "Mic 1"], channels["input", "Inst 3"]
    line, digital = channels["input", "Analog 5/6"], channels["input", "SPDIF"]
    assert (mic.gain, mic.gain_max, mic.phantom) == (0, 75, False)
    assert (mic.settings.autoset, mic.settings.hiz, mic.settings.reflevels) == (False, None, ())
    assert (inst.gain, inst.gain_max, inst.phantom) == (0, 24, None)
    assert (inst.settings.autoset, inst.settings.hiz) == (False, False)
    assert (inst.settings.reflevel, inst.settings.reflevels) == ("+13dBu", ("+13dBu", "+19dBu"))
    assert (line.gain, line.gain_max, line.settings.autoset, line.settings.hiz) == (
        0, 24, None, None)
    assert line.settings.reflevels == ("+13dBu", "+19dBu")
    assert (digital.gain, digital.phantom, digital.settings.reflevels) == (None, None, ())
    assert all(part is not None for part in (digital.eq, digital.lowcut, digital.dynamics,
                                             digital.autolevel))
    assert digital.roomeq is None
    analog, phones = channels["output", "Analog 1/2"], channels["output", "Phones 7/8"]
    assert analog.settings.reflevels == ("+4dBu", "+13dBu", "+19dBu")
    assert (phones.settings.reflevel, phones.settings.reflevels) == ("Low", ("Low", "High"))
    assert channels["output", "AES"].settings.reflevels == ()
    assert analog.roomeq is not None
    assert analog.eq is not None
    playback = channels["playback", "Playback 1/2"]
    assert (playback.eq, playback.lowcut, playback.dynamics, playback.roomeq) == (
        None, None, None, None)


def test_what_a_strip_has_is_what_the_service_says_its_channel_has():
    for strip in wire.strips({"/input/%d/stereo" % n: (0,) for n in range(1, 21)}):
        if strip.row != "input":
            continue
        channel = strip.index + 1
        assert (strip.phantom is not None) == UCX2.has("48v", channel)
        assert (strip.settings.hiz is not None) == UCX2.has("hi-z", channel)
        assert (strip.settings.autoset is not None) == UCX2.has("input-autoset", channel)
        assert (strip.gain is not None) == UCX2.has("input-gain", channel)
        assert bool(strip.settings.reflevels) == UCX2.has("input-reflevel", channel)
        if strip.gain is not None:
            assert strip.gain_max == register_at(UCX2, "/input/%d/gain" % channel).hi
    outputs = [strip for strip in wire.strips({"/output/%d/stereo" % n: (0,)
                                               for n in range(1, 21)}) if strip.row == "output"]
    assert len(outputs) == 20
    for strip in outputs:
        assert bool(strip.settings.reflevels) == UCX2.has("output-reflevel", strip.index + 1)
    assert wire.CHANNELS == len(UCX2.channels_for("input")) == len(UCX2.channels_for("output"))
    assert register_at(UCX2, "/input/3/reflevel").choices == wire.INPUT_REFLEVELS
    assert register_at(UCX2, "/output/1/reflevel").choices == wire.OUTPUT_REFLEVELS
    assert (wire.FLOOR, wire.MIC_GAIN) == (LEVEL_MIN, 75)


def test_a_strip_begins_at_the_channel_after_the_strips_before_it(mixer):
    assert [strip.first for strip in mixer.row("input")] == [
        1, 2, 3, 4, 5, 7, 9, 11, 13, 15, 17, 19]
    assert [strip.first for strip in mixer.row("output")] == [1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
    assert [strip.numbers for strip in mixer.row("input")][3:6] == ["4", "5/6", "7/8"]
    assert wire.at(mixer, "input", 4).name == "Inst 4"
    assert wire.at(mixer, "input", 5).name == wire.at(mixer, "input", 6).name == "Synth"
    assert wire.at(mixer, "output", 8).name == "Phones"
    assert wire.at(mixer, "input", 21) is None
    assert wire.at(mixer, "input", 0) is None


def test_a_channel_goes_out_in_the_interfaces_words(mixer):
    out = wire.render(mixer)
    vocal = {path[len("/input/1/"):]: value for path, value in out.items()
             if path.startswith("/input/1/")}
    assert vocal == {
        "mute": flag(False), "phase": flag(False), "record": flag(True),
        "fx": Value("f", (-18.0,)),
        "msproc": flag(False), "name": Value("s", ("Vocal Mic",)), "gain": Value("f", (32.0,)),
        "48v": flag(True), "autoset": flag(True),
        "eq": flag(True),
        "eq/band1type": Value("i", (1,)), "eq/band1freq": Value("i", (120,)),
        "eq/band1gain": Value("f", (-2.5,)), "eq/band1q": Value("f", (0.7,)),
        "eq/band2freq": Value("i", (2800,)), "eq/band2gain": Value("f", (3.0,)),
        "eq/band2q": Value("f", (1.4,)),
        "eq/band3type": Value("i", (1,)), "eq/band3freq": Value("i", (9500,)),
        "eq/band3gain": Value("f", (2.0,)), "eq/band3q": Value("f", (0.7,)),
        "lowcut": flag(True), "lowcut/freq": Value("i", (90,)), "lowcut/slope": Value("i", (2,)),
        "dynamics": flag(True), "dynamics/gain": Value("f", (4.0,)),
        "dynamics/attack": Value("i", (8,)), "dynamics/release": Value("i", (160,)),
        "dynamics/compthres": Value("f", (-22.0,)), "dynamics/compratio": Value("f", (3.0,)),
        "dynamics/expthres": Value("f", (-55.0,)), "dynamics/expratio": Value("f", (2.0,)),
        "autolevel": flag(False), "autolevel/maxgain": Value("f", (12.0,)),
        "autolevel/headroom": Value("f", (6.0,)), "autolevel/risetime": Value("f", (1.0,)),
    }
    # The guitar on an instrument input, the synth on the pair 5/6.
    assert (out["/input/3/hi-z"], out["/input/3/reflevel"]) == (flag(True), Value("i", (0,)))
    assert (out["/input/5/reflevel"], out["/input/5/gain"]) == (
        Value("i", (1,)), Value("f", (0.0,)))
    assert out["/input/2/fx"] == Value("f", (-65.0,))
    assert not {"/input/5/48v", "/input/9/gain", "/input/9/reflevel"} & set(out)


def test_a_pair_says_its_values_for_both_channels_and_its_name_and_its_cell_once(mixer):
    # The interface keeps a pair's values per channel and carries only
    # some of them over to the partner, so both are said. oscmix keeps a
    # pair's cell of the mix at its first channel.
    out = wire.render(mixer)
    for row, first in (("input", 5), ("output", 1), ("output", 7)):
        left = {path.split("/", 3)[3]: value for path, value in out.items()
                if path.startswith("/%s/%d/" % (row, first))}
        right = {path.split("/", 3)[3]: value for path, value in out.items()
                 if path.startswith("/%s/%d/" % (row, first + 1))}
        assert left.pop("name").tags == "s"
        assert len(left) > 20
        assert right == left
    assert (out["/input/6/gain"], out["/output/2/volume"], out["/output/8/reflevel"]) == (
        Value("f", (0.0,)), Value("f", (-12.0,)), Value("i", (0,)))
    assert out["/output/2/fx"] == out["/output/1/fx"]
    assert {"/mix/1/input/5", "/mix/1/input/2", "/mix/1/playback/1"} <= set(out)
    assert not {"/mix/1/input/6", "/mix/2/input/1", "/mix/2/input/5",
                "/mix/1/playback/2"} & set(out)
    # An input gain is each channel's own: the second stands where the
    # strip's offset puts it, and never outside the range of its kind.
    synth = wire.at(mixer, "input", 5)
    synth.gain, synth.gain_offset = 10, 6
    out = wire.render(mixer)
    assert (out["/input/5/gain"], out["/input/6/gain"]) == (
        Value("f", (10.0,)), Value("f", (16.0,)))
    synth.gain_offset = 30
    assert wire.render(mixer)["/input/6/gain"] == Value("f", (24.0,))


def test_a_pair_says_the_phase_of_each_of_its_channels(mixer):
    # The interface carries no phase over to the partner channel.
    mixer.channel("input", 4).phase_right = True
    mixer.channel("output", 0).phase = True
    out = wire.render(mixer)
    assert (out["/input/5/phase"], out["/input/6/phase"]) == (flag(False), flag(True))
    assert (out["/output/1/phase"], out["/output/2/phase"]) == (flag(True), flag(False))
    # Every other pair says one word for both.
    assert (out["/input/7/phase"], out["/input/8/phase"]) == (flag(False), flag(False))


def test_an_output_goes_out_with_its_volume_and_its_room_correction(mixer):
    out = wire.render(mixer)
    assert out["/output/1/volume"] == Value("f", (-12.0,))
    assert out["/output/1/pan"] == Value("i", (0,))
    assert out["/output/1/name"] == Value("s", ("Monitors",))
    assert (out["/output/1/reflevel"], out["/output/7/reflevel"]) == (
        Value("i", (0,)), Value("i", (0,)))
    assert out["/output/9/volume"] == Value("f", (-65.0,))
    assert not {"/output/9/reflevel", "/output/2/name"} & set(out)
    assert (out["/output/7/crossfeed"], out["/output/7/volume"]) == (
        Value("i", (2,)), Value("f", (-18.0,)))
    assert (out["/output/1/lowcut/freq"], out["/output/1/loopback"]) == (
        Value("i", (40,)), flag(False))
    assert (out["/output/1/roomeq"], out["/output/3/roomeq"]) == (flag(True), flag(False))
    # 0.6 ms: the interface counts the room delay in tens of milliseconds.
    assert out["/output/1/roomeq/delay"] == Value("f", (pytest.approx(0.06),))
    assert out["/output/1/roomeq/band1type"] == Value("i", (1,))
    assert out["/output/1/roomeq/band9type"] == Value("i", (1,))
    assert out["/output/1/roomeq/band2freq"] == Value("i", (80,))
    assert out["/output/1/roomeq/band2gain"] == Value("f", (-4.5,))
    assert out["/output/1/roomeq/band2q"] == Value("f", (4.0,))
    assert "/output/1/roomeq/band2type" not in out
    assert out["/output/1/volumecal"] == Value("f", (0.0,))
    assert [path for path in out if path.startswith("/playback/")] == [
        "/playback/%d/mute" % channel for channel in range(1, 21)]


def test_the_effects_and_the_control_room_go_out_once(mixer):
    out = wire.render(mixer)
    desk = {path: value for path, value in out.items()
            if path.split("/")[1] in ("reverb", "echo", "controlroom")}
    assert desk == {
        "/reverb": flag(True), "/reverb/type": Value("i", (1,)),
        "/reverb/predelay": Value("i", (18,)), "/reverb/lowcut": Value("i", (100,)),
        "/reverb/highcut": Value("i", (9000,)), "/reverb/highdamp": Value("i", (8000,)),
        "/reverb/attack": Value("i", (5,)), "/reverb/hold": Value("i", (40,)),
        "/reverb/release": Value("i", (400,)), "/reverb/smooth": Value("i", (50,)),
        "/reverb/roomscale": Value("f", (1.0,)), "/reverb/time": Value("f", (1.2,)),
        "/reverb/volume": Value("f", (-6.0,)), "/reverb/width": Value("f", (1.0,)),
        "/echo": flag(False), "/echo/type": Value("i", (0,)), "/echo/highcut": Value("i", (3,)),
        "/echo/delay": Value("f", (0.42,)), "/echo/feedback": Value("i", (35,)),
        "/echo/volume": Value("f", (-12.0,)), "/echo/width": Value("f", (1.0,)),
        "/controlroom/mainout": Value("i", (0,)), "/controlroom/dim": flag(False),
        "/controlroom/mainmono": flag(False), "/controlroom/muteenable": flag(True),
        "/controlroom/dimreduction": Value("f", (-20.0,)),
        "/controlroom/recallvolume": Value("f", (-18.0,)),
    }


def test_the_main_out_is_named_by_its_pair_and_none_by_minus_one(mixer):
    mixer.room = replace(mixer.room, mainout=3)
    assert wire.render(mixer)["/controlroom/mainout"] == Value("i", (3,))
    mixer.room = replace(mixer.room, mainout=None)
    assert wire.render(mixer)["/controlroom/mainout"] == Value("i", (-1,))
    # Where the outputs before it are single channels the pair counts on.
    parted = Mixer(wire.strips({"/output/1/stereo": (0,), "/output/2/stereo": (0,)}))
    parted.room = replace(parted.room, mainout=2)
    assert parted.channel("output", 2).name == "Analog 3/4"
    assert wire.render(parted)["/controlroom/mainout"] == Value("i", (1,))


def test_the_mix_goes_out_for_every_output_at_once(mixer):
    out = wire.render(mixer)
    cells = {path: value for path, value in out.items() if path.startswith("/mix/")}
    assert len(cells) == 10 * (12 + 10)
    assert {path: value for path, value in cells.items()
            if path.startswith("/mix/1/") and value != OFF} == {
        "/mix/1/input/1": Value("fi", (-6.0, 0)), "/mix/1/input/3": Value("fi", (-9.0, 0)),
        "/mix/1/input/5": Value("fi", (-14.0, 0)), "/mix/1/playback/1": Value("fi", (0.0, 0)),
        "/mix/1/playback/7": Value("fi", (-10.0, 0))}
    # The phones on 7/8 and the stream on ADAT 1/2.
    assert {path: value for path, value in cells.items()
            if path.startswith("/mix/7/") and value != OFF} == {
        "/mix/7/input/1": Value("fi", (-3.0, 0)), "/mix/7/input/3": Value("fi", (-12.0, 0)),
        "/mix/7/input/7": Value("fi", (-12.0, 0)), "/mix/7/playback/1": Value("fi", (-4.0, 0)),
        "/mix/7/playback/7": Value("fi", (0.0, 0))}
    assert cells["/mix/13/input/1"] == Value("fi", (0.0, 0))
    assert (out["/output/1/fx"], out["/output/7/fx"], out["/output/3/fx"]) == (
        Value("f", (-6.0,)), Value("f", (-10.0,)), Value("f", (-65.0,)))
    assert not [path for path in cells if path.split("/")[2] in ("2", "8")]
    # Which output the strips show the mix for changes nothing.
    mixer.mix_for(3)
    assert wire.render(mixer) == out


def test_a_silent_send_goes_out_at_the_floor_and_keeps_its_pan(mixer):
    mixer.set_send("input", 1, 0, pan=-40)
    mixer.set_send("input", 0, 0, level=-80.0, pan=25)
    out = wire.render(mixer)
    assert out["/mix/1/input/2"] == Value("fi", (-65.0, -40))
    assert out["/mix/1/input/1"] == Value("fi", (-65.0, 25))
    mixer.channel("output", 0).level = SILENT
    assert wire.render(mixer)["/output/1/volume"] == Value("f", (-65.0,))


def test_a_solo_silences_every_other_channel_in_every_mix(mixer):
    mixer.set_send("input", 2, 0, pan=30)
    mixer.press("input", 0, "solo")
    out = wire.render(mixer)
    assert out["/mix/1/input/1"] == Value("fi", (-6.0, 0))
    assert out["/mix/1/input/3"] == Value("fi", (-65.0, 30))
    assert out["/mix/1/playback/1"] == OFF
    assert (out["/mix/7/input/1"], out["/mix/7/playback/7"]) == (Value("fi", (-3.0, 0)), OFF)
    kept = wire.render(mixer, plain=True)
    assert kept["/mix/1/input/3"] == Value("fi", (-9.0, 30))
    assert kept["/mix/1/playback/1"] == Value("fi", (0.0, 0))
    mixer.press("playback", 0, "solo")
    assert wire.render(mixer)["/mix/1/playback/1"] == Value("fi", (0.0, 0))


def test_what_the_app_does_in_the_control_room_goes_out_as_levels_of_the_mix(mixer):
    mixer.set_send("playback", 0, 2, level=-30.0)
    out = wire.render(mixer)
    # The second pair of speakers is silent until it plays.
    assert (out["/mix/5/input/1"], out["/mix/5/playback/1"]) == (OFF, OFF)
    assert wire.render(mixer, plain=True)["/mix/5/playback/1"] == Value("fi", (-30.0, 0))
    mixer.room = replace(mixer.room, speakerb=True)
    out = wire.render(mixer)
    assert (out["/mix/1/input/1"], out["/mix/1/playback/1"], out["/output/1/fx"]) == (
        OFF, OFF, Value("f", (-65.0,)))
    assert (out["/mix/5/input/1"], out["/mix/5/playback/1"], out["/output/5/fx"]) == (
        Value("fi", (-6.0, 0)), Value("fi", (0.0, 0)), Value("f", (-6.0,)))
    kept = wire.render(mixer, plain=True)
    assert (kept["/mix/1/input/1"], kept["/output/1/fx"]) == (
        Value("fi", (-6.0, 0)), Value("f", (-6.0,)))
    # Talkback speaks on the phones at 0 dB: a send the kept mix does not have.
    mixer.room = replace(mixer.room, speakerb=False, talkback=True)
    assert wire.render(mixer)["/mix/7/input/2"] == Value("fi", (0.0, 0))
    assert wire.render(mixer, plain=True)["/mix/7/input/2"] == OFF


def test_where_the_outputs_carry_something_else_the_kept_value_is_said_beside_it():
    mixer = Mixer(wire.strips({}))
    assert wire.instead(mixer) == {}
    mixer.set_send("input", 0, 0, level=-6.0, pan=20)
    mixer.set_send("playback", 0, 0, level=-10.0)
    mixer.set_send("playback", 0, 3, level=-20.0)
    mixer.channel("output", 0).settings = replace(mixer.channel("output", 0).settings, fx=-12.0)
    mixer.room = replace(mixer.room, mainout=0)
    assert wire.instead(mixer) == {}
    # A solo: every other channel's send that is not silent already.
    mixer.press("input", 0, "solo")
    assert wire.instead(mixer) == {
        "/mix/1/playback/1": (Value("fi", (-10.0, 0)), OFF),
        "/mix/7/playback/1": (Value("fi", (-20.0, 0)), OFF)}
    # Mute FX: the return of the main out, said for both of its channels.
    mixer.press("input", 0, "solo")
    mixer.room = replace(mixer.room, mutefx=True)
    assert wire.instead(mixer) == {
        "/output/1/fx": (Value("f", (-12.0,)), Value("f", (-65.0,))),
        "/output/2/fx": (Value("f", (-12.0,)), Value("f", (-65.0,)))}
    # Everything said is a value that goes out, and the kept one beside it.
    out, kept = wire.render(mixer), wire.render(mixer, plain=True)
    assert all((kept[path], out[path]) == pair for path, pair in wire.instead(mixer).items())


def _extremes():
    """The example, then every knob of every channel and of the desk at
    its lowest and at its highest."""
    yield demo.demo_mixer()
    for place in (0.0, 1.0):
        mixer = demo.demo_mixer()
        for channel in mixer.channels():
            for knob in ("pan", "gain", *processing.PARAMETERS):
                mixer.turn(channel.row, channel.index, knob, place)
            channel.level = SILENT if place == 0.0 else 6.0
        for name, spec in effects.PARAMETERS.items():
            held = getattr(mixer, spec.family)
            value = spec.low if place == 0.0 else spec.high
            setattr(mixer, spec.family, replace(held, **{
                spec.field: type(getattr(held, spec.field))(value)}))
            assert name.startswith(spec.family)
        mixer.reverb = replace(mixer.reverb, kind=effects.REVERB_TYPES[-1])
        mixer.echo = replace(mixer.echo, kind=effects.ECHO_TYPES[-1],
                             highcut=effects.ECHO_HIGHCUTS[-1])
        for name, spec in controlroom.PARAMETERS.items():
            mixer.room = replace(mixer.room, mainout=9, **{
                name: spec.low if place == 0.0 else spec.high})
        yield mixer


def test_every_path_is_one_of_the_services_registers_with_its_type_and_inside_its_range():
    seen, marks = 0, 0
    for mixer in _extremes():
        for path, value in wire.render(mixer).items():
            if path.endswith("/record"):
                # The one value the service has no register for: a desk declares no
                # mark of the recorder. Its paths and words have a test of their own.
                marks += 1
                continue
            register = register_at(UCX2, path)
            assert register is not None, path
            # A list's choice is written as its number and reported with its word.
            assert value.tags == register.tags.replace("is", "i"), path
            assert len(value.args) == len(value.tags), path
            for tag, arg in zip(value.tags, value.args, strict=True):
                assert type(arg) is {"i": int, "f": float, "s": str}[tag], path
            if path.startswith("/mix/"):
                assert LEVEL_MIN <= value.args[0] <= LEVEL_MAX, path
                assert -100 <= value.args[1] <= 100, path
            elif register.choices:
                allowed = register.values or range(len(register.choices))
                assert value.args[0] in allowed, path
            elif register.lo is not None and register.hi is not None:
                assert register.lo <= value.args[0] <= register.hi, (path, value)
            seen += 1
    assert (seen, marks) == (3 * 2279, 3 * 40)


def test_a_mark_of_the_recorder_goes_out_for_every_channel_of_an_input_and_an_output(mixer):
    def marks():
        return {path: value for path, value in wire.render(mixer).items()
                if path.endswith("/record")}

    # The example marks its vocal, the first input, and nothing else.
    assert marks() == {
        **{"/input/%d/record" % channel: flag(channel == 1) for channel in range(1, 21)},
        **{"/output/%d/record" % channel: flag(False) for channel in range(1, 21)}}
    # A pair's mark is both channels': the synth on 5/6, the phones on 7/8.
    mixer.press("input", 4, "record")
    mixer.press("output", 3, "record")
    assert sorted(path for path, value in marks().items() if value == flag(True)) == [
        "/input/1/record", "/input/5/record", "/input/6/record",
        "/output/7/record", "/output/8/record"]
    # The recorder takes no playback channel: a press there marks nothing.
    mixer.press("playback", 0, "record")
    assert mixer.channel("playback", 0).record is False
    assert len(marks()) == 40


def test_a_lists_words_are_the_interfaces_own():
    assert register_at(UCX2, "/reverb/type").choices == effects.REVERB_TYPES
    assert register_at(UCX2, "/echo/type").choices == effects.ECHO_TYPES
    assert register_at(UCX2, "/echo/highcut").choices == effects.ECHO_HIGHCUTS
    for band, kinds in enumerate(processing.BAND_KINDS, 1):
        register = register_at(UCX2, "/input/1/eq/band%dtype" % band)
        assert (register is None and len(kinds) == 1) or kinds == register.choices
    mainout = register_at(UCX2, "/controlroom/mainout")
    assert (mainout.choices[:3], mainout.choices[-1]) == (("1/2", "3/4", "5/6"), "None")
    assert (mainout.values[:3], mainout.values[-1]) == ((0, 1, 2), -1)


def test_only_a_name_that_was_given_counts_as_one():
    mixer = Mixer(wire.strips({}))
    assert wire.given_names(mixer) == {}
    mixer.rename("input", 0, "Vocal")
    mixer.rename("output", 3, "Cans")
    mixer.rename("playback", 0, "Music")
    assert wire.given_names(mixer) == {"/input/1/name": Value("s", ("Vocal",)),
                                       "/output/7/name": Value("s", ("Cans",))}
