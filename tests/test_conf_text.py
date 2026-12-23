"""Single options of a desk file changed in its text: what changes, what
stays, and that the service's own parser reads the result as it was meant."""

import configparser

import pytest

from oscmix_desk.conftext import stated, with_options

DESK = """\
# My desk, 2026.
[device]
name = Fireface UCX II   # the one on the rack

[desk]
; how the matrix starts
base = keep
enforce=apply  ; for now

# The phones.
[output:7]
volume = -20.0
"""


def read(text):
    """The text as the service's parser reads it."""
    parser = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=("#", ";"))
    parser.read_string(text)
    return {section: dict(parser[section]) for section in parser.sections()}


def test_an_option_the_file_has_changes_in_its_line_alone():
    assert with_options(DESK, "desk", {"enforce": "watch"}) == DESK.replace(
        "enforce=apply  ; for now", "enforce=watch  ; for now")


def test_a_new_option_follows_the_last_one_of_its_section():
    assert with_options(DESK, "desk", {"peak-safe": "true"}) == DESK.replace(
        "enforce=apply  ; for now\n", "enforce=apply  ; for now\npeak-safe = true\n")


def test_several_options_change_at_once_and_new_ones_keep_their_order():
    changed = with_options(DESK, "desk", {"peak-safe": "true", "base": "daw", "zeta": "1"})
    assert changed == DESK.replace("base = keep", "base = daw").replace(
        "; for now\n", "; for now\npeak-safe = true\nzeta = 1\n")


def test_an_option_is_taken_out_with_its_line():
    assert with_options(DESK, "desk", {"base": None}) == DESK.replace("base = keep\n", "")


def test_the_last_option_can_go_while_another_comes():
    assert with_options(DESK, "desk", {"enforce": None, "base": "daw", "peak-safe": "true"}) == (
        DESK.replace("base = keep\nenforce=apply  ; for now\n", "base = daw\npeak-safe = true\n"))


def test_taking_out_what_is_not_there_changes_nothing():
    assert with_options(DESK, "desk", {"peak-safe": None}) == DESK
    assert with_options(DESK, "remote", {"listen": None}) == DESK


def test_a_section_the_file_lacks_is_added_at_the_end_after_a_blank_line():
    added = "\n[remote]\nenabled = true\nclients = 192.168.1.20\n"
    options = {"enabled": "true", "listen": None, "clients": "192.168.1.20"}
    assert with_options(DESK, "remote", options) == DESK + added
    assert with_options(DESK + "\n", "remote", options) == DESK + added


def test_a_file_without_a_last_line_end_gets_one():
    assert with_options("[desk]\nbase = keep", "desk", {"peak-safe": "true"}) == (
        "[desk]\nbase = keep\npeak-safe = true\n")
    assert with_options("[desk]\nbase = keep", "remote", {"enabled": "true"}) == (
        "[desk]\nbase = keep\n\n[remote]\nenabled = true\n")


def test_a_file_of_one_line_or_many_without_a_last_line_end_gets_one():
    assert with_options("[desk]", "desk", {"base": "daw"}) == "[desk]\nbase = daw\n"
    text = "[desk]\r\nbase = keep\r\n# the end"
    assert with_options(text, "remote", {"enabled": "true"}) == (
        text + "\r\n\r\n[remote]\r\nenabled = true\r\n")


def test_an_empty_file_begins_with_the_section():
    assert with_options("", "desk", {"base": "daw"}) == "[desk]\nbase = daw\n"


def test_a_section_without_an_option_takes_one_after_its_header():
    assert with_options("[desk]\n# nothing yet\n[pin]\n", "desk", {"base": "daw"}) == (
        "[desk]\nbase = daw\n# nothing yet\n[pin]\n")


def test_windows_line_ends_stay():
    text = "[desk]\r\nbase = keep\r\n"
    assert with_options(text, "desk", {"base": "daw", "peak-safe": "true"}) == (
        "[desk]\r\nbase = daw\r\npeak-safe = true\r\n")
    assert with_options(text, "remote", {"enabled": "true"}) == (
        "[desk]\r\nbase = keep\r\n\r\n[remote]\r\nenabled = true\r\n")


def test_a_value_over_several_lines_is_replaced_whole_and_its_comments_stay():
    text = "[remote]\nclients = 10.0.0.1,\n  # the tablet\n  10.0.0.2\nmeters = true\n"
    assert read(text)["remote"]["clients"] == "10.0.0.1,\n10.0.0.2"
    assert with_options(text, "remote", {"clients": "10.0.0.3"}) == (
        "[remote]\nclients = 10.0.0.3\n  # the tablet\nmeters = true\n")
    assert with_options(text, "remote", {"clients": None}) == (
        "[remote]\n  # the tablet\nmeters = true\n")


def test_a_new_option_does_not_become_part_of_a_long_value():
    text = "[remote]\nclients = 10.0.0.1,\n  10.0.0.2\n"
    changed = with_options(text, "remote", {"meters": "false"})
    assert changed == text + "meters = false\n"
    assert read(changed)["remote"] == {"clients": "10.0.0.1,\n10.0.0.2", "meters": "false"}


@pytest.mark.parametrize(("line", "changed"), [
    ("Base = keep", "Base = daw"),
    ("base: keep", "base: daw"),
    ("base =", "base = daw"),
    ("base =   # none", "base =   daw   # none"),
    ("  base = keep", "  base = daw"),
    ("base:", "base: daw"),
    ("base = ", "base = daw "),
    ("base = keep \t", "base = daw \t"),
    ("base = keep  # why  ", "base = daw  # why  "),
], ids=["case", "colon", "empty", "empty-with-comment", "indented", "empty-colon",
        "empty-with-a-blank", "blanks-behind", "blanks-behind-a-comment"])
def test_a_line_keeps_how_it_was_written(line, changed):
    assert with_options("[desk]\n%s\n" % line, "desk", {"base": "daw"}) == (
        "[desk]\n%s\n" % changed)


def test_the_same_option_of_another_section_is_left_alone():
    text = "[output:3]\nvolume = -10.0\n[output:4]\nvolume = -12.0\n"
    assert with_options(text, "output:4", {"volume": "-6.0"}) == (
        "[output:3]\nvolume = -10.0\n[output:4]\nvolume = -6.0\n")


def test_a_channel_is_found_however_its_number_is_spaced():
    text = "[output: 4]\nvolume = -12.0\n"
    assert with_options(text, "output:4", {"volume": "-6.0"}) == "[output: 4]\nvolume = -6.0\n"


def test_a_commented_section_is_no_section():
    text = "[desk]\nbase = keep\n#[remote]\n#enabled = true\n"
    assert with_options(text, "remote", {"enabled": "true"}) == (
        text + "\n[remote]\nenabled = true\n")


def test_a_section_says_what_its_options_are_without_comments():
    text = ("[remote]\nEnabled = yes  ; on\n"
            "clients = 10.0.0.1,\n  # the tablet\n  10.0.0.2  # it\n"
            "listen:\n[desk]\nbase = daw\n[ output : 3 ]\nmirror = 1/2\n")
    assert stated(text, "remote") == {
        "enabled": "yes", "clients": "10.0.0.1, 10.0.0.2", "listen": ""}
    assert stated(text, "desk") == {"base": "daw"}
    assert stated(text, "pin") == {}


def test_a_channel_s_section_is_read_however_its_number_is_spaced():
    assert stated("[output: 3]\nmirror = 1/2\n", "output:3") == {"mirror": "1/2"}
