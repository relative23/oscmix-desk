"""What a client of the OSC remote control may ask for.

The backend sends on whatever number it is given, so a wrong one has to end here. Addresses,
types and values are written out as a control surface sends them and as oscmix takes them.
"""

import math
import random
import struct

import pytest

from oscmix_desk.devices import device_for_name
from oscmix_desk.numeric import expected_report
from oscmix_desk.osc import decode_osc, encode_osc, iter_osc_messages
from oscmix_desk.registers import register_at
from oscmix_desk.remote import packets
from oscmix_desk.remotecommands import read_commands, surface

UCX2 = surface(device_for_name("Fireface UCX II"))
VOLUME = encode_osc("/output/1/volume", "f", -20.0)


def ask(path, tags="", *args, phantom=False):
    """The one message a client's message becomes; None where it asks for nothing."""
    read = read_commands(encode_osc(path, tags, *args), UCX2, phantom=phantom)
    assert read.refused == ()
    assert len(read.accepted) <= 1
    return read.accepted[0] if read.accepted else None


def refusal(path, tags="", *args):
    """Why a client's message is not passed on."""
    read = read_commands(encode_osc(path, tags, *args), UCX2, phantom=False)
    assert read.accepted == ()
    ((named, why),) = read.refused
    assert named == path
    return why


@pytest.mark.parametrize(("path", "tags", "args", "becomes"), [
    ("/output/1/volume", "f", (-20.0,), ("f", (-20.0,))),
    ("/output/20/volume", "i", (-20,), ("f", (-20.0,))),
    ("/output/1/volume", "f", (6.0,), ("f", (6.0,))),
    ("/output/1/mute", "f", (1.0,), ("i", (1,))),
    ("/output/1/pan", "f", (-33.4,), ("i", (-33,))),
    ("/input/1/gain", "f", (75.0,), ("f", (75.0,))),
    ("/input/1/name", "s", ("Vocal",), ("s", ("Vocal",))),
    ("/input/1/name", "s", ("elevenchars",), ("s", ("elevenchars",))),
    ("/input/1/eq/band1freq", "f", (80.4,), ("i", (80,))),
    ("/reverb/predelay", "f", (40.0,), ("i", (40,))),
    ("/reverb/volume", "f", (-6.0,), ("f", (-6.0,))),
    ("/output/3/stereo", "i", (1,), ("i", (1,))),
    ("/playback/3/mute", "i", (0,), ("i", (0,))),
    ("/mix/1/input/20", "fi", (0.0, 0), ("fi", (0.0, 0))),
    ("/mix/20/playback/3", "ff", (6.0, 12.6), ("fi", (6.0, 13))),
    ("/mix/1/input/2", "f", (-12.0,), ("f", (-12.0,))),
    ("/mix/1/input/2", "fi", (-12.0, -100), ("fi", (-12.0, -100))),
    ("/mix/1/input/2", "fi", (-12.0, 100), ("fi", (-12.0, 100))),
    ("/input/19/record", "f", (1.0,), ("i", (1,))),
    ("/output/3/record", "i", (0,), ("i", (0,))),
    ("/input/19/playchan", "f", (60.0,), ("i", (60,))),
    ("/output/3/playchan", "i", (0,), ("i", (0,))),
    ("/durec/file", "f", (3.0,), ("i", (3,))),
    ("/controlroom/mainout", "i", (-1,), ("i", (-1,))),
    ("/controlroom/mainout", "s", ("None",), ("i", (-1,))),
    ("/output/1/reflevel", "s", ("+13dBu",), ("i", (1,))),
    ("/output/1/reflevel", "s", ("+13DBU",), ("i", (1,))),
])
def test_a_value_is_passed_on_in_the_registers_own_type(path, tags, args, becomes):
    sent = ask(path, tags, *args)
    assert sent == (path, *becomes)
    assert [type(value) for value in sent[2]] == [type(value) for value in becomes[1]]
    assert decode_osc(encode_osc(*sent[:2], *sent[2]))[0] == path


@pytest.mark.parametrize("path", ["/output/1/volume", "/mix/1/input/2", "/mix/1/playback/2",
                                  "/echo/volume", "/reverb/volume"])
def test_a_level_below_its_scale_is_silence_and_one_above_it_is_refused(path):
    assert ask(path, "f", -math.inf) == (path, "f", (-65.0,))
    assert ask(path, "f", -65.5) == (path, "f", (-65.0,))
    assert ask(path, "f", -65.0) == (path, "f", (-65.0,))
    for loud in (6.5, 127.0, math.inf, math.nan):
        assert refusal(path, "f", loud)


