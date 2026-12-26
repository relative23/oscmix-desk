"""Which machine a profile is for.

A profile is the desk, not the machine: it inherits `[osc]` and
`[device]` from its `routing.conf`, is validated for the device that
names, and is refused when it names another one.
"""


import pytest
from profile_desk import GOOD, TRACKING, desk, retargeting_desk
from support import write_config

from oscmix_desk import profiles


def test_a_profile_without_an_osc_section_uses_the_main_config_port(tmp_path):
    """Written after this cost a real device its state.

    The profile below states no ``[osc] port``. Before the fix it fell
    back to the compiled-in default, 7222 -- which on the development
    machine was the *live backend*, so a unit test writing a profile
    reached a Fireface and moved a fader on it. It passed, because
    everything it asserted was true.

    The general rule it produced: a profile describes the desk, the main
    config describes the machine. Ports and the device name are the
    machine's.
    """
    write_config(tmp_path / "routing.conf",
                 "[osc]\nport = 9001\nrecv-port = 9002\n"
                 "[device]\nname = Fireface UFX III\n")
    write_config(tmp_path / "profiles" / "tracking.conf", GOOD)

    config = profiles.load_profile("tracking", tmp_path / "routing.conf")
    assert config.osc_port == 9001
    assert config.osc_recv_port == 9002
    assert config.device_name == "Fireface UFX III"

#: A value for each machine setting that is neither the default nor main's.
_STATED = {"port": "9500", "recv-port": "9600", "name": "Fireface 802",
           "usb-id": "2a39:3fb0", "serial": "11223344"}

_MAIN = ("[device]\nname = Some Box\nusb-id = 1111:2222\n"
         "serial = 99887766\n\n[osc]\nport = 9001\nrecv-port = 9002\n")


@pytest.mark.parametrize(("section", "option", "attr"),
                         [row for row in profiles.MACHINE_SETTINGS if row[0] == 'device'])
def test_a_profile_that_states_another_machine_setting_is_refused(
        tmp_path, section, option, attr):
    """Option by option: until 0.7.0 the stated one won and the other four
    were inherited, which made one persisted profile three targets -- its
    own backend for the switch, the running session's for the reload the
    switch sent, its own again after a restart. The refusal
    names the profile, the file it disagrees with, the one setting that
    differs and what to do."""
    path = write_config(tmp_path / "routing.conf", _MAIN)
    other = write_config(
        tmp_path / "profiles" / "one.conf",
        "[%s]\n%s = %s\n\n[route:x]\nplayback = 1/2\noutput = 1/2\n"
        % (section, option, _STATED[option]))
    main = profiles.load_config(path)
    stated = int(_STATED[option]) if section == "osc" else _STATED[option]
    with pytest.raises(profiles.ConfigError) as refused:
        profiles.load_profile("one", path)
    assert str(refused.value) == (
        "profile 'one' names another backend or interface than %s -- %s %r "
        "(not %r). A profile is the desk, not the machine: take "
        "[device] out of %s"
        % (path, attr.replace("_", " "), stated, getattr(main, attr), other))


def test_restating_what_routing_conf_says_is_not_naming_another_machine(
        tmp_path):
    """`--dump-config > profiles/x.conf`, the documented way to make a
    profile, writes `[device]` and `[osc]` into every one: the sections
    cannot be the rule, only the device identity they resolve to.
    Legacy ports can differ, including a stated compiled-in default."""
    from oscmix_desk.constants import DEFAULT_OSC_PORT

    path = write_config(tmp_path / "routing.conf", _MAIN)
    write_config(tmp_path / "profiles" / "same.conf", _MAIN + GOOD)
    same = profiles.load_profile("same", path)
    assert (same.osc_port, same.serial) == (9001, "99887766")
    write_config(tmp_path / "profiles" / "default.conf",
                 "[osc]\nport = %d\n" % DEFAULT_OSC_PORT + GOOD)
    assert profiles.load_profile("default", path).osc_port == DEFAULT_OSC_PORT


