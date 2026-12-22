# Development

How to work on mergetrain itself. For using mergetrain in a repo, start with [quickstart](quickstart.md).

## Project layout

```text
mergetrain/
  src/mergetrain/
    __init__.py        # version
    __main__.py        # python -m mergetrain
    cli.py             # argument parsing and top-level dispatch
    cli_support.py     # shared JSON/config/rendering helpers
    commands/          # command-domain execution modules
      setup.py         # init, contract, version, demo, MCP
      queue.py         # enqueue, retry, supersede, dismiss, cancel
      inspection.py    # status, inspect, events, history, stats, logs
      deploy.py        # validation/deploy execution
      daemon.py        # single-repository auto-deploy/validation daemon command
      recovery.py      # reconcile, unlock, verify, cleanup
      hub.py           # multi-repository hub commands
    config.py          # safe YAML loading + typed policy validation
    daemon.py          # auto-deploy/validation daemon loop
    evidence.py        # evidence-backed outcome, validation, and batching metrics
    errors.py          # MergetrainError hierarchy
    command_runner.py  # managed subprocesses, POSIX shell, environment
    gate_runner.py     # gate scheduling, paths, fingerprints, verify hooks
    git_ops.py         # narrow Git/ref queries and worktree garbage collection
    git_runner.py      # queue-aware single/batch train orchestration
    atomic_push.py     # durable marker, atomic push, post-push verification
    validation_reuse.py # validated-train identity and reuse decisions
    worktree_manager.py # ephemeral/persistent integration worktrees
    observability.py   # job/train outcomes and event/heartbeat read models
    snapshot.py        # privacy-conscious status and hub read model
    models.py          # queue, lock, runner-event, and recovery-event dataclasses
    path_gates.py      # POSIX glob matching and NUL-safe Git diff parsing
    persistence/
      transactions.py  # BEGIN IMMEDIATE and time helpers
      connection.py    # writable/read-only SQLite connection policy
      schema.py        # column lists and upgrades of older databases
      jobs.py          # queue/job reads, mutations, validated trains
      leases.py        # liveness, token-fenced locks, orphan recovery
      claims.py        # atomic job+lease+event claim transactions
      events.py        # append-only event storage and scoped reads
      operations.py    # append-only reconcile plus historical recovery evidence
      recovery.py      # durable push markers and reconcile guards
  benchmarks/          # agent-adoption, discovery, and multi-agent harnesses; retired pilot evidence
  docs/                # this documentation set
  examples/            # example .mergetrain.yaml and agent metadata
  integrations/        # provider-neutral adapters and the Claude Code plugin
  tests/               # unittest suite
  pyproject.toml
  AGENTS.md  CHANGELOG.md  LICENSE  README.md
  llms.txt  llms-full.txt
```

mergetrain uses a `src/` layout and requires PyYAML for safe, consistent
`.mergetrain.yaml` parsing on every supported platform. The parser output is
then validated into typed runtime policy by `config.py`.

`cli.py` owns only parsing, handler selection, and the top-level error envelope.
Command modules own presentation and command orchestration for one domain; they
call runner, persistence, recovery, and observability APIs rather than carrying
business rules of their own. Shared CLI helpers stay narrow so command modules
do not import each other.

## Product-surface budget

Public product surface has an owner-evidence-gated growth budget. Before adding a CLI
command or flag, YAML field, daemon/Hub behavior, MCP tool, recovery action,
notification path, or validated-reuse control, read
the [product scope and complexity budget](product-scope.md). A qualifying change
must name the manual step, incorrect state, measured latency/cost, enforceable
safety guarantee, or repeated user workflow that justifies it. Prefer improving
or consolidating an existing surface and update the baseline in the same
change.

This review budget complements the blocking structural checks below. It is
deliberately semantic rather than a gameable line or flag counter: a new mode
inside an old command still consumes product-surface budget, while a private
refactor that preserves behavior does not.

## Running tests

mergetrain requires **Python 3.10+** (it uses `dataclass(slots=True)` and other
3.10+ features). On macOS the built-in `/usr/bin/python3` is 3.9 and fails fast
with `TypeError: dataclass() got an unexpected keyword argument 'slots'` — reach
for an explicit newer interpreter (`python3.15`), a virtualenv, or pyenv. This
repo pins `.python-version` to a 3.15 build so bare `python` resolves correctly
under pyenv shims; note that a system `python3` earlier on your `PATH` can still
shadow it, so prefer `python` or a versioned `python3.15` when in doubt.

