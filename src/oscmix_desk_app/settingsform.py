"""The settings of a desk file as a form: which settings a page shows, how
each reads in a file's text, and which options of the text a hand's choice
changes.

The form holds nothing of its own. A line is read from the text whenever it
is drawn, and a change is a change of that text, so the form and the text
of the same file can never say two things. What the text comes to is the
service's to judge, as with any edit.
"""

import re
from dataclasses import dataclass
from functools import partial

from . import deskfacts, device

#: The pages, by their key and their words; those of routing.conf alone last.
PAGES = (("desk", "Desk"), ("pins", "Pins"), ("mirrors", "Mirrors"),
         ("remote", "Remote control"), ("service", "Service"))
#: The pages a profile has no say in: every profile inherits them.
MAIN_ONLY = ("remote", "service")
TITLES = {
    "desk": "Beside the mix",
    "pins": "Who keeps a value after the start",
    "mirrors": "Outputs that repeat another",
    "remote": "Remote control over OSC",
    "service": "The service and its interface",
}
NOTES = {
    "desk": "A clock or hardware option set here is put back at every start, switch and reload. "
            "Not set leaves it to the interface.",
    "pins": "Pin: the desk puts its value back at every start, switch and reload. Remember: the "
            "desk writes it once, then the mixer keeps it.",
    "mirrors": "A mirror sends what another output sends and has no routes of its own. Its fader, "
               "EQ and dynamics stay its own.",
    "remote": "A tablet with TouchOSC or a program of your own works the mixer while the service "
              "runs. Commands come from the clients named here and from no one else.",
    "service": "How the service keeps every desk, and which interface it looks for.",
}

NOT_SET = "Not set"
#: What stands for a value in the text: None for an option that is not there.
Raw = str | None
Changes = dict[str, Raw]


@dataclass(frozen=True)
class Setting:
    """A line of the form. ``choices`` pairs what the text says with the
    word shown for it; ``usual`` is what holds while the text says nothing."""

    section: str
    option: str
    label: str
    kind: str
    hint: str = ""
    choices: tuple[tuple[Raw, str], ...] = ()
    usual: str = ""

    @property
    def key(self) -> str:
        return "%s/%s" % (self.section, self.option)


BASE_WORDS = {
    "keep": "Keep the rest as it is",
    "clear-inputs": "Silence the other inputs",
    "clear-submixes": "Silence everything else",
    "straight-playback": "Playback 1:1",
    "daw": "Playback 1:1, inputs silent",
}
OPTION_WORDS = {
    "hi-z": "Hi-Z", "gain": "gain", "autoset": "AutoSet", "reflevel": "reference level",
    "mute": "mute", "phase": "phase", "msproc": "M/S processing", "fx": "FX level",
    "stereo": "stereo link", "volume": "volume", "crossfeed": "crossfeed", "pan": "pan",
    "volumecal": "volume calibration", "loopback": "loopback", "name": "name",
    "record": "mark for the recorder", "playchan": "play track",
}
KEEPER_WORDS = {"pin": "Pin", "remember": "Remember"}

#: Of the two parts of ``[remote] listen``, the address and the port.
REACH, PORT = "listen:host", "listen:port"
REACHES: tuple[tuple[Raw, str], ...] = (
    (deskfacts.LISTEN[0], "This computer only"), (deskfacts.ANY, "The network"))


def _global(model: str, family: str) -> list[Setting]:
    """The options of ``[clock]`` or ``[hardware]``, as the device window
    names them."""
    words = {fact.path: fact.name or fact.label
             for facts in device.CARDS.values() for fact in facts}
    lines = []
    for option, names in deskfacts.choices(model, family).items():
        values = [(name, name) for name in names] or [("off", "Off"), ("on", "On")]
        lines.append(Setting(family, option, words.get("/%s/%s" % (family, option), option),
                             "choice", choices=((None, NOT_SET), *values)))
    return lines


def _desk(model: str) -> list[Setting]:
    bases = tuple((base, BASE_WORDS.get(base, base)) for base in deskfacts.BASES)
    return [Setting("desk", "base", "Base", "choice",
                    "What an explicit start or switch does with the sends no route names",
                    bases, deskfacts.BASES[0]),
            *_global(model, "clock"), *_global(model, "hardware")]


def _pins(model: str) -> list[Setting]:
    lines = []
    for key, keeper in deskfacts.keepers(model).items():
        family, option = key.split(".")
        lines.append(Setting(
            "pin", key, "%s %s" % (family.capitalize(), OPTION_WORDS.get(option, option)),
            "choice", choices=((None, "As shipped: %s" % KEEPER_WORDS[keeper].lower()),
                               *KEEPER_WORDS.items())))
    return lines


def _mirrors(model: str) -> list[Setting]:
    outputs = deskfacts.outputs(model)
    pairs = [number for number in outputs if number % 2 and number + 1 in outputs]
    lines = []
    for left in pairs:
        sources = tuple(("%d/%d" % (other, other + 1), "Output %d/%d" % (other, other + 1))
                        for other in pairs if other != left)
        lines.append(Setting("output:%d" % left, "mirror", "Output %d/%d" % (left, left + 1),
                             "choice", choices=((None, "No mirror"), *sources)))
    for number in outputs:
        alone = tuple((str(other), "Output %d" % other) for other in outputs if other != number)
        lines.append(Setting("output:%d" % number, "mirror:alone", "Output %d alone" % number,
                             "choice", choices=((None, "No mirror"), *alone)))
    return lines


