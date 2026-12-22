# Design & architecture

mergetrain is a local-agent / worktree / deploy-branch-first deploy train. It serializes the committed branches that AI coding agents produce — each in its own Git worktree — through one queue, one runner, a Git merge train, configurable gates, atomic pushes, and an optional auto-only daemon.

This document describes the model and how the pieces fit together. For task-oriented detail, see the sibling guides: [install](install.md), [quickstart](quickstart.md), [config reference](config.md), [CLI reference](cli.md), [daemon](daemon.md), [failure modes](failure-modes.md), [security](security.md), [agent contract](agent-contract.md), [adapter pattern](adapter-pattern.md), [product scope](product-scope.md), and [development](development.md).

## Core flow

1. A user or agent commits work on a task branch.
2. The branch is enqueued into a SQLite queue.
3. A single runner claims the runner lock.
4. The runner creates a temporary detached Git worktree from the configured integration ref.
5. The runner merges queued task branches in FIFO order (the *merge train*).
6. Pre-push gates run once over the integrated result.
7. In deploy mode, the verified `HEAD` is pushed atomically to the configured refs.
8. Post-push verify hooks run.
9. Each job is marked `validated`, `deployed`, `blocked`, or `failed`.
10. Temporary worktrees are removed unless `--keep-worktree` is set.

The default `queue.processing: batch` combines queued work. Optional `ordered`
processing claims only the earliest unresolved `queue_order`. Each original
submission starts at its job ID; `retry` transfers its position to a fresh job
in the same transaction that cancels the failed attempt. The order survives
restart without an adapter ledger. Ordered claims cannot pass a failed,
blocked or unapproved earlier submission. A successful Git landing completes
its ordered position; post-push verification warnings remain visible without
holding later submissions. An uncertain push still requires reconciliation.
Existing runner leases,
atomic pushes, reconciliation, confirmation, and default rechecks are shared.
Processing policy is approval-bound; the default batch identity is unchanged.

Task agents never push deploy refs themselves; they enqueue the exact committed
HEAD and stop. One separately authorized runner (or daemon) owns merge, test,
push, and verify. Ordinary task or integration intent is not deploy approval.
Approval is either a human-readable one-shot decision bound internally to the
exact train or explicit bounded unattended authorization for a named task scope
and destination.

Relative queue, log, and integration-worktree state resolves to one shared
control checkout across standard Git linked worktrees. The current task
worktree remains the repository/branch identity used for readiness checks, but
all linked worktrees observe the same SQLite queue and runner lock and run the
control checkout's `.mergetrain.yaml`. This keeps
state ownership singular without adding a queue-selection mode.

## Runtime responsibility boundaries

`GitRunner` is the queue-aware coordinator, not the implementation home for
every Git, process, gate, worktree, and push primitive. Its collaborators have
one-way responsibilities:

| Module | Owns |
| --- | --- |
| `command_runner.py` | managed subprocess lifecycle, timeout/cancellation, the cross-platform POSIX-shell contract, and command environment construction |
| `git_ops.py` | narrow Git/ref queries, pending/audit ref names, push-rejection classification, and worktree garbage collection |
| `gate_runner.py` | deterministic gate scheduling, path selection, verify hooks, and gate/environment fingerprints |
| `validation_reuse.py` | validation identity construction and the fail-closed validated-reuse decision table |
| `worktree_manager.py` | ephemeral and persistent integration-worktree preparation, cleanup, and declared cache handling |
| `atomic_push.py` | the clean-tree tripwire, durable pending marker, audit ref, atomic push classification, and post-push verification state |
| `failure_isolation.py` | ordered subset selection, per-train probe cache and failure attribution |
| `git_runner.py` | queue events, lease fencing, train assembly, probe execution and fallback |

