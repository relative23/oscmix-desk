"""The settings of a desk file as a form, without a window: what each page
offers, how a line reads a file's text, and what a choice writes there. What
is written is judged by the service's own loader, so a line whose choice the
service would refuse or read as another value fails here."""

import pytest

from oscmix_desk.config import load_config
from oscmix_desk.errors import ConfigError
from oscmix_desk_app import deskfacts, settingsform
from oscmix_desk_app.settingsform import change, line, raw, settings, switched, typed

MODEL = "Fireface UCX II"
EVERYWHERE = "0.0.0.0"  # noqa: S104 - the words of a desk file, nothing listens
#: Every option of ``[clock]`` and ``[hardware]`` with the values it takes.
GLOBALS = {
    "clock/source": ["Internal", "Word Clock", "SPDIF", "AES", "Optical"],
    "clock/wckout": ["Off", "On"], "clock/wcksingle": ["Off", "On"],
    "clock/wckterm": ["Off", "On"],
    "hardware/opticalout": ["ADAT", "SPDIF"],
    "hardware/spdifout": ["Consumer", "Professional"],
    "hardware/ccmix": ["TotalMix App", "6ch + phones", "8ch", "20ch"],
    "hardware/standalonearc": ["Volume", "1s Op", "Normal"],
    "hardware/standalonemidi": ["Off", "On"], "hardware/lockkeys": ["Off", "Keys", "All"],
    "hardware/remapkeys": ["Off", "On"],
}


def lines(page, text="", model=MODEL):
    return {setting.key: line(setting, deskfacts.stated(text, setting.section))
            for setting in settings(page, model)}


def picked(page, key, word, text=""):
    """The text once a hand chose a word on a line."""
    setting = next(one for one in settings(page, MODEL) if one.key == key)
    value = next(value for value, said in setting.choices if said == word)
    said = deskfacts.stated(text, setting.section)
    return deskfacts.with_options(text, setting.section, change(setting, value, said))


def put(page, key, value, text=""):
    setting = next(one for one in settings(page, MODEL) if one.key == key)
    said = deskfacts.stated(text, setting.section)
    return deskfacts.with_options(text, setting.section, change(setting, value, said))


def loaded(tmp_path, text):
    path = tmp_path / "routing.conf"
    path.write_text(text)
    return load_config(path, strict=True)


def test_the_desk_s_page_offers_the_base_the_clock_and_the_hardware():
    found = lines("desk")
    assert list(found) == ["desk/base", *GLOBALS]
    assert {key: one["choices"] for key, one in found.items() if key != "desk/base"} == {
        key: ["Not set", *words] for key, words in GLOBALS.items()}
    assert [one["text"] for one in found.values()] == [
        "Keep the rest as it is", *["Not set"] * 11]
    assert not any(one["stated"] for one in found.values())
    assert found["clock/source"]["label"] == "Clock source"
    assert found["hardware/lockkeys"]["label"] == "Lock keys"


@pytest.mark.parametrize(("key", "place"), [
    (key, place) for key, words in GLOBALS.items() for place in range(len(words))])
def test_a_clock_or_hardware_choice_is_what_the_service_reads(tmp_path, key, place):
    word = GLOBALS[key][place]
    text = picked("desk", key, word)
    [setting] = loaded(tmp_path, text).globals
    held = word == "On" if word in ("Off", "On") and key != "hardware/lockkeys" else word
    assert ("%s/%s" % (setting.family, setting.option), setting.value) == (key, held)
    read = lines("desk", text)[key]
    assert (read["text"], read["at"], read["stated"]) == (word, place + 1, True)
    # Taken back, the desk says nothing of it.
    assert loaded(tmp_path, picked("desk", key, "Not set", text)).globals == ()


@pytest.mark.parametrize(("word", "base"), [
    ("Keep the rest as it is", "keep"), ("Silence the other inputs", "clear-inputs"),
    ("Silence everything else", "clear-submixes"), ("Playback 1:1", "straight-playback"),
    ("Playback 1:1, inputs silent", "daw")])
def test_a_base_is_what_the_service_reads(tmp_path, word, base):
    text = picked("desk", "desk/base", word)
    assert loaded(tmp_path, text).base == base
    assert lines("desk", text)["desk/base"]["text"] == word


