"""What runs as root for the app's key "Update now" (packaging/app-update).

The package tools are stand-ins that keep what they were asked; the
signature of an Arch release is made and checked by the real GnuPG with a
key of the test's own. Real packages go through the real tools in
containers.
"""

import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from support import repo_file, short_directory

GNUPG = shutil.which("gpg") and shutil.which("gpgv")
LIST, SIGNATURE = "SHA256SUMS-arch", "SHA256SUMS-arch.asc"
#: Keeps its arguments, and makes the change its environment file names.
TOOL = """#!/bin/sh
echo "$(basename "$0") $*" >> "{told}"
. "{does}"
"""


def load():
    path = repo_file("packaging/app-update")
    loader = importlib.machinery.SourceFileLoader("app_update", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("app_update", loader))
    loader.exec_module(module)
    return module


class System:
    """A system with one version installed, and what its tools were asked."""

    def __init__(self, monkeypatch, kind, version="0.12.1"):
        self.folder = short_directory()
        self.helper = load()
        self.told = self.folder / "told"
        self.does = self.folder / "does"
        self.record = self.folder / "package.json"
        self.kind = kind
        self.install(version)
        self.told.write_text("")
        self.does.write_text("")
        tools = self.folder / "bin"
        tools.mkdir()
        for name in ("apt-get", "dnf", "zypper", "pacman"):
            (tools / name).write_text(TOOL.format(told=self.told, does=self.does))
            (tools / name).chmod(0o755)
        monkeypatch.setattr(self.helper, "RECORD", self.record)
        monkeypatch.setattr(self.helper, "ENVIRONMENT", {
            **self.helper.ENVIRONMENT, "PATH": "%s:%s" % (tools, os.environ["PATH"])})
        for one in ("Apt", "Dnf", "Zypper"):
            monkeypatch.setattr(getattr(self.helper, one), "source", self.folder / one)
        self.answer(monkeypatch, "go\n")

    def install(self, version):
        self.record.write_text(json.dumps({"version": version, "format": self.kind}))

    def answer(self, monkeypatch, text):
        """What the caller says once everything is ready: a real pipe."""
        reader, writer = os.pipe()
        os.write(writer, text.encode())
        os.close(writer)
        monkeypatch.setattr(sys, "stdin", os.fdopen(reader))

    def change_installs(self, version, word):
        """The tool's call that holds this word brings the version."""
        new = json.dumps({"version": version, "format": self.kind})
        self.does.write_text("case \"$*\" in *--download*) ;; *%s*) echo '%s' > '%s' ;; esac\n"
                             % (word, new, self.record))

    @property
    def asked(self):
        return self.told.read_text().splitlines()


APT = ("apt-get --yes --no-remove -o DPkg::Lock::Timeout=60 install --only-upgrade "
       "oscmix-desk=0.13.0-* oscmix-desk-app=0.13.0-*")
DNF = "dnf --assumeyes upgrade oscmix-desk-0.13.0 oscmix-desk-app-0.13.0"
ZYPPER = "zypper --non-interactive install %soscmix-desk>=0.13.0 oscmix-desk-app>=0.13.0"


@pytest.mark.parametrize(("kind", "source", "prepared", "change"), [
    ("deb", "Apt", ["apt-get update", APT + " --download-only"], APT),
    ("rpm", "Dnf", [DNF + " --refresh --downloadonly"], DNF),
    ("rpm", "Zypper", ["zypper --non-interactive refresh oscmix-desk",
                       ZYPPER % "--download-only "], ZYPPER % "")])
def test_a_repository_s_tool_fetches_first_and_changes_after_the_word(
        monkeypatch, capfd, kind, source, prepared, change):
    system = System(monkeypatch, kind)
    (system.folder / source).touch()
    system.change_installs("0.13.0", "install" if source != "Dnf" else "upgrade")
    assert system.helper.update("0.13.0", None) is True
    assert system.asked == [*prepared, change]
    lines = capfd.readouterr().out.splitlines()
    # The word goes out between the two, on a line of its own.
    assert lines.index("ready") == len(prepared)
    assert lines[-1] == "+ " + change