Dependencies point toward the narrow collaborators: `git_runner` composes
them, while CLI and recovery code import only the primitives they use. The
collaborators must not import `git_runner`; this avoids cycles and keeps queue
state orchestration at the outer boundary. The isolation algorithm receives ordered jobs and
a callback that checks one subset. It returns individual failures, conflict
groups and survivors. The runner owns Git operations, fallback, queue updates
and validation of the survivors as a fresh train.

The CLI follows the same outer-boundary rule. `cli.py` owns `argparse`, handler
selection, and the process-level error envelope. Execution lives under
`commands/`, grouped into setup, queue, inspection, deploy, daemon, recovery,
and hub domains. `cli_support.py` contains only genuinely shared serialization,
configuration preflight, recovery-next-action, and human rendering helpers.
Command modules can call core services, but core services never import the CLI;
command modules also do not call each other. This keeps command names, flags,
exit codes, and versioned JSON shapes stable while making each execution path
have one obvious implementation home.

### Enforced dependency guardrails

`python scripts/check_architecture.py` parses production imports and is a
blocking CI check. It enforces the dependency direction described above:

- core modules do not import `cli.py`, `cli_support.py`, or `commands/`;
- command modules do not import one another;
- `persistence/` depends only on persistence primitives, models, and errors;
- Git/process/gate/worktree collaborators do not import the `GitRunner`
  coordinator;
- MCP stays independent of core business logic and uses only the machine
  contract, the shared error-redaction primitive, and the CLI's config-file
  discovery (which validates a per-call `repo` argument before any child runs);
  the Hub read model uses only its documented config, snapshot, and transaction
  dependencies;
- production modules have no internal import cycles.

The same check has a deliberately coarse monolith backstop: Python production
modules fail only beyond 2,500 lines or 100 KB. It is a boundary-loss alarm, not
a style target; smaller responsibility-specific budgets can be ratcheted
separately. If a new legitimate dependency is needed, update this document and
the explicit rule in the same reviewed change rather than bypassing the check.

## Concepts

**Job** — one task branch in the queue. It records a human-readable `task` name,
the `branch`, the originating `worktree_path`, a `status`, separate
`push_status` and `verify_status` outcomes, the SHAs captured at enqueue
(`base_sha`, `head_sha`), the integration result SHA the runner produces
(`deploy_sha`), validation-train and deployment-generation identity,
timestamps, a `log_path`, a `note`, and the `auto_deploy` flag.

**Validated train** — the exact group of jobs that passed a validation run. Each
member stores the shared `train_id`, expected `train_size`, `validated_at`,
`validation_base_sha`, and `validation_sha`, plus its own
`validated_head_sha`. New validations also record the validation tree, gate
policy, environment, and ordered train identity hashes. This makes the approval
target machine-readable and lets the deploy runner reject partial or changed
trains.

`status --diagnose` compares `validation_base_sha` with the locally known
integration ref. A changed base does not revoke deploy eligibility: deploy
reassembles the exact member HEADs on the current integration tip and reruns the
gates before push. The diagnostic prevents an earlier gate result from being
mistaken for current deploy evidence.

**Runner lock** — a single `runner` row in the `locks` table with an owner,
last heartbeat, expiry, and unique lease token. Claimed jobs carry the same token, so a stale
runner cannot refresh the lease or overwrite results after ownership changes.

**Run event** — an append-only, structured progress record for claiming,
fetching, assembly, gates, readiness, push, verification, and terminal outcomes.
`events` and the status read models use these records rather than parsing logs
or guessing from process output.

**Integration worktree** — normally a disposable, detached Git worktree created
under `state.worktree_root`, named
`{project.name}-mergetrain-{job_id}-{random8}`, starting from the integration
ref. An opt-in persistent validation workspace instead uses the derived stable
path `{project.name}-validation-workspace` and preserves only declared,
Git-ignored cache directories across compatible validations. Deploy reassembly
and bisect probes always remain disposable. The runner lock serializes the
persistent path, resets tracked inputs and cleans undeclared generated content
before use, and never pushes from it. Agents therefore never check out or push
the deploy branch.