@pytest.mark.parametrize(('option', 'value', 'attr'), [
    ('port', 9500, 'osc_port'), ('recv-port', 9600, 'osc_recv_port'),
])
def test_legacy_ports_are_validated_but_do_not_retarget_a_profile(tmp_path, option, value, attr):
    path = write_config(tmp_path / 'routing.conf', _MAIN)
    write_config(tmp_path / 'profiles/old.conf', '[osc]\n%s = %d\n' % (option, value) + GOOD)
    profile = profiles.load_profile('old', path)
    assert getattr(profile, attr) == value
    assert (profile.device_name, profile.usb_id, profile.serial) == (
        'Some Box', '1111:2222', '99887766')
    write_config(tmp_path / 'profiles/invalid.conf', '[osc]\n%s = 65536\n' % option + GOOD)
    with pytest.raises(profiles.ConfigError, match=r'1\.\.65535'):
        profiles.load_profile('invalid', path)


def test_every_machine_level_field_on_config_is_inherited(tmp_path):
    """The table cannot silently miss one.

    A `Config` field is machine-level when no `[route]` and no channel
    section can write it -- those are the desk. Everything else
    describes the box the desk is plugged into, and a profile that
    reverted it to the compiled-in default would be wrong on any machine
    that had set it. `usb-id` was missing from the first version of the
    table for exactly that reason: nothing pointed at it.
    """
    import dataclasses

    from oscmix_desk.model import Config

    # `policies` is the desk's, not the machine's: "should my monitor
    # faders come back after a restart" is a statement about how this
    # set of routing is meant to behave, so a profile brings its own.
    # `globals` likewise -- an echo send is part of a mix, not part of
    # the box it runs on.
    # `base` too: what the matrix is beneath the routes belongs to the routes.
    # `colours` as well: a channel section states them, and a profile marks
    # the channels of its own mix.
    desk = {"routes", "channels", "policies", "globals", "base", "colours"}
    # Neither: `loaded` records the machine settings the file resolved to,
    # and `overrides` what the command line replaced -- no file's to
    # state, and carried along by `keep_machine_settings` beside the
    # table (0.6.11).
    record = {"loaded", "overrides"}
    # `enforce` is how the session keeps any desk: routing.conf's alone, set
    # on every profile by `load_profile`, and read again on each reload --
    # so not kept from the start like the machine (tests/test_watch.py).
    # `remote` likewise: who may work the mixer is no part of a mix. And
    # `updates`: what the desktop app may ask is the user's.
    session = {"enforce", "peak_safe", "remote", "updates"}
    machine = {f.name for f in dataclasses.fields(Config)} - desk - record - session
    covered = {attr for _section, _option, attr in profiles.MACHINE_SETTINGS}
    assert machine == covered, (
        "not inherited by a profile switch: %s" % sorted(machine - covered))

def test_usb_id_is_inherited_like_the_ports(tmp_path):
    write_config(tmp_path / "routing.conf",
                 "[device]\nname = Fireface UCX II\nusb-id = 2a39:3fd9\n")
    write_config(tmp_path / "profiles" / "tracking.conf", GOOD)
    assert profiles.load_profile("tracking", tmp_path / "routing.conf"
                                 ).usb_id == "2a39:3fd9"

def test_a_profile_is_validated_for_the_desk_s_device_not_the_default(
        tmp_path, caplog):
    """Measured before the fix, on a desk for an interface nobody modelled:
    a profile routing to output 25/26 was refused because "channel 25 does
    not exist on a Fireface UCX II", and a profile's `[output:1] volume`
    was accepted through the UCX II's table and would have been written
    -- while the same section in routing.conf has been ignored with a
    warning since 0.6.2. The profile was parsed while it still named the
    default device, and given the desk's name afterwards (0.6.11)."""
    path = write_config(tmp_path / "routing.conf",
                        "[device]\nname = Some Box\n\n"
                        "[route:main]\nplayback = 1/2\noutput = 1/2\n")
    write_config(tmp_path / "profiles" / "far.conf",
                 "[route:far]\nplayback = 1/2\noutput = 25/26\n")
    write_config(tmp_path / "profiles" / "vol.conf",
                 "[route:main]\nplayback = 1/2\noutput = 1/2\n\n"
                 "[output:1]\nvolume = -10.0\n")
    far = profiles.load_profile("far", path)
    assert far.device_name == "Some Box"
    assert [route.output for route in far.routes] == [(25, 26)]
    with caplog.at_level("WARNING"):
        vol = profiles.load_profile("vol", path)
    assert vol.channels == (), "nothing of it may reach a device nobody modelled"
    assert "ignoring [output:1]: no register model for 'Some Box'" in caplog.text