@pytest.mark.parametrize("answer", ["", "no\n", "go", "go on\n"])
def test_without_the_word_nothing_changes(monkeypatch, capfd, answer):
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    system.answer(monkeypatch, answer)
    assert system.helper.update("0.13.0", None) is False
    assert [line for line in system.asked if "--download-only" not in line] == ["apt-get update"]
    assert "ready" in capfd.readouterr().out.splitlines()


def test_the_word_is_not_waited_for_without_end(monkeypatch):
    system = System(monkeypatch, "deb")
    reader, _writer = os.pipe()
    monkeypatch.setattr(sys, "stdin", os.fdopen(reader))
    monkeypatch.setattr(system.helper, "PATIENCE", 0.05)
    assert system.helper.told_to_go() is False
    os.close(_writer)


@pytest.mark.parametrize("version", [
    "0.12.1", "0.12.0", "0.9.9", "0.13", "0.13.0-1", "0.13.0;id", "--help", "0.13.0\n", ""])
def test_only_a_newer_release_by_its_three_numbers_is_taken(monkeypatch, version):
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    with pytest.raises(ValueError, match=r"not a release|not newer"):
        system.helper.update(version, None)
    assert system.asked == []


@pytest.mark.parametrize("kind", ["deb", "rpm", "other"])
def test_packages_without_the_repository_are_left_alone(monkeypatch, kind):
    system = System(monkeypatch, kind)
    # The other kind's file does not count.
    (system.folder / ("Dnf" if kind == "deb" else "Apt")).touch()
    with pytest.raises(ValueError, match="not subscribed"):
        system.helper.update("0.13.0", None)
    assert system.asked == []


def test_a_release_the_repository_does_not_have_ends_before_the_word(monkeypatch, capfd):
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    system.does.write_text("case \"$*\" in *--download-only*) exit 100 ;; esac\n")
    with pytest.raises(ValueError, match="apt-get ended with 100"):
        system.helper.update("0.13.0", None)
    assert "ready" not in capfd.readouterr().out.splitlines()


def test_another_source_that_cannot_be_read_does_not_stop_the_update(monkeypatch):
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    system.change_installs("0.13.0", "install")
    system.does.write_text(system.does.read_text() + '[ "$1" != update ] || exit 100\n')
    assert system.helper.update("0.13.0", None) is True


@pytest.mark.parametrize(("code", "good"), [(0, True), (102, True), (103, True), (104, False)])
def test_zypper_s_advice_to_start_anew_is_no_failure(monkeypatch, code, good):
    system = System(monkeypatch, "rpm")
    (system.folder / "Zypper").touch()
    system.change_installs("0.13.0", "install")
    system.does.write_text(system.does.read_text() + '[ "$2" = refresh ] || exit %d\n' % code)
    if good:
        assert system.helper.update("0.13.0", None) is True
    else:
        with pytest.raises(ValueError, match="zypper ended with 104"):
            system.helper.update("0.13.0", None)


def test_a_change_that_got_only_half_way_is_no_success(monkeypatch):
    """The service's package came, and the tool failed at the app's."""
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    system.change_installs("0.13.0", "install")
    system.does.write_text(system.does.read_text() + 'case "$*" in *--download*) ;; '
                           '*install*) exit 100 ;; esac\n')
    with pytest.raises(ValueError, match="apt-get ended with 100"):
        system.helper.update("0.13.0", None)


def test_a_tool_that_ends_well_without_the_release_is_no_success(monkeypatch):
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    with pytest.raises(ValueError, match=r"0\.13\.0 did not get installed"):
        system.helper.update("0.13.0", None)


# -- the files of a release for pacman -------------------------------------

