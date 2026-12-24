PYTHON ?= python3
SCRIPTS = bin/oscmix-session bin/oscmix-desk-app
PACKAGE = src/oscmix_desk
# The desktop app: a second package, which may use a toolkit.
APP = src/oscmix_desk_app
SHELL_SCRIPTS = install.sh uninstall.sh scripts/verify-unit.sh scripts/install-payload.sh scripts/stage-install.sh packaging/oscmix-desk.install systemd/system-sleep/oscmix service/openrc/oscmix-desk service/runit/run service/runit/finish service/runit/log-run service/runit/hup service/resume
SHELL_SCRIPTS += scripts/qualify-leap.sh
# Repeats for the flakiness gate. The suite binds real Unix sockets and
# runs background threads, so a single green run proves little.
REPEAT ?= 5
# Restart cycles for `make soak`. The scheduled workflow runs 200.
SOAK_CYCLES ?= 50
# A mutated decoder can allocate forever before its CPU timeout. Bound each
# runner/worker to 2 GiB; clean tests run under the same limit before mutants.
MUTATION_VMEM_KB ?= 2097152

.PHONY: all check test test-core test-window lint typecheck deadcode coverage mutation mutation-shard \
	mutation-join mutation-merge flake soak \
	verify-hardware install uninstall clean

all: check

# The fast gates, in the order that fails fastest. CI adds `coverage`
# (with its ratchet), `flake`, the unit-file verification and the build
# of the pinned oscmix; the release checklist runs those by hand.
check: lint typecheck deadcode test

test:
	$(PYTHON) -m pytest -q

# CI runs the suite in two parts (tests/suite_parts.py): the tests that start
# the desktop app's window take nearly all of its time, so they run once, in
# $(WINDOW_SHARDS) shards, and every other job runs the rest, under which a
# window refuses to start. `test` runs both here.
CORE = -m "not window"
WINDOW_SHARDS ?= 8
test-core:
	OSCMIX_NO_WINDOWS=1 $(PYTHON) -m pytest -q $(CORE)

test-window:
	$(PYTHON) -m pytest -q -m window --window-shard "$(SHARD)/$(WINDOW_SHARDS)"

lint:
	$(PYTHON) -m py_compile $(SCRIPTS) service/run-session
	$(PYTHON) -m ruff check .
	shellcheck $(SHELL_SCRIPTS)

# --strict on the package: it is the whole runtime, and nothing in it has
# an excuse for an untyped boundary. The bin/ shims stay on the relaxed
# setting because they exist to bootstrap sys.path before any import.
typecheck:
	$(PYTHON) -m mypy --strict $(PACKAGE)
	$(PYTHON) -m mypy --strict $(APP)
	$(PYTHON) -m mypy --ignore-missing-imports --scripts-are-modules $(SCRIPTS)

# Runtime and tooling only. A monkeypatch stub must accept the signature
# it replaces whether or not it uses every parameter, so "unused" in a
# test says nothing; in the runtime it is a defect.
#
# 60 % rather than 80: at 80 vulture reports only what it is nearly
# certain of, and three functions with no caller at all sat below that
# line through five releases. What is legitimately unused by the runtime
# -- test contracts, documented data -- is listed with its reason in
# quality/vulture-allowlist.py, which vulture reads as usage.
deadcode:
	$(PYTHON) -m vulture $(PACKAGE) $(APP) $(SCRIPTS) scripts/ packaging/oscmix-setup packaging/package-guard quality/vulture-allowlist.py --min-confidence 60

# parallel mode plus a combine step: the integration tests measure the
# session subprocess too, and each process writes its own data file. The
# window tests are left out: their app runs in a process of its own that is
# not measured, and the service's code they reach in-process the rest reaches.
coverage:
	$(PYTHON) -m coverage erase
	OSCMIX_NO_WINDOWS=1 $(PYTHON) -m coverage run -m pytest -q $(CORE)
	$(PYTHON) -m coverage combine
	$(PYTHON) -m coverage report

# The only check that measures audio rather than messages. Needs a
# connected interface, a running backend and a quiet bus; exits 77 and
# says why when any of those is missing, so it is safe to wire into CI.
verify-hardware:
	$(PYTHON) scripts/verify-hardware.py --evidence hardware-evidence.json

# Answers what coverage cannot: whether the assertions catch a wrong
# value or merely execute the line. A full run takes hours, so it is not part of
# `check`; the baseline in quality/ turns the result into a ratchet.
# mutmut forks a child per mutant after importing the tests, so the suite
# must first pass in a forked child too; otherwise its failures read as kills.
# Every mutation target first checks the tools against requirements-mutation.txt.
mutation:
	$(PYTHON) scripts/mutation-tools-check.py
	OSCMIX_NO_WINDOWS=1 $(PYTHON) scripts/mutation-fork-check.py $(CORE) tests/
	ulimit -v $(MUTATION_VMEM_KB) && OSCMIX_NO_WINDOWS=1 $(PYTHON) -m mutmut run --max-children 4
	$(PYTHON) scripts/mutation-policy.py

# The same run in parts, as the nightly CI job runs it: one shard of
# $(SHARDS) per runner, its results recorded, then mutation-join joins the
# shards into ./mutants (scripts/mutation-shards.py) and mutation-merge also
# judges them as one run. Nightly CI fails when the join fails; the score
# itself only reports there.
SHARDS ?= 10
SHARD_OUTPUT ?= build/mutation-shard
SHARD_RESULTS ?= build/mutation-shards/*
mutation-shard:
	$(PYTHON) scripts/mutation-tools-check.py
	OSCMIX_NO_WINDOWS=1 $(PYTHON) scripts/mutation-fork-check.py $(CORE) tests/
	pattern=$$($(PYTHON) scripts/mutation-shards.py pattern "$(SHARD)" "$(SHARDS)") \
		&& ulimit -v $(MUTATION_VMEM_KB) \
		&& OSCMIX_NO_WINDOWS=1 $(PYTHON) -m mutmut run --max-children 4 "$$pattern"
	$(PYTHON) scripts/mutation-shards.py record "$(SHARD)" "$(SHARDS)" --output $(SHARD_OUTPUT)

mutation-join:
	$(PYTHON) scripts/mutation-tools-check.py
	$(PYTHON) scripts/mutation-shards.py merge $(SHARD_RESULTS)

mutation-merge: mutation-join
	$(PYTHON) scripts/mutation-policy.py

# Runs the suite repeatedly: races in the socket/threading fakes only show up
# across runs, and one such race was shipped before this gate existed. Without
# the window tests, which would make each run forty minutes long.
flake:
	@for i in $$(seq 1 $(REPEAT)); do \
		echo "--- run $$i/$(REPEAT)"; \
		OSCMIX_NO_WINDOWS=1 $(PYTHON) -m pytest -q $(CORE) || exit 1; \
	done

# A convenience, not the gate. The gate is .github/workflows/soak.yml,
# which runs on a schedule -- a soak that has to be invoked by hand is a
# soak that does not run. This target exists to reproduce a scheduled
# failure locally. ~1.2 s per cycle.
soak:
	OSCMIX_SOAK_CYCLES=$(SOAK_CYCLES) $(PYTHON) -m pytest tests/test_soak.py -q

install:
	./install.sh

uninstall:
	./uninstall.sh

clean:
	rm -rf build tests/__pycache__ .pytest_cache .ruff_cache .mypy_cache \
		.coverage htmlcov mutants hardware-evidence.json