The suite remains compatible with plain `unittest`. This is the
dependency-light contributor fallback; with the `src/` layout, put the package
on the path:

```sh
PYTHONPATH=src python -m unittest discover -s tests
```

Or install editable and run without `PYTHONPATH`:

```sh
python -m pip install -e .
python -m unittest discover -s tests
```

Pytest is configured with `pythonpath = ["src"]`, so the blocking CI and local
deploy-gate command always imports the current checkout even if the selected
interpreter also has an older mergetrain installed. Install the dev extra first;
it supplies pytest-xdist, Ruff, and mypy:

```sh
python -m pip install -e ".[dev]"
python -m pytest -q -n auto --cov=mergetrain --cov-report=term-missing --cov-report=json:.coverage.json
python scripts/check_critical_coverage.py .coverage.json
```

Some tests intentionally bind localhost sockets or inspect child processes. If
a restricted sandbox reports `PermissionError` for socket binding or `ps`,
rerun the full suite once outside that sandbox; repeating the same sandboxed
suite cannot add evidence. Use focused tests inside the sandbox before that
single full run.

## Testing strategy

The suite covers the behaviors that make the queue safe:

- **persistence** — atomic token-fenced claims; stale-owner rejection; cooperative whole-train cancellation; validated-train identity; resumable/scoped events; orphan recovery; and versioned legacy-DB migrations.
- **daemon** — default `--once` processes only auto jobs; `--validate-only`
  processes only manual jobs and pauses at an existing validated train; repeated
  DB connections do not leak file descriptors; a tick exception releases the
  lock and leaves the job queued.
- **git_runner** — managed subprocess heartbeats, timeout/process-group cleanup, cooperative cancellation, atomic refs, exact validation identity, integration movement, and failure isolation.
- **cli** — structured JSON errors and result counts, truthful exit codes,
  generated agent instructions, five-state status and next actions, resumable
  JSONL events, inspect/log termination, global option normalization, removed
  interface migration errors, and init output.
- **hub** — privacy-conscious read-only snapshots, per-repo error isolation,
  and the registry roster.
- **config** — safe YAML loading, ambiguous-scalar rejection, fail-closed deploy
  refs, positive queue timing, unique gate names, defaults, and path resolution.

When adding behavior, add or extend the matching `tests/test_*.py` module.

### Coverage and typing ratchets

Coverage is a regression guard, not a target to inflate with trivial tests.
The blocking pytest command enforces the measured cross-platform baseline of
88% overall coverage through `pyproject.toml`. It also writes `.coverage.json`
and runs `scripts/check_critical_coverage.py`, which applies higher floors to
correctness-critical modules:

| Module | Minimum |
| --- | ---: |
| `atomic_push.py` | 94% |
| `command_runner.py` | 85% |
| `gate_runner.py` | 94% |
| `git_ops.py` | 85% |
| `git_runner.py` | 91% |
| `persistence/claims.py` | 90% |
| `persistence/connection.py` | 87% |
| `persistence/events.py` | 94% |
| `persistence/jobs.py` | 90% |
| `persistence/leases.py` | 82% |
| `persistence/operations.py` | 94% |
| `persistence/recovery.py` | 86% |
| `persistence/schema.py` | 95% |
| `persistence/transactions.py` | 90% |
| `recovery.py` | 93% |
| `reuse.py` | 94% |
| `validation_reuse.py` | 83% |
| `worktree_manager.py` | 91% |

The original floors were chosen from the same successful Linux, macOS, and
Windows CI matrix. The collaborator floors preserve the exercised behavior
after the GitRunner and persistence responsibility splits, with conservative
headroom for platform-specific branches. The state-transition tests below
support the raised atomic-push, train-orchestration, job-store, recovery, and
overall floors; the blocking matrix confirms them before merge.
Raise them when durable state-transition coverage improves. Lower them only
with a documented explanation of which behavior moved or became unreachable.
A missing critical module in coverage JSON fails closed rather than silently
disappearing from the policy.

