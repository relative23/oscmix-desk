"""A capture of reports heard elsewhere: what the desktop app saves as a profile.

The app has heard the interface already; it hands what it heard, and the playback values it
wrote itself, to the service's capture. The profile is the one ``--capture`` makes, and of a
playback cell both the journal and the app wrote the later write counts.
"""

from support import signed

from oscmix_desk import reads
from oscmix_desk.discovery import lock_key
from oscmix_desk.journal import journal_path, record_written, stamp
from oscmix_desk.model import Config
from oscmix_desk.profiles import load_profile, save_capture
from oscmix_desk.reads import DeviceRead, capture_of, capture_text

SERIAL = "00000000"
APP = "the desktop app's writes"
#: A playback pair on an output pair, as the device reports the links.
LINKS = {"/output/1/stereo": (1,), "/output/2/stereo": (1,), "/input/1/stereo": (1,),
         "/output/5/stereo": (1,), "/output/6/stereo": (1,)}
PAIR = {"/playback/1/stereo": ("i", (1,)), "/playback/2/stereo": ("i", (1,))}


def desk(tmp_path):
    path = tmp_path / "routing.conf"
    path.write_text("[device]\nname = Fireface UCX II\n")
    return path


def reading(**registers):
    return DeviceRead({**LINKS, **registers}, SERIAL, "")


def journal_of(path, written, seconds):
    journal = journal_path(path, lock_key("2a39:3fd9", SERIAL))
    journal.parent.mkdir(parents=True, exist_ok=True)
    assert record_written(journal, written, now=seconds)
    return journal


def playback_level(text, tmp_path, path):
    save_capture("taken", text, path)
    routes = [route for route in load_profile("taken", path).routes if route.playback]
    assert [route.source for route in routes] == [("playback", (1, 2))]
    return routes[0].level


def test_the_reports_heard_become_the_profile_the_command_would_make(tmp_path):
    path = desk(tmp_path)
    text = capture_of(reading(**{"/mix/5/input/1": (-12.0, 0), "/output/3/volume": (-20.0,)}),
                      Config(device_name="Fireface UCX II"), path)
    assert text.startswith("# Captured by oscmix-session --capture.\n")
    save_capture("taken", text, path)
    profile = load_profile("taken", path)
    routes = {route.name: route for route in profile.routes}
    assert routes["in1-2-out5-6"].level == -12.0
    assert [s.value for s in profile.channels
            if (s.family, s.channel, s.option) == ("output", 3, "volume")] == [-20.0]
    assert profile.base == "clear-inputs"


def test_without_writes_of_its_own_it_is_the_command_s_text(tmp_path, monkeypatch):
    path = desk(tmp_path)
    journal_of(path, {"/mix/1/playback/1": ("fi", (-20.0, 0)), **PAIR}, 1000.0)
    heard = reading(**{"/mix/5/input/1": (-12.0, 0), "/input/2/gain": (30.0,)})
    config = Config(device_name="Fireface UCX II")
    # The command reads the interface first; here it hears what the app heard.
    monkeypatch.setattr(reads, "_read_device", signed(reads._read_device, heard))
    assert capture_of(heard, config, path) == capture_text(config, path)


def test_a_playback_send_the_app_wrote_later_than_the_journal_counts(tmp_path):
    path = desk(tmp_path)
    journal = journal_of(path, {"/mix/1/playback/1": ("fi", (-6.0, 0)), **PAIR}, 1000.0)
    text = capture_of(reading(), Config(device_name="Fireface UCX II"), path,
                      {"/mix/1/playback/1": ("fi", (-3.0, 0), stamp(2000.0))}, APP)
    assert "# From %s, %s: what desk last sent" % (journal, APP) in text
    assert playback_level(text, tmp_path, path) == -3.0


def test_a_journal_write_later_than_the_app_counts(tmp_path):
    path = desk(tmp_path)
    journal_of(path, {"/mix/1/playback/1": ("fi", (-6.0, 0)), **PAIR}, 3000.0)
    text = capture_of(reading(), Config(device_name="Fireface UCX II"), path,
                      {"/mix/1/playback/1": ("fi", (-3.0, 0), stamp(2000.0))}, APP)
    assert playback_level(text, tmp_path, path) == -6.0


def test_without_a_journal_the_app_writes_alone_make_the_playback(tmp_path):
    path = desk(tmp_path)
    wrote = {name: (tags, args, stamp(2000.0)) for name, (tags, args) in PAIR.items()}
    wrote["/mix/1/playback/1"] = ("fi", (-9.0, 0), stamp(2000.0))
    text = capture_of(reading(), Config(device_name="Fireface UCX II"), path, wrote, APP)
    assert "# From %s: what desk last sent" % APP in text
    assert playback_level(text, tmp_path, path) == -9.0


def test_what_the_device_reports_is_never_taken_from_the_app(tmp_path):
    path = desk(tmp_path)
    text = capture_of(reading(**{"/output/3/volume": (-20.0,)}),
                      Config(device_name="Fireface UCX II"), path,
                      {"/output/3/volume": ("f", (-5.0,), stamp(2000.0)),
                       # A record mark: no register of the device's model.
                       "/input/1/record": ("i", (1,), stamp(2000.0))}, APP)
    assert APP not in text, "neither says anything of the app's writes"
    assert "\nvolume = -20.0\n" in text
    assert "volume = -5.0" not in text
    assert "# From no write journal: what desk last sent" in text
