"""The port of a window under test: the app opens it and the test finds it.

A port looked up before the start belongs to nobody until the window opens
it, and any program may take it in between.
"""

import socket
import subprocess
import sys

import pytest
from app_window import port_of

#: A process that prints the port it listens on beside one it only talks through.
LISTENS = """
import socket, sys
other = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
own = socket.create_server(("127.0.0.1", 0))
print(own.getsockname()[1], flush=True)
sys.stdin.read()
"""
#: The same without a port of its own.
TALKS = """
import socket, sys
other = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
print("talks", flush=True)
sys.stdin.read()
"""


@pytest.fixture
def beside():
    """Start a script beside this process, which listens on a port itself."""
    begun = []
    with socket.create_server(("127.0.0.1", 0)) as server:
        def start(script):
            process = subprocess.Popen(
                [sys.executable, "-c", script, str(server.getsockname()[1])],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            begun.append(process)
            return process, process.stdout.readline().strip()
        yield start
        for process in begun:
            process.communicate(timeout=20)


def test_the_port_a_process_listens_on_is_found_among_the_others(beside):
    process, port = beside(LISTENS)
    assert port_of(process.pid) == int(port)


def test_a_process_that_listens_on_no_port_has_none(beside):
    process, said = beside(TALKS)
    assert said == "talks"
    with pytest.raises(ConnectionError, match="listens on no port"):
        port_of(process.pid)


def test_a_process_that_has_ended_has_no_port(beside):
    process, _ = beside(LISTENS)
    process.communicate(timeout=20)
    with pytest.raises(ConnectionError, match="listens on no port"):
        port_of(process.pid)
