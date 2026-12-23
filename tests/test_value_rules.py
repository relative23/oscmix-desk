"""Rules between values, routes and files that one example each decides."""

from dataclasses import replace

import pytest

from oscmix_desk.autogain import validate_autogain
from oscmix_desk.deskfiles import check_edit, open_file, save_edit
from oscmix_desk.devices import UCX2
from oscmix_desk.discovery import usb_revision
from oscmix_desk.errors import ConfigError
from oscmix_desk.model import ChannelSetting, Config, Route, validate_route_pan
from oscmix_desk.numeric import equal_float, number_value
from oscmix_desk.registers import PIN, register_at


def route(name, source, output, **said):
    return Route(name, playback=source, output=output, **said)


def test_a_balance_does_not_clash_with_a_mono_route_elsewhere():
    """Each pair's link is its own: one linked and one single pair are no contradiction."""
    validate_route_pan((route("wide", (1, 2), (1, 2), pan=20),
                        Route("talk", input=(5,), output=(7,)),
                        Route("hall", input=(6,), output=(8,))))


def test_a_contradicted_balance_is_found_after_a_send_without_one():
    with pytest.raises(ValueError, match="disagree on level/pan"):
        validate_route_pan((route("plain", (1, 2), (5, 6)),
                            route("left", (3, 4), (5, 6), pan=20),
                            route("right", (3, 4), (5, 6), pan=30)))


def auto(channel, value=True):
    return ChannelSetting("input", channel, "autoset", value)


GAIN = ChannelSetting("input", 1, "gain", 30.0)
VOLUME = ChannelSetting("output", 1, "volume", -10.0)
PINNED = {("input", "gain"): PIN}


def test_an_output_s_setting_does_not_hide_the_inputs_after_it():
    with pytest.raises(ConfigError, match="conflicts with declared AutoSet"):
        validate_autogain(Config(channels=(VOLUME, auto(1), GAIN), policies=PINNED))


def test_a_playback_route_does_not_hide_the_mono_input_after_it():
    """Input 1 alone is routed, so AutoSet on input 2 does not reach its gain."""
    mono = Route("talk", input=(1,), output=(5,))
    channels = (GAIN, auto(2))
    validate_autogain(Config(routes=(route("main", (1, 2), (1, 2)), mono), channels=channels,
                             policies=PINNED))
    with pytest.raises(ConfigError, match="conflicts with declared AutoSet"):
        validate_autogain(Config(channels=channels, policies=PINNED))


def test_a_register_with_one_bound_is_held_to_it():
    gain = register_at(UCX2, "/input/1/gain")
    assert number_value(75.0, replace(gain, lo=None)) == 75.0
    with pytest.raises(ValueError, match="out of range"):
        number_value(75.1, replace(gain, lo=None))


def test_noise_far_below_a_step_is_no_difference_even_from_zero():
    """A relative tolerance alone allows nothing around zero."""
    volume = register_at(UCX2, "/output/1/volume")
    assert equal_float(0.0, 0.000005, volume)
    assert not equal_float(0.0, 0.1, volume)


def test_a_device_whose_name_cannot_be_read_does_not_hide_the_next(tmp_path):
    for name, product, release in (("1-1", None, "0100"), ("1-2", "UCX II (12345678)", "0301")):
        entry = tmp_path / name
        entry.mkdir()
        (entry / "idVendor").write_text("2a39\n")
        (entry / "idProduct").write_text("3fd9\n")
        (entry / "bcdDevice").write_text(release + "\n")
        if product:
            (entry / "product").write_text("Fireface %s\n" % product)
    assert usb_revision("2a39:3fd9", tmp_path, serial="12345678") == "3.01"


@pytest.fixture
def large(tmp_path):
    """A desk for an interface with 30 outputs, and a profile that uses the last two."""
    path = tmp_path / "routing.conf"
    path.write_text("[device]\nname = Fireface 802\n")
    (tmp_path / "profiles").mkdir()
    (tmp_path / "profiles" / "late.conf").write_text(LAST)
    return path


LAST = "[route:last]\nplayback = 1/2\noutput = 29/30\n"


def test_an_edited_profile_is_judged_for_its_own_interface(large):
    louder = LAST + "level = -3\n"
    assert check_edit("late", louder, large).refusal == ""
    assert save_edit("late", open_file("late", large), louder, large).refusal == ""
    assert (large.parent / "profiles" / "late.conf").read_text() == louder


def test_an_edit_of_it_that_loads_only_in_part_is_refused_for_its_own_interface(large):
    part = LAST + "[someday]\nvalue = 1\n"
    assert "ignore a part" in check_edit("late", part, large).refusal
    with pytest.raises(ConfigError, match="ignore a part"):
        save_edit("late", open_file("late", large), part, large)
    assert (large.parent / "profiles" / "late.conf").read_text() == LAST


def test_a_profile_may_not_say_what_only_the_main_desk_says(large):
    said = "[desk]\nenforce = watch\n"
    assert check_edit(None, large.read_text() + said, large).refusal == ""
    assert "enforce" in check_edit("late", LAST + said, large).refusal