class Key:
    """A signing key like the project's: a subkey signs."""

    def __init__(self, folder):
        self.home = folder
        folder.mkdir(mode=0o700)
        self.gpg("--quick-generate-key", "test@example.invalid", "rsa2048", "cert", "1y")
        self.primary = self.fingerprints()[0]
        self.gpg("--quick-add-key", self.primary, "rsa2048", "sign", "1y")

    def gpg(self, *words, said=None):
        return subprocess.run(
            ["gpg", "--batch", "--no-options", "--homedir", str(self.home), "--pinentry-mode",
             "loopback", "--passphrase", "", *words],
            check=True, capture_output=True, text=True, timeout=60, input=said).stdout

    def fingerprints(self):
        return [line.split(":")[9] for line in self.gpg("--with-colons", "--list-keys").split("\n")
                if line.startswith("fpr:")]

    def sign(self, source):
        self.gpg("--yes", "--armor", "--digest-algo", "SHA256", "--output",
                 str(source) + ".asc", "--detach-sign", str(source))


@pytest.fixture(scope="module")
def keys():
    if not GNUPG:
        pytest.skip("GnuPG is not installed")
    folder = short_directory()
    return Key(folder / "project"), Key(folder / "other")


@pytest.fixture
def arch(monkeypatch, keys):
    """An Arch system that trusts the first key, and a release's files."""
    system = System(monkeypatch, "arch")
    certificate = system.folder / "key.asc"
    certificate.write_text(keys[0].gpg("--armor", "--export", keys[0].primary))
    monkeypatch.setattr(system.helper, "CERTIFICATE", certificate)
    monkeypatch.setattr(system.helper, "CHECK", repo_file("packaging/repository/verify.py"))
    monkeypatch.setattr(system.helper, "PRIMARY", keys[0].primary)
    system.files = system.folder / "files"
    system.files.mkdir()
    system.names = ["%s-0.13.0-1-%s.pkg.tar.zst" % (name, os.uname().machine)
                    for name in ("oscmix-desk", "oscmix-desk-app")]
    for name in system.names:
        (system.files / name).write_text("the package " + name)
    system.sums = "".join("%s  %s\n" % (hashlib.sha256((system.files / name).read_bytes())
                                        .hexdigest(), name) for name in system.names)
    (system.files / LIST).write_text(system.sums + "%s  notes.txt\n" % ("0" * 64))
    keys[0].sign(system.files / LIST)
    return system


def test_pacman_gets_the_files_that_were_checked_and_not_the_caller_s(arch, capfd):
    seen = arch.folder / "seen"
    arch.change_installs("0.13.0", "--upgrade")
    arch.does.write_text(arch.does.read_text() + 'cat "$3" "$4" > "%s"\n' % seen)
    assert arch.helper.update("0.13.0", arch.files) is True
    [call] = arch.asked
    assert call.startswith("pacman --upgrade --noconfirm /")
    paths = [Path(word) for word in call.split()[3:]]
    assert [path.name for path in paths] == arch.names
    # Out of the caller's reach, and gone afterwards.
    assert paths[0].parent == paths[1].parent != arch.files
    assert not paths[0].parent.exists()
    assert seen.read_text() == "".join("the package " + name for name in arch.names)
    assert "ready" in capfd.readouterr().out.splitlines()


def test_files_the_caller_changes_after_the_copy_change_nothing(arch, monkeypatch):
    """The caller owns its files and may exchange them at any moment."""
    take = arch.helper.take

    def taken(source, target):
        take(source, target)
        source.write_text("something else")
    monkeypatch.setattr(arch.helper, "take", taken)
    seen = arch.folder / "seen"
    arch.change_installs("0.13.0", "--upgrade")
    arch.does.write_text(arch.does.read_text() + 'cat "$3" "$4" > "%s"\n' % seen)
    assert arch.helper.update("0.13.0", arch.files) is True
    assert seen.read_text() == "".join("the package " + name for name in arch.names)


