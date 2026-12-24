"""A refused value names where it stands, and a warning names sections that exist.

The wording of a refusal is free. The section and the option in it are not: they are what a
reader looks for in the file, and a list of alternatives that would not load is worse than none.
"""

import configparser
from dataclasses import replace

import pytest

from oscmix_desk import sections
from oscmix_desk.config import load_config
from oscmix_desk.devices import UCX2
from oscmix_desk.errors import ConfigError
from oscmix_desk.registers import Register, VerifyClass


@pytest.fixture
def refused(tmp_path):
    """The words a desk of the given text is refused with."""
    def load(text):
        path = tmp_path / "routing.conf"
        path.write_text(text)
        with pytest.raises(ConfigError) as fault:
            load_config(path, strict=True)
        return str(fault.value)
    return load


ROUTE = {"playback": "1/2", "output": "1/2"}


@pytest.mark.parametrize("option", ["playback", "output", "level", "volume", "stereo", "pan"])
def test_a_route_s_value_that_cannot_be_read_is_named_with_its_route(refused, option):
    values = {**ROUTE, option: "nonsense"}
    text = "[route:main]\n" + "".join("%s = %s\n" % pair for pair in values.items())
    said = refused(text)
    assert "[route:main] %s: " % option in said
    assert "'nonsense'" in said


@pytest.mark.parametrize(("section", "option"), [
    ("echo", "delay"), ("echo", "type"), ("eq:input:3", "band1freq"), ("eq:input:3", "enabled"),
    ("input:1", "gain"), ("output:3", "reflevel")])
def test_a_register_s_value_that_cannot_be_read_is_named_with_its_section(refused, section,
                                                                          option):
    assert "[%s] %s: " % (section, option) in refused(
        "[%s]\n%s = nonsense\n" % (section, option))


@pytest.mark.parametrize("section", ["device", "desk", "osc", "route:main", "input:3", "echo",
                                     "eq:input:3"])
def test_an_option_nobody_knows_is_named_with_its_section(refused, section):
    said = refused("[%s]\nflavour = sweet\n" % section)
    assert "[%s]: " % section in said
    assert "flavour" in said


def test_a_mirror_that_names_no_output_is_named_with_its_section(refused):
    assert "[output:3]" in refused("[output:3]\nmirror = nonsense\n")


def test_a_channel_beyond_the_interface_is_found_after_one_it_says_nothing_of(tmp_path,
                                                                             monkeypatch):
    """A capability the device's table does not list is passed over; the next one is not."""
    channels = {name: found for name, found in UCX2.channels.items() if name != "playback"}
    monkeypatch.setattr("oscmix_desk.config.device_for_name",
                        lambda _name: replace(UCX2, channels=channels))
    path = tmp_path / "routing.conf"
    path.write_text("[route:main]\nplayback = 1/2\noutput = 41/42\n")
    with pytest.raises(ConfigError, match=r"\[route:main\] output: channel 41 does not exist"):
        load_config(path)


def test_every_section_the_warning_offers_is_one_a_desk_can_use(refused, tmp_path):
    said = refused("[someday]\nvalue = 1\n")
    offered = said[said.index("(known: ") + len("(known: "):said.rindex(")")].split(", ")
    assert offered[0] == "[device]"
    assert {"[desk]", "[osc]", "[pin]", "[route:<name>]", "[input:<n>]", "[output:<n>]",
            "[playback:<n>]", "[echo]", "[reverb]", "[eq:input:<n>]",
            "[roomeq:output:<n>]"} < set(offered)
    route = "playback = 1/2\noutput = 1/2\n"
    path = tmp_path / "offered.conf"
    for name in offered:
        header = name.replace("<name>", "main").replace("<n>", "1")
        path.write_text(header + "\n" + (route if "route" in header else ""))
        load_config(path, strict=True)


def test_phantom_power_is_explained_where_it_is_asked_for_and_nowhere_else(refused):
    assert "phantom" in refused("[input:1]\n48v = on\n")
    for text in ("[input:1]\nflavour = sweet\n", "[output:1]\n48v = on\n"):
        said = refused(text)
        assert "phantom" not in said
        assert said.endswith(")"), "nothing follows the list of options"


def test_a_number_without_a_unit_is_asked_for_without_one(refused):
    assert refused("[echo]\nfeedback = loud\n").endswith("'loud' is not a number")
    assert refused("[input:1]\ngain = loud\n").endswith("'loud' is not a number in dB")


def test_a_bare_number_is_refused_in_the_bounds_it_was_given_in(refused):
    """Room EQ's delay takes the backend's own units or milliseconds, ten to a unit."""
    assert "42" in refused("[roomeq:output:1]\ndelay = 43 ms\n")
    bare = refused("[roomeq:output:1]\ndelay = 5\n")
    assert "4.2" in bare
    assert "ms" not in bare


def test_a_family_the_device_only_reports_is_refused_as_that():
    """No family of the UCX II is like this today; Room EQ was until 0.6.0."""
    device = replace(UCX2, registers=(
        *UCX2.registers, Register("/input/{ch}/tuner/note", "i", VerifyClass.VERIFIABLE, "input")))
    parser = configparser.ConfigParser()
    parser.read_string("[tuner:input:1]\nnote = 3\n")
    with pytest.raises(ConfigError, match="cannot be set"):
        sections._parse_nested_section(parser, "tuner:input:1", device)
    assert sections._parse_nested_section(parser, "tuner:input:1", None) == []
    assert sections._parse_nested_section(parser, "tuner:input:1", UCX2) == []
