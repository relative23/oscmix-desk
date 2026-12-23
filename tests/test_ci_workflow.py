"""Hygiene rules for the CI workflow itself.

Written after a job with no `timeout-minutes` hung on `sudo apt-get
update` and burned GitHub's 360-minute default -- six hours, on a job
whose measured maximum is under seven minutes. Four of the six jobs had
no timeout at the time; nothing said they should.

Parsed textually rather than with PyYAML, which is not a dev dependency
and would be a lot of weight for this. A textual parse can silently find
nothing and pass, so the test asserts it found the jobs it expects
before it asserts anything about them -- otherwise a formatting change
would turn this into a test that always succeeds.
"""

import re

from support import repo_file

WORKFLOW = ("quality", "test", "window", "coverage", "flake", "mutation", "mutation-score",
            "build-oscmix")
#: The nightly jobs: the mutation shards and the job that judges them together.
NIGHTLY = ("mutation", "mutation-score")


def _jobs(name="ci.yml"):
    """Job id -> its block of the workflow, for jobs that run somewhere."""
    text = repo_file(".github", "workflows", name).read_text()
    blocks = re.split(r"\n  (?=[\w-]+:\n)", text)
    found = {}
    for block in blocks:
        match = re.match(r"\s*([\w-]+):", block)
        if match and "runs-on:" in block:
            found[match.group(1)] = block
    return found


def test_the_parse_finds_the_jobs_it_is_about_to_judge():
    # The guard on the guard. Without it, a reformat that breaks the
    # regex makes every assertion below vacuously true.
    assert set(_jobs()) == set(WORKFLOW)


def test_every_ci_job_has_a_timeout():
    """No job may inherit GitHub's 360-minute default.

    That default is not a ceiling anybody chose for this repository. It
    was reached once, by `sudo apt-get update` hanging on a runner, on
    the one job that builds upstream -- and the run sat there for six
    hours before GitHub killed it.
    """
    missing = sorted(job for job, block in _jobs().items()
                     if "timeout-minutes:" not in block)
    assert missing == [], (
        "these inherit the 360-minute default: %s" % missing)


def test_timeouts_are_bounded_for_their_job_cost():
    """A timeout of 300 would be a default with extra steps.

    Each one is meant to catch a hang, so it belongs well above the
    job's measured maximum and far below the default -- the numbers are
    recorded in the workflow next to them. Mutation had its own ceiling,
    240 and then 330 minutes, until the run was split into shards in
    0.10.0; a shard has to fit the same bound as every other job.
    """
    too_generous = {}
    for job, block in _jobs().items():
        found = re.search(r"timeout-minutes:\s*(\d+)", block)
        if found and int(found.group(1)) > 180:
            too_generous[job] = int(found.group(1))
    assert too_generous == {}, (
        "these are long enough to hide a hang: %s" % too_generous)


def test_five_mutation_shards_have_time_to_finish():
    # Run 50853733016 exhausted 150 minutes twice on shard 2 even though
    # the counter was still advancing. Re-measure if the split changes.
    block = _jobs()["mutation"]
    minutes = re.search(r"^    timeout-minutes:\s*(\d+)", block, re.MULTILINE)
    assert minutes is not None
    assert int(minutes.group(1)) > 150


# --------------------------------------------------------------------------
# The concurrency group, which decides whether a commit is tested at all.
# --------------------------------------------------------------------------

def _concurrency(name="ci.yml"):
    """The `concurrency:` block, comments stripped and folded to one line.

    `group:` is a folded scalar over two lines, so a test that matched
    the raw text would break on a rewrap rather than on a change of
    meaning.
    """
    text = repo_file(".github", "workflows", name).read_text()
    match = re.search(r"\nconcurrency:\n(.*?)\n\w", text, re.DOTALL)
    assert match, "no concurrency block -- this test judges nothing"
    body = [line.split("#")[0] for line in match.group(1).splitlines()]
    return " ".join(" ".join(body).split())


def test_a_push_gets_its_own_concurrency_group():
    """Otherwise a commit can reach main having run no jobs at all.

    A group holds one running run and one queued run, and a third
    arrival cancels the queued one. Three pushes to main inside an hour
    did exactly that: the middle run reported `cancelled` with zero jobs
    and nothing was ever tested on that commit. Keying the group on the
    commit means no push run can ever be queued behind another.
    """
    assert "github.sha" in _concurrency()


