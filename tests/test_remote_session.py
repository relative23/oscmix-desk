"""The OSC remote control in a whole session process, from the desk's file to the wire.

`bin/oscmix-session` runs against the stub backend of test_session_integration.py; the
packets are real ones on this machine.
"""

import os
import re
import signal
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from support import free_udp_port, repo_file, signed
from test_session_integration import SESSION_BIN, make_env, terminate, wait_for_line

from oscmix_desk import remote as remote_module
from oscmix_desk.config import load_config
from oscmix_desk.devices import device_for_name
from oscmix_desk.locking import device_lock_path
from oscmix_desk.model import Config
from oscmix_desk.osc import encode_osc
from oscmix_desk.registers import register_at
from oscmix_desk.remote import own_journal
from oscmix_desk.remotecommands import read_commands, surface

GUIDE = repo_file("docs", "OSC-REMOTE.md")
ROUTE = "[route:main]\nplayback = 1/2\noutput = 5/6\n"


@pytest.mark.skipif(bool(os.environ.get("MUTANT_UNDER_TEST")),
                    reason="subprocess tests cannot observe mutants")
def test_a_packet_reaches_the_backend_of_a_running_session(tmp_path):
    """The stub serves one connection at a time, so a reload is backend_remote.py's to show."""
    env, stub_dir, _backend = make_env(tmp_path, with_client=True, with_usb=True)
    config = tmp_path / "routing.conf"
    server = ("127.0.0.1", free_udp_port())
    config.write_text("[route:main]\nplayback = 1/2\noutput = 5/6\n"
                      "[remote]\nenabled = true\nlisten = %s:%d\nclients = 127.0.0.1:%d\n"
                      % (*server, free_udp_port()))
    log = tmp_path / "session.log"
    with log.open("wb") as out:
        proc = subprocess.Popen([sys.executable, str(SESSION_BIN), "--config", str(config)],
                                env=env, stdout=out, stderr=subprocess.STDOUT)
    mute = encode_osc("/output/9/mute", "i", 1)
    try:
        assert wait_for_line(log, "remote: taking OSC at %s:%d" % server)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.sendto(mute, server)
        assert wait_for_line(stub_dir / "datagrams.hex", mute.hex())
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == 0
    finally:
        terminate(proc)
    assert "Traceback" not in log.read_text()


def test_the_guides_settings_load(tmp_path):
    settings = re.findall(r"```ini\n(.*?)```", GUIDE.read_text(), re.DOTALL)
    assert len(settings) == 2
    path = tmp_path / "routing.conf"
    read = []
    for text in settings:
        path.write_text(text)
        read.append(load_config(path, strict=True).remote)
    assert read[0].listen == ("127.0.0.1", 7222)
    assert read[0].clients == (("127.0.0.1", 8222),)
    assert (read[1].listen, read[1].clients) == (("0.0.0.0", 7222),  # noqa: S104
                                                 (("192.168.1.20", 8222),))


def test_the_guides_addresses_are_the_ones_a_client_may_use():
    """Each address of its table is taken, and none that is taken is missing from it."""
    ucx2 = surface(device_for_name("Fireface UCX II"))
    table = GUIDE.read_text().split("## Addresses")[1].split("The remaining values")[0]
    named = re.findall(r"`(/[^`]+)`", "\n".join(
        line.split("|")[1] for line in table.splitlines() if line.startswith("| `/")))
    templates = set()
    for address in named:
        channels = [address.replace("N", str(number)) for number in (1, 3)]
        found = next(filter(None, (register_at(ucx2, path) for path in channels)), None)
        if found is None:
            read = read_commands(encode_osc(address), ucx2, phantom=False)
            assert read.accepted == ((address, "", ()),), address
        else:
            templates.add(found.template)
    # The values below an equalizer, a room EQ, the dynamics or an effect are left to the table.
    below = r"/(clock|hardware|reverb|echo)/|/(input|output)/\{ch\}/\w+/"
    assert templates == {register.template for register in ucx2.registers
                         if not re.match(below, register.template)}


def test_the_line_to_the_backend_is_a_windows_to_the_child_the_session_started(monkeypatch):
    calls = []

    def connect(config, config_path=None, *, sources, should_stop=None, expected_pid=None):
        calls.append((config, config_path, sources, should_stop, expected_pid))

    monkeypatch.setattr(remote_module, "connect_gui", connect)
    desk, stop = Config(), signed(lambda: None, False)
    path = Path("/desks/routing.conf")
    remote_module.gui_line(desk, path, 4242)(3, stop)
    assert calls == [(desk, path, 3, stop, 4242)]


def test_the_journal_lies_beside_the_interfaces_lock(tmp_path):
    path = tmp_path / "routing.conf"
    own = own_journal(Config(serial="12345678"), path)
    assert own.parent == device_lock_path(path, "2a39-3fd9-12345678").parent
    assert own.name == "2a39-3fd9-12345678.remote.%d.json" % os.getuid()
    assert own_journal(Config(), path) is None
