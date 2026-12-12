"""What the interface said elsewhere, exported as a config: the text of ``--dump-config``."""

import pytest
from support import signed

from oscmix_desk import reads
from oscmix_desk.discovery import lock_key
from oscmix_desk.journal import journal_path, record_written, stamp
from oscmix_desk.model import Config
from oscmix_desk.reads import DeviceRead, _dump_config, export_of

SERIAL = "00000000"
HEARD = DeviceRead({"/output/1/stereo": (1,), "/output/2/stereo": (1,),
                    "/input/1/stereo": (1,), "/mix/1/input/1": (-12.0, 0),
                    "/output/3/volume": (-20.0,)}, SERIAL, "")


@pytest.fixture
def desk(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text("[device]\nname = Fireface UCX II\n")
    journal = journal_path(path, lock_key("2a39:3fd9", SERIAL))
    journal.parent.mkdir(parents=True, exist_ok=True)
    assert record_written(journal, {"/playback/1/stereo": ("i", (1,)),
                                    "/playback/2/stereo": ("i", (1,)),
                                    "/mix/1/playback/1": ("fi", (-20.0, 0))}, now=1000.0)
    return path


@pytest.mark.parametrize("written", [False, True])
def test_the_export_is_the_command_s_text(desk, monkeypatch, capsys, written):
    config = Config(device_name="Fireface UCX II")
    monkeypatch.setattr(reads, "_read_device", signed(reads._read_device, HEARD))
    assert _dump_config(config, desk, include_written=written) == 0
    text = export_of(HEARD, config, desk, include_written=written)
    assert text == capsys.readouterr().out
    assert "\nlevel = -12.0\n" in text
    assert ("level = -20.0" in text) is written


def test_the_app_s_later_write_counts_with_the_writes(desk):
    text = export_of(HEARD, Config(device_name="Fireface UCX II"), desk, include_written=True,
                     also={"/mix/1/playback/1": ("fi", (-3.0, 0), stamp(2000.0))},
                     also_from="the desktop app's writes")
    assert "\nlevel = -3.0\n" in text
    assert ", the desktop app's writes: what desk last sent" in text
