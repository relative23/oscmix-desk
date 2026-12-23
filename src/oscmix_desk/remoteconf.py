"""The `[remote]` section: OSC over UDP for a control surface or a program of one's own.

Off unless the section says ``enabled = true``, and then for this machine alone. UDP carries
no login: whoever can send from a client's address works the mixer. So a client is named by
its address, and listening beyond this machine is a line of its own. The section is
routing.conf's: a profile inherits it and may not set it (``profiles.load_profile``).
"""

from __future__ import annotations

import configparser
from ipaddress import IPv4Address

from .errors import ConfigError
from .model import Address, Remote
from .sections import _parse_bool

#: More clients than anyone holds in two hands; each costs every report once more.
CLIENTS_MAX = 8
#: Listens at every address of this machine.
ANY = "0.0.0.0"  # noqa: S104 -- a word of the config, chosen there and nowhere else


def _address(raw: str, option: str, port: int) -> Address:
    """``192.168.1.20`` or ``192.168.1.20:9000``; no names, which another host could answer."""
    host, separator, said = raw.strip().partition(":")
    try:
        address = IPv4Address(host)
    except ValueError:
        raise ConfigError("[remote] %s: %r is not a numeric IPv4 address, such as "
                          "192.168.1.20 or 192.168.1.20:%d" % (option, raw, port)) from None
    if separator:
        if not (said.isascii() and said.isdigit() and 1 <= int(said) <= 65535):
            raise ConfigError("[remote] %s: %r is not a port between 1 and 65535" % (option, said))
        port = int(said)
    if address.is_multicast or address == IPv4Address("255.255.255.255"):
        raise ConfigError("[remote] %s: %s is a group of machines, not one" % (option, address))
    return str(address), port


def _client(raw: str, listen: Address) -> Address:
    """One client of ``clients``, which must be able to reach ``listen``."""
    host, port = _address(raw, "clients", Remote().clients[0][1])
    if host == ANY:
        raise ConfigError("[remote] clients: %s names no machine; name the address of each "
                          "client" % ANY)
    if port == listen[1]:
        # Its own reports would come back as commands where the two share a machine.
        raise ConfigError("[remote] clients: port %d is the one this machine listens at; "
                          "let %s listen at another" % (port, host))
    if listen[0] != ANY and IPv4Address(host).is_loopback != IPv4Address(listen[0]).is_loopback:
        raise ConfigError("[remote] clients: %s cannot reach %s; set listen to an address of "
                          "this machine it can reach, or to %s for all of them"
                          % (host, listen[0], ANY))
    return host, port


def parse_remote(parser: configparser.ConfigParser, section: str, *,
                 profile: bool) -> Remote | None:
    """The remote control routing.conf asks for, or None where it is off."""
    if profile:
        raise ConfigError("[remote]: the remote control is set in routing.conf, and every "
                          "profile inherits it; take it out of the profile")
    if parser.options(section) and not parser.has_option(section, "enabled"):
        raise ConfigError("[remote]: say 'enabled = true' or 'enabled = false'")
    usual = Remote()
    listen = (_address(parser.get(section, "listen"), "listen", usual.listen[1])
              if parser.has_option(section, "listen") else usual.listen)
    clients = usual.clients
    if parser.has_option(section, "clients"):
        named = [part for part in parser.get(section, "clients").split(",") if part.strip()]
        clients = tuple(dict.fromkeys(_client(part, listen) for part in named))
        if not 1 <= len(clients) <= CLIENTS_MAX:
            raise ConfigError("[remote] clients: name 1 to %d clients, got %d"
                              % (CLIENTS_MAX, len(clients)))
    elif not IPv4Address(listen[0]).is_loopback:
        raise ConfigError("[remote]: listen = %s is open to other machines; name the ones "
                          "that may work the mixer in clients" % listen[0])
    else:
        for host, port in clients:
            _client("%s:%d" % (host, port), listen)

    def flag(option: str, fallback: bool) -> bool:
        return (_parse_bool(parser.get(section, option), section, option)
                if parser.has_option(section, option) else fallback)

    settings = Remote(listen, clients, flag("phantom", usual.phantom),
                      flag("meters", usual.meters))
    return settings if flag("enabled", False) else None