@pytest.mark.parametrize(("path", "tags", "args"), [
    ("/output/1/pan", "i", (101,)),
    ("/output/1/pan", "i", (-101,)),
    ("/mix/1/input/2", "fi", (0.0, 101)),
    ("/mix/1/input/2", "fi", (0.0, -101)),
    ("/mix/1/input/2", "", ()),
    ("/mix/1/input/2", "fif", (0.0, 0, 0.0)),
    ("/mix/1/input/2", "s", ("loud",)),
    ("/mix/1/input/2", "fs", (0.0, "left")),
    ("/input/1/gain", "f", (75.5,)),
    ("/input/3/gain", "f", (-0.5,)),
    ("/input/3/gain", "f", (24.5,)),
    ("/output/1/mute", "f", (0.5,)),
    ("/output/1/mute", "i", (2,)),
    ("/output/1/mute", "i", (-1,)),
    ("/output/1/mute", "", ()),
    ("/output/1/mute", "ii", (1, 1)),
    ("/output/1/mute", "s", ("on",)),
    ("/output/1/volume", "s", ("-20",)),
    ("/output/1/volume", "", ()),
    ("/output/1/pan", "f", (math.nan,)),
    ("/reverb/predelay", "i", (70000,)),
    ("/input/1/name", "s", ("twelve chars",)),
    ("/input/1/name", "s", ("a\nb",)),
    ("/input/1/name", "i", (1,)),
    ("/controlroom/mainout", "i", (10,)),
    ("/controlroom/mainout", "i", (-2,)),
    ("/controlroom/mainout", "s", ("Bathroom",)),
    ("/controlroom/mainout", "f", (0.5,)),
    ("/durec/file", "i", (-1,)),
    ("/durec/play", "i", (2,)),
])
def test_a_value_the_register_does_not_hold_is_refused(path, tags, args):
    assert refusal(path, tags, *args)


@pytest.mark.parametrize(("path", "tags", "args", "named"), [
    ("/output/1/mute", "i", (2,), "0 or 1, got 2"),
    ("/output/1/mute", "ii", (1, 1), "one value, got 2"),
    ("/output/1/mute", "s", ("on",), "'on'"),
    ("/mix/1/input/2", "fi", (7.0, 0), "7 out of range -65"),
    ("/mix/1/input/2", "fi", (0.0, 101), "101 out of range -100..100"),
    ("/mix/1/input/2", "fif", (0.0, 0, 0.0), "got 3 values"),
    ("/input/1/gain", "f", (75.5,), "75.5 out of range 0"),
    ("/output/1/reflevel", "s", ("loud",), "+4dBu, +13dBu, +19dBu"),
    ("/output/1/reflevel", "i", (9,), "0, 1, 2"),
])
def test_a_refusal_names_what_came_and_what_the_register_holds(path, tags, args, named):
    """The service's log is all that whoever sets up a control surface sees of it."""
    assert named in refusal(path, tags, *args)


def test_what_the_interface_reports_at_the_ends_of_a_range_can_be_sent_back():
    """A surface returns a report as it came: 9.9 as the next float above it."""
    path = "/input/1/eq/band1q"
    reported = expected_report(9.9, register_at(UCX2, path))
    assert reported != 9.9
    assert ask(path, "f", reported) == (path, "f", (reported,))


@pytest.mark.parametrize("path", [
    "/output/0/volume", "/output/21/volume", "/output/01/volume", "/output/x/volume",
    "/mix/21/input/1", "/mix/1/input/21", "/mix/1/input/0", "/mix/1/input/02",
    "/mix/1/playback/21", "/mix/1/output/2", "/input/9/gain", "/input/3/48v",
    "/output/1/roar", "/output/1", "/output/1/volume/2", "/register", "/register/1",
    "/output/*/volume", "/output/{1,2}/volume", "/refresh/", "/", "", "volume",
])
def test_an_address_the_interface_does_not_have_is_refused(path):
    assert "no such address" in refusal(path, "f", 0.0)


@pytest.mark.parametrize("path", ["/clock/source", "/clock/samplerate", "/hardware/ccmix",
                                  "/hardware/standalonemidi"])
def test_the_clock_and_the_hardware_options_stay_the_desk_files(path):
    assert "desk's file" in refusal(path, "i", 1)


def test_a_recording_is_never_deleted():
    assert "asks first" in refusal("/durec/delete", "i", 1)


