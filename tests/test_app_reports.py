"""The interface's reports, taken into the mixer: one report where the
mixer keeps that value, a whole desk from everything an interface has
said, and the report that links or parts two channels. The reports are
written as the backend delivers them. No window and no socket is
involved.
"""

from dataclasses import replace

import pytest

from oscmix_desk_app import demo, reports, wire
from oscmix_desk_app.values import SILENT

INFINITY = float("inf")


@pytest.fixture
def mixer():
    return demo.demo_mixer()


def strip(mixer, row, index):
    return mixer.channel(row, index)


REPORTS = [
    # An output's own values; the second channel of a pair speaks for the strip too.
    ("/output/1/volume", (-20.0,), lambda m: strip(m, "output", 0).level, -20.0),
    ("/output/2/volume", (-31.5,), lambda m: strip(m, "output", 0).level, -31.5),
    ("/output/7/volume", (-65.0,), lambda m: strip(m, "output", 3).level, SILENT),
    ("/output/1/pan", (-30,), lambda m: strip(m, "output", 0).pan, -30),
    ("/output/3/mute", (1,), lambda m: strip(m, "output", 1).mute, True),
    ("/output/3/phase", (1,), lambda m: strip(m, "output", 1).phase, True),
    ("/output/7/crossfeed", (4,), lambda m: strip(m, "output", 3).settings.crossfeed, 4),
    ("/output/1/volumecal", (-1.25,), lambda m: strip(m, "output", 0).settings.volumecal, -1.25),
    ("/output/7/fx", (-12.5,), lambda m: strip(m, "output", 3).settings.fx, -12.5),
    ("/output/1/fx", (-65.0,), lambda m: strip(m, "output", 0).settings.fx, SILENT),
    ("/output/3/roomeq", (1,), lambda m: strip(m, "output", 1).settings.roomeq, True),
    # Tens of milliseconds on the wire, milliseconds on the knob.
    ("/output/3/roomeq/delay", (1.25,), lambda m: strip(m, "output", 1).settings.roomdelay,
     12.5),
    ("/output/3/roomeq/band2gain", (-6.5,), lambda m: strip(m, "output", 1).roomeq.bands[1].gain,
     -6.5),
    ("/output/3/roomeq/band9freq", (9000,), lambda m: strip(m, "output", 1).roomeq.bands[8].freq,
     9000),
    ("/output/3/roomeq/band9type", (2, "Low Pass"),
     lambda m: strip(m, "output", 1).roomeq.bands[8].kind, "Low Pass"),
    ("/output/3/roomeq/band1type", (0, "Peak"),
     lambda m: strip(m, "output", 1).roomeq.bands[0].kind, "Peak"),
    # A list's choice arrives as its number and its word.
    ("/output/1/reflevel", (2, "+19dBu"), lambda m: strip(m, "output", 0).settings.reflevel,
     "+19dBu"),
    ("/output/7/reflevel", (1, "High"), lambda m: strip(m, "output", 3).settings.reflevel,
     "High"),
    ("/input/3/reflevel", (1, "+19dBu"), lambda m: strip(m, "input", 2).settings.reflevel,
     "+19dBu"),
    # An input's.
    ("/input/1/gain", (45.0,), lambda m: strip(m, "input", 0).gain, 45),
    ("/input/5/gain", (12.5,), lambda m: strip(m, "input", 4).gain, 13),
    ("/input/2/48v", (1,), lambda m: strip(m, "input", 1).phantom, True),
    ("/input/3/hi-z", (0,), lambda m: strip(m, "input", 2).settings.hiz, False),
    ("/input/1/autoset", (0,), lambda m: strip(m, "input", 0).settings.autoset, False),
    ("/input/9/msproc", (1,), lambda m: strip(m, "input", 6).settings.msproc, True),
    ("/input/10/mute", (1,), lambda m: strip(m, "input", 6).mute, True),
    ("/input/1/phase", (1,), lambda m: strip(m, "input", 0).phase, True),
    ("/input/1/fx", (-40.0,), lambda m: strip(m, "input", 0).settings.fx, -40.0),
    ("/input/2/eq", (1,), lambda m: strip(m, "input", 1).eq.on, True),
    ("/input/2/eq/band1type", (3, "Low Pass"), lambda m: strip(m, "input", 1).eq.bands[0].kind,
     "Low Pass"),
    ("/input/2/eq/band3type", (3, "High Pass"), lambda m: strip(m, "input", 1).eq.bands[2].kind,
     "High Pass"),
    ("/input/2/eq/band2freq", (440,), lambda m: strip(m, "input", 1).eq.bands[1].freq, 440),
    ("/input/2/eq/band2q", (2.5,), lambda m: strip(m, "input", 1).eq.bands[1].q, 2.5),
    ("/input/2/lowcut", (1,), lambda m: strip(m, "input", 1).lowcut.on, True),
    ("/input/2/lowcut/freq", (150,), lambda m: strip(m, "input", 1).lowcut.freq, 150),
    ("/input/2/lowcut/slope", (3,), lambda m: strip(m, "input", 1).lowcut.slope, 3),
    ("/input/2/dynamics", (1,), lambda m: strip(m, "input", 1).dynamics.on, True),
    ("/input/2/dynamics/compthres", (-33.5,),
     lambda m: strip(m, "input", 1).dynamics.compthres, -33.5),
    ("/input/2/dynamics/attack", (12,), lambda m: strip(m, "input", 1).dynamics.attack, 12),
    ("/input/2/autolevel", (1,), lambda m: strip(m, "input", 1).autolevel.on, True),
    ("/input/2/autolevel/risetime", (4.5,),
     lambda m: strip(m, "input", 1).autolevel.risetime, 4.5),
    # The mix: a cell is named by the first channels of its two strips.
    ("/mix/1/input/1", (-12.0, 20), lambda m: m.send("input", 0, 0), (-12.0, 20)),
    ("/mix/7/input/5", (-3.5, -100), lambda m: m.send("input", 4, 3), (-3.5, -100)),
    ("/mix/1/input/3", (-INFINITY, 15), lambda m: m.send("input", 2, 0), (SILENT, 15)),
    ("/mix/1/input/5", (-65.0, 0), lambda m: m.send("input", 4, 0), (SILENT, 0)),
    ("/mix/3/playback/7", (-9.0, 0), lambda m: m.send("playback", 3, 1), (-9.0, 0)),
    ("/mix/1/input/1", (0.0, 250), lambda m: m.send("input", 0, 0), (0.0, 100)),
    # The effects and the control room.
    ("/reverb", (0,), lambda m: m.reverb.on, False),
    ("/reverb/type", (5, "Attack"), lambda m: m.reverb.kind, "Attack"),
    ("/reverb/predelay", (120,), lambda m: m.reverb.predelay, 120),
    ("/reverb/roomscale", (2.25,), lambda m: m.reverb.roomscale, 2.25),
    ("/reverb/volume", (-3.5,), lambda m: m.reverb.volume, -3.5),
    ("/echo", (1,), lambda m: m.echo.on, True),
    ("/echo/type", (2, "Pong Echo"), lambda m: m.echo.kind, "Pong Echo"),
    ("/echo/highcut", (5, "2kHz"), lambda m: m.echo.highcut, "2kHz"),
    ("/echo/delay", (1.5,), lambda m: m.echo.delay, 1.5),
    ("/echo/feedback", (60,), lambda m: m.echo.feedback, 60),
    ("/controlroom/mainout", (3, "7/8"), lambda m: m.room.mainout, 3),
    ("/controlroom/mainout", (-1, "None"), lambda m: m.room.mainout, None),
    ("/controlroom/dim", (1,), lambda m: m.room.dim, True),
    ("/controlroom/mainmono", (1,), lambda m: m.room.mono, True),
    ("/controlroom/muteenable", (0,), lambda m: m.room.muteenable, False),
    ("/controlroom/dimreduction", (-12.5,), lambda m: m.room.dimreduction, -12.5),
    ("/controlroom/recallvolume", (-30.0,), lambda m: m.room.recallvolume, -30.0),
]