Mypy remains incremental for peripheral adapters and CLI rendering. The train
coordinator, its six correctness-critical collaborators, the persistence
package, and the existing recovery/reuse modules additionally reject untyped
definitions, check function bodies, reject implicit optionals, and warn on
`Any` returns. This
keeps the stricter boundary focused on lease fencing, process control,
worktrees, recovery, validation identity/reuse, and atomic push state rather
than forcing a repository-wide annotation rewrite.

The correctness ratchet directly executes the high-value state transitions
that were previously recorded as evidence gaps. These checks live in
`tests/test_critical_transitions.py` and cover:

- successful automatic clearing and audit of a dead-owner lock, plus the race
  where a replacement lock appears during the remote check;
- cancellation and failure of the deploy audit-ref preflight before the
  durable pending-push marker exists;
- validated-train reassembly that encounters a merge conflict or unexpectedly
  leaves the integration worktree dirty; and
- the row-count race where an active train changes while cancellation is being
  recorded, including rollback of every partial mutation.

Prefer similarly stateful boundary tests over tests that merely increase the
percentage.

### The fault matrix

`tests/test_fault_*.py` inject the failures that decide whether mergetrain tells
the truth about what shipped, against real git and a real bare remote:

| File | Injects |
| --- | --- |
| `test_fault_push_kill.py` | a real `git push --atomic` SIGKILLed mid-flight, once with the refs applied (`post-receive` hook) and once not (`pre-receive`), as one decision table |
| `test_fault_push_timeout.py` | a push exceeding `command_timeout_seconds`, both hook variants — the likeliest real ambiguous push, and the one that also runs on Windows |
| `test_fault_reconcile_ancestry.py` | a remote tip that moved *on top of* a landed deploy, a legacy no-audit rewind, and an audited deploy rewritten sideways that must block |
| `test_fault_lock_steal.py` | `unlock --force` stealing the lease between a landed push and its `deployed` write |
| `test_fault_db_contention.py` | a SQLite writer held past `busy_timeout` across the pre-push and post-push status writes |

Every fault-matrix test is now a normal passing expectation; there are no
`@unittest.expectedFailure` markers hiding a known incorrect state transition.

Run the suite in parallel — every case builds its own repo and bare remote, so the
work is I/O-bound on git and parallelism is nearly free:

```sh
python -m pytest -q -n auto
```

That is ~30s wall time versus ~160s serial on a 10-core machine, which is what
makes fault injection cheap enough to run on every push. CI uses `-n auto`.

The non-enumerable evidence came from the completed
[real-remote soak](soak.md): repeated released-wheel use on a confirmed
throwaway GitHub repository, classified operator interventions, and one
deliberate crash whose queue verdict matched the real remote. Its one-off
simulator is retired; the evidence note links to it at the `v3.1.1` tag.

## Claude Code plugin authoring

The self-marketplace manifest lives at `.claude-plugin/marketplace.json`; the
plugin itself lives under `integrations/claude/plugin`. Validate both surfaces
with the same strict CLI checks used by CI:

```sh
claude plugin validate integrations/claude/plugin --strict
claude plugin validate . --strict
python scripts/check_agent_protocol.py
```

The generated block in `CLAUDE.md` and the plugin's operating skill come
from the CLI's `render_agent_contract()` output. After intentionally changing
that contract, run `python scripts/check_agent_protocol.py --write` and review
the result. The checker also requires the skill reference tables to enumerate every
implemented `next_action` and MCP-local error code.

## Packaging

The build backend is `hatchling`; the wheel packages `src/mergetrain` and exposes the `mergetrain` console script.

```sh
python -m build
python -m pip install dist/*.whl
mergetrain --version
```

CI's `package` job installs the built wheel into a clean virtualenv, asserts
that Python imports the installed package rather than the checkout, and runs
`mergetrain demo --brief`. The demo drives the installed console script
through a disposable repository and bare remote, from init through an approved
atomic deploy, and exits non-zero when any outcome differs from the expected
one.

Release checks cover Python 3.10 through 3.15. See the
[release checklist](release.md) for the full publish flow.

## Documentation media

The introduction is a 14-second silent cycle of the default **batch** mode.
Passing C/D deploy while A/B return for repair. Ordered processing would hold
later landings behind an unresolved earlier submission; this is not an ordered
demo. The preserved recording ran version 3.5.0, before ordered was added.