def test_every_pin_says_what_ships_and_takes_both_words(tmp_path):
    found = lines("pins")
    assert len(found) == 27
    assert [found["pin/%s" % key]["label"] for key in ("input.name", "output.record")] == [
        "Input name", "Output mark for the recorder"]
    assert {key: one["text"] for key, one in found.items() if key in (
        "pin/input.gain", "pin/output.volume", "pin/playback.stereo")} == {
        "pin/input.gain": "As shipped: pin", "pin/output.volume": "As shipped: remember",
        "pin/playback.stereo": "As shipped: pin"}
    assert found["pin/output.reflevel"]["label"] == "Output reference level"
    text = ""
    for key in found:
        text = picked("pins", key, "Remember", text)
    assert text.count("[pin]") == 1
    policies = loaded(tmp_path, text).policies
    assert len(policies) == 27
    assert {policy.value for policy in policies.values()} == {"remember"}
    text = picked("pins", "pin/output.volume", "Pin", text)
    assert loaded(tmp_path, text).policies["output", "volume"].value == "pin"
    assert lines("pins", text)["pin/output.volume"]["text"] == "Pin"
    text = picked("pins", "pin/output.volume", "As shipped: remember", text)
    assert ("output", "volume") not in loaded(tmp_path, text).policies


ROUTES = ("[route:a]\nplayback = 1/2\noutput = 1/2\n"
          "[route:b]\nplayback = 3\noutput = 5\nstereo = no\n")


def test_a_mirror_is_a_pair_or_a_single_output(tmp_path):
    found = lines("mirrors")
    assert len(found) == 30
    assert [one["label"] for one in found.values()][:2] == ["Output 1/2", "Output 3/4"]
    assert [one["label"] for one in found.values()][-1] == "Output 20 alone"
    assert found["output:3/mirror"]["choices"][:3] == ["No mirror", "Output 1/2", "Output 5/6"]
    assert found["output:3/mirror:alone"]["choices"][:4] == [
        "No mirror", "Output 1", "Output 2", "Output 4"]
    text = picked("mirrors", "output:3/mirror", "Output 1/2", ROUTES)
    text = picked("mirrors", "output:8/mirror:alone", "Output 5", text)
    assert loaded(tmp_path, text).routes[2:] != ()
    assert {(route.output, route.source) for route in loaded(tmp_path, text).routes[2:]} == {
        ((3, 4), ("playback", (1, 2))), ((8,), ("playback", (3,)))}
    read = lines("mirrors", text)
    assert {key: one["text"] for key, one in read.items() if one["stated"]} == {
        "output:3/mirror": "Output 1/2", "output:8/mirror:alone": "Output 5"}
    text = picked("mirrors", "output:3/mirror", "No mirror", text)
    assert len(loaded(tmp_path, text).routes) == 3


def test_the_remote_control_is_set_whole(tmp_path):
    found = lines("remote")
    assert [(one["label"], one["kind"], one["on"], one["text"], one["usual"])
            for one in found.values()] == [
        ("Remote control", "switch", False, "", ""),
        ("Reachable from", "choice", False, "This computer only", "127.0.0.1"),
        ("UDP port", "text", False, "", "7222"),
        ("Clients", "text", False, "", "127.0.0.1:8222"),
        ("48V by a client", "switch", False, "", ""),
        ("Send the meters", "switch", True, "", "on")]
    text = put("remote", "remote/enabled", "on")
    remote = loaded(tmp_path, text).remote
    assert (remote.listen, remote.clients, remote.phantom, remote.meters) == (
        ("127.0.0.1", 7222), (("127.0.0.1", 8222),), False, True)
    text = picked("remote", "remote/listen:host", "The network", text)
    assert deskfacts.stated(text, "remote")["listen"] == EVERYWHERE
    text = put("remote", "remote/listen:port", "9100", text)
    text = put("remote", "remote/clients", "192.168.1.20:9000, 192.168.1.21", text)
    text = put("remote", "remote/phantom", "on", put("remote", "remote/meters", "off", text))
    remote = loaded(tmp_path, text).remote
    assert (remote.listen, remote.clients, remote.phantom, remote.meters) == (
        (EVERYWHERE, 9100), (("192.168.1.20", 9000), ("192.168.1.21", 8222)), True, False)
    read = lines("remote", text)
    assert [(one["on"], one["text"]) for one in read.values()] == [
        (True, "on"), (False, "The network"), (False, "9100"),
        (False, "192.168.1.20:9000, 192.168.1.21"), (True, "on"), (False, "off")]
    # Without the port the usual one holds, and the address stays.
    text = put("remote", "remote/listen:port", None, text)
    assert loaded(tmp_path, text).remote.listen == (EVERYWHERE, 7222)


def test_a_port_alone_keeps_the_remote_control_on_this_computer(tmp_path):
    text = put("remote", "remote/listen:port", "9100", "[remote]\nenabled = true\n")
    assert loaded(tmp_path, text).remote.listen == ("127.0.0.1", 9100)
    text = put("remote", "remote/listen:port", None, "[remote]\nenabled = true\nlisten = :9100\n")
    assert deskfacts.stated(text, "remote") == {"enabled": "true"}


def test_an_address_of_ones_own_is_shown_as_it_stands():
    read = lines("remote", "[remote]\nenabled = true\nlisten = 192.168.1.5:7222\n")
    host = read["remote/listen:host"]
    assert (host["text"], host["at"], host["stated"]) == ("192.168.1.5", -1, True)