**Gate** — a pre-push verification command (`gates` in config) run inside the
integration worktree. Top-level gates may optionally declare repository-relative
`paths` patterns. A scoped gate runs when any path changed between the captured
integration base and exact deploy SHA matches; path discovery failure is
fail-closed and runs the gate. A gate failure is a pre-push failure: nothing
ships.

**Verify hook** — a post-push verification command (`deploy.verify` in config) run after the push to confirm the deploy is live.

**Deployment generation** — one atomic push and its post-push verification
result. Every member records a shared random `deployment_id`, the credential-
free destination identity, and the verification-policy identity before remote
I/O. A definitive rejection or unlanded cancellation clears that identity; a
landed deployment retains it so one later recheck can resolve every member
without grouping by train ID or commit SHA.

**Auto job** — a job enqueued with `--auto` (`auto_deploy = 1`). It is the only
kind the default and Hub daemons will deploy. `--auto` does not mean the agent
decided to auto-deploy; it records that the caller already holds explicit
unattended-deploy approval. The single-repo `daemon --validate-only` mode is the
inverse queue filter: it validates only manual jobs and cannot deploy.
Auto jobs also store a credential-free hash of the approved fetch endpoint,
the effective push endpoint, integration ref, payload refs, and permanent
audit-ref policy. A daemon restart, retry, `pushurl` change, or live URL rewrite
cannot silently redirect that approval.

See the [config reference](config.md) for how gates, verify hooks, and worktree paths are configured.

## Data model

State lives in a single SQLite database, initialized on connect.

### `deploy_queue`

```sql
CREATE TABLE IF NOT EXISTS deploy_queue (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  task          TEXT NOT NULL,
  branch        TEXT NOT NULL,
  worktree_path TEXT NOT NULL DEFAULT '',
  status        TEXT NOT NULL DEFAULT 'queued',
  base_sha      TEXT NOT NULL DEFAULT '',
  head_sha      TEXT NOT NULL DEFAULT '',
  deploy_sha    TEXT NOT NULL DEFAULT '',
  requested_at  TEXT NOT NULL,
  started_at    TEXT NOT NULL DEFAULT '',
  finished_at   TEXT NOT NULL DEFAULT '',
  log_path      TEXT NOT NULL DEFAULT '',
  note          TEXT NOT NULL DEFAULT '',
  auto_deploy   INTEGER NOT NULL DEFAULT 0,
  approval_destination_sha TEXT NOT NULL DEFAULT '',
  approval_execution_policy_sha TEXT NOT NULL DEFAULT '',
  train_id      TEXT NOT NULL DEFAULT '',
  train_size    INTEGER NOT NULL DEFAULT 0,
  validated_at  TEXT NOT NULL DEFAULT '',
  validation_base_sha TEXT NOT NULL DEFAULT '',
  validation_sha TEXT NOT NULL DEFAULT '',
  validated_head_sha TEXT NOT NULL DEFAULT '',
  validation_tree_sha TEXT NOT NULL DEFAULT '',
  validation_gate_policy_sha TEXT NOT NULL DEFAULT '',
  validation_environment_sha TEXT NOT NULL DEFAULT '',
  validation_train_sha TEXT NOT NULL DEFAULT '',
  reused_validation_sha TEXT NOT NULL DEFAULT '',
  claim_token   TEXT NOT NULL DEFAULT '',
  cancel_requested_at TEXT NOT NULL DEFAULT '',
  pending_deploy_sha TEXT NOT NULL DEFAULT '',
  pending_deploy_remote TEXT NOT NULL DEFAULT '',
  pending_deploy_refs TEXT NOT NULL DEFAULT '',
  pending_deploy_destination_sha TEXT NOT NULL DEFAULT '',
  deployment_id TEXT NOT NULL DEFAULT '',
  deployment_destination_sha TEXT NOT NULL DEFAULT '',
  verification_policy_sha TEXT NOT NULL DEFAULT ''
);
```