@pytest.mark.parametrize(("path", "args", "read", "expected"), REPORTS,
                         ids=["%s %s" % (path, args) for path, args, _, _ in REPORTS])
def test_a_report_lands_where_the_mixer_keeps_that_value(mixer, path, args, read, expected):
    assert read(mixer) != expected
    assert reports.absorb(mixer, path, args) is True
    assert read(mixer) == expected
    # A whole number stays one: a frequency is not kept as 440.0.
    assert type(read(mixer)) is type(expected)


@pytest.mark.parametrize("path", sorted({report[0] for report in REPORTS}))
def test_every_report_the_app_can_place_is_a_value_it_says_itself(mixer, path):
    # A session weighs a report against what the app wrote or knew of its
    # path, so the app has to know something of every path it can place.
    assert path in wire.render(mixer)


def test_the_strips_show_a_reported_send_to_the_output_the_mix_is_made_for(mixer):
    assert reports.absorb(mixer, "/mix/1/input/1", (-12.0, 20)) is True
    assert (mixer.channel("input", 0).level, mixer.channel("input", 0).pan) == (-12.0, 20)
    assert reports.absorb(mixer, "/mix/7/input/1", (-1.0, -5)) is True
    assert mixer.channel("input", 0).level == -12.0
    mixer.mix_for(3)
    assert (mixer.channel("input", 0).level, mixer.channel("input", 0).pan) == (-1.0, -5)