def test_phantom_power_waits_for_a_word_in_the_desk():
    assert "phantom = true" in refusal("/input/1/48v", "i", 1)
    assert "phantom = true" in refusal("/input/2/48v", "i", 0)
    assert ask("/input/1/48v", "f", 1.0, phantom=True) == ("/input/1/48v", "i", (1,))
    assert ask("/output/1/mute", "i", 1, phantom=True) == ("/output/1/mute", "i", (1,))


@pytest.mark.parametrize("path", ["/refresh", "/durec/play", "/durec/stop", "/durec/record"])
def test_a_key_acts_when_it_is_pressed_and_not_when_it_is_let_go(path):
    assert ask(path) == (path, "", ())
    assert ask(path, "f", 1.0) == (path, "", ())
    assert ask(path, "f", 0.0) is None


def bundle(*messages):
    return b"#bundle\0" + bytes(8) + b"".join(
        struct.pack(">i", len(message)) + message for message in messages)


def test_a_refused_message_leaves_the_others_of_its_bundle():
    read = read_commands(bundle(encode_osc("/output/1/volume", "f", 127.0),
                                encode_osc("/output/1/mute", "i", 1),
                                encode_osc("/nowhere", "i", 1),
                                encode_osc("/durec/play", "i", 0),
                                encode_osc("/output/2/mute", "i", 0)), UCX2, phantom=False)
    assert read.accepted == (("/output/1/mute", "i", (1,)), ("/output/2/mute", "i", (0,)))
    assert [path for path, _why in read.refused] == ["/output/1/volume", "/nowhere"]


def test_the_values_without_an_argument_are_a_keys_two_states():
    def key(tag):
        return read_commands(b"/output/1/mute\0\0," + tag + b"\0\0", UCX2, phantom=False)

    assert key(b"T").accepted == (("/output/1/mute", "i", (1,)),)
    assert key(b"F").accepted == (("/output/1/mute", "i", (0,)),)
    with pytest.raises(ValueError, match="N"):
        key(b"N")


def test_a_packet_that_is_no_osc_to_its_end_is_refused_whole():
    good = encode_osc("/output/1/mute", "i", 1)
    for packet in (b"hello", good[:-4], bundle(good)[:-4], bundle(good, b"rubbish!")):
        with pytest.raises(ValueError, match=r"."):
            read_commands(packet, UCX2, phantom=False)


def test_no_packet_does_worse_than_be_refused():
    """Whatever arrives at an open port ends as a value in range, a refusal or a ValueError."""
    dice = random.Random(20261223)
    seeds = [encode_osc("/output/1/volume", "f", -20.0), encode_osc("/input/1/name", "s", "Mic"),
             encode_osc("/mix/1/input/2", "fi", 0.0, 0),
             bundle(encode_osc("/output/1/mute", "i", 1), encode_osc("/durec/file", "i", 2))]
    for _ in range(4000):
        packet = bytearray(dice.choice(seeds))
        for _ in range(dice.randint(1, 3)):
            packet[dice.randrange(len(packet))] = dice.randrange(256)
        try:
            read = read_commands(bytes(packet[:dice.randint(0, len(packet) + 8)]), UCX2,
                                 phantom=False)
        except ValueError:
            continue
        for path, tags, args in read.accepted:
            assert len(tags) == len(args)
            assert not path.endswith("48v")
            assert all(not isinstance(value, float) or -65.0 <= value <= 75.0 for value in args)


def test_a_report_longer_than_a_packet_is_split_between_its_messages():
    small = [encode_osc("/output/%d/volume" % number, "f", -20.0) for number in range(1, 21)] * 8
    told = list(packets(small))
    assert len(told) > 1
    assert all(len(packet) <= 1400 for packet in told)
    assert len(told[0]) > 1300  # each is filled before the next is begun
    assert [raw for packet in told for raw in iter_osc_messages(packet)] == small
    assert all(packet[:16] == b"#bundle\0" + b"\0" * 7 + b"\1" for packet in told)


def test_a_packet_is_filled_to_its_last_byte():
    # Sixteen bytes of the bundle, four before each message.
    messages = [b"a" * 684, b"b" * 692]
    assert [len(packet) for packet in packets(messages)] == [1400]
    assert [len(packet) for packet in packets([b"a" * 684, b"b" * 696])] == [704, 716]


def test_a_message_too_long_for_a_packet_goes_alone():
    long = encode_osc("/input/1/name", "s", "x" * 2000)
    assert [list(iter_osc_messages(packet)) for packet in packets([VOLUME, long, VOLUME])] == [
        [VOLUME], [long], [VOLUME]]
    assert list(packets([])) == []
