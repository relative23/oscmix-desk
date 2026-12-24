"""``colour =``: how a desk marks a channel. It is the desk's word for the
desktop app and nothing else: the interface has no register for it."""

import pytest

from oscmix_desk import reconcile
from oscmix_desk.config import load_config
from oscmix_desk.errors import ConfigError

DEVICE = "[device]\nname = Fireface UCX II\n\n"


def desk(tmp_path, text):
    path = tmp_path / "routing.conf"
    path.write_text(DEVICE + text)
    return load_config(path)


def test_each_kind_of_channel_can_have_a_colour(tmp_path):
    config = desk(tmp_path, "[input:1]\ncolour = red\n[playback:3]\ncolour = Pink\n"
                            "[output:20]\nmute = no\ncolour = blue\n")
    assert dict(config.colours) == {("input", 1): "red", ("playback", 3): "pink",
                                    ("output", 20): "blue"}
    with pytest.raises(TypeError):
        config.colours["input", 1] = "blue"


def test_a_colour_writes_nothing(tmp_path):
    marked = desk(tmp_path, "[input:1]\ngain = 30\ncolour = red\n[playback:3]\ncolour = grey\n")
    plain = desk(tmp_path, "[input:1]\ngain = 30\n")
    assert marked.channels == plain.channels
    assert reconcile.desired(marked) == reconcile.desired(plain)


@pytest.mark.parametrize(("text", "why"), [
    ("[input:1]\ncolour = purple\n",
     r"\[input:1\] colour: 'purple' is not one of grey, red, orange, yellow, green, blue, pink"),
    ("[input:1]\ncolour =\n", r"\[input:1\] colour: '' is not one of"),
    ("[output:21]\ncolour = red\n", r"\[output:21\] colour: Fireface UCX II has no output 21"),
    ("[eq:input:1]\ncolour = red\n", "unknown option"),
])
def test_what_is_no_colour_of_a_channel_is_refused(tmp_path, text, why):
    with pytest.raises(ConfigError, match=why):
        desk(tmp_path, text)