def test_a_package_tool_hears_nothing_of_the_caller(arch):
    """What the caller sends is an answer to this program alone, and no
    answer to a question of the tool's."""
    heard = arch.folder / "heard"
    arch.change_installs("0.13.0", "--upgrade")
    arch.does.write_text(arch.does.read_text() + 'readlink /proc/self/fd/0 > "%s"\n' % heard)
    own, (reader, writer) = os.dup(0), os.pipe()
    os.dup2(reader, 0)
    try:
        assert arch.helper.update("0.13.0", arch.files) is True
    finally:
        os.dup2(own, 0)
        for handle in (own, reader, writer):
            os.close(handle)
    assert heard.read_text() == "/dev/null\n"


def test_the_check_leaves_nothing_beside_itself(arch, monkeypatch):
    """The folder is the package's, and root writes here."""
    place = arch.folder / "lib"
    place.mkdir()
    shutil.copy(repo_file("packaging/repository/verify.py"), place / "signature-check.py")
    monkeypatch.setattr(arch.helper, "CHECK", place / "signature-check.py")
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    arch.change_installs("0.13.0", "--upgrade")
    assert arch.helper.update("0.13.0", arch.files) is True
    assert [path.name for path in place.iterdir()] == ["signature-check.py"]


def refused(system, match, folder=None):
    with pytest.raises((ValueError, OSError), match=match):
        system.helper.update("0.13.0", folder or system.files)
    assert system.asked == []


def test_a_list_signed_by_another_key_is_refused(arch, keys):
    keys[1].sign(arch.files / LIST)
    refused(arch, "no single current")


def test_another_key_is_refused_even_where_the_certificate_holds_it(arch, keys, monkeypatch):
    monkeypatch.setattr(arch.helper, "PRIMARY", keys[1].primary)
    refused(arch, "does not match the project key")


def test_a_signature_of_a_revoked_part_of_the_key_is_refused(arch, keys):
    """A stolen signing key is worth nothing once the installed certificate
    knows of it, whatever was signed before."""
    copy = Key.__new__(Key)
    copy.home = arch.folder / "revoked"
    shutil.copytree(keys[0].home, copy.home, ignore=shutil.ignore_patterns("S.*"))
    copy.gpg("--command-fd", "0", "--edit-key", keys[0].primary,
             said="key 1\nrevkey\ny\n1\n\ny\nsave\n")
    refused_by(arch, copy.gpg("--armor", "--export", keys[0].primary))


def test_a_signature_after_the_key_s_end_is_refused(arch):
    past = "--faked-system-time", str(int(time.time()) - 3 * 86400)
    old = Key.__new__(Key)
    old.home = arch.folder / "old"
    old.home.mkdir(mode=0o700)
    old.gpg(*past, "--quick-generate-key", "test@example.invalid", "rsa2048", "cert", "1y")
    primary = old.fingerprints()[0]
    old.gpg(*past, "--quick-add-key", primary, "rsa2048", "sign", "1d")
    old.gpg(*past, "--yes", "--armor", "--digest-algo", "SHA256", "--output",
            str(arch.files / SIGNATURE), "--detach-sign", str(arch.files / LIST))
    arch.helper.PRIMARY = primary
    refused_by(arch, old.gpg("--armor", "--export", primary))


def refused_by(system, certificate):
    system.helper.CERTIFICATE.write_text(certificate)
    refused(system, r"did not sign these files, do not install them \(.*no single current")


def test_a_list_changed_after_the_signature_is_refused(arch):
    with open(arch.files / LIST, "a") as file:
        file.write("more\n")
    refused(arch, "no single current")


def test_a_package_changed_after_the_signature_is_refused(arch):
    with open(arch.files / arch.names[1], "a") as file:
        file.write("more")
    refused(arch, "is not the file the project signed, do not install it")


def test_a_list_without_the_wanted_release_is_refused(arch, keys):
    (arch.files / LIST).write_text(arch.sums.replace("0.13.0", "0.12.1"))
    keys[0].sign(arch.files / LIST)
    refused(arch, r"holds no one package oscmix-desk 0\.13\.0")