def _remote(_model: str) -> list[Setting]:
    return [
        Setting("remote", "enabled", "Remote control", "switch",
                "Off until it is switched on here or in the file"),
        Setting("remote", REACH, "Reachable from", "choice",
                "The network: clients at other machines, such as a tablet", REACHES,
                deskfacts.LISTEN[0]),
        Setting("remote", PORT, "UDP port", "text", "Where this computer listens",
                usual=str(deskfacts.LISTEN[1])),
        Setting("remote", "clients", "Clients", "text",
                "Address and port of each, up to %d, with a comma between: 192.168.1.20:9000"
                % deskfacts.CLIENTS_MAX, usual="%s:%d" % deskfacts.CLIENT),
        Setting("remote", "phantom", "48V by a client", "switch",
                "A client switches 48V at once: the question the app asks first is not asked"),
        Setting("remote", "meters", "Send the meters", "switch",
                "The level meters are most of the traffic", usual="on"),
    ]


def _service(_model: str) -> list[Setting]:
    return [
        Setting("desk", "enforce", "Watch the interface", "switch",
                "Puts a pinned value back when the interface reports another one"),
        Setting("desk", "peak-safe", "Quiet switches", "switch",
                "The outputs a switch changes stay at -65 dB until the new mix stands"),
        Setting("device", "name", "Interface", "text", "The name of the model",
                usual=deskfacts.DEFAULT_DEVICE_NAME),
        Setting("device", "usb-id", "USB ID", "text", "Vendor and product, as lsusb writes them",
                usual=deskfacts.DEFAULT_USB_ID),
        Setting("device", "serial", "Serial number", "text",
                "Only needed to tell two interfaces of one model apart", usual="Any"),
        Setting("app", "updates", "Check for updates", "switch",
                "The app asks GitHub once a day whether a newer version is out", usual="on"),
    ]


_LINES = {"desk": _desk, "pins": _pins, "mirrors": _mirrors, "remote": _remote,
          "service": _service}


def settings(page: str, model: str) -> list[Setting]:
    """The lines of a page for a desk of this model."""
    return _LINES[page](model)


def _listen(stated: dict[str, str]) -> tuple[str, str]:
    """The address and the port ``[remote] listen`` states, "" for one it
    leaves out."""
    host, _, port = stated.get("listen", "").partition(":")
    return host.strip(), port.strip()


def raw(setting: Setting, stated: dict[str, str]) -> Raw:
    """What the text says of a setting, or None."""
    if setting.option in (REACH, PORT):
        return _listen(stated)[setting.option == PORT] or None
    if setting.option.partition(":")[0] == "mirror":
        said = "".join(stated.get("mirror", "").split())
        # A pair and a single output are lines of their own.
        return said if said and ("/" in said) == (setting.option == "mirror") else None
    if setting.option == "enforce":
        return "on" if stated.get("enforce") == "watch" else None
    return stated.get(setting.option) or None


def _place(setting: Setting, said: Raw) -> int:
    """Which of the choices the text says; -1 where it says none of them."""
    known = [choice for choice, _ in setting.choices]
    if said is None:
        return known.index(None if None in known else setting.usual)
    words = [None if choice is None else choice.lower() for choice in known]
    if said.lower() in words:
        return words.index(said.lower())
    # A switch of a clock or of the hardware, in another of its words.
    for word, others in (("on", deskfacts.YES), ("off", deskfacts.NO)):
        if {"on", "off"} <= set(words) and said.lower() in others:
            return words.index(word)
    return -1


def line(setting: Setting, stated: dict[str, str]) -> dict[str, object]:
    """A line of the form as the window draws it."""
    said = raw(setting, stated)
    at = _place(setting, said) if setting.kind == "choice" else -1
    return {
        "key": setting.key, "label": setting.label, "hint": setting.hint, "kind": setting.kind,
        "on": deskfacts.on(setting.usual if said is None else said),
        "text": setting.choices[at][1] if at >= 0 else said or "",
        "usual": setting.usual, "at": at,
        "choices": [word for _, word in setting.choices],
        "stated": said is not None}


def _whole(setting: Setting, value: Raw, stated: dict[str, str]) -> Changes:
    """The options of the section that say this value."""
    if setting.option in (REACH, PORT):
        host, port = _listen(stated)
        if setting.option == REACH:
            host = value or ""
        else:
            port = value or ""
        if not host and not port:
            return {"listen": None}
        return {"listen": ":".join(part for part in (host or deskfacts.LISTEN[0], port) if part)}
    if setting.option.partition(":")[0] == "mirror":
        return {"mirror": value}
    if setting.option == "enforce":
        return {"enforce": "watch" if value == "on" else "apply"}
    return {setting.option: value}


def change(setting: Setting, value: Raw, stated: dict[str, str]) -> Changes:
    """What to change in the setting's section for a value; None takes the
    setting out of the text."""
    changes = _whole(setting, value, stated)
    if setting.section == "remote" and "enabled" not in {**stated, **changes}:
        # The service refuses the section without this word.
        changes = {"enabled": "off", **changes}
    return changes


def switched(setting: Setting, stated: dict[str, str]) -> Raw:
    """The other state of a switch."""
    said = raw(setting, stated)
    return "off" if deskfacts.on(setting.usual if said is None else said) else "on"


#: What would begin a comment in a value a hand types.
_strip_comment = partial(re.sub, r"[#;]", "")


def typed(text: str) -> Raw:
    """A typed value as the text can hold it; None for an empty field."""
    return _strip_comment(text).strip() or None