Schema v12 adds `approval_destination_sha`. Legacy/blank auto approvals cannot
be proven against a current destination, so production daemon claims fail
closed; manual deploy commands remain explicit operator actions.

Schema v13 adds the internal `pending_deploy_destination_sha`. It is a
credential-free hash of the exact push endpoint and ref policy used for an
interrupted push. Reconcile accepts the currently resolved endpoint only when
that hash matches, so recovery never follows a changed `pushurl`. The field is
intentionally omitted from the public job JSON contract. A v12 marker migrated
with a blank hash remains parked: v2.3.1 cannot prove its historical endpoint
from current config and will not reconcile it automatically.

Schema v14 adds the internal `approval_execution_policy_sha` to auto jobs. It
binds approval to the semantic gate policy (including the default command
timeout), validation-reuse configuration and authorization, and verify hooks.
Legacy rows migrate with a blank value and therefore fail closed instead of
being silently upgraded to the current policy. The field is intentionally
omitted from public job JSON.

Schema v15 adds the three internal deployment-generation fields. They are
written atomically with the pending-push marker, shared by all train members,
and omitted from public job JSON. Existing rows migrate with blank identity:
recovery may resolve a selected legacy row explicitly, but never guesses a
group from a train ID or deploy SHA, and an automatic re-run requires a
persisted matching verification policy.

### `locks`

```sql
CREATE TABLE IF NOT EXISTS locks (
  name          TEXT PRIMARY KEY,
  owner         TEXT NOT NULL,
  worktree_path TEXT NOT NULL DEFAULT '',
  head_sha      TEXT NOT NULL DEFAULT '',
  acquired_at   TEXT NOT NULL,
  heartbeat_at  TEXT NOT NULL DEFAULT '',
  expires_at    TEXT NOT NULL,
  token         TEXT NOT NULL DEFAULT ''
);
```

### `run_events`

```sql
CREATE TABLE IF NOT EXISTS run_events (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  claim_token TEXT NOT NULL DEFAULT '',
  job_id      INTEGER,
  phase       TEXT NOT NULL,
  state       TEXT NOT NULL DEFAULT 'info',
  message     TEXT NOT NULL,
  detail      TEXT NOT NULL DEFAULT '',
  created_at  TEXT NOT NULL
);
```

### `recovery_operation_events`

```sql
CREATE TABLE IF NOT EXISTS recovery_operation_events (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  invocation_id TEXT NOT NULL DEFAULT '',
  operation     TEXT NOT NULL,
  state         TEXT NOT NULL,
  applied       INTEGER NOT NULL DEFAULT 0,
  detail        TEXT NOT NULL DEFAULT '',
  created_at    TEXT NOT NULL
);
```

Schema version 11 inserts one `tracking` baseline and then records a `started`
event before each recovery invocation. Historical `recover` entries remain
readable; v3 writes `reconcile`. A separate terminal
event records success, conflict, expected refusal, or error. If the process
dies between them, the invocation remains visibly incomplete. This sparse
local ledger is unbounded; it contains only command kind, apply mode, aggregate
result detail, and timestamps—never task text, branches, paths, credentials, or
telemetry. The baseline also distinguishes a new database, whose all-history
window is complete, from an upgraded database with an honestly unknown
pre-baseline interval.

Lease tokens remain internal. `RunEvent.to_dict()` removes `claim_token`, as do
the public job and lock models. `RecoveryOperationEvent.to_dict()` likewise
removes its internal correlation ID. The `hub status --json` payload also
omits local worktree and log paths and reduces the owner identity to
`local:<pid>`.

### Connection policy

`connect()` creates the parent directory, sets the row factory to
`sqlite3.Row`, and applies `PRAGMA busy_timeout = 5000` and
`PRAGMA journal_mode = WAL`. Writes are wrapped in `BEGIN IMMEDIATE`
transactions to take an early lock and reduce queue-state conflicts under
concurrent writers. Status and Hub builders wrap their related
`SELECT` statements in one deferred read transaction, fixing counts, jobs,
events, and the resulting action to one WAL snapshot without blocking writers.
Each evolving table's columns are defined once: a fresh database is created
from that list, and an older one gains whichever columns it lacks, then its
indexes and version backfills, in one transaction. Databases newer than the
running binary fail closed.