UNPLACED = [
    # Nothing the app keeps.
    ("/clock/samplerate", (48000,)), ("/hardware/dspload", (12,)), ("/input/1/level", (0.0,)),
    ("/input/1/stereo", (1,)), ("/playback/1/record", (1,)), ("/output/1/playchan", (3,)),
    ("/input/1/name", ("Kick",)), ("/output/1/loopback", (1,)), ("/unknown", (1,)),
    ("/", (1,)), ("", (1,)), ("/reverb/unknown", (1,)), ("/controlroom/unknown", (1,)),
    ("/input/1/eq/band1", (1,)), ("/input/1/eq/bandxgain", (1.0,)),
    ("/input/1/eq/abcd2gain", (1.0,)), ("/input/1/eq/band0gain", (1.0,)),
    ("/output/1/roomeq/band0freq", (100,)),
    ("/input/1/dynamics/unknown", (1.0,)), ("/input/1/eq/band1gain/more", (1.0,)),
    # A channel that is not there, or that lacks the value.
    ("/input/21/mute", (1,)), ("/input/0/mute", (1,)), ("/input/x/mute", (1,)),
    ("/output/21/volume", (0.0,)), ("/input/5/48v", (1,)), ("/input/1/hi-z", (1,)),
    ("/input/5/autoset", (1,)), ("/input/9/gain", (6.0,)), ("/input/1/reflevel", (1, "+19dBu")),
    ("/output/9/reflevel", (1, "+13dBu")), ("/input/1/volume", (0.0,)),
    ("/input/1/roomeq", (1,)), ("/playback/1/volume", (0.0,)), ("/playback/1/eq", (1,)),
    ("/playback/1/fx", (0.0,)), ("/input/1/eq/band4gain", (1.0,)),
    ("/output/1/roomeq/band10gain", (1.0,)), ("/input/1/eq/band2type", (1, "Low Shelf")),
    # The second channel of a pair has no cell of its own in the mix.
    ("/mix/2/input/1", (0.0, 0)), ("/mix/1/input/6", (0.0, 0)), ("/mix/1/playback/2", (0.0, 0)),
    ("/mix/21/input/1", (0.0, 0)), ("/mix/1/input/21", (0.0, 0)), ("/mix/1/output/1", (0.0, 0)),
    ("/mix/1/input/1", (0.0,)), ("/mix/1/input", (0.0, 0)),
    # A value that is none of the path's.
    ("/output/1/volume", ()), ("/output/1/volume", ("loud",)), ("/output/1/pan", (0.5,)),
    ("/output/3/mute", ("on",)), ("/input/3/record", ("on",)), ("/output/3/record", (1.0,)),
    ("/reverb/type", (99, "?")), ("/reverb/type", ("Attack",)),
    ("/echo/highcut", (6, "?")), ("/input/3/reflevel", (2, "?")),
    ("/input/2/eq/band1type", (4, "?")), ("/controlroom/mainout", (10, "?")),
    ("/mix/1/input/1", ("x", 0)), ("/mix/1/input/1", (0.0, 0.5)),
    ("/output/1/roomeq/delay", ("x",)), ("/input/1/gain", (True,)),
]


