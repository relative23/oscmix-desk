"""`[remote]`: who may work the mixer over the network is said in full, or the desk is refused.

A setting that is wrong here opens the mixer to somebody or leaves a tablet without a word, so
each one that cannot be meant is refused with the option it stands in.
"""

import pytest
from support import write_config

from oscmix_desk import profiles
from oscmix_desk.config import load_config
from oscmix_desk.errors import ConfigError
from oscmix_desk.model import Remote


@pytest.fixture
def read(tmp_path):
    """What a `[remote]` section of the given lines is read as."""
    def load(*lines):
        path = write_config(tmp_path / "routing.conf", "\n".join(("[remote]", *lines)) + "\n")
        return load_config(path, strict=True).remote
    return load


def test_nothing_listens_unless_the_section_says_so(read, tmp_path):
    assert load_config(write_config(tmp_path / "plain.conf", "[device]\n")).remote is None
    assert read() is None
    assert read("enabled = false", "listen = 0.0.0.0", "clients = 192.168.1.20") is None


def test_enabled_alone_serves_this_machine_at_oscmix_ports(read):
    assert read("enabled = true") == Remote(
        listen=("127.0.0.1", 7222), clients=(("127.0.0.1", 8222),), phantom=False, meters=True)


def test_every_setting_is_read_as_it_stands(read):
    assert read("enabled = yes", "listen = 192.168.1.5:9000",
                "clients = 192.168.1.20, 192.168.1.21:9001,", "phantom = on",
                "meters = off") == Remote(
        ("192.168.1.5", 9000), (("192.168.1.20", 8222), ("192.168.1.21", 9001)), True, False)
    assert read("enabled = true", "listen = 0.0.0.0", "clients = 10.0.0.2, 127.0.0.1").clients == (
        ("10.0.0.2", 8222), ("127.0.0.1", 8222))
    assert read("enabled = true", "clients = 127.0.0.1, 127.0.0.1:8222").clients == (
        ("127.0.0.1", 8222),)
    assert read("enabled = true", "listen = 127.0.0.1:1", "clients = 127.0.0.1:65535") == Remote(
        ("127.0.0.1", 1), (("127.0.0.1", 65535),))


@pytest.mark.parametrize(("lines", "named"), [
    (("listen = 127.0.0.1",), "enabled"),
    (("enabled = maybe",), "enabled"),
    (("enabled = true", "colour = red"), "colour"),
    (("enabled = true", "listen = tablet.local"), "listen"),
    (("enabled = true", "listen = ::1"), "listen"),
    (("enabled = true", "listen = 127.0.0.1:"), "listen"),
    (("enabled = true", "listen = 127.0.0.1:0"), "listen"),
    (("enabled = true", "listen = 127.0.0.1:65536"), "listen"),
    (("enabled = true", "listen = 127.0.0.1:+80"), "listen"),
    (("enabled = true", "listen = 224.0.0.1", "clients = 10.0.0.2"), "listen"),
    (("enabled = true", "clients ="), "clients"),
    (("enabled = true", "clients = , ,"), "clients"),
    (("enabled = true", "clients = 224.0.0.1"), "clients"),
    (("enabled = true", "listen = 0.0.0.0", "clients = 255.255.255.255"), "clients"),
    (("enabled = true", "listen = 0.0.0.0", "clients = 0.0.0.0"), "clients"),
    (("enabled = true", "clients = 192.168.1.0/24"), "clients"),
    (("enabled = true", "clients = 127.0.0.1:7222"), "clients"),
    (("enabled = true", "phantom = perhaps"), "phantom"),
    (("enabled = true", "meters = 2"), "meters"),
])
def test_a_setting_that_cannot_be_meant_is_refused_by_name(read, lines, named):
    with pytest.raises(ConfigError, match=r"^\[remote\].*" + named):
        read(*lines)


def test_a_client_the_listening_address_cannot_hear_is_refused(read):
    """A tablet named beside the default address would knock at a closed door for ever."""
    with pytest.raises(ConfigError, match=r"192\.168\.1\.20 cannot reach 127\.0\.0\.1.*listen"):
        read("enabled = true", "clients = 192.168.1.20")
    with pytest.raises(ConfigError, match=r"127\.0\.0\.1 cannot reach 192\.168\.1\.5"):
        read("enabled = true", "listen = 192.168.1.5", "clients = 127.0.0.1")


@pytest.mark.parametrize("listen", ["0.0.0.0", "192.168.1.5"])  # noqa: S104
def test_listening_beyond_this_machine_names_its_clients(read, listen):
    with pytest.raises(ConfigError, match=r"%s is open to other machines.*clients" % listen):
        read("enabled = true", "listen = " + listen)


def test_a_handful_of_clients_is_the_most(read):
    def named(count):
        return "clients = " + ", ".join("127.0.0.1:%d" % (9000 + n) for n in range(count))

    assert len(read("enabled = true", named(8)).clients) == 8
    with pytest.raises(ConfigError, match=r"1 to 8 clients, got 9"):
        read("enabled = true", named(9))


def test_a_profile_inherits_the_remote_control_and_may_not_set_it(tmp_path):
    main = write_config(tmp_path / "routing.conf", "[remote]\nenabled = true\nphantom = true\n")
    write_config(tmp_path / "profiles" / "one.conf",
                 "[route:x]\nplayback = 1/2\noutput = 1/2\n")
    assert profiles.load_profile("one", main).remote == Remote(phantom=True)
    write_config(tmp_path / "profiles" / "two.conf", "[remote]\nenabled = false\n")
    with pytest.raises(ConfigError, match=r"\[remote\].*routing\.conf.*take it out"):
        profiles.load_profile("two", main)