### Persistence responsibility boundaries

Callers import from the `persistence/` module that owns each operation. The
modules expose SQLite semantics directly—there is no ORM, generic repository
layer, or re-export façade:

| Module | Owns |
| --- | --- |
| `transactions.py` | write transactions, stable read snapshots, rollback/commit handling, and `QueueBusy` translation |
| `connection.py` | writable versus observer-only connections, WAL/FULL pragmas, and state-directory safety |
| `schema.py` | the column lists, upgrades of older databases, and forward-version refusal |
| `jobs.py` | queue/job reads and compare-and-swap mutations plus validated-train identity |
| `leases.py` | process liveness, token-fenced runner locks, and marker-aware orphan splitting |
| `claims.py` | cross-boundary atomic claims that acquire a lease, select jobs, and record the claim event in one transaction |
| `events.py` | append-only run events, retention, resume, and job/train scoping |
| `operations.py` | append-only recovery-command starts/terminals and windowed reads |
| `recovery.py` | fsync-backed pending-push markers and deploy-reconcile guards |

Dependencies flow from the small transaction/schema primitives toward jobs,
leases, events, and recovery, then into `claims.py` where an operation genuinely
needs several boundaries atomically. Persistence modules do not depend on CLI,
Git, or runner orchestration concerns.

## Job lifecycle

**Active states:** `queued`, `in_progress`, `blocked`, `failed`, `validated`,
`needs_reconcile`.
**Terminal states:** `deployed`, `canceled`.

| State | Meaning |
|---|---|
| `queued` | Waiting to be processed. |
| `in_progress` | Claimed by a runner with a unique lease token. |
| `blocked` | Merge conflict or a policy situation needing human action. |
| `failed` | Command failure or unexpected error. |
| `validated` | A `validate` run succeeded; the exact train remains deployable and nothing was pushed. |
| `needs_reconcile` | A durable push marker exists but the remote outcome is not yet proven; deploy remains paused until reconcile resolves it. |
| `deployed` | A `deploy` push succeeded; inspect `verify_status` for the independent post-push outcome. |
| `canceled` | Cancelled by a user. |

A branch may only re-enter the queue once its previous job is terminal.

Routine output projects these details into five product states: Waiting,
Running, Ready, Attention, and Done. The database vocabulary remains detailed
because crash recovery requires it; users branch on the projection and inspect
detail only when needed.

**All claims are atomic.** Lock acquisition, job selection, and the transition to
`in_progress` occur in one `BEGIN IMMEDIATE` transaction. Every selected row
receives the lock's unique claim token. Manual deploy claims the oldest complete
eligible validated train and leaves newer validated or queued jobs untouched.
The selected train ID is bound internally and is never a user input.

## Runner behavior

### Validation and deployment

The shared runner handles one or many jobs. It creates a unique integration
worktree, fetches the configured remote, merges each exact task commit, checks
tree integrity, runs gates, and removes the temporary worktree. Subprocess
output streams to the job log while a polling loop renews the lease, checks
cancellation, and enforces command timeouts. Losing the token stops the process
group and prevents stale state writes.

