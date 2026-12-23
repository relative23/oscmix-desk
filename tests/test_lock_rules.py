"""The device lock's file and its wait, on a clock and an owner of the test's own.

test_locking.py and test_lock_file.py hold the lock between real writers. What a test cannot
have for real on every machine, a second group, a read-only folder's answer or a deadline met
to the instant, is given here.
"""

import os
from types import SimpleNamespace

import pytest

from oscmix_desk import locking


@pytest.fixture
def config(tmp_path, monkeypatch):
    """A config whose lock lies beside it, since there is no runtime directory."""
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setenv("OSCMIX_LOCK_DIR", str(tmp_path / "none"))
    return tmp_path / "routing.conf"


@pytest.fixture
def clock(monkeypatch):
    found = SimpleNamespace(now=500.0, slept=[])

    def sleep(seconds):
        assert len(found.slept) < 100, "the wait goes on past its deadline"
        found.slept.append(seconds)
        found.now += seconds

    monkeypatch.setattr(locking, "time",
                        SimpleNamespace(monotonic=lambda: found.now, sleep=sleep))
    return found


def test_a_writer_looks_ten_times_a_second_and_gives_up_at_its_deadline(config, clock):
    held = locking.take_device_lock(config)
    try:
        assert "still holds" in locking.device_lock(config, wait=0.25)
        assert clock.slept == [0.1, 0.1, 0.1]
        clock.slept.clear()
        assert "still holds" in locking.device_lock(config, wait=0)
        assert clock.slept == [], "a wait of nothing asks once"
    finally:
        held.release()


def test_a_writer_that_logs_its_refusal_hears_a_stop_too(config, clock, caplog):
    held = locking.take_device_lock(config)
    try:
        assert locking.take_device_lock(config, None, 5, lambda: True) is None
    finally:
        held.release()
    assert clock.slept == []
    assert locking.STOPPED_WAITING in caplog.text


def test_the_lock_of_a_switch_is_the_one_every_writer_of_that_config_takes(config, clock):
    with locking._switch_lock(config) as refusal:
        assert refusal is None
        assert locking.take_device_lock(config, wait=0) is None
    free = locking.take_device_lock(config, wait=0)
    assert free is not None
    free.release()


def test_a_new_lock_file_gets_the_folder_s_group_and_keeps_its_owner(tmp_path, monkeypatch):
    path = tmp_path / "key.lock"
    given, real = [], os.stat

    def stat(target, *args, **kwargs):
        info = real(target, *args, **kwargs)
        return SimpleNamespace(st_gid=info.st_gid + 1) if target == tmp_path else info

    fd = os.open(path, os.O_CREAT | os.O_RDWR)
    try:
        group = os.fstat(fd).st_gid + 1
        monkeypatch.setattr(locking.os, "stat", stat)
        monkeypatch.setattr(locking.os, "fchown", lambda *said: given.append(said))
        locking._share_with_the_directory_group(fd, path)
        assert given == [(fd, -1, group)]
        assert os.fstat(fd).st_mode & 0o777 == 0o660
    finally:
        os.close(fd)


def test_a_file_that_cannot_be_looked_at_is_no_lock(tmp_path, monkeypatch):
    path = tmp_path / "key.lock"
    closed = []

    class Os:
        """The module as the lock sees it; everybody else keeps theirs."""

        def __getattr__(self, name):
            return getattr(os, name)

        def fstat(self, _fd):
            raise OSError("gone")

        def close(self, fd):
            closed.append(fd)
            os.close(fd)

    monkeypatch.setattr(locking, "os", Os())
    assert locking._open_regular(path, os.O_CREAT) is None
    assert len(closed) == 1, "its descriptor is not left open"


def test_a_folder_that_gives_no_answer_is_not_called_read_only(tmp_path, monkeypatch):
    def unknown(_directory):
        raise OSError("gone")

    monkeypatch.setattr(locking.os, "statvfs", unknown)
    assert "read-only" not in locking._why_not_creatable(tmp_path)
    monkeypatch.setattr(locking.os, "statvfs",
                        lambda _directory: SimpleNamespace(f_flag=os.ST_RDONLY))
    assert "read-only" in locking._why_not_creatable(tmp_path)