@pytest.mark.parametrize(("path", "args"), UNPLACED,
                         ids=["%s %s" % pair for pair in UNPLACED])
def test_a_report_the_app_cannot_place_changes_nothing(mixer, path, args):
    before = wire.render(mixer), mixer.state()
    assert reports.absorb(mixer, path, args) is False
    assert (wire.render(mixer), mixer.state()) == before


def test_a_negative_place_in_a_list_is_no_choice(mixer):
    # Python would count it from the list's end.
    for path, args in (("/reverb/type", (-1, "?")), ("/input/3/reflevel", (-1, "?")),
                       ("/echo/highcut", (-2, "?")), ("/input/2/eq/band1type", (-1, "?")),
                       ("/controlroom/mainout", (-2, "?"))):
        before = wire.render(mixer)
        assert reports.absorb(mixer, path, args) is False, path
        assert wire.render(mixer) == before


def test_the_main_out_is_the_strip_of_the_reported_pair():
    mixer = reports.desk({"/output/1/stereo": (0,), "/output/2/stereo": (0,)})
    assert reports.absorb(mixer, "/controlroom/mainout", (1, "3/4")) is True
    assert mixer.main_out().name == "Analog 3/4"
    assert reports.absorb(mixer, "/controlroom/mainout", (0, "1/2")) is True
    assert mixer.main_out().name == "Analog 1"


def test_a_desk_is_built_from_everything_an_interface_has_said():
    mixer = reports.desk({
        "/input/1/stereo": (1,), "/input/2/stereo": (1,), "/output/3/stereo": (0,),
        "/output/4/stereo": (0,),
        "/input/1/gain": (30.0,), "/input/2/gain": (30.0,), "/input/1/48v": (1,),
        "/input/3/hi-z": (1,), "/input/5/reflevel": (1, "+19dBu"),
        "/output/1/volume": (-12.0,), "/output/2/volume": (-12.0,), "/output/3/volume": (-20.0,),
        "/output/4/volume": (-25.0,), "/output/7/volume": (-18.0,),
        "/mix/1/input/1": (-6.0, 0), "/mix/3/input/1": (-9.0, -100), "/mix/4/input/1": (-9.0, 100),
        "/mix/7/input/3": (0.0, 0),
        "/reverb": (1,), "/reverb/type": (7, "Old School"), "/controlroom/mainout": (0, "1/2"),
        "/controlroom/dimreduction": (-20.0,), "/clock/samplerate": (48000,),
    })
    assert [channel.name for channel in mixer.row("input")][:3] == ["Mic 1/2", "Inst 3", "Inst 4"]
    assert [channel.name for channel in mixer.row("output")][:5] == [
        "Analog 1/2", "Analog 3", "Analog 4", "Analog 5/6", "Phones 7/8"]
    pair = mixer.channel("input", 0)
    assert (pair.width, pair.gain, pair.phantom) == (2, 30, True)
    assert mixer.channel("input", 1).settings.hiz is True
    assert mixer.channel("input", 3).settings.reflevel == "+19dBu"
    assert [mixer.channel("output", index).level for index in range(5)] == [
        -12.0, -20.0, -25.0, SILENT, -18.0]
    assert mixer.send("input", 0, 0) == (-6.0, 0)
    assert (mixer.send("input", 0, 1), mixer.send("input", 0, 2)) == ((-9.0, -100), (-9.0, 100))
    assert mixer.send("input", 1, 4) == (0.0, 0)
    assert mixer.send("playback", 0, 0) == (SILENT, 0)
    assert (mixer.reverb.on, mixer.reverb.kind) == (True, "Old School")
    assert (mixer.main_out().name, mixer.room.dimreduction) == ("Analog 1/2", -20.0)
    # Nothing is switched that the interface does not have.
    assert (mixer.room.speakerb, mixer.room.phones, mixer.room.talksource) == (False, None, None)