During `validate`, the runner merges all queued jobs into one integration
worktree in order. A branch that conflicts is marked `blocked`, `git merge
--abort` is attempted, and the remaining jobs are still tried. Gates then run
**once** over the whole train. If a pre-push gate fails, the train is torn
down and the failure is isolated. A one-job train needs no isolation: its
failed tree is exactly the base plus that job, so the job finishes `failed`
without its gates running again. Multi-job trains use subset re-assembly and
gate probes to find either an
individually failing job (`failed`) or a minimal set of jobs that pass alone but
fail together — a **semantic conflict**, finished `blocked` with partner job IDs
in `conflict_with` and partner SHAs in the note. Every conflict member is
verified to pass alone before being blamed; probes that hit merge conflicts
or a non-reproducing failure abort probing and fall back to one-by-one
isolation, which runs each job as a one-job train. Surviving jobs re-run as a
fresh train, so nothing ships without a full gate pass over the exact final
combination. Successful jobs receive
a shared train identity and validation SHA. Path-scoped gates are evaluated
against each probe's captured base and exact probe SHA, so a skipped gate cannot
hide a failure during isolation.

Failed trains containing two or three merged jobs probe individual jobs in
train order until one is proven to fail alone. The remaining jobs then run as
a fresh combined train; another failure there triggers isolation again. If
every individual job passes, joint-failure minimization still verifies the
conflict members and their combination. Larger failed trains retain recursive
subset bisection. This reduces probes for a small train with one bad job, while
multiple independent failures can require an extra gate run. Final-combination
gates and the default pre-push gate rerun remain required.

During a later validated deploy, the selected train is atomic: every current
task branch must still resolve to its recorded `validated_head_sha`, and the
stored member count and shared metadata must be complete. The runner starts
from the current integration ref, merges the recorded commits, and evaluates
the configured gate policy. The default path reruns all gates; explicitly
authorized validated-gate reuse follows the stricter identity checks below.
Integration movement is therefore safe, but an identity mismatch,
merge conflict, or gate failure blocks/fails the whole approved train rather
than shipping a subset. On success, every member is marked `deployed` with the
new shared `deploy_sha`.

Validated-gate reuse is an explicit optimization layered on top of that safe
default. Committed configuration (`deploy.reuse.enabled`) must authorize it;
v3 has no per-deploy override. The runner checks the exact integration
base, current task heads, ordered train identity, validation commit and tree,
semantic gate/fingerprint policy, adapter-provided environment hash, and age.
Only the unchanged case restores and pushes the exact `validation_sha` while
skipping reusable gates; gates marked `always_rerun_on_deploy` still execute.
Any mismatch either falls back to the full path or fails closed according to
policy, and events explicitly say whether each gate was reused, skipped because
no changed path matched, or run. If changed-path discovery is unavailable while
considering reuse, scoped gates run instead of inheriting an ambiguous skipped
result.
Schema v5 adds the reuse identity fields with empty defaults. Older validated
rows remain deployable through the full gate path but cannot be reused because
they do not claim an identity that was never recorded.

### Atomic push

Deploy mode pushes the verified commit to every ref in `git.push_refs` and to a
content-addressed recovery audit ref in the same atomic operation:

```sh
git push --atomic --no-follow-tags --recurse-submodules=no \
  --force-with-lease=refs/mergetrain/deploys/<sha>:<expected-or-empty> \
  <remote> <sha>:<ref1> <sha>:<ref2> ... \
  <sha>:refs/mergetrain/deploys/<sha>
```

`--no-follow-tags` and `--recurse-submodules=no` keep operator push settings
from widening the approved push: `push.followTags` would also publish local
tags, and `push.recurseSubmodules` or `submodule.recurse` would push submodule
commits to other repositories. Check that submodule commits are published in a
gate if the project needs it.

Before approval, the control checkout resolves `git remote get-url --push
--all <remote>`. Mergetrain requires exactly one result, rejects relative local
paths, canonicalizes absolute local paths, and pins the resulting raw URL in an
in-memory destination object. Audit lookup and push each use a fresh random
sentinel URL that Git rewrites once to that frozen endpoint through
command-scoped configuration. Rules matching the endpoint itself therefore do
not get a second chance to redirect it, including rules inserted between audit
lookup and push. Split fetch and push endpoints remain valid. Raw credentials
are neither persisted nor included in the subprocess argv or logs.