@pytest.mark.parametrize(("old", "new"), [("-1-", "-2-"), (os.uname().machine, "riscv64")])
def test_a_list_with_a_second_build_is_refused_and_another_machine_s_is_no_second(
        arch, keys, old, new):
    more = "".join(line.replace(old, new) + "\n" for line in arch.sums.splitlines())
    (arch.files / LIST).write_text(arch.sums + more)
    keys[0].sign(arch.files / LIST)
    if old == "-1-":
        refused(arch, r"holds no one package oscmix-desk 0\.13\.0")
    else:
        arch.change_installs("0.13.0", "--upgrade")
        assert arch.helper.update("0.13.0", arch.files) is True


@pytest.mark.parametrize("name", [LIST, SIGNATURE, 0, 1])
def test_a_missing_file_and_one_that_is_only_a_link_are_refused(arch, name):
    path = arch.files / (name if isinstance(name, str) else arch.names[name])
    kept = path.rename(arch.folder / "kept")
    refused(arch, "No such file")
    path.symlink_to(kept)
    refused(arch, "symbolic link")


def test_a_pipe_and_a_file_beyond_every_release_are_refused(arch, monkeypatch):
    path = arch.files / arch.names[1]
    path.unlink()
    os.mkfifo(path)
    refused(arch, "not a file of a release")
    path.unlink()
    path.write_bytes(b"x" * 5000)
    monkeypatch.setattr(arch.helper, "LARGEST", 4000)
    refused(arch, "not a file of a release")


def test_pacman_needs_the_folder(arch):
    with pytest.raises(ValueError, match="no folder"):
        arch.helper.update("0.13.0", None)


# -- the program -----------------------------------------------------------

def test_only_root_gets_past_the_command_line(monkeypatch, capsys):
    helper = load()
    monkeypatch.setattr(helper.os, "getuid", lambda: 1000)
    monkeypatch.setattr(sys, "argv", ["app-update", "0.13.0"])
    with pytest.raises(SystemExit) as ended:
        helper.main()
    assert ended.value.code == 2
    assert "as root" in capsys.readouterr().err


@pytest.mark.parametrize(("answer", "installs", "code", "last"), [
    ("go\n", True, 0, "+ apt-get"), ("", True, 1, "Nothing was changed."),
    ("go\n", False, 1, "oscmix-desk update: 0.13.0 did not get installed")])
def test_the_end_says_how_it_went(monkeypatch, capfd, answer, installs, code, last):
    system = System(monkeypatch, "deb")
    (system.folder / "Apt").touch()
    system.answer(monkeypatch, answer)
    if installs:
        system.change_installs("0.13.0", "install")
    monkeypatch.setattr(system.helper.os, "getuid", lambda: 0)
    monkeypatch.setattr(system.helper.os, "umask", lambda mask: 0)
    monkeypatch.setattr(system.helper.os, "chdir", lambda path: None)
    monkeypatch.setattr(sys, "argv", ["app-update", "0.13.0"])
    assert system.helper.main() == code
    assert capfd.readouterr().out.splitlines()[-1].startswith(last)


def test_the_project_s_key_is_the_one_the_repositories_are_signed_with():
    keys = json.loads(repo_file("packaging/keys/archive-key.json").read_text())
    assert keys["primary_fingerprint"] == load().PRIMARY


@pytest.mark.skipif(not GNUPG, reason="GnuPG is not installed")
def test_the_shipped_certificate_holds_that_key():
    shown = subprocess.run(
        ["gpg", "--batch", "--no-options", "--homedir", str(short_directory()), "--with-colons",
         "--show-keys", str(repo_file("packaging/keys/oscmix-desk-archive.asc"))],
        check=True, capture_output=True, text=True, timeout=60).stdout
    prints = [line.split(":")[9] for line in shown.splitlines() if line.startswith("fpr:")]
    assert prints[0] == load().PRIMARY