def test_a_pull_request_still_supersedes_its_own_older_revisions():
    """The behaviour the group existed for in the first place: pushing a
    fix to a PR should not leave the previous revision burning runners.
    Both halves have to be there, so the fix above cannot be "drop the
    grouping entirely"."""
    group = _concurrency()
    assert "github.ref" in group
    assert "github.event_name == 'pull_request'" in group
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" \
        in group


# --------------------------------------------------------------------------
# Which jobs run when.
# --------------------------------------------------------------------------

def _job_condition(job, name="ci.yml"):
    """The `if:` line of one job, or None when it has none."""
    block = _jobs(name)[job]
    match = re.search(r"^\s{4}if: (.+)$", block, re.MULTILINE)
    return match.group(1).strip() if match else None


def test_the_mutation_job_runs_nightly_and_not_on_every_push():
    """Measured 2026-08-24: 72 minutes, and the cost is mutants times
    suite time, so it grows multiplicatively with the project.

    The value was never in the gate. The score has never failed one, in
    any run. It was in reading the survivors, which found three real
    defects in 0.3.0 -- including pinning silently not working -- while
    the policy was green either way. A nightly score change still
    prompts that reading, a day later.
    """
    for job in NIGHTLY:
        condition = _job_condition(job)
        assert condition is not None
        assert "schedule" in condition
        assert "push" not in condition


def test_every_other_job_still_runs_on_a_push():
    """The nightly move is for the one expensive job, not a retreat from
    per-push checking. Nothing else may quietly follow it."""
    for job in WORKFLOW:
        if job in NIGHTLY:
            continue
        condition = _job_condition(job)
        assert condition is None or "push" in condition, (
            "%s no longer runs on a push: %s" % (job, condition))


def test_the_score_waits_for_every_shard():
    block = _jobs()["mutation-score"]
    assert re.search(r"^\s{4}needs: mutation$", block, re.MULTILINE)
    assert "!cancelled()" in _job_condition("mutation-score")
    assert "make mutation-join" in block


def _steps(job):
    """The steps of one job, each as its block of text."""
    return re.split(r"\n\s{6}- ", _jobs()[job])[1:]


def test_jobs_running_the_core_suite_check_out_full_history():
    # The contributor check reads the whole log, including in the clean
    # suite each mutation shard runs before testing any mutants.
    for job in ("test", "coverage", "flake", "mutation"):
        checkout = [step for step in _steps(job) if "uses: actions/checkout@" in step]
        assert len(checkout) == 1, job
        assert re.search(r"^          fetch-depth: 0 *(?:#.*)?$", checkout[0], re.MULTILINE), job


def test_a_night_without_a_joined_result_fails_while_the_score_only_reports():
    """November 8 to 12, 2026: every shard stopped after nine minutes and
    the nights stayed green, because both jobs had continue-on-error. A
    missing joined result is broken tooling; the score keeps its old
    standing, a report that prompts reading the survivors."""
    block = _jobs()["mutation-score"]
    assert not re.search(r"^\s{4}continue-on-error:", block, re.MULTILINE)
    join = [step for step in _steps("mutation-score") if "make mutation-join" in step]
    policy = [step for step in _steps("mutation-score") if "mutation-policy.py" in step]
    assert len(join) == 1
    assert "continue-on-error" not in join[0]
    assert len(policy) == 1
    assert re.search(r"^\s{8}continue-on-error: true$", policy[0], re.MULTILINE)


def test_the_mutation_jobs_install_the_pinned_tools():
    # mutmut pinned alone met pytest 9.2.0, which it cannot run under.
    for job in NIGHTLY:
        block = _jobs()[job]
        assert "pip install -r requirements-mutation.txt" in block, job
        assert "mutmut==" not in block, job
        assert "requirements-mutation.txt\n" in block.split("cache-dependency-path:")[1], job


def test_the_release_fingerprints_every_requirements_file():
    # The tag build refuses a tree whose tested files changed after the
    # software qualification; a requirements file it does not list could.
    workflow = repo_file(".github", "workflows", "release.yml").read_text()
    names = sorted(path.name for path in
                   repo_file("requirements-dev.txt").parent.glob("requirements*.txt"))
    assert "requirements-mutation.txt" in names
    for name in names:
        assert "'%s'" % name in workflow, name