The lease permits only creation or the identical existing value. Mergetrain
never force-rewrites or deletes these remote audit refs. They remain after the
local `refs/mergetrain/pending/<job_id>` recovery pin is cleared and let
`reconcile` distinguish "never landed" from "landed, then payload refs were
rewritten." A mismatch or concurrent audit-ref change rejects the entire atomic
push.

An explicitly empty `push_refs` value is rejected while loading config; only an
omitted field defaults to the integration branch.

Human-gated deploys may carry the `deploy_plan_sha` emitted by preview. The hash
covers the exact validated train, resolved fetch/push destination identity, pre-push
gate/reuse policy, and post-push verify hooks. It is checked inside the claim
transaction, against the exact validated train being claimed, and again
immediately before the recovery marker and atomic push, including for trains
that bisect or isolation re-run. A confirmed deploy never claims queued jobs.
Auto jobs use the narrower persisted destination identity at the same two
boundaries.

Contract 2 uses the canonical `deploy` vocabulary throughout. Machine state
remains `deployed`/`deploy_sha`. Completion proves the Git ref update only; it
does not by itself prove or authorize a provider release.

### Post-push verify policy

Because a push already updates the remote, a verify-hook failure after push does
**not** mark jobs `failed`. The jobs stay `deployed` with
`push_status=succeeded`. A hook that exits 75 leaves `verify_status=unknown`.
Other nonzero exits set `verify_status=failed`. Reverification applies the same
rule to the entire deployed group. CLI results use
`result=warning`/`ok=true`, and the terminal completion event stays in warning
state so it cannot visually erase the unresolved verification result. A schema
v4 migration backfills legacy `deployed` rows as pushed and recognizes the
canonical warning-note prefix when available; otherwise historical verification
remains `not_run` because no stronger fact was persisted. A deploy whose
verification did not finish, because an error came after the push, records
`verify_status=unknown` and is also graded `result=warning`; the daemon reports
both cases as `unverified:<n>` rather than `landed:<n>`. See [failure
modes](failure-modes.md#post-push-verify-failure).

Unknown and failed verification remain current Attention until explicitly
resolved; a later deployment cannot hide them. For schema-v15 deployments,
`verify --job` checks that the stored verification-policy identity matches the
current hooks, runs those hooks once against the recorded deploy SHA, and
updates the entire deployment generation in one transaction. Missing or
changed policy fails closed and requires the existing explicit
`--ack succeeded/failed` review path. Legacy rows have no trustworthy grouping
or policy identity, so automatic re-verification is refused rather than
silently treating an empty current hook list as success.

## Daemon model

The daemon is a foreground runner. By default each tick checks for `queued`
jobs with `auto_deploy = 1`; only if any exist does it claim and deploy the
batch. Before claim it atomically blocks any auto job whose persisted approved
destination differs from the current destination. `daemon --validate-only`
instead checks only manual queued jobs, runs the
batch with deployment disabled, and pauses while any validated train exists.
That pause is checked both read-only and inside the claim transaction so a
second train cannot slip past the approval boundary. Both modes release only
the exact lease token they acquired and finish the current tick before exiting
on `SIGINT`/`SIGTERM`. The Hub daemon retains only the auto-deploy policy.
Operational detail and supervisor recipes are in the [daemon guide](daemon.md).

## Agent CLI observability

The SQLite `run_events` table is the durable progress journal. `events --jsonl`
reads it with an exclusive integer event cursor and adds follow-only heartbeat
frames from the current runner lock. Persisted event IDs are resumable; heartbeat
frames are ephemeral because the lock already stores only the latest heartbeat.
The table retains the newest 5,000 events, so callers that reconnect beyond that
window start from the oldest retained row.

Job filtering reconstructs a run from the job's current claim token and tokens
on prior job-specific events. Shared batch events have no job ID but carry the
same internal token, so `events --job` can include fetching/gating while excluding
other jobs' individual merge/completion records. Tokens remain internal and are
removed from every CLI payload.

`inspect` combines the latest run events, job timestamps, runner lock heartbeat,
and persisted push/verify outcomes into one snapshot. It provides stable outcome
categories for jobs and trains instead of requiring callers to parse notes.
`logs` deliberately remains separate: the runner publishes the confined log path
when processing starts, and the command follows raw output only after an explicit
job-ID request. Structured events contain redacted command templates or safe
return-code summaries, never subprocess output.

Scoped followers terminate after draining events when all selected jobs validate
or deploy, fail/block, cancel, or lose the matching lease. Unscoped follow is an
operator-wide feed and continues until interrupted.

## Read model

`hub status --json` embeds one read-only snapshot per registered repository:
its counts, runner lock, recent jobs and events, selected and validated
trains, reuse explanation, and next action. During gates, `inspect` and
`events` in that repository expose structured gate position and a redacted
command template, so a reader can tell what is running instead of only
repeating a log message. The snapshot's dashboard-era ETA and progress read
model was retired in contract 5
([migration](contract.md#contract-4-to-5-hub-read-model-retirement)).

No read surface has a write path: cancel, retry, validate, deploy, and recovery
remain explicit CLI actions.

Structured events are capped at the newest 5,000 rows to keep observability
bounded without requiring a separate maintenance process.

## Safety & liveness

The runner lock records an owner (`{user}:{pid}` by default) and an expiry. Owner liveness is derived from the trailing PID:

- parse failure → `unknown`
- `os.kill(pid, 0)` succeeds → `alive`
- `ProcessLookupError` → `dead`
- `PermissionError` → `alive`
- other `OSError` → `unknown`

From that: a **dead** owner's lock is reclaimed immediately; an **alive** owner is never stolen, even past TTL; an **unknown** owner whose lock has not expired blocks progress; an unknown owner with an expired lock but an `in_progress` job is **not** auto-reclaimed (a human must inspect). If there is no lock but `in_progress` jobs remain, the next claim re-queues them with the note `re-queued by mergetrain (previous runner gone)`. Recovery commands are in [failure modes](failure-modes.md).

## Branch model

Each agent/session works on its own task branch (for example `agent/feature-a`). Before enqueue: changes committed, worktree clean, current branch matching `--branch`, and no other active job for the same branch. The runner merges task branches onto the integration ref in order:

```
origin/main
  + agent/a
  + agent/b
  + agent/c
  = deploy_sha
```

On success every merged job shares that `deploy_sha`. A conflicting branch becomes `blocked`; the fix is to rebase it against the integration branch, commit a clean result, and enqueue a **new** clean job — reusing a blocked job in place is deliberately not the model, because a fresh clean job is more predictable for an agent to drive.

## Design principles

mergetrain is built so an LLM agent can operate it reliably:

- **Small grammar.** Normal work uses `init`, `status`, `enqueue`, `validate`,
  `deploy`, and `inspect`.
- **JSON-first.** JSON mode returns structured success, partial failure, and
  error payloads; a job failure returns a nonzero exit.
- **Next safe action.** `status --json` emits an exact `next_action` so an agent
  does not infer one.
- **Explicit consent.** Interactive deploy shows and confirms one exact plan;
  unattended eligibility needs bounded `--auto` approval; destructive cleanup
  needs `gc --apply`.
- **Machine detail stays internal.** Agents and users do not copy commit SHAs,
  train IDs, or deploy-plan hashes.

The full operating contract is in [agent-contract.md](agent-contract.md).

## Provider neutrality

The core ships no provider APIs for Kubernetes, AWS, Argo, Vercel, GitHub, GitLab, or any service-specific platform. Provider behavior is expressed through shell commands in `gates` and `deploy.verify`, or through a thin adapter outside the core package — see the [adapter pattern](adapter-pattern.md).

## Product direction

Version 3 freezes the six-verb core grammar and the five-tool MCP surface. The
next work is external adoption evidence and authority/recovery benchmarks, not
new engine features. A new public surface must pass the evidence-based
[product-scope admission test](product-scope.md).