Two large messages stay visible throughout the loop: **Passing work lands
first** and **Keep building during checks**. The first has the emphasis for
3.5 seconds; C/D remain applied while A/B are visibly repaired. At 3.5 seconds, agents start E/F
while mergetrain checks A/B. New work is labeled `Next task` in the same four
agent lanes. Applied receipts are grouped by batch. Letters retain recorded
work identity without a changing letter-by-letter narration. The still poster
contains both messages. Building during checks is possible in either mode.

| Visual work | Recorded branches | Outcome in this window |
| --- | --- | --- |
| A, B | `agent/faster-timeout`, `agent/health-check` | Repaired, resubmitted and applied |
| C, D | `agent/add-retries`, `agent/request-logging` | First compatible deployment |
| E, F | `agent/retry-backoff`, `agent/structured-log` | Committed during repair validation, refreshed, then applied |
| G, H | `agent/health-response`, `agent/retry-summary` | Drafts started during E/F validation, then refreshed without losing edits |
| I, J | `agent/capped-backoff`, `agent/log-request-id` | Drafts started after the third deployment |

All three deployments retain approval and the default recheck. A fresh clone of
the final local remote passes six tests. Four following drafts remain unsubmitted
on that final base. Their dashed cards distinguish them from submitted work.
At replay, work markers briefly fade and labels switch. The agent identities and
paths stay visible. This repeats a finite recorded window, with no completion
screen. It does not claim an infinite development session.

The capture scripts agent-authored changes and three operator approvals. It does
not launch an AI service. The four agent lanes represent roles, not recorded AI
process identities. Two capture-only gate barriers hold validation open while
E/F commits and G/H drafts are made. The evidence records both gate-ready times,
command intervals and the still-running validators. This makes overlap
reproducible; it is not a throughput benchmark. The fixture does not change
Mergetrain's queue, gates, approval rules or default recheck. The ordinary
`mergetrain demo` remains the shorter original walkthrough.

```sh
PYTHONPATH=src python scripts/capture_demo_cycle.py
npm --prefix docs/media install
node scripts/render_demo_loop.mjs
node --test scripts/test_demo_loop.mjs scripts/test_demo_story.mjs
```

The capture requires a POSIX terminal and only uses a disposable local repository
and bare remote. `docs/media/cycle-evidence.json` records commands, outputs,
return codes, overlap intervals, original and refreshed commits, replacement
jobs, three remote heads, and final drafts. `cycle-transcript.txt` is the readable
run. The renderer rejects missing repair, overlap, next-batch, deployment, final
test or draft evidence. The earlier repair-only recording remains in
`repair-evidence.json`, `repair-transcript.txt`, and `capture_demo_repair.py`.

The renderer exports `docs/images/mergetrain-loop.gif` (720×600, 20 fps), a
silent H.264 MP4 (960×800, 24 fps, baseline profile, fast-start metadata), and a
readable PNG poster. `docs/media/loop-production.json` contains evidence mapping,
asset hashes, sizes, mode, and the playback-to-story timing map. The 14-second
export shortens holds on the original story timeline while retaining repair,
both overlaps, all approvals and the default rechecks. It does not change the
recorded commands or imply that the commands finish in 14 seconds. It also
updates content-version query strings in the README and landing page so returning
visitors request the new files. `--stills`
renders just the poster. The README embeds the GIF. The landing page loads the
MP4 when visible, unless reduced motion or data saving is enabled. Playback
failure restores the poster and allows retry. GIF and still-image links remain
usable without JavaScript. Test on a real phone before claiming iOS or Android
playback has been verified; a narrow desktop viewport only verifies layout.

The original, longer production remains archived below for provenance.

The 50-second film and explainer use actual mergetrain 3.5.0 CLI results from
`docs/media/demo-evidence.json`. Four agent branches passed their unit tests
individually. Combined validation blocked the conflicting pair. The demo
operator explicitly dismissed that pair, then approved the compatible train.
Default pre-push checks reran, and the atomic push and verification succeeded
against a disposable local bare remote.

The walkthrough script performs the demo operator actions. Its exact-plan
authorization applies only to the disposable Git destination.

The graphics explain this recorded workflow. They are illustrations, not
screenshots of a graphical mergetrain application. Receipts use recorded stdout.
Sandbox and installed-tool paths are normalized. Command labels display the
Python module invocation as the equivalent console command. The evidence also
contains the normalized original argument vectors. Output and exit codes are
otherwise preserved. The complete transcript and gate-failure log are included
with the evidence. Timings describe this one run, not a performance benchmark.