def test_a_first_word_of_the_remote_control_leaves_it_off(tmp_path):
    # The service refuses the section without `enabled`.
    text = put("remote", "remote/meters", "off")
    assert text == "[remote]\nenabled = off\nmeters = off\n"
    assert deskfacts.stated(text, "remote") == {"enabled": "off", "meters": "off"}
    assert loaded(tmp_path, text).remote is None
    # One that says how it stands keeps its word.
    text = put("remote", "remote/meters", "off", "[remote]\nenabled = yes\n")
    assert deskfacts.stated(text, "remote") == {"enabled": "yes", "meters": "off"}


def test_the_service_s_page_sets_how_every_desk_is_kept_and_for_which_interface(tmp_path):
    found = lines("service")
    assert [(one["label"], one["kind"], one["on"], one["text"], one["usual"])
            for one in found.values()] == [
        ("Watch the interface", "switch", False, "", ""),
        ("Quiet switches", "switch", False, "", ""),
        ("Interface", "text", False, "", "Fireface UCX II"),
        ("USB ID", "text", False, "", "2a39:3fd9"), ("Serial number", "text", False, "", "Any"),
        ("Check for updates", "switch", True, "", "on")]
    assert loaded(tmp_path, put("service", "app/updates", "off")).updates is False
    text = put("service", "desk/enforce", "on", put("service", "desk/peak-safe", "on"))
    text = put("service", "device/serial", "12345678", text)
    text = put("service", "device/usb-id", "2a39:3fda", text)
    desk = loaded(tmp_path, text)
    assert (desk.enforce, desk.peak_safe, desk.serial, desk.usb_id) == (
        "watch", True, "12345678", "2a39:3fda")
    assert lines("service", text)["desk/enforce"]["on"] is True
    text = put("service", "desk/enforce", "off", put("service", "device/serial", None, text))
    desk = loaded(tmp_path, text)
    assert (desk.enforce, desk.serial) == ("apply", "")
    assert lines("service", text)["desk/enforce"]["on"] is False


@pytest.mark.parametrize(("word", "on"), [
    ("1", True), ("YES", True), ("true", True), ("on", True),
    ("0", False), ("no", False), ("False", False), ("off", False)])
def test_a_switch_is_read_in_every_word_the_service_takes(tmp_path, word, on):
    text = "[desk]\npeak-safe = %s\n[clock]\nwckout = %s\n" % (word, word)
    desk = loaded(tmp_path, text)
    assert (desk.peak_safe, desk.globals[0].value) == (on, on)
    setting = settings("service", MODEL)[1]
    assert line(setting, {"peak-safe": word})["on"] is on
    assert switched(setting, {"peak-safe": word}) == ("off" if on else "on")
    assert lines("desk", text)["clock/wckout"]["text"] == ("On" if on else "Off")


def test_every_setting_of_routing_conf_alone_has_a_hint():
    """A press on one of these changes how the service runs, not what is heard."""
    for page in ("remote", "service"):
        assert all(one["hint"] for one in lines(page).values())


def test_a_switch_that_is_on_until_the_file_says_otherwise_goes_off_first():
    meters = settings("remote", MODEL)[-1]
    assert switched(meters, {}) == "off"
    assert switched(meters, {"meters": "no"}) == "on"


def test_a_value_no_choice_stands_for_is_shown_as_written(tmp_path):
    text = "[clock]\nsource = Sundial\n"
    read = lines("desk", text)["clock/source"]
    assert (read["text"], read["at"], read["stated"]) == ("Sundial", -1, True)
    with pytest.raises(ConfigError):
        loaded(tmp_path, text)


def test_an_unknown_model_has_no_clock_no_pins_and_no_mirrors():
    assert list(lines("desk", model="Another Box")) == ["desk/base"]
    assert lines("pins", model="Another Box") == {}
    assert lines("mirrors", model="Another Box") == {}
    assert len(lines("remote", model="Another Box")) == 6


@pytest.mark.parametrize(("said", "value"), [
    ("  9000 ", "9000"), ("", None), ("  ", None), ("10.0.0.1 # mine", "10.0.0.1  mine"),
    (";", None)])
def test_a_typed_value_holds_no_comment(said, value):
    assert typed(said) == value


def test_the_pages_of_routing_conf_stand_last():
    keys = [key for key, _ in settingsform.PAGES]
    assert tuple(keys[-2:]) == settingsform.MAIN_ONLY
    assert set(keys) == set(settingsform.TITLES) == set(settingsform.NOTES)


def test_an_empty_word_says_nothing():
    port = settings("remote", MODEL)[2]
    assert raw(port, {"listen": EVERYWHERE}) is None
    assert raw(settings("mirrors", MODEL)[0], {"mirror": "1 / 2"}) == "1/2"