def test_a_mark_of_the_recorder_is_taken_for_an_input_and_an_output(mixer):
    marked = [(channel.row, channel.name) for channel in mixer.channels() if channel.record]
    assert marked == [("input", "Vocal Mic")]
    assert reports.absorb(mixer, "/input/1/record", (0,)) is True
    # Either channel of a pair says the strip's mark: the synth on 5/6,
    # the phones on 7/8.
    assert reports.absorb(mixer, "/input/6/record", (1,)) is True
    assert reports.absorb(mixer, "/output/7/record", (1,)) is True
    assert [(channel.row, channel.name) for channel in mixer.channels() if channel.record] == [
        ("input", "Synth"), ("output", "Phones")]
    assert reports.absorb(mixer, "/input/5/record", (0,)) is True
    assert mixer.channel("input", 4).record is False
    # A mark is no part of the mix as it is kept.
    assert reports.absorb(mixer, "/output/8/record", (0,)) is True
    built = reports.desk({"/input/3/record": (1,), "/output/20/record": (1,),
                          "/input/5/record": (0,), "/input/6/record": (1,)})
    # Where a pair's channels differ at once, the first one speaks.
    assert [(channel.row, channel.first) for channel in built.channels() if channel.record] == [
        ("input", 3), ("output", 19)]


def test_where_the_two_channels_of_a_pair_differ_the_first_one_speaks():
    # The order the interface says them in is no matter.
    for said in ({"/input/5/fx": (-10.0,), "/input/6/fx": (-20.0,),
                  "/output/2/volume": (-30.0,), "/output/1/volume": (-12.0,)},
                 {"/input/6/fx": (-20.0,), "/input/5/fx": (-10.0,),
                  "/output/1/volume": (-12.0,), "/output/2/volume": (-30.0,)}):
        mixer = reports.desk(said)
        assert (mixer.channel("input", 4).settings.fx, mixer.channel("output", 0).level) == (
            -10.0, -12.0)
    # The second channel alone is the strip's word too, and single
    # channels keep their own.
    mixer = reports.desk({"/input/6/fx": (-20.0,), "/input/1/fx": (-30.0,),
                          "/input/2/fx": (-40.0,)})
    assert [mixer.channel("input", index).settings.fx for index in (0, 1, 4)] == [
        -30.0, -40.0, -20.0]
    reports.fill(mixer, {"/input/5/fx": (-5.0,), "/input/6/fx": (-6.0,)})
    assert mixer.channel("input", 4).settings.fx == -5.0


def test_a_pair_keeps_the_phase_of_each_of_its_channels(mixer):
    synth, phones = strip(mixer, "input", 4), strip(mixer, "output", 3)
    assert reports.absorb(mixer, "/input/6/phase", (1,)) is True
    assert (synth.phase, synth.phase_right) == (False, True)
    reports.absorb(mixer, "/input/5/phase", (1,))
    reports.absorb(mixer, "/input/6/phase", (0,))
    assert (synth.phase, synth.phase_right) == (True, False)
    reports.absorb(mixer, "/output/8/phase", (1,))
    assert (phones.phase, phones.phase_right) == (False, True)
    # Said at once, in either order, each channel's word stays its own.
    for said in ({"/input/7/phase": (0,), "/input/8/phase": (1,)},
                 {"/input/8/phase": (1,), "/input/7/phase": (0,)}):
        line = strip(reports.desk(said), "input", 5)
        assert (line.phase, line.phase_right) == (False, True)
    # A single channel has one phase, whichever of a pair's places it stands at.
    parted = reports.desk({"/input/5/stereo": (0,), "/input/6/stereo": (0,),
                           "/input/6/phase": (1,)})
    left, right = strip(parted, "input", 4), strip(parted, "input", 5)
    assert (left.phase, left.phase_right, right.phase, right.phase_right) == (
        False, False, True, False)


