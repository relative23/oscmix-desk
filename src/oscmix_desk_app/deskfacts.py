"""What a desk file may say beyond the mix, as the service's own tables have
it: the bases, the models with their registers, who keeps a value after the
start, and which outputs can be a mirror. The settings window offers these
and nothing else. No file is read here and no window is known.
"""

from oscmix_desk.base import BASES as BASES
from oscmix_desk.conftext import stated as stated
from oscmix_desk.conftext import with_options as with_options
from oscmix_desk.constants import DEFAULT_DEVICE_NAME as DEFAULT_DEVICE_NAME
from oscmix_desk.constants import DEFAULT_USB_ID as DEFAULT_USB_ID
from oscmix_desk.devices import device_for_name
from oscmix_desk.model import Remote
from oscmix_desk.registers import (
    BOOL,
    ENUM,
    register_at,
    register_policy,
    settable_globals,
    settable_options,
)
from oscmix_desk.remoteconf import ANY as ANY
from oscmix_desk.remoteconf import CLIENTS_MAX as CLIENTS_MAX

#: Where the remote control listens and sends where the desk does not say.
LISTEN, CLIENT = Remote().listen, Remote().clients[0]
#: The words of a desk file for a switch, as the service reads them.
YES = ("1", "yes", "true", "on")
NO = ("0", "no", "false", "off")
FAMILIES = ("input", "output", "playback")


def on(raw: str) -> bool:
    """Whether a switch of a desk file is on."""
    return raw.strip().lower() in YES


def choices(model: str, family: str) -> dict[str, tuple[str, ...]]:
    """The options of a section such as ``[clock]`` with the values each
    takes: the names of a list, or none for a switch."""
    return {option: register.choices if register.domain is ENUM else ()
            for option, register in settable_globals(device_for_name(model), family).items()
            if register.domain in (ENUM, BOOL)}


def keepers(model: str) -> dict[str, str]:
    """The keys of ``[pin]`` with who keeps each value after the start where
    the desk does not say: ``pin`` for the desk, ``remember`` for the mixer."""
    device = device_for_name(model)
    found = {}
    for family in FAMILIES:
        options = [*settable_options(device, family)]
        if register_at(device, "/%s/1/stereo" % family) is not None:
            options.append("stereo")
        for option in options:
            found["%s.%s" % (family, option)] = register_policy(
                device, "/%s/1/%s" % (family, option)).value
    return found


def outputs(model: str) -> tuple[int, ...]:
    """The outputs of a model, by their numbers."""
    device = device_for_name(model)
    return () if device is None else device.channels_for("output")