def test_a_profile_on_an_802_desk_is_held_to_the_802_s_channels(tmp_path):
    path = write_config(tmp_path / "routing.conf",
                        "[device]\nname = Fireface 802\n\n"
                        "[route:main]\nplayback = 1/2\noutput = 1/2\n")
    write_config(tmp_path / "profiles" / "far.conf",
                 "[route:far]\nplayback = 1/2\noutput = 29/30\n")
    write_config(tmp_path / "profiles" / "gone.conf",
                 "[route:gone]\nplayback = 1/2\noutput = 31/32\n")
    assert profiles.load_profile("far", path).routes[0].output == (29, 30)
    with pytest.raises(profiles.ConfigError, match="Fireface 802"):
        profiles.load_profile("gone", path)

def test_a_profile_that_names_its_own_device_is_held_to_that_one(tmp_path):
    """A profile may state a machine setting, and then it wins -- for the
    validation too, which is the half the old order got right by luck."""
    path = write_config(tmp_path / "routing.conf",
                        "[device]\nname = Some Box\n\n"
                        "[route:main]\nplayback = 1/2\noutput = 1/2\n")
    write_config(tmp_path / "profiles" / "ucx.conf",
                 "[device]\nname = Fireface UCX II\n\n"
                 "[route:far]\nplayback = 1/2\noutput = 25/26\n")
    with pytest.raises(profiles.ConfigError, match="Fireface UCX II"):
        profiles.load_profile("ucx", path)

def test_the_serial_is_inherited_like_the_usb_id(tmp_path):
    """A profile that does not state it keeps the running one.

    Without this a switch would hand the next writer an empty serial,
    the key would be recomputed from the card list, and the pinning done
    at start-up would be undone by the first profile change.
    """
    path = desk(tmp_path, tracking=TRACKING)
    path.write_text(path.read_text() + "\n[device]\nserial = 12345678\n")
    profile = profiles.load_profile("tracking", path)
    assert profile.serial == "12345678"

def test_a_profile_that_names_another_machine_changes_nothing_anywhere(
        tmp_path, caplog, recording_backend):
    """Refused where it is loaded, so every path that loads one agrees: a
    switch writes nothing and moves no marker, a listing names it as
    broken, and a marker that already points at one -- written by 0.6.x,
    where such a profile still won -- falls back to routing.conf with a
    warning, as for any active profile that no longer loads."""
    from oscmix_desk import marker as marker_mod
    from oscmix_desk import outcome as outcome_mod

    path = retargeting_desk(tmp_path)
    for name in ("here", "same"):
        assert profiles.load_profile(name, path).osc_port == 9001, name
    outcome = profiles.switch_profile("there", config_path=path,
                                      backend=recording_backend, verify=False)
    assert outcome.state == outcome_mod.REFUSED
    assert "serial '99887766' (not '')" in outcome.reason
    assert 'osc port' not in outcome.reason
    assert recording_backend.sent == []
    assert marker_mod.active_profile(path) is None
    listed = "\n".join(profiles.describe_profiles(path))
    assert "there" in listed
    assert "not the machine" in listed

    (tmp_path / "active-profile").write_text("there\n")
    with caplog.at_level("WARNING"):
        config, active = profiles.effective_config(path)
    assert active is None
    assert config.osc_port == 9001, "the desk in effect is routing.conf"
    assert "profile 'there' names another backend or interface" in caplog.text


def test_a_dumped_profile_is_accepted_until_routing_conf_moves(tmp_path):
    from oscmix_desk.dump import render_config

    path = write_config(tmp_path / "routing.conf", GOOD)
    dumped = render_config(profiles.load_config(path))
    assert "[device]" in dumped, "which is why the sections cannot be the rule"
    assert "[osc]" in dumped
    write_config(tmp_path / "profiles" / "dumped.conf", dumped)
    assert profiles.load_profile("dumped", path).routes
    # Legacy port edits select no interface and cannot invalidate a dump.
    write_config(tmp_path / "routing.conf", "[osc]\nport = 9100\n" + GOOD)
    assert profiles.load_profile('dumped', path).routes
    write_config(path, '[device]\nname = Some Box\n' + GOOD)
    with pytest.raises(profiles.ConfigError, match="device name 'Fireface UCX II'"):
        profiles.load_profile("dumped", path)
