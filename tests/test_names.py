"""`name = Vocal` in `[input:N]` and `[output:N]`: what is taken, written, kept and exported.

The backend copies eleven bytes of a name and reports none, so the row is WRITE_ONLY with a
TEXT domain and REMEMBER: a start or switch writes the declared name, a reload leaves the one
on the interface alone, and nothing ever confirms it (the words: tests/backend_writes.py).
"""

import pytest
from backend_doubles import RecordingBackend
from support import routing_conf

from oscmix_desk import dump, routing
from oscmix_desk.config import load_config
from oscmix_desk.devices import UCX2
from oscmix_desk.errors import ConfigError
from oscmix_desk.model import ChannelSetting
from oscmix_desk.names import name_value, spelled_name
from oscmix_desk.reconcile import policy_for
from oscmix_desk.registers import PIN, REMEMBER, TEXT, WRITE_ONLY, register_at
from oscmix_desk.verify import register_ever_reported


@pytest.mark.parametrize("path", ["/input/1/name", "/input/20/name", "/output/20/name"])
def test_the_row_is_a_remembered_write_only_text(path):
    row = register_at(UCX2, path)
    assert (row.tags, row.verify, row.domain, row.policy) == ("s", WRITE_ONLY, TEXT, REMEMBER)
    assert register_ever_reported(path, UCX2) is False


@pytest.mark.parametrize("name", ["V", "Vocal", "Git DI L/R", "elevenchars", "a~!", "#1", "Mic;2"])
def test_a_name_the_interface_keeps_whole_is_taken(name):
    assert name_value(name) == name


@pytest.mark.parametrize("name", ["", " ", "twelve chars", " Vocal", "Vocal ", "a\nb", "a\tb",
                                  "Gr\N{LATIN SMALL LETTER U WITH DIAERESIS}n", "\x7f", "Vocal\n",
                                  5, None])
def test_a_name_it_would_cut_or_change_is_refused(name):
    with pytest.raises(ValueError, match="1 to 11 characters of plain ASCII"):
        name_value(name)


@pytest.mark.parametrize("name", ["#1", ";x", "Mic #2", "a ;b"])
def test_a_name_the_file_would_cut_as_a_comment_is_not_spelled(name):
    with pytest.raises(ValueError, match="begins a comment"):
        spelled_name(name)


@pytest.mark.parametrize("name", ["Mic#2", "a;b", "Git DI L/R", "= x", "100%", "%(a)s", "[x]"])
def test_a_spelled_name_is_read_back_from_the_file(tmp_path, name):
    config = load_config(routing_conf(tmp_path, "[input:3]\nname = %s\n" % spelled_name(name)))
    assert config.channels == (ChannelSetting("input", 3, "name", name),)


def test_a_declared_name_is_written_as_a_string(tmp_path):
    config = load_config(routing_conf(
        tmp_path, "[input:1]\nname = Vocal\n[output:20]\nname = Git DI L/R\n"))
    backend = RecordingBackend()
    routing.apply_routing(config, backend)
    assert backend.sent == [("/input/1/name", "s", ("Vocal",)),
                            ("/output/20/name", "s", ("Git DI L/R",))]


@pytest.mark.parametrize("raw", ["twelve chars", "Gr\N{LATIN SMALL LETTER U WITH DIAERESIS}n", ""])
def test_a_file_with_a_name_the_interface_cannot_keep_is_refused(tmp_path, raw):
    with pytest.raises(ConfigError, match=r"\[input:3\] name: '.*' cannot be kept"):
        load_config(routing_conf(tmp_path, "[input:3]\nname = %s\n" % raw))


def test_a_playback_channel_has_no_name_on_the_interface(tmp_path):
    with pytest.raises(ConfigError, match="name"):
        load_config(routing_conf(tmp_path, "[playback:3]\nname = DAW\n"))


def test_a_name_can_be_pinned(tmp_path):
    config = load_config(routing_conf(
        tmp_path, "[input:1]\nname = Vocal\n[pin]\ninput.name = pin\n"))
    assert policy_for("/input/1/name", UCX2, config.policies) is PIN
    assert policy_for("/output/1/name", UCX2, config.policies) is REMEMBER


def test_an_export_says_where_a_name_comes_from_and_leaves_out_one_the_file_cannot_hold():
    warnings = []
    channels = dump.channels_from_observed(
        {"/input/1/name": ("Vocal",), "/input/2/name": ("Mic #2",)}, UCX2, warnings)
    assert channels == (ChannelSetting("input", 1, "name", "Vocal"),)
    assert warnings == [("/input/2/name: a # or ; after a space begins a comment in the file: "
                         "'Mic #2'; omitted")]
    lines = dump._channel_sections(_only(channels), UCX2)
    assert lines == [
        "[input:1]", "# name = Vocal   # as last written: the device never reports it", ""]
    assert dump._channel_sections(_only(channels), UCX2, capture=True) == [
        "[input:1]", "name = Vocal", ""]


def _only(channels):
    from oscmix_desk.model import Config
    return Config(device_name="Fireface UCX II", usb_id="2a39:3fd9", channels=channels)