def test_the_release_collects_the_packages_a_native_run_builds():
    # A release takes one manifest for each package of a target and refuses
    # any other set: the names are the components the repository builder knows,
    # Arch has no repository client, and only APT's targets bring the
    # transitional package of the former GTK companion.
    workflow = repo_file(".github", "workflows", "release.yml").read_text()
    assert ("              components = ({'core', 'app'} if target == 'arch' else\n"
            "                            {'core', 'app', 'repository'} if target.startswith"
            "(('fedora', 'opensuse'))\n"
            "                            else {'core', 'app', 'gtk', 'repository'})\n") in workflow
    builder = repo_file("scripts", "build-repository.py").read_text()
    assert ("PACKAGE_NAMES = {'core': 'oscmix-desk', 'app': 'oscmix-desk-app',\n"
            "                 'repository': 'oscmix-desk-repository'}\n") in builder
    assert "FORMER_NAMES = {'gtk': 'oscmix-desk-gtk'}\nTRANSITIONAL = {'deb': FORMER_NAMES}\n" in (
        builder)
    targets = re.search(r"for target in \((.*?)\):", workflow, re.DOTALL).group(1)
    assert sorted(re.findall(r"'(\w+)'", targets)) == [
        "arch", "debian13", "fedora44", "fedora45", "opensuse16", "ubuntu2404", "ubuntu2604"]


def test_the_workflow_is_scheduled_at_all():
    """A job conditioned on `schedule` in a workflow with no schedule
    never runs again, and nothing would say so."""
    text = repo_file(".github", "workflows", "ci.yml").read_text()
    head = text[:text.index("\njobs:")]
    assert "schedule:" in head
    assert re.search(r"cron:", head)


def test_the_release_check_reads_the_sweep_format_the_tool_writes():
    # The release workflow still checked schema 2 and top-level
    # before/after states after the sweep moved to one transaction per
    # lease; only the tag build would have noticed.
    workflow = repo_file(".github", "workflows", "release.yml").read_text()
    tool = repo_file("scripts", "sweep-writes.py").read_text()
    checked = re.findall(r"sweep\['schema'\] == (\d+)", workflow)
    written = re.findall(r'"schema": (\d+),', tool)
    assert checked
    assert checked == written
    for field in ("transactions", "complete", "not_restored", "before_messages",
                  "after_messages"):
        assert "'%s'" % field in workflow, field
        assert re.search(r"""['"]%s['"]|\b%s=""" % (field, field), tool), field


def test_every_test_and_script_a_run_names_is_in_the_tree():
    # A job that names a removed file fails only when it runs: the GTK check
    # and the launcher's tests were named by a workflow and by the source
    # qualification's list when they went.
    sources = sorted(repo_file(".github", "workflows").glob("*.yml"))
    sources.append(repo_file("scripts", "test-distribution.sh"))
    named = set()
    for source in sources:
        named.update(re.findall(r"\b((?:tests|scripts)/[\w./-]+\.(?:py|sh))\b",
                                source.read_text()))
    assert len(named) > 30
    assert "tests/backend_app.py" in named
    assert "tests/test_install_former_mixer.py" in named
    assert not sorted(name for name in named if not repo_file(*name.split("/")).is_file())


def test_the_backend_job_s_tests_ask_for_no_library_the_job_does_not_install():
    # A test that asks pkg-config for a library passes on a developer's machine and
    # fails on the runner: one built a probe against gtk+-3.0 after libgtk-3-dev
    # had gone from the job's packages (2026-12-11).
    workflow = repo_file(".github", "workflows", "ci.yml").read_text()
    job = workflow[workflow.index("name: Build Upstream oscmix"):
                   workflow.index("Parse generated named sinks")]
    packages = re.search(r"apt-get install -y --no-install-recommends \\\n(.*)\n", job).group(1)
    assert packages.split() == ["build-essential", "pkg-config", "libasound2-dev", "pipewire-bin",
                                "libfontconfig1"]
    tests = re.findall(r"tests/\w+\.py", job[job.index("python -m pytest -q"):])
    assert tests == ["tests/backend_control.py", "tests/backend_mixer.py",
                     "tests/backend_writes.py", "tests/backend_gui.py", "tests/backend_app.py",
                     "tests/backend_remote.py", "tests/test_backend_series.py"]
    sources = [repo_file(*name.split("/")) for name in tests]
    sources += sorted(repo_file("tests", "backend_mixer").glob("*.c"))
    sources += sorted(repo_file("tests").glob("*.c"))
    assert len(sources) > 12
    assert [path.name for path in sources if "pkg-config" in path.read_text()] == []
    assert [path.name for path in sources if "gtk" in path.read_text().lower()] == []