def test_a_pair_keeps_the_gain_of_each_of_its_channels():
    # The interface carries no gain over to the partner channel: a UCX II
    # was read with 45 dB and 0 dB in one linked pair.
    for said in ({"/input/5/gain": (10.0,), "/input/6/gain": (20.0,)},
                 {"/input/6/gain": (20.0,), "/input/5/gain": (10.0,)}):
        pair = reports.desk(said).channel("input", 4)
        assert (pair.gain, pair.gain_offset) == (10, 10)
    mixer = reports.desk({"/input/5/gain": (10.0,), "/input/6/gain": (20.0,)})
    pair = mixer.channel("input", 4)
    # One channel's word leaves the other's where it is.
    assert reports.absorb(mixer, "/input/5/gain", (4.0,)) is True
    assert (pair.gain, pair.gain_offset) == (4, 16)
    assert reports.absorb(mixer, "/input/6/gain", (4.0,)) is True
    assert (pair.gain, pair.gain_offset) == (4, 0)
    # What goes out comes back as the same two gains.
    pair.gain, pair.gain_offset = 12, -7
    back = reports.desk({path: value.args for path, value in wire.render(mixer).items()})
    assert (back.channel("input", 4).gain, back.channel("input", 4).gain_offset) == (12, -7)
    # Single channels have no second gain.
    single = reports.desk({"/input/1/gain": (30.0,), "/input/2/gain": (40.0,)})
    assert [(single.channel("input", index).gain, single.channel("input", index).gain_offset)
            for index in (0, 1)] == [(30, 0), (40, 0)]


def test_an_interface_that_says_nothing_gives_a_silent_desk():
    mixer = reports.desk({})
    assert (len(mixer.row("input")), len(mixer.row("playback")), len(mixer.row("output"))) == (
        12, 10, 10)
    assert {channel.level for channel in mixer.channels()} == {SILENT}
    assert mixer.room.mainout is None
    out = wire.render(mixer)
    assert {value.args[0] for path, value in out.items() if path.startswith("/mix/")} == {-65.0}


def test_a_report_that_links_or_parts_two_channels_reshapes_the_desk(mixer):
    assert reports.reshapes(mixer, "/input/1/stereo", (1,)) is True
    assert reports.reshapes(mixer, "/input/2/stereo", (1,)) is True
    assert reports.reshapes(mixer, "/input/5/stereo", (0,)) is True
    assert reports.reshapes(mixer, "/output/8/stereo", (0,)) is True
    assert reports.reshapes(mixer, "/playback/20/stereo", (0,)) is True
    # What the strips show already is no news.
    assert reports.reshapes(mixer, "/input/1/stereo", (0,)) is False
    assert reports.reshapes(mixer, "/input/6/stereo", (1,)) is False
    assert reports.reshapes(mixer, "/playback/1/stereo", (1,)) is False
    for path, args in (("/input/1/mute", (1,)), ("/input/21/stereo", (1,)),
                       ("/input/x/stereo", (1,)), ("/mix/1/stereo", (1,)),
                       ("/input/1/stereo", ()), ("/input/1/stereo/more", (1,)), ("", (1,))):
        assert reports.reshapes(mixer, path, args) is False, path


def as_reported(path, value):
    """What the backend says of a value the app wrote: a list's choice
    comes back with its word, everything else as it went."""
    if path.endswith(("type", "reflevel", "/echo/highcut", "/controlroom/mainout")):
        return (*value.args, "word")
    return value.args


def test_what_goes_out_comes_back_the_same():
    source = demo.demo_mixer()
    source.room = replace(source.room, mainout=3, dim=True, mono=True)
    source.press("output", 1, "mute")
    source.press("input", 5, "phase-right")
    source.set_send("input", 4, 6, level=-7.5, pan=-35)
    target = reports.desk({})
    sent = wire.render(source, plain=True)
    never_reported = [path for path, value in sent.items()
                      if not reports.absorb(target, path, as_reported(path, value))]
    assert sorted({path.split("/", 3)[-1] for path in never_reported}) == ["loopback", "name"]
    # A name is the app's: the interface takes it and never says it.
    back = wire.render(target, plain=True)
    assert back.keys() == sent.keys()
    assert {path.split("/", 3)[-1] for path in sent if sent[path] != back[path]} == {"name"}
    assert back["/mix/13/input/5"] == wire.Value("fi", (-7.5, -35))
    assert (back["/controlroom/mainout"], back["/output/3/mute"]) == (
        wire.Value("i", (3,)), wire.Value("i", (1,)))
    assert (back["/input/7/phase"], back["/input/8/phase"]) == (
        wire.Value("i", (0,)), wire.Value("i", (1,)))
