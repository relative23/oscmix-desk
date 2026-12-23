"""Each command line action works on the desk and the file the command line named."""

import pytest
from support import signed, write_config

from oscmix_desk import cli
from oscmix_desk.constants import EXIT_CONFIG, EXIT_DIFFERS, EXIT_FAILURE, EXIT_OK

ROUTE = "[route:main]\nplayback = 1/2\noutput = 1/2\n"
#: A section of some later version: a warning by default, a refusal with --strict.
LATER = "[someday]\nvalue = 1\n"


@pytest.fixture
def desk(tmp_path):
    write_config(tmp_path / "profiles" / "late.conf", LATER + ROUTE + "level = -6\n")
    return write_config(tmp_path / "routing.conf", ROUTE)


def run(desk, *said):
    return cli.main(["--config", str(desk), *said])


def test_a_strict_comparison_refuses_what_a_plain_one_passes_over(desk):
    assert run(desk, "--diff-profile", ":main", "late") == EXIT_DIFFERS
    assert run(desk, "--strict", "--diff-profile", ":main", "late") == EXIT_CONFIG


def test_a_strict_list_marks_the_profile_a_strict_switch_would_refuse(desk, capsys):
    assert run(desk, "--list-profiles") == EXIT_OK
    assert "BROKEN" not in capsys.readouterr().out
    assert run(desk, "--strict", "--list-profiles") == EXIT_OK
    assert "BROKEN" in capsys.readouterr().out


@pytest.mark.parametrize(("said", "asked", "written"), [
    (["--dump-config"], "_dump_config", {}),
    (["--dump-config", "--include-written"], "_dump_config", {"include_written": True}),
    (["--diff"], "_diff", {}),
    (["--snapshot"], "_snapshot", {}),
    (["--capture", "evening"], "capture_text", {}),
])
def test_an_action_gets_the_desk_in_effect_and_the_file_it_came_from(desk, monkeypatch, said,
                                                                    asked, written):
    calls = []

    def action(config, config_path, **options):
        calls.append(([route.name for route in config.routes], config_path, options))
        return None if asked == "capture_text" else EXIT_OK

    monkeypatch.setattr(cli, asked, action)
    assert run(desk, *said) == (EXIT_FAILURE if asked == "capture_text" else EXIT_OK)
    assert calls == [(["main"], desk, written)]


def test_only_the_actions_that_show_the_desk_say_its_notices(desk, monkeypatch):
    said = []
    monkeypatch.setattr(cli, "log_desk_notices", said.append)
    for action in ("_diff", "_dump_config", "_pipewire_sinks"):
        monkeypatch.setattr(cli, action, signed(getattr(cli, action), EXIT_OK))
    run(desk, "--dump-config")
    assert said == []
    run(desk, "--diff")
    run(desk, "--pipewire-sinks")
    assert [len(config.routes) for config in said] == [1, 1]


def test_the_log_names_the_file_the_desk_was_read_from(desk, monkeypatch, caplog):
    caplog.set_level("INFO", logger="oscmix-session")
    monkeypatch.setattr(cli, "_diff", signed(cli._diff, EXIT_OK))
    run(desk, "--diff")
    assert str(desk) in caplog.text
    caplog.clear()
    (desk.parent / "active-profile").write_text("late\n")
    run(desk, "--diff")
    (line,) = [record.getMessage() for record in caplog.records
               if record.getMessage().startswith("configuration: ")]
    assert str(desk.parent / "profiles" / "late.conf") in line


@pytest.mark.parametrize(("flag", "values", "operation"), [
    ("--check", [], "check"), ("--diff-profile", [":main", "late"], "comparison"),
    ("--profile", ["late"], "switch"), ("--no-profile", [], "restore")])
def test_a_refused_device_option_is_explained_by_the_action_it_was_given_with(
        desk, capsys, flag, values, operation):
    with pytest.raises(SystemExit) as refused:
        run(desk, "--device", "Fireface 802", flag, *values)
    assert refused.value.code == 2
    assert operation in capsys.readouterr().err.split(flag + ": ")[1]