GPT-6 Astra generated the SVG scene code from that evidence and the published
Oddfini page. `docs/media/demo-production.json` records the model and original
output hash. Playback does not call a model. Both images and all video frames
come from `docs/media/demo-scenes.mjs`.

To recapture evidence, use the reviewed checkout's Python environment:

```sh
PYTHONPATH=src python scripts/capture_demo_media.py
```

Review the recorded results before updating media. Rendering requires Node,
Sharp, and FFmpeg. Install the documentation-only dependency separately:

```sh
npm --prefix docs/media install
node scripts/render_demo_media.mjs
```

`--stills` exports only the SVGs, PNGs, and standalone explainer HTML. The full
render produces a silent H.264 MP4 at 1280×720, 24 fps, and exactly 50 seconds.
A 10-second preview GIF is exported from the opening scene. English captions are in `docs/images/mergetrain-demo.vtt`. Refresh the full CLI
recording with `vhs docs/demo.tape`; the tape uses the current public commands.
The Pages workflow stages the canonical media from `docs/images/` into
`site/media/` before publishing. Do not commit a duplicate copy there.

## Dogfooding: mergetrain deploys mergetrain

The repository commits its own `.mergetrain.yaml`, so `status --diagnose` reports real
configuration instead of running on defaults, and a train through this repo runs
the checks CI runs:

| Gate | Covers |
| --- | --- |
| `diff-check` | whitespace errors against the integration ref |
| `ruff`, `mypy` | the blocking `lint` CI job |
| `tests` | the full unit suite on Python 3.15, parallelized with pytest-xdist |

Install the `dev` extra in the control checkout. The gate wrapper searches
`.venv-3.15/bin`, then `.venv/bin`, then the runner's normal search path.
All gates use the same Python 3.15 interpreter across linked worktrees.

```sh
uv venv --python 3.15 .venv-3.15
uv pip install --python .venv-3.15/bin/python -e '.[dev]'
```

Only this repository opts into validated gate reuse for 30 minutes.
The toolchain fingerprint covers Python, the host platform, Git, installed
package versions and selected test settings. Changes to these inputs or
to the validated train or gate policy cause a full rerun. The fingerprint
cannot detect in-place edits to packages that retain their version.
The post-push CI check always runs.

Plain `unittest` discovery remains available as a
dependency-light contributor command, but it is intentionally not the deploy
gate: serial execution turns the current suite into a roughly five-minute
delay, while the CI-shaped parallel run completes in about one minute.

The repository's gate plan also exercises the resource scheduler shipped in
1.2: `ruff` and `mypy` share the `quality` parallel group, while `tests`
explicitly depends on both and consumes the complete four-token budget. This
shortens the independent lint phase without overlapping pytest-xdist's
CPU-heavy worker pool. The built-in integrity check still finishes first.

One machine cannot reproduce the whole matrix, so the CI legs it cannot run
(Windows, Intel macOS, Linux 3.10 and 3.15, `package`) are covered *after* the push by
the `github-ci` verify hook — [`scripts/verify-ci.sh`](../scripts/verify-ci.sh)
waits for the `ci.yml` run on the pushed SHA. Tunables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `MERGETRAIN_CI_WAIT_SECONDS` | `900` | how long to wait for a conclusion |
| `MERGETRAIN_CI_POLL_SECONDS` | `15` | interval between polls |
| `MERGETRAIN_CI_WORKFLOW` | `ci.yml` | workflow to watch |

The hook checks the push workflow for the deployed commit. A confirmed job
failure records `failed`. Missing credentials, an unavailable GitHub CLI,
an inconclusive query, cancellation without a failed job or an expired wait
returns exit 75 and records `unknown`. Both outcomes keep the deployed job in
Attention. Recheck with `mergetrain verify --job ID` when evidence is available.

## Conventions

- Keep the core provider-neutral. Service-specific deploy logic belongs in `gates`/`deploy.verify` config or an [adapter](adapter-pattern.md), never in the core package.
- Any new shell execution path (gates, verify hooks, subprocess calls) must be documented; see [security](security.md).
- Never put provider credentials in examples or tests.
