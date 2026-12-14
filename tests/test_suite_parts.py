"""The suite's two parts as CI runs them: the window tests in shards, and
the rest without a window (tests/suite_parts.py)."""

import re
import subprocess
import sys
import tomllib

import pytest
import suite_parts
from support import PROJECT_ROOT, repo_file


def collected(*arguments):
    """The files of the tests that pytest collects with these arguments."""
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         *arguments], cwd=PROJECT_ROOT, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    return {line.split("::")[0].removeprefix("tests/") for line in done.stdout.splitlines()
            if "::" in line}


def test_the_files_go_longest_first_to_the_shard_with_the_least_time():
    seconds = {"a.py": 10, "b.py": 7, "c.py": 6, "d.py": 4, "e.py": 3, "f.py": 3}
    # a, b and c open the three; d joins c (6), e joins b (7), and f, with
    # all three at 10, the first.
    assert suite_parts.assign(seconds, 3) == [["a.py", "f.py"], ["b.py", "e.py"], ["c.py", "d.py"]]
    assert suite_parts.assign(seconds, 1) == [["a.py", "b.py", "c.py", "d.py", "e.py", "f.py"]]
    # More shards than files: the rest stay empty.
    assert suite_parts.assign({"a.py": 1}, 2) == [["a.py"], []]


@pytest.mark.parametrize("text", ["", "0/6", "7/6", "1/0", "a/6", "1-6", "1/6/2"])
def test_a_shard_is_one_of_its_count(text):
    with pytest.raises(pytest.UsageError):
        suite_parts.shard(text)


def test_the_measurement_names_every_file_with_window_tests_and_nothing_else():
    assert collected("-m", "window") == set(suite_parts.measured())


def test_the_eight_shards_of_ci_are_the_window_tests_each_once():
    shards = suite_parts.assign(suite_parts.measured(), 8)
    files = [name for part in shards for name in part]
    assert sorted(files) == sorted(suite_parts.measured())
    assert all(shards)
    # The selection pytest makes for a shard is that shard's files.
    assert collected("--window-shard", "2/8") == set(shards[1])


def test_no_window_starts_in_the_part_without_windows(monkeypatch):
    import app_window

    monkeypatch.setenv(suite_parts.NO_WINDOWS, "1")
    with pytest.raises(RuntimeError, match="part without windows"):
        app_window.headless_environment(1)


def test_ci_runs_every_shard_and_every_other_job_without_windows():
    workflow = repo_file(".github", "workflows", "ci.yml").read_text()
    window = workflow[workflow.index("\n  window:"):workflow.index("\n  coverage:")]
    assert "shard: [1, 2, 3, 4, 5, 6, 7, 8]" in window
    assert "Window Tests ${{ matrix.shard }}/8" in window
    assert 'make test-window SHARD="$SHARD" WINDOW_SHARDS=8' in window
    test = workflow[workflow.index("\n  test:"):workflow.index("\n  window:")]
    assert "make test-core" in test
    makefile = repo_file("Makefile").read_text()
    assert 'CORE = -m "not window"' in makefile
    # Each of these runs the suite, and each runs it without its windows.
    for target in ("test-core", "coverage", "flake", "mutation", "mutation-shard"):
        body = re.search(r"\n%s:\n((?:\t.*\n|.*\\\n)+)" % re.escape(target), makefile).group(1)
        runs = [line for line in body.splitlines() if "pytest" in line or "mutmut run" in line
                or "fork-check" in line]
        assert runs, target
        assert all("OSCMIX_NO_WINDOWS=1" in line for line in runs), (target, runs)
    pyproject = repo_file("pyproject.toml").read_text()
    assert 'pytest_add_cli_args = ["-m", "not window"]' in pyproject


def test_a_mutation_run_has_every_package_the_tests_import():
    # mutmut runs the tests in a copy that holds the packages it mutates and
    # what it is told to copy beside them. Without the app's package the run
    # ended at the first test of the app.
    settings = tomllib.loads(repo_file("pyproject.toml").read_text())["tool"]["mutmut"]
    source = repo_file("packaging").parent / "src"
    assert settings["source_paths"] == ["src/oscmix_desk/"]
    assert sorted(settings["source_paths"] + settings["also_copy"]) == sorted(
        "src/%s/" % module.parent.name for module in source.glob("*/__init__.py"))
