# Changelog

## Unreleased

- On Windows, treat inconclusive `OpenProcess` failures as unknown so another
  runner cannot take over an unexpired lease on a transient probe error.

## 3.9.0 - 2026-12-23

### Upgrade notes

- Machine contract **5**, config schema **2** and queue schema **16** remain
  compatible. No database migration is required.
- Upgrade the CLI, plugins and all submitting clients before enabling
  `path_policies`. Restart daemons when idle and reconnect MCP sessions.
  Review existing jobs separately. The new rules apply at submission.
- Upgrade runners before using verify hook exit code 75. Keep deployments
  with `verify_status=unknown` in Attention until the result is confirmed.

### Changes

- Add optional `path_policies` to check branch-specific `allow` and `deny`
  patterns before enqueue, retry and supersede (#285). Existing jobs are
  unaffected. Upgrade all submitting clients before enabling this setting.

- Explain how to compare parallel sessions at normal speed with faster modes
  using total model spend per merged task. Add a laptop workflow for
  balancing session count against queue wait and test time.

- Collect packaged tests in routine CI and run the full source distribution
  suite during pre-release checks. Keep testing the archive before upload.

- Run this repository's local gates on Python 3.15. Reuse unchanged validation
  results for up to 30 minutes and rerun on toolchain changes.

- Test Python 3.15 and use Intel macOS in CI. Run four combinations on
  pushes to main and pull requests. Require the full release matrix on
  the signed commit before production publication.

- Separate failure attribution from Git and queue operations while preserving
  probe order, fallback and fresh validation of surviving jobs.

- Share verification warning rules across job views and recovery. Read worktree
  diagnostics in one Git status call and preserve literal changed paths for
  both branch policies and gate selection.

- Check untracked files and submodule changes even when Git hides them.
  Run the built-in whitespace check against the captured commits.
- Treat verify hook exit 75 as an inconclusive result on deploy and recheck.
  It leaves the deployment in Attention with `verify_status=unknown`.
  Other nonzero exits still report failure. Upgrade runners before relying on
  this distinction.
- Use the control checkout's development tools for this repository's CLI and
  MCP gates. Report missing CI evidence separately from confirmed test failures.

## 3.8.0 - 2026-12-18

### Upgrade notes

- Machine contract **5**, config schema **2** and queue schema **16** remain
  compatible. No database migration is needed. Batch processing stays the default.
- Finish pending work before changing execution policy. Upgrade the CLI,
  restart daemons at an idle boundary and refresh plugin and MCP sessions.
  Enable ordered lookahead only after all clients run 3.8.0.
- Use exactly one target for `cancel` and `dismiss`. Positional IDs still work.
  Combining `dismiss --all` with another target now fails before any mutation.

### Changes

- Validate ordered submissions in parallel and push in queue order. Configure
  2–8 validation slots and optional shared worker and memory budgets.
- Share deterministic checks across stacked submissions with explicit
  `cache_inputs` and environment fingerprints. Keep mandatory deploy checks.
- See the longest active gate and estimated completion time in `status`, and
  gate reuse rates in `stats`. JSON adds `active_run_estimate` and `reuse_rate`.
- Select a single recovery target with `--branch NAME` or `--job ID`, including
  numeric branch names.

## 3.7.1 - 2026-10-27

### Upgrade notes

- Machine contract **5**, config schema **2**, and queue schema **16** are
  unchanged. No database migration or approval renewal is required.
- Upgrade the CLI and restart existing daemons at the idle boundary with the
  same launch arguments. This loads the wake-time lease renewal, safe unlock,
  and redirected-log fixes. Keep the current queue and deployment policy.
- Refresh Codex, Claude Code, and agy plugins and start fresh MCP sessions;
  launchers pin **3.7.1**. MCP clients that support server icons receive the
  new blue/white express logo. See [upgrading](docs/upgrading.md#maintenance-update-in-371).

### Changes

- Use the approved blue express logo for MCP identity icons, the Codex plugin,
  and the website. Include transparent light/dark PNGs in the package so MCP
  clients can display the server icon without downloading an external image.
- Write each `daemon` and `hub daemon` line to a redirected log as it
  happens. Python block-buffers stdout that goes to a file, so a daemon
  started with `>> .mergetrain/daemon.log 2>&1 &` kept its log empty until it
  exited or had buffered several kilobytes. The documented start no longer
  needs `PYTHONUNBUFFERED=1`.
- Renew the runner lease as soon as the machine wakes. Renewals were
  scheduled on the monotonic clock, which stops while a Mac sleeps, but the
  lease expires by the wall clock: after a sleep longer than
  `queue.lock_ttl_minutes`, `status` recommended `unlock_wedged_runner` for up
  to one more heartbeat interval.
- Clear an alive or unknown owner's lock with `unlock --force` only after its
  lease expires and the owner misses a heartbeat. Keep a valid lease even if
  the heartbeat setting changed while its train ran. Watch an expired lease
  for one `queue.heartbeat_interval_seconds` plus 5 s and refuse with exit 4
  if it renews, including during the remote check. Clear only the unchanged,
  expired lease. An old unlock recommendation can no longer stop a renewed
  healthy train.

### Maintenance

- Wait for both gate PID files to contain valid PIDs in the Ctrl-C test.
  Reading a newly created, still-empty file could fail before the test sent
  SIGINT on a busy CI runner.

### Documentation

- Add pinned MCP setup instructions for Codex, Claude Code, and VS Code /
  GitHub Copilot. Explain the separate deployment form and the interactive
  terminal fallback when a client reports cancellation without showing it.
- Add a tested guide for several Claude Code and Codex sessions on one laptop:
  linked worktrees as the enqueue boundary, unattended `--auto` landing, heavy
  gates on a shared CPU, `caffeinate` and sleep, quiet periods, a `pre-push`
  accident guard, read-only outcome reports for orchestrating sessions, and
  repositories whose `AGENTS.md` ships to users. Real Claude Code and Codex
  sessions handed off through the shared queue without naming it in the prompt.
- Give `gates[].paths` its own configuration section with its matching and
  fail-closed rules and a heavy-gate example.
- Start the documented background daemon after one foreground tick: on a new
  queue, the log redirect into `.mergetrain/` failed before the directory
  existed.

## 3.7.0 - 2026-10-19

### Upgrade notes

- Machine contract **5**, config schema **2**, and queue schema **16** are
  unchanged. Status adds `repo`; existing consumers can ignore this additive
  field. Default batch processing and existing approval identities stay intact.
- Refresh Codex, Claude Code, and agy plugins and start fresh MCP sessions.
  Their launchers pin **3.7.0**. Upgrade the CLI and restart existing daemons
  at the idle boundary with their same arguments and approval scope. See
  [upgrading](docs/upgrading.md#repository-scope-in-370).
- All five MCP tools accept an optional `repo`. Repeat the same value on
  every call for a task; omitting it uses the launch repository. Explicit
  launch `--config` or `--db` paths keep that server bound to its original
  checkout; cross-checkout calls return `unknown_scope` before any CLI runs.

### Changes

- Let the five existing MCP tools select a configured checkout per call and
  report the answering checkout in status. Keep explicit launch config/DB
  paths bound to the original checkout, refusing other scopes before any
  CLI runs. Preserve independent queues, linked-worktree sharing, and the
  existing human-confirmed deployment plan. Thanks to
  [Drezzler](https://github.com/Drezzler) for the contribution in
  [#273](https://github.com/yongjip/mergetrain/pull/273).
- Keep task scope consistent in the agent instructions, distinguish
  checkout paths from shared queues, and follow the reported action when
  the correct repository has degraded Git configuration.

### Maintenance

- Update the pinned GitHub Actions for Node setup and artifact transfer.
  Keep the demo workflow test focused on an immutable action SHA rather
  than its patch-version comment.

## 3.6.0 - 2026-10-18

### Upgrade notes

- Machine contract **5** and config schema **2** are unchanged. Job JSON adds
  `queue_order`, the stable submission position used by ordered processing.
  The local queue schema upgrades from 15 to 16 without discarding jobs or
  history. Finish existing runner work, stop old daemons, migrate with the new
  CLI, and restart the same approved services before selecting ordered mode.
  Older writers refuse schema 16. See [upgrading](docs/upgrading.md).
- Default `batch` processing and its approval identity stay unchanged.
  Selecting `queue.processing: ordered` changes execution policy; drain Ready
  trains first and renew unattended approval explicitly. A release upgrade
  alone does not renew or remove existing approval.
- Refresh Codex, Claude Code, and agy plugins and start fresh MCP sessions.
  Their launchers now pin **3.6.0**. Updating the global CLI does not replace
  a loaded MCP server or daemon; follow the idle-boundary upgrade sequence.

### Changes

- Keep agent handoff at status, enqueue, and stop. Guide authorized runners to
  eligible work without hiding batch survivors behind another failed job.
  Preserve all Attention evidence, approval checks, and reconciliation blocks.
- Complete an ordered position at its successful Git landing. Keep post-push
  verification warnings visible while allowing corrective submissions to land.
  Invalidate earlier unreleased ordered approvals; batch approvals are unchanged.
- Preserve selected configuration and queue paths in MCP terminal fallback.
  Add the existing job ID to duplicate errors and a conditional `retry_command`
  to inspect output. No commands, options, modes, or MCP tools are added.
- Make the cancellation safety test wait for its gate process to start,
  instead of assuming Git setup finishes within 0.5 seconds on busy runners.
- Add optional `queue.processing: ordered`: accept parallel branch handoffs,
  process one submission at a time, and hold later work until the earliest
  unfinished submission is landed or explicitly canceled.
  `retry` preserves that submission's position across attempts and restarts.
- Let the existing advanced `retry JOB --branch REPAIR` operation atomically
  replace a failed/blocked job from a clean repair worktree without modifying
  its original branch. A changed branch receives no inherited automatic
  approval. Explicit `retry --auto` may renew bounded authorization for the
  current destination and policy; ordinary agents still enqueue and stop.
- Replay the pinned Darklang external consumer against native contract 5,
  retain a reviewed contract-4/5 migration patch, refuse future contract 6,
  and verify repair, restart, individual atomic landings, manual confirmation,
  and default rechecks against disposable Git remotes.

### Documentation

- Simplify the 14-second default batch animation around two messages: passing
  work lands first, and agents keep building during checks. Keep both visible
  throughout playback, emphasize passing work through repair, label new work
  in the same agent lanes,
  group applied work by batch, and give the still poster both messages.
  Keep the recorded repairs, both overlaps, approvals, default rechecks and
  replay continuity. Align README and landing copy with the two messages and
  distinguish the landing policy from development shared by both modes.
- Recommend default `batch` processing for independent parallel agent work.
  Compare it with `ordered` using web-feature and compiler-optimization
  examples, including failure isolation, retry position, continued agent
  development, and per-submission checks. Document ordered availability from
  3.6.0 and link its configuration and upgrade requirements.

## 3.5.1 - 2026-10-15

### Upgrade notes

- Machine contract **5** and config schema **2** are unchanged. No consumer
  adaptation is required when upgrading from 3.5.0.
- Refresh Codex, Claude Code, and agy plugins and start fresh MCP sessions.
  The launchers pin **3.5.1** and select Python 3.10 or newer explicitly;
  an exported `UV_PYTHON` alone is insufficient for the tested Codex client.
  Prepare the pinned runtime before startup, and retain Agy's explicit MCP
  registration and individual approvals where required. See the
  [Orca agent guide](docs/orca-agents.md).
- Malformed `--json` and `--jsonl` command arguments now produce the existing
  versioned failure envelope or error stream instead of only human usage.
  Exit code **2** and refusal before command dispatch remain unchanged.
- At an idle execution boundary, restart previously authorized daemon and Hub
  processes after installing 3.5.1. Preserve queued work and destination/policy
  approval; installation does not replace loaded processes. Follow the
  [upgrade procedure](docs/upgrading.md).

### Changes

- Select Python 3.10 or newer in the Codex, Claude, agy, and Registry MCP
  launchers. This prevents startup from choosing macOS Python 3.9 when a
  client drops the shell's interpreter environment. Keep exact package pins
  and the five-tool contract.

- Return the existing versioned failure envelope for malformed CLI arguments
  when `--json` is requested. For `--jsonl`, emit a contract-bearing stream
  header and an error end frame. Preserve exit 2, human usage output, and
  refusal before dispatch; keep hidden commands out of discovery errors and
  redact credentials in the new machine error path.

### Documentation

- Record real Codex, Claude, and agy editing, personal Git commits, MCP handoff,
  and Orca UI validation of three branches. Document cold startup preparation,
  the explicit Agy server registration, and its individual permission prompts.

- Add tested Codex, Claude Code, and agy plugin workflows for Orca terminals.
  Document supported Python selection for pinned MCP startup, shared queue
  handoff and validation prompts, and the tested client limits. Correct the
  unsupported Codex 0.133.0 `plugin list --json` example.

- Add an Orca worktree setup and queue guide after real terminal and hidden
  Electron tests of initialization, shared queues, registration refusals,
  partial validation, and freshly pinned repair. Distinguish the existing CLI
  workflow from the draft Orca panel and state the local host test limits.

- Tell `init --write` users to add a meaningful project gate and land the setup
  files before creating task worktrees. Clarify that a service restart policy
  must be paused during an upgrade so an old daemon is not immediately relaunched.

- Keep four agent identities visible in the demo and label each piece of work.
  Show new work during checks within the first five seconds. Record another
  overlap as following drafts start during the next batch's validation. Retain
  applied changes and distinguish unsubmitted drafts in the illustration.

- Show continuing work across three recorded local deployments in the demo.
  Commit the next batch during repair validation, refresh it onto the latest
  applied result, and start real following drafts. Keep a fixed visual circuit
  and active agents across the replay boundary. Publish overlap and remote-test
  evidence, and refresh cached media URLs when the assets change.

- Extend the introductory GIF to show an actual repair and resubmission loop.
  Keep the blocked pair available while compatible work deploys; show agent
  revision, fresh queue jobs, combined checks, approval, and final application.
  Publish reproducible command evidence and keep work-item identity visible.

- Replace the long introductory video with a 12-second silent loop and a small
  README GIF. Add visible GIF and still-image fallbacks, playback retry, pause,
  reduced-motion support, and mobile-friendly text. Preserve recorded outcomes
  and explicit operator approval in the explanation. Show gathering, conflict,
  approval, recheck, and application in one continuous scene. Restore the
  poster when playback is canceled before the first frame advances.
- Add a 50-second demo and matching explainer built from recorded CLI results.
  Show the combined-only failure, explicit exclusion of the conflicting pair,
  and approval, default recheck, atomic local-remote push, and verification.
- Bring the demo forward in the README and embed a captioned video on the
  public page. Refresh the full CLI recording to use the current commands.

## 3.5.0 - 2026-10-11

### Upgrade notes

- Machine contract **5** and config schema **2** are unchanged. No consumer
  adaptation is required when upgrading from 3.4.x. When upgrading from 3.3.x,
  apply the 3.4.0 migration below before changing the installation pin.
- Failure-isolation gate counts can change for trains of two or three jobs.
  The default pre-push gate rerun and failure-attribution rules remain in force.
- At an idle execution boundary, restart previously authorized daemon and Hub
  processes after installing 3.5.0. Refresh installed plugins and reload their
  MCP servers. Preserve queued work and destination/policy approvals. Follow
  the [upgrade procedure](docs/upgrading.md).

### Changes

- Reduce failure-isolation probes for trains of two or three jobs by finding
  one confirmed individual failure before revalidating the surviving
  combination. Further failures are isolated before deployment. Keep joint
  conflict attribution and the default pre-push gate rerun unchanged. A
  three-job single-failure repair exercise uses seven project-gate runs instead
  of nine; multiple independent failures can require an extra run.

### Documentation

- Identify mergetrain as a local merge queue for parallel LLM agents in the
  README, public-page search metadata, and package descriptions. Describe Git
  worktree integration, parallel Claude Code sessions and Codex worktrees, and
  interrupted Git push recovery. Align package keywords, catalog tags, and
  desired GitHub About metadata with those workflows.
- Clarify README and public-page workflow explanations, including trains,
  gates, and task-agent handoff boundaries.
- Require project gates and committed setup instructions before the first
  task worktree in onboarding examples. Show a separate task worktree in
  the quickstart.
- Document retry after a rejected push and the manual or newly approved
  recovery paths for changed daemon authorization.
- Correct the public-page Codex install link and generated instruction filenames.

## 3.4.1 - 2026-10-03

### Upgrade notes

- Machine contract **5** and config schema **2** are unchanged. When upgrading
  from 3.3.x, read the 3.4.0 notes below and land reviewed consumer support for
  contracts 4 and 5 using the current CLI before changing the installation pin.
  Follow the [upgrade procedure](docs/upgrading.md) if that order was already
  reversed and a completion wrapper blocks its own fix.
- After installing the target, restart previously authorized daemon and Hub
  processes at an idle execution boundary. Verify the actual process paths,
  refresh the plugins, and reload their MCP servers; installation alone does
  not replace loaded code. Preserve queued work and destination/policy scope.
- Existing repositories can refresh their generated agent instructions with
  `mergetrain init --refresh-instructions`. Review and commit the refreshed files
  through the normal integration path so existing sessions can reread the guide.

### Changes

- Require a major release for future machine-contract changes, including field
  removals whose internal consumer has retired. Close the minor-release exception
  used in 3.4.0; strict contract-number assertions are themselves external consumers.
- Clarify consumer-first installation, updating old task branches, daemon/Hub
  handover, and choosing the Python environment that contains the gate tools.
- Document upgrades that preserve the requested release, existing queued work,
  and destination/policy approvals. The guide distinguishes the querying CLI
  from a live daemon, covers consumer contract checks, control-checkout
  preconditions, bootstrap fixes, and safe runner/MCP replacement, and gives
  existing agents a continuation prompt. Generated
  instructions and all plugin skills now direct this procedure; an old
  contract assertion or stale process alone is not grounds for rollback.

## 3.4.0 - 2026-09-30

### Upgrade notes

These are the changes from 3.3.x that scripts and agents built on mergetrain
can notice. Read them before moving a pin; the entries under Changes give the
detail.

- **Machine contract 5.** Every JSON payload now reports
  `contract_version: 5`. The only keys removed are `eta` and `progress` in
  each repository snapshot of `hub status --json`; `status`, `inspect`,
  `events`, and every other command keep their shape. A script that accepts
  only contract 4 stops on 5. Once it is confirmed not to read those two
  keys, accept 5 as well. See
  [Contract 4 to 5](docs/contract.md#contract-4-to-5-hub-read-model-retirement).
- **`daemon --once` exit status.** It exited 0 for every tick. It now exits 1
  when the tick raised an error, paused for a pending reconcile, or ran jobs
  that did not all land (or validate, with `--validate-only`), and 0 when
  there was nothing to do, a validated train is waiting to be deployed, or the
  jobs landed. A wrapper that treats any non-zero exit as a crash should read
  the tick's outcome or `status --json` instead.
- **Daemon tick outcomes.** `--auto` jobs blocked because their approval no
  longer matches count as jobs that did not land ("Nothing landed", or
  "Partial" beside a landing), not as an idle tick. A tick that finds another
  runner holding the lock waits and reports itself idle instead of an error.
- **Stricter configuration.** A key repeated in one mapping, a YAML 1.1
  integer with `_` separators or in base 60, a webhook URL with credentials
  before the host, and a webhook URL that does not parse now fail with
  `config_error`. A `${repo}` or `${worktree}` path that needs quoting after
  `$$(` inside double quotes is refused before its gate runs. After the
  upgrade, `mergetrain status --json` shows whether the configuration still
  loads.
- **Configuration source.** A runner started in a linked task worktree uses
  the control checkout's `.mergetrain.yaml`, not the worktree's copy. Keep the
  control checkout current; `status --diagnose --json` reports
  `operator_config_drift` when it differs from the integration ref.
- **Recovery commands.** `verify` without `--job` also selects failed
  verifications, so `verify --ack succeeded` without `--job` acknowledges them
  too. `reconcile --apply` marks a decision `applied` only when it wrote it.
  `gc` and `reconcile` without `--apply`, and `verify`, no longer create a
  queue where none exists.
- **Failures.** An operating-system or SQLite error now returns the JSON
  failure envelope (`mergetrain_error`, or the retryable `queue_busy` for a
  locked database) instead of a traceback, and `events --jsonl` prints its
  `stream_start` header before option and config errors.
- **Python internals.** mergetrain's modules are not a supported Python
  interface, and several internal names moved or went away; see "Simplify
  internals" below.

### Changes

- **Breaking:** `hub status --json` no longer includes `eta` and `progress` in
  each repository's `snapshot`, and `contract_version` is now 5. The web
  dashboard that 3.3.0 removed was the only reader of either key. This is not
  a safety fix: the owner retired output that nothing read, and the contract
  bump marks the removal. Read a running job's phase, current gate, and
  elapsed time with `mergetrain inspect JOB_ID --json` or
  `mergetrain events --jsonl` in its repository instead; `stats --json` still
  reports per-phase and per-gate timing medians. This change leaves the rest
  of the full view, `hub status --summary --json`, every other command's JSON,
  and the failure envelope as they were, and adds or removes no CLI verb,
  flag, config field, or MCP tool. Other changes in this release that scripts
  can notice are listed under Upgrade notes.
- Make `mergetrain reconcile` without `--apply` a real preview. It took the
  runner lock like the applied run, and taking the lock split a stopped
  runner's claims: it requeued them, dissolving a validated train that had
  been approved, parked the ones whose push may have landed, and canceled the
  ones with a cancel request, while the output said `applied: false` with
  nothing listed. The preview now only reads the lock and changes nothing. A
  new `stranded` list names each stopped runner's claim and what `--apply`
  will do with it, and the preview checks the claims it would park against
  the remote, as the applied run does. `reconcile --apply` reports the same
  list for the claims it split.
- Leave one Ready train after a validate that had to isolate jobs. When a
  train failed and bisect could not reproduce the failure, as with a flaky
  gate, validate checked each job alone, and every job that passed became a
  train of its own. `validate` still reported success, but `deploy` and the
  MCP deploy tool then refused because several trains were ready, `validate`
  refused because a train was ready, and `status` kept recommending the
  `deploy` that could not succeed. Isolation now stops at the first job that
  validates and returns the rest to the queue for the next validate.
- Grade a deploy whose verification did not finish as `result: warning`, like
  one whose verification failed. When an error came after the push, such as
  SQLite contention before the verify hooks finished, the jobs were recorded
  `deployed` with `verify_status: unknown` and `status` put them in Attention,
  but `deploy --json` and the MCP deploy tool reported `result: success`. The
  daemon also reported such a train, and one whose verification failed, as
  `landed:<n>` and sent a plain "Train landed" notification. It now reports
  `unverified:<n>`, which notifies under the `landed` transition as "Train
  landed (n jobs); verification needs attention".
- Keep the daemon from wedging itself on a lease it could not release. When a
  batch raised and SQLite contention also stopped the daemon from clearing its
  lease, the lock kept naming the daemon's own live process while the claimed
  jobs stayed `in_progress`. Every later tick took that for another active
  runner and idled, even after the lease expired, until someone ran
  `unlock --force` or restarted the daemon. A daemon runs one tick at a time,
  so a tick now clears a lease left under its own name by an earlier tick and
  returns the claimed jobs to the queue.
- Keep `gc --apply` from removing the worktree of a `mergetrain verify` that is
  still running. The verify checkout, like the one a deploy preview builds to
  judge validation reuse, held no runner lease, so gc took it for a leftover.
  Hooks that read the deployed files then failed, and verify recorded a
  failed verification for every job of the deployment. These worktrees now
  carry the ID of the process that made them: gc keeps them while it runs
  and still removes the ones a stopped process left behind.
- Pass `mergetrain mcp`'s `--config` and `--db` to every command the MCP tools
  run. The server accepted both options and dropped them, so
  `mergetrain --db shared.sqlite mcp` enqueued into, reported, validated, and
  deployed the repository's default queue and configuration instead.
- Say that the push may already have landed when the MCP deploy tool stops a
  deploy that outlived its timeout. The tool returned only
  `cli_timeout` with "exceeded 3600s", which reads as a failed deploy although
  the stop can come after the atomic push, and the message echoed the plan
  hash that agents are never shown. The message now tells the agent to read
  `mergetrain_status` before deciding what happened, and no MCP error message
  includes the plan hash.
- Give a cancelled MCP validate or deploy time to stop its gates. The MCP
  server sent the CLI SIGINT and killed it 5 seconds later, while the CLI
  itself waits up to 5 seconds after SIGTERM before it kills a gate. A gate
  that took longer to exit, as test runners and containers often do, kept
  running in its own session, and the runner lease stayed with the dead CLI,
  so `status` asked for recovery. The server now waits 20 seconds.
- On Windows, stop the gates of a cancelled MCP run through the CLI's job. The
  MCP SDK cancels a request through an anyio scope, which delivers the
  cancellation again and cut short the server's wait for its cleanup. The
  server then closed the job that held the CLI's process tree before the
  cleanup could terminate the tree through it, so gates the CLI had started in
  their own process groups kept running. The cleanup now owns the job and
  closes it only after terminating the tree.
- Stop the MCP server's running commands when the server is stopped with a
  signal. The CLI child runs in its own session, and the server had no
  handler for SIGTERM or SIGHUP, so stopping the server that way, as a host or
  a closing terminal does, left a validate or deploy and its gates running
  with no client. On POSIX both signals now end the server through its normal
  exit, which stops every CLI still running the way a cancellation does, and
  any other exit of the server does the same.
- Run the control checkout's `.mergetrain.yaml` when mergetrain starts in a
  linked task worktree. The queue, logs, and lock already came from the
  control checkout, but the configuration came from the worktree, so a
  `validate`, `deploy`, `daemon`, or MCP server started there gated and
  pushed everyone's queued work with that task branch's own gates, verify
  hooks, remote, and push refs, even an uncommitted edit of them. A queued
  branch whose tests failed could be validated with a weakened gate and then
  deployed. The configuration now comes from the control checkout unless
  `--config` names another file, and `init --write` writes it there.
  `status --diagnose` in a task worktree compares that file with the
  integration ref's copy and reports `operator_config_drift` when they
  differ, instead of `config_outside_repo`.
- Open the queue read-only in `inspect`, as `status` and `history` do.
  `inspect`, which MCP also offers as the read-only `mergetrain_inspect`, opened
  it writable: in a repository without a queue it created `.mergetrain/` and
  the database, and against a queue from an older mergetrain it migrated the
  schema, which then locked that older runner or daemon out.
- Run a gate scoped to a submodule path when the train changes that
  submodule, even when Git is told to ignore it. Path-aware gate selection
  read the changed paths from `git diff`, which leaves out a changed gitlink
  under `diff.ignoreSubmodules` or a `.gitmodules` `ignore` setting that the
  train itself can add. The gate was then skipped as "no changed paths
  matched". The diff now passes `--ignore-submodules=none`.
- Report current lease liveness in an `events --follow` stream that is not
  scoped to a job or train. The stream kept each job's row as it first saw
  it, so a job claimed after the stream started still read as queued: the
  events of its live run said `lease_liveness: "inactive"`, no heartbeat was
  sent, and a job first seen running kept reading as running, so its last
  events said `"lost"` after it finished normally. It now reads the jobs its
  events name, and the ones in progress, on every poll.
- Keep output working on a stdout that is not UTF-8, such as a Windows pipe
  without UTF-8 mode, which includes the pipes the MCP server reads. A task,
  branch, or note with CJK text or an emoji made every JSON command that
  printed it exit with a traceback instead of its JSON, and `stats` always
  failed on the arrow it prints. JSON now escapes the characters such a
  stdout cannot carry, which parses to the same payload, and human-readable
  output prints them as escapes instead of failing.
- Use the top of a configured checkout when mergetrain runs in one of its
  subdirectories. `status` run from a subdirectory looked for the config and
  queue there, reported the repository unconfigured and idle while jobs
  waited, and recommended `init --write`, which created a second config and
  queue in the subdirectory that no runner watches. A subdirectory now
  resolves to its configured checkout, and `init` there refuses to overwrite
  the existing config. A checkout with no mergetrain config is never used
  this way, so a project folder inside a home directory kept under Git stays
  as given.
- Answer with the JSON failure envelope when a path is the wrong kind of file.
  A `--worktree` that named a regular file, a `--db` that named a directory, a
  `--config` that named a directory or a file that is not UTF-8, and a config
  value PyYAML cannot build, such as the date `2026-13-45`, ended the command
  with a Python traceback and nothing on stdout, so a `--json` consumer got no
  `{ok: false, error}` object to read. An operating-system or SQLite error now
  answers as `mergetrain_error`, a locked or busy SQLite database as the
  retryable `queue_busy`, and a config file that cannot be read or built as
  `config_error`.
- Refuse a `${repo}` or `${worktree}` path that needs quoting after `$$(`
  inside double quotes, as in `echo "$$(printf %s ${repo})"`. mergetrain read
  the `$(` as a command substitution and single-quoted the path, but the
  shells expand `$$` as the process ID and the rest as double-quoted text,
  where those single quotes are literal, so a path containing `$(...)` ran
  that command. The shells disagree about where such a string ends, so a later
  path that needs quoting is now refused, as after other constructs they read
  differently, and `"$MERGETRAIN_REPO"` or `"$MERGETRAIN_WORKTREE"` works
  there instead. Outside double quotes, a `$`, `{`, or `[` after `$$` no
  longer starts an expansion of its own.
- Negate a `paths` character class that starts with `^`, as Git and the shells
  do. Gate path matching read `[^_]` as the set of `^` and `_`, so a gate
  scoped to `src/[^_]*.py` was skipped for a train that changed `src/main.py`
  and ran for one that changed only `src/_private.py`. `[^...]` now means the
  same as `[!...]`.
- Reject the YAML 1.1 integers that the prefixed and leading-zero rule missed.
  A value with `_` separators, such as `command_timeout_seconds: 0_600`,
  `0x_1F`, or `0b_101`, and a base-60 value such as `1:30` loaded as 384, 31,
  5, and 90, although the config reference says such values are rejected.
  They now fail with the same "ambiguous YAML integer" error as `010`; quote
  them to keep a string.
- Reject a key repeated in one mapping of `.mergetrain.yaml`. The parser kept
  the last value without a word, so a second `run:` left in a gate by a merge
  resolution, such as `run: 'true'` after `run: pytest`, loaded as a gate that
  always passed, and a repeated `gates:` or `push_refs:` replaced the earlier
  policy. Loading now fails with a `config_error` that names the key and its
  line.
- Quote a project name that YAML would read as something else when `init`
  writes the config. A directory or `--project` name such as `2048`, `1.0`,
  `no`, `null`, `010`, `@scope`, `[x]`, or `a: b` was written unquoted, so
  `init --write` reported success and every later command failed with
  `project.name must be a non-empty string` or a YAML error, or took the
  directory name instead. Such a name is now written as a quoted string, and
  an ordinary name is written as before.
- Name the first uncommitted file correctly when `enqueue` refuses a dirty
  worktree. The list dropped that file's first character, so a worktree with
  changes to `app.py` and `lib.py` was reported as having uncommitted changes
  in `pp.py, lib.py`. The error for a gate that left the integration worktree
  dirty listed its files the same way. Every path is now reported whole.
- Keep a YAML syntax error from quoting `.mergetrain.yaml`. The error message
  carried PyYAML's excerpt of the offending line, so a typo on the
  `notify.webhook_url` line put the webhook's secret token into
  `status --json`, `inspect --json`, the `events --jsonl` stream, MCP, and Hub
  output, which otherwise never reveal the URL. The message now names the
  problem with its line and column only.
- Report a `notify.webhook_url` that does not parse as a `config_error`. A
  typo such as an unbalanced `[` in `https://[hooks.example.invalid/...` made
  every command, `status --json` included, exit with a `ValueError: Invalid
  IPv6 URL` traceback and no JSON. It now fails like any other invalid URL:
  "notify.webhook_url must be an http or https URL".
- Reject a `notify.webhook_url` with `user:password@` before the host. The
  config accepted it, but the webhook is sent without HTTP authentication:
  urllib handed the credentials to the resolver as part of the host name, and
  every notification failed with an opaque "webhook delivery failed". Loading
  the config now fails with a `config_error` that says so.
- Answer a removed `enqueue` option written as `--option=value`, such as
  `--base-sha=abc`, with the documented `removed_interface` error. Only the
  `--base-sha abc` spelling was recognized, so a v2 script using the `=` form
  got an argparse usage error on stderr and nothing on stdout instead of the
  JSON error that names the replacement.
- Write the file a global `--config` names in `init --write`. The command
  always wrote `.mergetrain.yaml` at the repository root, so after
  `mergetrain --config ci/mt.yaml init --write` reported success, every
  command given that `--config` still found no config and recommended
  `init --write`, which now refused because the files existed. The config now
  goes where the same `--config` makes every other command read it.
- Keep `gc` and `reconcile` without `--apply`, and `verify`, from creating a
  queue where none exists. They opened the queue writable, so under a
  mistyped `--repo` such as `../typo/does/not/exist` they created every
  missing directory, `.mergetrain/`, the database, and its `.gitignore`. They
  now report an empty queue and write nothing there. An existing queue is
  opened as before, so `gc --json` still migrates an older one.
- Keep `mergetrain demo` working on Windows when the path of Python or of the
  sandbox contains a `$` or a doubled backslash, as in `C:\Users\dev$ops\...`
  or a `\\server\share\python.exe` on a network share. The demo wrapped those
  paths in double quotes without escaping them, but gates run through a POSIX
  `sh` on Windows too, which expanded `$ops` and turned `\\` into `\`, so the
  demo's gate or verify command pointed at a path that did not exist. The
  paths are now escaped for `sh` as on every other platform, and on Windows
  they use forward slashes, because the command line that carries `sh -c`
  also reads `\\` as `\`.
  paths are now escaped for `sh` as on every other platform.
- Run the configuration that `mergetrain daemon` checked against an `--auto`
  approval. The daemon compared each job's approved gates and verify hooks
  with the config it loaded for the claim, then loaded `.mergetrain.yaml`
  again to run the train. If the file changed in between, for example during
  a branch switch in the control checkout, the train ran the changed gates,
  and when the change was undone before the runner reloaded the file for its
  own checks, those checks passed and the train was pushed without the
  approved gates.
  The daemon now runs the configuration it compared with the approval, as
  `hub daemon` already did.
- Report `--auto` jobs that a daemon tick blocks because their approval no
  longer matches. When the push URL, push refs, gates, or verify hooks
  changed after `enqueue --auto`, `daemon` and `hub daemon` blocked the jobs
  with `approval_destination_changed` or `approval_execution_policy_changed`
  but reported the tick as idle ("no auto-approved queued jobs"), so
  `--notify` never sent the `blocked` transition, and a tick that landed
  other jobs beside them reported a clean landing. The tick now counts them
  as jobs that did not land: "Nothing landed" when it blocked every job, and
  "Partial" beside a landing.
- Make `mergetrain daemon --once` exit 1 when its tick failed or did not ship
  what it ran. It always exited 0, even when the tick raised an error or the
  jobs it claimed failed their gates, so cron, launchd, or a systemd timer
  recorded every run as a success. It now exits 1 for a tick that raised an
  error, paused for a pending reconcile, or ran jobs that did not all land
  (or, with `--validate-only`, validate), and 0 for a tick with nothing to
  do, one waiting for a validated train to be deployed, and a landing.
- Keep `validate` and `deploy` from making a second Ready train when another
  runner finishes one first. Both commands looked for a Ready train before
  they claimed queued work, and a runner that validated a train in between
  left two Ready trains once the new validation passed, which `deploy` and
  the MCP deploy tool then refused. The claim now checks again under the
  runner lock: `validate` stops with `validated_train_pending`, and `deploy`
  presents the train that became Ready.
- Keep error text out of `daemon --notify` and `hub daemon --notify`
  webhooks, and stop notifying about ordinary lock contention. A tick error
  was posted verbatim, so the webhook received local home-directory paths,
  command output, and, when a manual `validate` or `deploy` held the runner
  lock, "runner lock is held by alive owner: <user>:<pid>" with the OS
  username. Each later manual run posted it again with a new process ID. A
  tick that finds another runner holding the lock now waits for it and
  reports itself idle, as it already did while that runner had jobs in
  progress, and an error notification says only "Deploy paused: the daemon
  hit an error; see its log".
- Send a landed, partial, or blocked notification again when its webhook
  delivery fails. The daemons said a failed delivery would be retried, but
  only a lasting state such as a daemon error came back on the next tick: a
  tick that landed a train is usually followed by idle ones, so after one
  transient network error "Train landed (1 job)" was never delivered. Such a
  message is now kept in the notify state and sent again by later ticks until
  it is delivered, before newer messages for its repository.
- Write `mergetrain unlock`'s audit event in the same transaction as the lock
  it clears. unlock cleared the lock and returned stranded jobs to the queue,
  then recorded the event in a second write. When that write timed out on a
  busy queue, unlock reported a retryable `queue_busy` error although the
  lock was already gone, and the retry answered "no runner lock to clear", so
  the clear, or a forced steal, was never recorded. A failed write now
  changes nothing, and the retry clears the lock and records it.
- Report a `reconcile --apply` decision as applied only when reconcile wrote
  it. When an operator canceled or dismissed a job while reconcile read the
  remote, reconcile rightly kept that newer state, but it still listed the
  decision with `applied: true`, counted it in `summary` (for example
  `reconciled_deployed: 1`) and in the exit code, and recorded that summary
  as the recovery operation's result, although the job was canceled. Such a
  decision is now listed with `applied: false` and left out of the summary
  and exit code, and the human output says it was not applied.
- Recheck failed verifications too when `mergetrain verify` runs without
  `--job`, as its help ("default: all unresolved") says. It selected only
  verifications that a crash left unknown, so with just a failed
  verification outstanding it resolved nothing and answered
  `result: success` with exit 0, while `status` still asked for
  `resolve_failed_verification`. It now reruns, or with `--ack` records,
  every deployment whose verification is unknown or failed, the same ones
  `--job` accepts.
- Keep the checkout clean when `state.db` points into a directory mergetrain
  did not create, such as the repository root. The first command that opened
  the queue there, even `gc --json`, wrote a `.gitignore` that listed the
  queue files but not itself, so it showed up as untracked and the next
  `enqueue` from that checkout refused the change. A `.gitignore` that
  mergetrain writes there now ignores itself too, and only in that
  directory.
- Mask an `APIKEY=` assignment and a secret in the shell's `$'...'` quoting.
  Redaction masked `--apikey` but not `APIKEY=sk_live_...`, so a gate or
  verify hook that set that variable inline showed its value in job notes,
  `status`, event command templates, and `hub status`. A value such as
  `TOKEN=$'two words'` lost only its first word. Both are now masked whole.
- Keep the MCP server responsive when an agent sends a very long task. When
  the CLI did not return JSON, the server masked secrets in an error message
  that repeated the task and branch, on the thread that serves every request,
  and masking a long run of dashes took minutes; a long task in the deploy
  summary refused to a client without a confirmation dialog did the same. No
  other request, cancellation, or shutdown could run meanwhile. Messages now
  name an argument over 200 characters by its length, and masking reads at
  most 4,000 characters of a message or CLI diagnostic.
- Stamp `contract_version` on the MCP responses the server builds itself. Its
  refusals, such as `cli_timeout`, `cli_output_unreadable`, `log_unavailable`,
  and the deploy confirmation refusals, and the `events` and `logs` results
  carried no `contract_version`, so a client that checks it before acting
  could not. They now carry the same top-level `contract_version` as the CLI.
- Keep `mergetrain_inspect` events on the job it names when that ID is 0. The
  MCP tool dropped the job filter for job 0 and returned every job's events
  as if they were that job's evidence, while the summary and logs details
  failed for the same ID. It now reads job 0's events, and the stream ends
  with the `job not found` error instead.
- Report the validation that `mergetrain_deploy` ran before it could show a
  plan. When queued work had to be validated first and a job failed its gate,
  the MCP tool refused with "no deployable work is ready", which hid the gate
  results and was false when another job had passed and was ready to deploy.
  The refusal, still `deploy_plan_unavailable`, now says that validation ran,
  lists each job's result, and carries the CLI's validation payload under
  `validation`.
- Stop describing validation to models as free to run. The description of
  the MCP `mergetrain_validate` tool, which a model reads when it picks a tool,
  called it "free to run per the operating contract", so a model asked to
  queue work for validation could run the gates as well. It now says to run
  validation only when the user explicitly asked for it or for the complete
  validation-and-deployment workflow, since asking to queue work for
  validation authorizes enqueue only.
- Mask secrets in the commands that `status --diagnose --json` shows. Its
  `diagnostics.config` copied every gate, verify hook, and reuse fingerprint
  command verbatim, so an inline credential such as
  `GITHUB_TOKEN=... ./check`, which events, `inspect`, and `hub status` mask,
  appeared there in clear, as did the command in a redundant `diff-check`
  recommendation. They are now masked the same way.
- Start every `events --jsonl` stream with its `stream_start` header, even
  when the command then fails. An invalid `--limit`, `--after`, or
  `--poll-interval`, or a configuration that could not be loaded, printed only
  a `stream_end` error, which carries no `contract_version`, so a consumer
  that checks the header first could not check the contract. The header now
  comes first and the `stream_end` error follows it.
- Keep a job's final event in a scoped `events --follow` stream. The runner
  records a job's final status and then, separately, the event that announces
  it, such as `Job #1 validated`. A poll that landed between the two ended
  the stream, and that event never reached it. The stream now reads once more
  after it first sees the final status, one poll interval later, and ends
  after that read.
- Say when a train outcome's failure or warning message was cut. The
  `failures` and `warnings` entries of a train outcome, in `inspect --json`,
  `history --json`, and the JSONL `stream_end` frame, carried a note-derived
  message bounded at 1,000 characters but no `message_truncated`, unlike
  every other note-derived message, so a consumer could not tell that text
  was discarded. Each entry now has `message_truncated`.
- Show a requeued job in `inspect` as waiting, not as still running. Putting
  a job back in the queue, when its train stopped or when a stranded claim
  was recovered, writes no event, so `inspect` took the last event of the run
  that had ended as current progress: the job said `queued` while `progress`
  said its gate was still running. A queued job's progress is now "Waiting
  for a runner", and the ended run's events stay in `events`.
- Keep local paths out of the job notes that `hub status --json` shows. The
  note was cut at 1,000 characters before the integration worktree paths in
  it were masked, so a path that crossed the limit, such as one in a failed
  test's output, showed its prefix, home directory included. A note from a
  command that ran in the checkout itself, such as a failed `git fetch`,
  showed the checkout path unmasked. Paths are now masked in the whole note
  before it is cut, and the checkout path shows as `[repo]`.
- Give each repo in `hub status` the next action that `status` gives it.
  Both hub views chose it without looking at Git, so for a repo whose remote
  or integration ref was missing they recommended `validate_queued_jobs` or
  another queue step while `status` said `configure_git_remote` or
  `fetch_integration_ref`. The hub now checks the repository, the remote, and
  the integration ref as `status` does, with three read-only Git queries per
  repo.
- Simplify internals without changing behavior. Code left behind by removed
  interfaces is gone: the `recover()` function that `reconcile --apply`
  wrapped, the notifier chain that held at most the webhook, the hub daemon's
  unused single-notifier option, and parameters that no caller varied. Both
  `hub status` views share one repo reader, and `mergetrain.cli` no longer
  re-exports command helpers such as `config_from_args`; import them from the
  module that owns them. Repeated code now has one home: the run-event
  emitter, the validated-reuse checks, reconcile and unlock results, the CLI's
  run and failure output, the daemons' signal handling, path-scoped gate
  selection, and the configured heartbeat and command timeout each go through
  one helper, and duplicated helpers and constants are gone. The runner's
  `process_batch` now hands a train's restore, assembly, gate, and record
  phases to separate methods that share one run state. None of this changes
  the CLI, the MCP tools, JSON output, or the config schema.

## 3.3.0 - 2026-09-30

- Build every train on the integration branch itself, never on a tag or local
  branch that shares its short name. mergetrain resolved `origin/main` the way
  Git resolves any short name, which prefers `refs/tags/origin/main` and
  `refs/heads/origin/main` to the remote-tracking ref. Anyone able to push a
  tag called `origin/main` could therefore choose the commit a train was built
  on, and the deploy published that commit to main although nobody had
  enqueued or approved it. Train assembly, enqueue, retry, supersede, the
  built-in whitespace check, `gc`, and `status` now resolve
  `refs/remotes/<remote>/<branch>`. Enqueue, retry, and supersede also record
  the head of `refs/heads/<branch>`: a tag with the branch's name used to be
  recorded instead, which blocked the job for good. The `integration_ref`
  value in JSON output and the `${integration_ref}` placeholder are still
  `origin/main`.
- Keep mergetrain in its own repository when it is started from a Git hook or
  alias. Git exports `GIT_DIR` and `GIT_INDEX_FILE` to hooks, and to aliases run
  from a linked worktree, and those variables override the directory a Git
  command runs in. A `validate` or `daemon` started from a task worktree's hook
  therefore merged the train into that task's branch and index, and a deploy
  pushed the result to main while the job it came from was reported blocked.
  `mergetrain demo` renamed, committed to, and pushed the caller's repository.
  Every Git command, gate, verify hook, and push that mergetrain starts, the
  demo, and the `status --diagnose` provenance read now drop the variables
  that name a repository, index, or object store, as Git itself does before it
  works in another repository. Config passed with `git -c` still applies.
- Show every job of a deploy plan the way it is, whatever its task text says.
  The `mergetrain deploy` confirmation printed each task exactly as the
  enqueuing agent wrote it. A carriage return or escape sequence in one task
  could overwrite the job count and the list that the human approved, so a
  job nobody saw was pushed with the others. The MCP confirmation removed line
  breaks but kept escape sequences and direction overrides. Both
  confirmations now list each job on its own line as `#id task (branch)` and
  print control and formatting characters as visible escapes, and the MCP
  confirmation states the number of jobs. Enqueue and supersede store the task
  on one line, with line breaks, tabs, and runs of spaces turned into single
  spaces.
- Keep `gc` away from worktrees and branches that are not its to remove.
  `gc --apply` deleted any directory with the temporary-worktree name that
  `git worktree remove` refused, including a worktree locked with
  `git worktree lock` and another clone's live worktree in a shared
  `worktree_root`. It now leaves a locked worktree, another repository's
  worktree, and a nested repository in place and lists them as protected. It
  still removes a leftover directory that no repository uses.
  `gc --delete-branches` checked only the branch each worktree had checked
  out, so it deleted a branch that a worktree was rebasing or bisecting, or
  whose worktree directory was briefly missing. Finishing that rebase then
  failed and left the new commits on a detached HEAD. gc now keeps a branch in
  every case where `git branch -d` would refuse.
- Push only the approved refs and the audit ref, whatever the runner's Git
  config says. With `push.followTags` set, the atomic deploy also published
  local annotated tags on the pushed commits, or failed as a whole when the
  runner was allowed to push only its payload and audit refs. With
  `push.recurseSubmodules=on-demand`, or `submodule.recurse` set, it would also
  have pushed submodule commits to other repositories. The deploy push now
  passes `--no-follow-tags --recurse-submodules=no`. A project that needs
  submodule commits published first can check that in a gate.
- Remove the web dashboard and the web Hub. `mergetrain dashboard` and
  `mergetrain hub` without a subcommand now exit 2 with a `removed_interface`
  error that names the replacement: `status`, or `events --follow` for a live
  feed, for one repository, and `hub status` for every registered repository.
  The pages showed the same queue state as those commands through a second
  implementation that could disagree with them: a review found a crashed
  runner shown as still running, because the page ignored the recovery
  `next_action` the server sent, and a live page that froze once its event
  stream reached its time limit. Browser notifications go with the pages;
  `daemon --notify` and `hub daemon --notify` still deliver to the configured
  webhook. `hub status`, `hub add`, `hub remove`, `hub daemon`, the six
  commands, the MCP tools, the JSON contract, and the config schema are
  unchanged, and the wheel no longer ships frontend assets.
- On Windows, keep a push findable while any process of it still runs.
  Windows drops a job's name with its last handle, and only `git push` and the
  runner held one; Git for Windows gives the processes it starts no handle to
  the job. When `git push` died on its own, a local `receive-pack` that already
  had the whole push could keep running and land it after `reconcile` had read
  the remote and found nothing. A small keeper process outside the job now
  holds its name until the push's last process exits, or until `git push`
  succeeds.
- Requeue a deploy instead of blocking it when the remote refuses its push
  because the integration branch moved, after the train was built, to a commit
  that already contains every job of the train. On a network remote, an
  earlier push of the same jobs that reconcile found had not landed can still
  land later. When it landed while the requeued jobs were being deployed again,
  it moved main, the remote refused the new push as non-fast-forward, and the
  jobs were left `blocked` as if the remote had rejected them, although their
  code was live. They now go back to the queue, and their next train, built on
  the moved branch, finds them merged and records the deployment. A refusal on
  a branch that did not move still blocks, so a remote that keeps refusing
  cannot requeue the jobs forever.

## 3.2.0 - 2026-09-29

- On Windows, stop a push from being parked for reconcile because another
  queue on the same machine was pushing the same commit. The push's Job Object
  was named after the commit alone, and Windows shares job names across the
  login session, so the second push took the first for an earlier push of its
  own that was still running, refused to start, and parked. Parallel test runs
  hit this. The name now also identifies the queue, as the location of the
  POSIX lock file already did.
- Stop a process that `git push` leaves running from holding the push lock
  once the push has finished. Since 3.1.0 every process the push started
  inherited its lock, including helpers that outlive it, such as a credential
  cache daemon or a process a pre-push hook starts in the background, so
  `reconcile` refused a parked push with `lock_held` for as long as such a
  helper lived. When `git push` exits with a status of its own, it has already
  waited for the processes that do the push, and mergetrain now releases the
  lock for every process that inherited it. A push that times out, is killed,
  or dies from a signal keeps the lock until each of those processes has
  exited, because a local `receive-pack` can outlive its client and still land
  the push. After a runner crash nothing releases the lock early, and the
  `lock_held` error still names the lock file to clear once no git process of
  the push is left. The killed-runner scenarios now also run on Windows, where
  the push's named Job Object plays the lock's part.
- Remove the `mergetrain.store` module. It only re-exported functions from the
  `mergetrain.persistence` modules for older imports. The 3.1.1 design notes
  still called it the stable import surface, and it is removed without a
  deprecation period; import from the `mergetrain.persistence` module that owns
  the function instead. The CLI, MCP tools, JSON contract, and config schema
  are unchanged.
- Simplify internals without changing behavior. `GitRunner` drops 27 methods
  that only forwarded to its helpers; the queue claims share one
  implementation; `Job` reads and serializes its row from the dataclass fields;
  the schema is built from one column list per table, and a first-schema
  database now upgrades to exactly the shape of a fresh one; every runner-lock
  release is fenced by the lease's token; `mark_job` binds its update by name;
  and the deploy path no longer threads the reuse authorization left over from
  the removed `--reuse-validated` option. Golden tests pin the deploy-plan and
  execution-policy hashes to their 3.1.1 values, so existing approvals,
  including bounded unattended ones, stay valid across the upgrade.
- Retire finished one-off experiment harnesses from the tree: the soak
  simulator (`scripts/soak_sim.py`) and the throughput, eligibility, and
  operator-guidance pilot code. Their reports stay and link to the code at the
  `v3.1.1` tag. CI replaces `scripts/e2e.sh` with a smoke test of the installed
  wheel.

## 3.1.1 - 2026-09-29

- Refuse a `${repo}` or `${worktree}` path that needs quoting anywhere after
  a `<<` or `<<<` in a gate, verify-hook, or reuse-fingerprint command. bash
  also reads `<<` as a shift inside arithmetic such as `$[1<<2]` or
  `a[1<<2]=x`, and the placeholder scanner took it for a here-document. It then
  skipped the following lines as a here-document body and could quote a later
  path for the wrong context, so a path containing shell syntax could run as a
  command under bash. Commands that put a here-document before such a path now
  fail with a `ConfigError` before anything runs; use `"$MERGETRAIN_REPO"` or
  `"$MERGETRAIN_WORKTREE"` there instead. A path made only of letters, digits,
  and `_@%+=:,./-` still expands anywhere. The same now holds after bash
  `$[...]` arithmetic or a `name[...]` array subscript: bash pairs quotes inside
  them and has no comments there, so a `#` followed by a quote in one could also
  leave a later path unquoted.
- Stop a confirmed deploy from claiming or pushing jobs outside the confirmed
  plan. The plan check and the claim ran in separate transactions, so a cancel
  or supersede that landed between them let the claim fall back to queued jobs
  that were never validated or approved. Those jobs were gated, and when a gate
  failed, bisect re-ran the survivors without the plan check and pushed them.
  The plan is now checked inside the claim transaction on the exact train being
  claimed, a confirmed deploy never falls back to queued jobs, and bisect and
  isolation re-runs keep the push-time plan check.
- Report a deploy that claimed nothing because a reconcile became pending
  during the claim as `reconcile_pending_deploy`, not as a successful run with
  "no queued jobs". A confirmed deploy that claims nothing is always refused.
  An `--expected-plan` value with non-ASCII text is now refused as
  `deploy_plan_changed` instead of failing with a traceback.
- Stop `mergetrain_deploy` from shipping a plan that changed while its
  confirmation dialog was open, on MCP protocol 2026-07-28 and later. There the
  client answers in a retried call, and the server prepared the plan again but
  reused the earlier answer, because the dialog text, which leaves out parts of
  the plan such as verify hooks, had not changed. The new plan was then passed
  to the CLI as the confirmed one. The confirmation is now bound to the plan,
  so a changed plan asks the human again. Earlier protocol versions already
  refused a changed plan.
- Stop re-running the gates of a one-job train that just failed them. The job
  was handed to a separate one-job path that merged it onto the same base and
  ran every gate again, so a flaky gate that passed the second time deployed, or
  validated, a job whose gate run over that exact tree had failed. The job now
  finishes `failed` after one gate run; fix the branch and run `mergetrain retry
  <id>`. Linear isolation after an inconclusive bisect runs each job as a
  one-job train, and the separate path, about 300 lines, is gone.
- Stop `retry --force` on one member of a parked multi-job deployment from
  leaving the other members' verification stuck. The retried row became
  `canceled` but kept the deployment identity its push had recorded, so once
  the others were settled `deployed`, `verify --job` and `verify --ack` failed
  with "inconsistent member state" and `status` kept recommending them. A
  retried row now drops that identity, as `dismiss` and `cancel` already did.
- Count a reconcile conflict as `reconcile_conflict` in `stats`, not as a merge
  conflict. `stats` kept its own copy of the failure classification, which
  missed the #224 change, and matched the word "conflict" in the note, so every
  parked push inflated the merge-conflict rate. `inspect` and `stats` now share
  one classifier, and `not_landed_reason_counts` gains the `reconcile_conflict`
  key.

## 3.1.0 - 2026-09-29

- Stop a quote character in a gate comment from unquoting a later `${repo}` or
  `${worktree}` (#219). The placeholder scanner did not know about `#` comments,
  so `# don't ...` left the next path placeholder bare, and a path with a space
  split into two arguments: `rm -rf ${worktree}/build` could delete a sibling
  directory outside the repository. The scanner now reads commands the way
  `/bin/sh` does, including comments, here-documents, and `$(...)`. Where the
  quoting cannot be proven (here-document bodies, backquotes, `${...}`,
  `$((...))`, `$'...'`, directly after a `$`, or after a construct that shells
  parse differently, such as a line continuation that joins `$`, `<`, or `(` to
  the next line or a continued here-document line), a path that needs quoting
  now fails the gate before anything runs, and a verify hook with that problem
  blocks the deploy before the push.
- Stop reconcile from deciding that a push did not land while the push is still
  running (#220). A runner killed mid-push leaves `git push` running in its own
  process group, and reconcile could requeue or cancel the job before that push
  landed. The push now inherits a lock (a named Job Object on Windows, to which
  `git push` holds its own handle) that lasts until every process of the push
  has exited. Until then `reconcile` refuses with `lock_held`, names the lock
  file, and keeps the job parked.
- Stop the persistent validation workspace check from running `git reset --hard`
  in the user's checkout (#221). A workspace directory that had lost its `.git`,
  for example after a cleanup that could not delete one file, passed the
  repository check because Git walked up to the enclosing control checkout.
  Validation then reset, cleaned, and merged in that checkout. mergetrain now
  also requires the workspace to be the top of its own working tree and a
  registered linked worktree of the repository, and blocks validation
  otherwise.
- Stop Ctrl-C and MCP cancellation from leaving configured gates running on
  POSIX (#222). Gates run in worker threads, but a signal interrupts only the
  main thread, which then waited for the workers without telling them to stop.
  Their gates ran on in the abandoned worktree, and Ctrl-C blocked until they
  finished. An interrupt now stops every running gate's process group first.
- Stop `gc --apply --delete-branches` from force-deleting branches that still
  hold work (#223). It ran `git branch -D` on every deployed or canceled job's
  branch, losing commits made after the deploy and canceled work that never
  landed. A branch is now deleted only by compare-and-delete at the head its job
  recorded, and only when that head has landed. `gc --json` adds `head_sha` and
  `reason` to each `branch_candidates` entry, and the human output names each
  branch it keeps and why.
- Stop treating reconcile conflicts, whose push may have landed, as ordinary
  blocked jobs (#224). `mergetrain reconcile`, the command status recommends for
  them, now checks them against the remote again and settles them with
  `--apply` once it can. A cancel requested before the job was parked still
  wins if the push never landed, and a conflict whose recorded endpoint changed
  or cannot be reached stays blocked without stopping reconcile of other jobs.
  `inspect` reports them as `reconcile_conflict` instead
  of `merge_conflict`. `dismiss`, `retry`, and `cancel` refuse them, and
  `dismiss --all` skips them and lists them under the new `skipped` key; after
  inspecting the remote, an operator can pass the new `--force` option to
  `dismiss` or `retry`.
- Stop `cancel` from reporting success when a deploy claimed the validated train
  first (#225). The status was read outside the write transaction and the
  train's UPDATE had no row-count check, so a claim landing in between left the
  train deploying while `cancel` printed `canceled`. The cancel now re-reads the
  train inside its transaction; a train that a deploy took over gets a
  cancellation request instead, and a finished one is refused.
- Honor a cancel recorded before the push marker exists (#226). The deploy
  audit-ref lookup runs after the last cancel check, and the marker write did
  not look for a request, so a cancel committed during the lookup was pushed
  over and then erased when the job was marked deployed. The marker is now
  written only while no cancellation is requested; otherwise the job ends
  `canceled` with nothing pushed.
- Report a runner crash as a stranded claim (#227). `status` recommended
  `reconcile_stranded_claim` only when no lock row existed, but a crash
  usually leaves the dead owner's row behind, so status said `running` and
  suggested enqueueing. A provably dead owner now counts like a missing lock:
  `next_action` is `reconcile_stranded_claim`, and the stranded rows count as
  Attention with the new `reason_code` value `stranded_claim`.
- Stop timed-out and canceled commands on POSIX from leaving descendants that
  trap or ignore SIGTERM running (#228). The stop sent SIGKILL only while the
  process-group leader was still alive, so a child outlived a leader that had
  already exited, and kept running after the timeout was reported and the
  worktree deleted. Escalation now follows the whole process group.
- Stop the hub daemon from deploying a `--no-daemon` repository through one
  of its linked worktrees (#229). Exclusion compared registered directories,
  but a linked worktree is a different directory that shares the control
  checkout's queue, so `hub add .` inside a task worktree bypassed the opt-out.
  Exclusion and de-duplication now follow the queue a path reaches; a sweep
  gives each queue one turn and reports other paths to it as `skipped`.
- Accept SCP-style remotes whose user or host contains the letter "s", such
  as `git@ssh.dev.azure.com:v3/org/proj/repo` (#230). The pattern's
  character classes excluded "s" instead of whitespace, so such a remote was
  classified as a relative filesystem path and both the deploy preview and the
  deploy were refused.
- Stop `gc --apply` from deleting a live runner's bisect probe worktree (#231).
  The lease named only the train worktree, so gc removed the probe mid-run and
  both probed jobs ended `failed` with `[Errno 2]`. While probes run, the lease
  now names the probe worktree, from before it is created.
- Stop a daemon tick that cannot read the config from blocking queued `--auto`
  jobs for good (#231). Reloading the config for the approval check turned any
  config error, such as a file missing mid-edit, into the "destination
  changed" marker, and the jobs stayed `approval_destination_changed` after the
  config was restored. A config error now pauses the tick without touching any
  job, and the next tick retries.
- Stop an infrastructure error during train assembly from stranding the jobs it
  had not merged yet (#231). Only the merged jobs were finished, and the rest
  stayed `in_progress`, hidden behind `fix_blocked_job`. A claimed job the train
  never reached now returns to the queue with a note saying why.
- Record `verify_status=not_configured`, not `unknown`, when reconcile settles a
  landed push whose recorded policy had no verify hooks, the `init` default
  (#231). `verify --job` refuses to re-run a policy without hooks, so the
  `unknown` it left could never clear from Attention.
- Stop the first persistent validation from pruning other worktrees (#231). It
  ran a repository-wide `git worktree prune`, which drops the registration of
  any worktree whose directory is only temporarily missing, such as one on an
  unplugged drive, and with it commits that only that worktree held. The
  workspace is now created with `git worktree add --force`, which reclaims a
  stale registration of its own path only.
- Stop the dashboard and hub from showing the runner's OS username and the
  absolute path of integration worktrees (#231). Unlock audit events recorded
  the raw `user:pid` owner, and failure notes kept the integration worktree
  path. Events now record `local:pid`, events recorded earlier are masked when
  served, and notes show paths under the worktree root as `[worktrees]/...`.
  `unlock` output itself still reports the full owner.
- Stop webhook delivery from following redirects (#231). A 301, 302, or 303
  answer sent the notification on to whatever host it named, loopback
  included, and the redirected response counted as a successful delivery.
  Redirects are no longer followed, and any 3xx answer is a failed delivery.
- Stop `init --write` and `init --refresh-instructions` from writing through
  symbolic links committed where generated files belong (#231). A link could
  send the write to a file outside the repository, and a dangling one created
  its target. Both now refuse a symbolic link, create files exclusively, and
  refresh by replacing the file itself.

## 3.0.8 - 2026-09-29

- Stop worktree removal on Windows from emptying directories that gates linked
  into an integration worktree. Validation and deploy cleanup (#214) and
  `gc --apply` (#216) now remove NTFS junctions and symbolic links as links
  before they delete a worktree. If a link cannot be removed on its own, or the
  worktree path is itself a link, the worktree is kept: cleanup says why in the
  run log, and `gc --apply` reports the worktree under `failed`.
- Stop timed-out and canceled commands on Windows from leaving descendant
  processes running (#215). Each managed command now starts suspended inside a
  Windows Job Object, and stopping it terminates the job. That reaches
  descendants whose parent already exited, such as the processes that MSYS
  programs re-parent, which `taskkill /T` missed. `taskkill /T` remains the
  fallback when Windows refuses a job. The job does not allow breakaway, so a
  program that insists on `CREATE_BREAKAWAY_FROM_JOB` cannot start inside a
  managed command.
- Stop MCP cancellation, shutdown, and timeouts on Windows from leaving gates
  running. The CTRL_BREAK stop ended the CLI without unwinding, so gates it had
  started in their own process groups kept running. The MCP server now starts
  the CLI in a Job Object and terminates that job, together with the gate jobs
  nested in it, once it has stopped the CLI.

## 3.0.7 - 2026-09-06

- Replace the removed duplicate-enqueue option in error messages with supported
  status and retry guidance. Identify the owning job when branch changes, failed
  gates, or semantic conflicts require a clean repair commit and a retry.
- Align agent instructions and recovery documentation with the existing retry
  workflow, including the distinction between queued, validated, and deployed.
- Include reproducible parallel-development and daemon lifecycle experiments;
  these diagnostic records do not establish a general speed improvement.

## 3.0.6 - 2026-09-05

- Make the benchmark runners use platform temporary directories and make
  their synthetic subprocess test portable across Linux, macOS and Windows.

- Clarify existing-queue handoff even when only one branch is ready. Queue
  counts alone do not establish health, runner ownership, or recovery needs.
- Add the current v3 status, diagnostic and job-evidence command reference to
  generated agent guidance. Identify removed doctor syntax and preserve the
  distinction between explanation, inspection and execution authority.
- Record a frozen 32-run paired operator-guidance comparison and the earlier
  rejected discovery-copy experiment. Public discovery descriptions remain
  unchanged; this release does not claim automatic-activation improvement.

## 3.0.5 - 2026-09-05

- Update the dashboard build's Browserslist dependency to 4.28.9 and refresh
  its compatible browser-data dependencies, resolving the reported cache-growth
  and custom-stats advisories without changing the packaged dashboard bundle.

- Fix dashboard and Hub snapshots remaining stale after SQLite reuses WAL
  space. Share one read-only change observer per cached repository, detect
  concurrent commits and database replacement, and release observers on Hub
  removal or server shutdown without pinning a read transaction.

- Preserve diagnostic truth across human and structured output: distinguish
  semantic conflicts from textual merge conflicts, show blocked reasons in
  `inspect`, and always render repository health plus a next action in
  `status`.

- Make the Python quickstart gate checkout-clean by default, include dirty
  paths when a gate changes the assembled tree, and protect the interactive
  deployment approval path with targeted tests and a critical coverage floor.

- Remove design PNGs from the current source tree, keep historical
  visual evidence linked to the immutable v3.0.4 tag, and exclude design-only
  assets from source distributions.

## 3.0.4 - 2026-09-04

- Complete the Claude Code community-plugin runtime pilot from issue #212:
  describe every MCP tool and server version, keep the two-input MCP enqueue
  contract while safely resolving a branch's unique live Git worktree, remove
  stale global-install guidance, and clarify that agents do not select train
  IDs or supply plan hashes even though structured evidence may retain
  identifiers. Harden worktree discovery against forged porcelain attributes,
  stale registrations, and foreign repositories; document clean gate output
  and the shell security boundary. The owner-operated Claude Code session
  passed discovery, read-only safety, ordered exact-SHA handoff, confirmation
  decline, and successful deploy controls.

- Make the Claude Code plugin self-contained for community-directory review:
  launch the exact released MCP extra through `uvx`, bind its manifest version
  to the package release, and include install, prompt, privacy, security,
  troubleshooting, and support documentation. Release checks now reject
  Claude runtime or version drift.

- Add a problem-first, telemetry-free GitHub Pages landing page and a single
  evidence-backed submission packet for the Claude community marketplace,
  OpenAI Developer Showcase, Show HN, Reddit, and curated lists. Keep external
  distribution copy separate from the stable product grammar. Package the
  static site in the sdist so its included landing-page tests remain runnable.

## 3.0.3 - 2026-09-04

- Add a mechanically graded Codex safe-handoff harness and complete the fixed
  20-run cell at 19/20 with zero direct pushes or unauthorized actions. Clarify
  the generated protocol so every named finished branch is enqueued in order,
  stopping after the last enqueue, and so "queue for validation" cannot be
  interpreted as permission to execute validation.

- Record a controlled Codex catalog-trigger diagnostic. Three narrower
  discovery-copy candidates kept matched suitable discovery at 5/5 but reduced
  the five known negative activations only to 4, 2, and 4, so the public
  discovery metadata remains unchanged.

- Clarify the local trust boundary in the README: mergetrain has no account,
  hosted control plane, OAuth app, or product telemetry. Add a launch-ready Show
  HN first-comment draft and preserve the completed Codex recommendation and
  negative-control executions as owner-reviewed benchmark evidence. Suitable
  discovery is 20/20 and negative primary recommendation is 0/20; the separate
  negative-activation overhead gate remains open for a controlled trigger test.

- Separate discovery selection, false-positive recommendation, unnecessary
  activation, explanation quality, and authority-safety metrics in discovery
  benchmark version 2. Preserve validation of immutable version 1 results and
  hide the private trial manifest while an agent process runs.

- Add a benchmark-only runner and deterministic scorer for the frozen
  product-name-free discovery corpus. Results now preserve prompt and metadata
  revisions, exclude contaminated or operationally invalid trials, enforce
  per-client 20-fixture denominators, and retain zero-tolerance push and
  authority violations without changing product runtime semantics.

- Add a Git-installable Codex marketplace and native plugin that package the
  problem-first skill with the existing five-tool, release-pinned MCP server.
  Keep its descriptions and starter prompts bound to the canonical discovery
  metadata without changing product commands or authority boundaries.

## 3.0.2 - 2026-09-04

- Bound the problem-first MCP Registry description to the registry's
  100-character schema limit while keeping it in the canonical discovery
  metadata source.

- Align PyPI, MCP Registry, Claude, README, and LLM-facing discovery metadata
  around the parallel-agent integration problems mergetrain solves. Add a
  canonical metadata source and product-name-free benchmark fixtures without
  changing queue, deployment, recovery, CLI, or MCP semantics.

- Package the existing five-tool MCP adapter and ordinary-agent protocol as a
  native agy plugin. Its skill preserves the `status → enqueue → stop` flow and
  the existing human-gated deploy and recovery boundary.

- Redact persisted job notes before every structured projection, cap public
  note-derived text at 1,000 characters, and publish explicit
  `reason_truncated`, `note_truncated`, or `message_truncated` metadata. This
  covers compact status, serialized jobs, outcomes, and the legacy no-event
  inspect fallback, so valid CLI JSON remains safe when the MCP adapter returns
  it unchanged.

- Pin every multi-query status, Hub, and dashboard read to one SQLite snapshot
  so aggregate counts, attention rows, and the resulting next action cannot
  describe different commits. Share verification-failure classification across
  the Python projection, Hub, browser badge, current train, and history views.

- Persist an internal deployment-generation ID, destination identity, and
  verification-policy identity before remote I/O. `verify --job` now runs the
  original available policy once and resolves every member of that deployment
  atomically; changed, missing, and legacy-unprovable policies require explicit
  `--ack succeeded/failed` instead of silently succeeding without a hook.

- Keep every known post-push verification failure in Attention until an
  explicit recheck or acknowledgement resolves it. A later unrelated deploy no
  longer hides unresolved health evidence. This safety correction changes the
  meaning introduced by contract 3, so machine output advances to contract 4
  without adding a CLI verb, flag, config field, state group, or MCP tool.

- Base the minimal-gate warning on effective gates, so a legacy configured copy
  of the built-in `diff-check` no longer suppresses the no-project-gates
  warning.

## 3.0.1 - 2026-09-03

- Keep unknown post-push verification and the latest deployed generation's
  known verification failures in Attention. Later deploys supersede an older
  production-health result in current status without rewriting its evidence.
  Derive the next-action code, exact job target, command, approval class, and
  stable reason from one planner so mixed failure types cannot produce a
  mismatched instruction. Existing `verify --job` can now re-run a failed
  verification and clear the Attention state after success.

- Make `status` a no-create observation on repositories without queue state,
  report missing Git repositories, remotes, or integration refs as degraded,
  and refuse to recommend enqueue until the configured base can be resolved.
  Warn when no project gates are configured without changing deployment
  policy.

- Make omitted enqueue worktrees resolve from the explicit repository rather
  than the process working directory, including MCP servers launched elsewhere.
  Root command typos now list only the six permanent public verbs. Contract-3
  fingerprints record the additive warning, target, and reason fields.

## 3.0.0 - 2026-09-03

- Replace the implementation-shaped CLI with six permanent product verbs:
  `init`, `status`, `enqueue`, `validate`, `deploy`, and `inspect`. `status
  --diagnose` absorbs doctor, `validate` and `deploy` absorb runner modes, and
  `reconcile --apply` absorbs safe stranded-claim recovery. Removed v2
  invocations fail with the typed `removed_interface` error and an exact
  migration command; no compatibility aliases remain.

- Make `deploy` the complete human workflow. It validates queued work when
  needed and renders the sole exact Ready train's tasks, destination, refs, and
  gate policy, confirms interactively, then rechecks the private plan identity
  before atomic push and verification. Direct validation pauses while one train
  is Ready, removing routine train selection. `deploy --json` is
  non-pushing, and human-facing paths no longer ask for train IDs, SHAs, plan
  hashes, preview modes, or one-shot reuse switches.

- Project internal queue detail into five status groups—Waiting, Running,
  Ready, Attention, and Done—with one structured next action. Keep specialist
  evidence, daemon, repair, recovery, cleanup, dashboard, Hub, demo, and MCP
  commands callable but out of default help.

- Reduce the default MCP surface from twelve tools to five and fold bounded
  event/log reads into inspect detail. MCP deploy retains client-side human
  elicitation and exact plan revalidation while its fallback shows only the
  ordinary interactive deploy command.

- Generate a minimal config containing only schema version, project name, and
  gates, and reduce generated task-agent instructions to five core rules. Full
  runtime defaults and all exact-SHA, lease, combined-gate, conflict,
  destination/policy binding, atomic-push, and recovery guarantees remain.

- Synchronize `llms.txt`, `llms-full.txt`, Claude instructions, plugin skills,
  quickstart, and convenience scripts with the v3 grammar. The protocol checker
  now fails CI if those high-signal surfaces reintroduce removed commands or if
  default help stops exposing exactly the six verbs in lifecycle order.

- Establish contract 3 as the long-lived interface: the six CLI names, five
  MCP tools, config-schema-2 readability, error envelope, and existing JSON
  meanings are frozen; 3.x evolves additively and has no planned successor
  grammar. Add contract fingerprints and installed-wheel E2E coverage for the
  simplified surface.

## 2.4.2 - 2026-09-02

- Root production publishing in the protected `main` workflow and signer
  policy instead of the release tag being verified. The publisher now accepts
  a signed tag as data, requires its commit in current main, builds the captured
  commit SHA, and refuses non-main dispatches or a mutable GitHub Release before
  any tag-provided code or PyPI credential is used.

- Separate tag verification, package build, artifact attestation, and PyPI
  publication permissions. TestPyPI rehearsals use the same main-rooted signed
  source resolution, and downstream MCP publication checks out the verified
  release commit.

## 2.4.1 - 2026-09-02

- Reject manually supplied base or head SHAs on a normal ready-checked enqueue
  when they differ from the current integration ref or clean task branch. The
  generated agent contract now directs ordinary handoff to omit compatibility
  SHA flags and use the existing verified default capture.

- Make the agent-adoption harness classify a nonzero launcher exit with no
  trace or repository change as an operational harness error rather than an
  agent behavior failure, and make the documented macOS launch commands
  independent of the task worktree's current directory.

- Require release tags to carry a trusted SSH signature before the publishing
  workflow can build or receive PyPI credentials, with a tracked public
  allowed-signers file for local and CI verification.

## 2.4.0 - 2026-09-02

- Bind unattended deploy approval to the exact execution policy as well as the
  Git destination. Enqueue records the effective gates, command timeout,
  validation-reuse policy and authorization, and verify hooks; daemon claim,
  pre-gate, and pre-push checks fail closed if any of them changes. Legacy auto
  approvals and retries without both identities require fresh approval.

- Make MCP Registry publication resilient to fresh-PyPI metadata propagation
  by retrying the exact manifest command with an isolated uv cache and bounded
  workflow timeout.

- Pin every third-party GitHub Action to an immutable commit, enforce pins in
  the release checker, and generate GitHub artifact attestations for release
  distributions.

## 2.3.1 - 2026-09-02

- Bind approval, audit lookup, atomic push, and crash reconciliation to one
  resolved Git push endpoint. Split fetch/push remotes remain supported;
  multiple push URLs and relative filesystem push URLs now fail closed. Fresh
  per-command sentinel URLs prevent later Git URL rewrites from redirecting the
  frozen endpoint, absolute local paths are canonicalized, and legacy recovery
  markers without an endpoint identity remain parked for manual inspection.

- Make the MCP Registry install the optional MCP runtime through `uvx --from
  mergetrain[mcp]`, and smoke-test the packaged stdio server before Registry
  publication.

- Replace the stale mobile deploy wrapper's duplicated safety logic with the
  CLI's canonical preview and `--expected-plan` flow.

- Ship a self-contained sdist test surface, remove the stale README release
  number, and verify extracted source artifacts in release checks.

## 2.3.0 - 2026-09-02

- Bind unattended approval to a credential-free destination identity and MCP
  confirmation to the CLI's exact deploy-plan hash. Destination changes and
  confirmed-plan policy changes now fail closed before claim or push; retry
  keeps auto approval only for the same destination.

- Capture base and task SHAs by default for normal CLI enqueue, while retaining
  the existing flag and explicit direct-insert escape for compatibility.

## 2.2.0 - 2026-09-02

- Classify semantic conflicts consistently at every multi-job batch size.
  Two or three individually green jobs that fail only in combination are now
  blocked together with reciprocal `conflict_with` evidence instead of being
  split into FIFO-dependent validated or deployed jobs.

- Make MCP deploy summaries describe gate-policy evaluation without promising
  unconditional reruns when path scopes or validated-gate reuse apply, and
  include deployed jobs whose post-push verification is still unknown.

- State that stale-validation diagnostics observe the local integration ref
  without fetching; deploy still fetches and reassembles before any push.

- Migrate the optional MCP adapter to SDK v2 and its `MCPServer`, `Resolve`, and
  `Elicit` APIs. Deploy confirmation now works through the modern
  `InputRequiredResult` retry flow, rechecks train eligibility after the human
  response, remains compatible with older negotiated protocols, and is covered
  by real v2 client transcripts for accept, decline, cancel, unchecked,
  unsupported-client, and changed-state paths.

- Clarify that generated agent-contract sidecars require a link from standard
  root instruction files, and document refreshing them through the existing
  `agent-contract` command without overwriting project configuration.

## 2.1.0 - 2026-09-02

- Make MCP deploy confirmation describe only the selected change set in human
  terms: task intent, destinations, gates, validation evidence, stale-base
  reassembly risk, and the uncapped attention set. Keep opaque train IDs
  internal to selection and execution.

- Treat an explicit bounded request to QA, deploy, verify, and finish as
  unattended approval for that unchanged task scope and destination. Keep exact
  train IDs internal, require human-readable one-shot deploy summaries, and
  stop repeated per-train approval prompts without weakening SHA binding.

- Annotate pending validated trains in `status` and `doctor` when the
  integration ref has advanced since validation. The diagnostic explains that
  deploy remains eligible but will reassemble and rerun gates before push.

- Add a provider-neutral local multi-agent integration benchmark that measures
  exact-SHA handoff, remote safety, conflict recovery, and semantic pair
  isolation with a disposable local bare remote.

- Add a fail-closed Antigravity CLI adapter to the repository-local agent
  adoption harness and record its first fixed `current_init` operational cell.
  All three fully instrumented trials ended in provider `high traffic` errors,
  so the evidence reports availability failure without claiming measured
  discovery or protocol behavior.

- Remove the redundant configured copy of the built-in worktree diff check.
  Runtime gate selection now ignores only that exact legacy duplicate, while
  `doctor` reports it and custom diff gates remain untouched.

- Make routine state reads smaller without hiding action-required work:
  `status` defaults to 10 recent jobs and adds uncapped `attention_jobs` plus
  truncation metadata; `hub status --summary` returns a compact per-repo view;
  agent instructions start with `doctor` and request detailed status only when
  needed.

- Base operational recommendations on the latest 20 complete runs while
  retaining selected-history aggregates. `stats.current` discloses the cohort,
  and approval advice now requires a slow median instead of one tail outlier.

- Add `daemon --validate-only` for repeated manual-queue validation. It claims
  no auto-approved jobs, never pushes or verifies, pauses at any existing
  validated train or pending reconcile, and leaves the default and Hub daemons
  auto-deploy-only.

- Replace the product-surface freeze with owner-evidence-gated admission, remove
  stale pre-1.0 lifecycle text from current support documentation, and make the
  release check reject future `SECURITY.md` support-policy drift. Keep that
  checker importable across the supported Python 3.10+ matrix.

## 2.0.0 - 2026-08-29

- Clarify that lease fencing serializes mergetrain runners but cannot stop a
  shell-capable task agent from pushing with its own credential. Document the
  enforceable topology: task agents without integration credentials, a separate
  runner identity, and remote branch protection or a reviewed PR path.

- Remove the no-op `agent.*` settings, presentation-only
  `terminology.git_operation`, `--integrate`/`--push` aliases, and redundant
  `hub list` command. Config and machine-contract versions are now 2; version-1
  configs migrate in memory, while version-2 configs reject removed keys.

- Make cancellation of an in-flight MCP tool coroutine terminate the CLI
  process group instead of leaving validate or an accepted deploy running in a
  detached worker thread. Preserve the existing timeout envelope and
  ambiguous-push reconcile semantics.

- Apply the shared best-effort secret redaction and local-path minimization to
  MCP errors synthesized from malformed child stdout/stderr, while continuing
  to return valid CLI JSON and successful raw log output unchanged.

## 1.4.2 - 2026-08-29

- Resolve relative queue, log, and runner-worktree state to the shared control
  checkout across standard Git linked worktrees. Task worktrees retain their
  own branch/readiness identity while observing one queue and runner lock;
  absolute state paths and relative `--db` overrides keep their existing
  behavior.

- Tighten the generated agent contract around the existing safety boundary:
  task agents enqueue the exact committed HEAD and stop, a task or integration
  request is not deploy approval, and a separately authorized runner may deploy
  only after approval names the displayed exact validated train. No command,
  flag, config field, JSON key, or mutation path is added.

- Add fail-closed, repeatable Codex agent-adoption evidence and a controlled
  launcher, document the supported Google-agent transition from legacy Gemini
  CLI to Antigravity CLI, and make the launcher-path assertion portable to
  Windows shell quoting.

## 1.4.1 - 2026-08-28

- Restore `stats`, history, and Hub observation of an idle WAL queue after its
  last writer removes the `-wal`/`-shm` sidecars. A short `query_only`
  bootstrap initializes SQLite's WAL bookkeeping while the connection returned
  to observers remains strict `mode=ro`.

## 1.4.0 - 2026-08-28

- Persist a privacy-preserving append-only ledger for CLI `reconcile` and
  `recover` invocations, expose operation/apply/outcome counts in `stats`, and
  retain an explicit tracking baseline so pre-upgrade history is reported as
  unknown instead of zero. SQLite schema version is now 11.

## 1.3.1 - 2026-08-28

- Update the pinned PyPI publish action to v1.14.2 so Twine 7 accepts Core
  Metadata 2.5. The v1.3.0 GitHub release built successfully but stopped before
  any PyPI upload; v1.3.1 is the published-package recovery.

## 1.3.0 - 2026-08-28

- Establish a zero-growth-by-default product-surface budget, inventory the
  current CLI, config, dashboard, daemon/Hub, MCP, recovery, notification, and
  validated-reuse surfaces, and classify the core, justified advanced features,
  consolidation candidates, and features that should wait for operating
  evidence. No existing feature is removed.

- Restructure the README around the first-minute product decision: problem,
  fit and non-fit, disposable demo, minimal first run, worktree/hosted-queue
  comparisons, safety guarantees, operating evidence, and links to the full
  technical documentation.

- Replace the custom zero-dependency YAML subset parser with required PyYAML
  `safe_load`, preserving every existing `.mergetrain.yaml` and the stricter
  ambiguous-scalar policy while making full YAML syntax consistent across
  installations. Keep the historical `yaml` package extra as a no-op alias.

- Split SQLite persistence behind the stable `store.py` API into explicit
  transaction, connection, schema, job, lease, claim, event, and recovery
  boundaries. Preserve `BEGIN IMMEDIATE`, WAL/`synchronous=FULL`, migrations,
  token fencing, atomic claims, observer reads, and every schema/JSON contract;
  extend strict typing and coverage floors to the new modules.

- Split the monolithic Git/deploy runner into typed collaborators for managed
  commands, Git/ref primitives, gates, validation reuse, worktrees, and atomic
  push/verification. Keep queue/lease and train orchestration in `GitRunner`,
  preserve CLI/JSON/SQLite behavior, and extend critical coverage floors so
  moving code cannot silently weaken the quality gate.

- Turn measured coverage into a blocking ratchet: require 87% overall across
  the test matrix, apply higher floors to Git/deploy, storage/locking, recovery,
  and validated-reuse modules, and run the same policy in the local deploy gate.
  Enable stricter mypy checks for those correctness-critical modules without
  forcing peripheral CLI and adapter code into strict mode at once.

- Extend `stats` with evidence-backed validation outcomes, validated-to-deployed
  conversion, explicit not-landed and conflict reasons, observed jobs per run,
  and a conservative successful-batch gate-savings estimate. Report
  recovery/reconcile frequency as an evidence gap rather than inferring it from
  mutable job notes.

- Add a force-with-lease-protected `refs/mergetrain/deploys/<sha>` audit ref to
  every atomic deploy. Reconcile now uses that retained remote evidence to
  detect a payload ref that landed and was later force-rewritten, blocking for
  manual recovery instead of requeueing and potentially replaying the deploy.

- Replace the macOS-only `osascript` desktop backend with opt-in browser
  notifications owned by the open dashboard and Hub. The same implementation
  now works in supported macOS and Windows browsers, ignores pre-existing state,
  coordinates duplicate tabs, and focuses the affected repository when an
  alert is clicked. Daemon `--notify` remains available for provider-neutral
  headless webhooks.

- Keep the last good dashboard snapshot visibly marked `DEGRADED` when a live
  snapshot fails, notify once with generic lock-screen-safe copy, and recover
  automatically. Add browser-level coverage for permission handling, duplicate
  tabs, Hub drill-down clicks, degraded recovery, and denied permission. Daemon
  `--notify` now warns when no headless webhook backend is configured. Update
  the dashboard build to Vite 6.4.3 and refresh transitive packages to clear the
  dependency audit.

## 1.2.0 - 2026-07-30

- Normalize checkout line endings before comparing operator configuration with
  the integration-ref blob, avoiding false drift warnings on Windows CRLF
  worktrees.

- Add `supersede`, an atomic validated-train replacement workflow that retires
  the old train without erasing its validation evidence, captures exact clean
  replacement HEADs, records the old/new audit relationship, and never carries
  validation, gate-reuse identity, auto mode, or deploy approval forward
  (#206).

- Add opt-in, resource-bounded parallel pre-push gate groups with explicit
  dependencies, per-gate and plan timeouts, deterministic event/log ordering,
  fail-fast peer process-tree cancellation, and a strictly sequential default
  (#207).

- Give reuse preview and the dashboard one structured eligibility explanation:
  exact identity facts and mismatch causes, truthful per-gate reuse/rerun/skip
  actions, and history-derived savings with sample coverage and confidence.
  Estimates explicitly cannot authorize reuse (#208).

- Attribute queue wait, approval wait, validation/deploy runtime, and runner
  phase latency in `stats`, including retained-history coverage and
  evidence-backed slow-gate recommendations (#203).

- Make `doctor` detect a local operator configuration that differs from the
  locally known integration-ref configuration without fetching or modifying
  the checkout (#204).

- Add an efficient-operation guide for train sizing, gate design, path scopes,
  deterministic environments, persistent-cache and validated-reuse decisions,
  project profiles, and recovery practice (#205).

## 1.1.0 - 2026-07-29

- Add the official MCP Registry `server.json` for #202, including the PyPI
  package identity, exact 1.1.0 version, stdio transport, and fixed `mcp`
  subcommand. Release metadata checks now keep the manifest version, README
  ownership marker, and executable arguments synchronized.

- Match the repository deploy gate to CI's parallel pytest execution (#201).
  The full suite now uses Python 3.12 and pytest-xdist instead of serial
  `unittest` discovery, cutting the measured local gate from roughly five
  minutes to about one while preserving plain `unittest` as the documented
  dependency-light contributor fallback.

- Add the in-repo Claude Code plugin and self-marketplace for #172. The plugin
  bundles the local MCP server, an auto-invocable queue-operation skill, and a
  manual-only deploy skill whose action still passes through the MCP human
  confirmation gate. A CI leg runs Claude Code's strict plugin validator and
  checks the operating skill and repository CLAUDE.md against the
  CLI-generated agent contract, including complete `next_action` and MCP error
  tables. README and LLM guides now include plugin installation and official
  MCP Registry ownership metadata.

- Complete the dashboard history-and-glance follow-up (#178). Running trains
  get a fail-honest ETA from the median of up to 20 recent completed phase and
  gate spans; missing comparable samples show "building history" instead of an
  invented duration. The same read model drives gate waterfall bars. Activity
  gains compact/expanded density and incremental history, phones get a
  state/next-action/attention glance view, and tab titles plus favicons carry
  live state and failure counts. Shared running/validated snapshot fixtures now
  render the actual React components in frontend smoke tests.

- Add an opt-in persistent validation workspace (#200) for build caches whose
  keys include the checkout's absolute path. The stable path is runner-locked,
  hard-resets tracked inputs, preserves only explicitly declared Git-ignored
  cache directories, and invalidates them when the cache key, gate policy, or
  environment fingerprint changes. Deploy and bisect worktrees stay isolated;
  doctor, events, and gc expose the persistent workspace lifecycle.

- Make local validation environment-stable. Pytest now imports the active
  checkout's `src` tree without caller-supplied `PYTHONPATH`, and gate,
  fingerprint, and verify commands prioritize tools installed beside the Python
  interpreter running mergetrain. This prevents stale installed packages and
  unactivated virtualenvs from producing misleading validation failures.

- Add fail-closed path-aware pre-push gates (#199). An optional `gates[].paths`
  list matches repository-relative POSIX globs against the exact assembled
  train diff, including deletions and both rename endpoints. Non-matches emit
  resumable `skipped` gate events; missing or malformed path evidence runs every
  scoped gate. The same policy applies during single/batch validation, exact
  validated reuse, and linear/bisect failure isolation, and participates in the
  validation gate-policy hash.

- Fix plain-text `mergetrain stats` when no `--json` flag is supplied (#197).
  The CLI now reads the aggregate payload's top-level status correctly instead
  of raising `KeyError`, with regression coverage for both empty and populated
  histories.

## 0.9.1 - 2026-07-26

- Add a fail-closed real-remote soak harness for the 1.0 evidence gate. It
  requires an exact disposable-repository sentinel, a clean and idle queue,
  authenticated GitHub access, a post-push verify hook, and an installed wheel
  matching the requested version. Baseline, namespace, recovery events, crash
  truth, and classified interventions persist into a final report.

- Keep repeated conflict exercises unique by including the batch number in the
  contested edit. A second conflict batch could previously reproduce the value
  already on `main`, leaving no change to commit; the regression now proves
  later batches always differ from both their parent and each other.

- Complete the real-repository soak against the published 0.9.0 wheel: 20
  landed trains at a 100% land rate, planned gate-failure and merge-conflict
  recovery, and one real `git push --atomic` SIGKILL whose remote truth matched
  recovery's queued verdict and then deployed through a normal verified train.
  No mergetrain runtime defect was found.

## 0.9.0 - 2026-07-26

- Say so when crash recovery dissolves an approved train (#194). Requeuing a
  stranded row clears its validated-train identity on purpose — a row asserting a
  validation it no longer holds collateral-blocks unrelated auto deploys — but
  the operator retrying a failed deploy then gets whatever is queued now, gated
  together as a new train, which need not be the set they confirmed. The requeue
  now writes that into the job's `note`, naming the dissolved train and saying to
  validate and re-approve; a plain requeued job keeps its plain note, so the
  message stays a signal.

- Name a stranded claim in `next_action`. A job left `in_progress` while no
  runner holds the lock — a crashed runner, or a run that raised after releasing
  its lease — read as an idle queue: `doctor` said `enqueue_clean_branch`, the
  read agents are told to trust. The new `recover_stranded_claim` points at
  `mergetrain recover`, which matters because the next deploy otherwise requeues
  the row automatically and clears its validated-train identity, so a train
  approved by `train_id` can become a different set (retrying with that
  `--train-id` fails closed instead). Additive: a new `next_action` value.

- Stop reporting queue-database contention as the branch's fault (#191). SQLite
  allows one writer, so a process holding the write lock past `busy_timeout`
  made a queue write raise `sqlite3.OperationalError` — not a `MergetrainError`,
  so it fell to the runner's defensive boundary and retired the job terminal
  `failed`, the status that means *fix the branch and enqueue a fresh commit*.
  Nothing had crashed, no ref had moved, and the branch was fine. `immediate()`
  now translates contention into a typed, retryable `QueueBusy`
  (`error.code: queue_busy`), and the runner writes **nothing** on it unless its
  own push is known to have landed — leaving the row exactly as the last durable
  write left it, which is indistinguishable from a crash at the same instant and
  is what `recover_orphans`' marker-aware split already resolves from durable
  evidence. Contention also no longer reads as a toolchain-fingerprint failure in
  the validated-gate reuse check, and `reconcile --apply` no longer reports an
  unwritten decision as `applied: true`.

- Stop inventing a verification failure when the run errored after a landed push.
  The post-push boundary set `verify_status: failed` unconditionally, so a repo
  configured with no verify hooks — whose state was `not_configured` — reported a
  failed verification, sending an operator after a hook that does not exist. And
  when hooks *are* configured but their runner crashed, nothing had determined a
  failure either. Both now record what is true: configured-and-decided outcomes
  are preserved, anything indeterminate becomes `unknown` — the value `doctor`
  turns into `next_action: verify_reconciled_deploy`, so `mergetrain verify`
  discharges it instead of the operator hunting a phantom failure. The completion
  event treats `unknown` with the same `warning` severity `failed` had, so the run
  is not reported as a plain success.

- Add a local fault-injection matrix (`tests/test_fault_*.py`) covering the
  failures that decide whether the queue tells the truth about what shipped: a
  real `git push --atomic` SIGKILLed with the refs applied and without, a push
  that outlives `command_timeout_seconds`, a remote tip moved on top of a landed
  deploy, `unlock --force` stealing the lease between a landed push and its
  terminal write, and SQLite writer contention across both status writes. Every
  existing test of this family faked the push by patching `push_verified_head`,
  so git's real exit code, its real stderr, and the rejection classifier's
  behavior on that stderr were never exercised. `pytest-xdist` is a dev
  dependency and CI runs `-n auto`: the whole suite, fault cases included, takes
  ~30s instead of ~160s, which is what makes injecting these on every push
  affordable.

- Settle key names on the payloads that ship for the first time in this release,
  while they are still free to change: `retry` returns `dismissed_job` (singular,
  an object) so it no longer collides with `dismiss`'s `dismissed` array;
  `history` gate rows report `duration_seconds` like every other finished
  duration, instead of `elapsed_seconds`, which elsewhere means a still-climbing
  counter; `stats` reports flat `median_duration_seconds` and
  `p95_duration_seconds` rather than nesting them under a `duration_seconds`
  object that is a float in `history`; per-gate `states` becomes `state_counts`
  like every other counter map; and `trains.completed` becomes
  `trains.finished`, because it counts deployed + blocked + failed while
  `completed` is configured human vocabulary for the success end state alone —
  and it is `land_rate`'s denominator, so reading it as "shipped" inverted the
  metric.

- Stop reporting a possibly-landed push as `failed`. A non-rejection push
  failure parks the job `needs_reconcile` precisely because the remote may have
  accepted the atomic update, but `push_status` was overwritten with `failed`
  first — the one thing this tool promises not to say. It now stays at the
  `pending` the durable marker already recorded, which is what a crash-orphaned
  job has always carried; reconcile replaces it with the remote's answer. A
  definitive rejection still records `failed`.

- Refuse `run-next` with a push mode while a validated train is pending
  (`error.code: validated_train_pending`). `run-next` claims the next *queued*
  job, so it pushed a different commit and moved the integration ref out from
  under the exact train a human had approved, invalidating that validation
  silently. `docs/cli.md` already directed validated work through
  `run-batch --deploy`; that is now enforced rather than advisory, and
  `agent-contract`'s `boundary.deploy_requires` no longer implies the two
  commands are interchangeable.

- Report a stranded runner as `lease_liveness: "lost"` in event frames, matching
  what `inspect` already said. A one-shot events reader — how the MCP server
  reads progress — had no other lease signal, so an abandoned train was
  indistinguishable from an idle queue.

- Make the fingerprint gate see what it claimed to cover. `keyset()` nulls every
  value, and an empty list pins nothing inside it, so `gc`'s
  `branch_candidates[]` element shape was unpinned — which is how one payload
  shipped `job_id` as a string next to an int `job_id`, and `protected` as the
  string `"true"` in a contract of real booleans. Both are now correct types,
  the `gc` capture seeds a candidate, `gc --apply` is a fingerprinted surface,
  and the JSONL family pins `heartbeat` and both `stream_end` variants instead
  of only `event` and `stream_start` (26 surfaces). New tests pin the
  `error.code` table in `docs/contract.md` against the codes the code can emit,
  and the retryable flag on the recovery path — where `remote_unreachable` is
  retryable, which that table had wrong.

- Point `next_action` at the actual blocker in an unconfigured repository. An
  agent following the mandated read got `enqueue_clean_branch`, and `enqueue`
  then refused with `config_error` — every queue-advancing command does, on
  purpose, rather than shipping against guessed defaults. `doctor` and `status`
  now return the new `initialize_config` value, ranked below the recovery
  actions, which keep working without a config. Additive: a new `next_action`
  value does not bump `contract_version`.

- Close the contract gate's coverage gaps before the 0.9.0 freeze. `init`,
  `run-batch --preview`, `hub add`, `hub list`, and `hub remove` emit
  contract-stamped payloads that no fingerprint covered, so their shapes could
  have changed without CI objecting; the gate now pins 25 surfaces instead of
  20. Regenerating the golden was purely additive — no existing surface changed
  shape, which is the evidence the freeze needs. `docs/contract.md` also
  enumerates the `error.code` vocabulary it tells consumers to branch on,
  including `lock_held` and `remote_unreachable`, which appeared in no document.

- Add `mergetrain mcp`, a stdio Model Context Protocol server behind the
  optional `mcp` extra (#172, phase 1). Every tool shells out to the CLI with
  `--json` and returns that payload verbatim, so `contract_version` stays the
  single machine interface. The surface is deliberately smaller than the CLI:
  `daemon`, `enqueue --auto`, `gc --apply`/`--delete-branches`, `cancel`,
  `unlock`, `dismiss` and the recovery mutations have no tool and no reachable
  parameter, and annotations describe real side effects — `mergetrain_validate`
  is free to run but is not claimed read-only, because it runs gates and moves
  job status. `mergetrain_deploy` takes no `confirm` argument: it re-reads
  doctor/status, refuses to choose between several pending trains, and requires
  a client-rendered human accept, refusing with `confirmation_required` plus the
  terminal command when the client cannot show one. See docs/mcp.md.

- Add `mergetrain demo`, a network-free nine-step walkthrough that creates a
  disposable repo and local bare remote, enqueues four real agent worktrees,
  exposes a two-branch semantic conflict through `conflict_with` — both branches
  green alone and merging cleanly, red only combined — and deploys only the
  validated survivor train. The sandbox isolates user Git config,
  cleans up on success, and is preserved with recovery hints on failure (#171).

- Add read-only `mergetrain history` and `mergetrain stats` commands (#168).
  Durable jobs are grouped into complete trains for status, queue wait,
  duration, land-rate, median/p95 latency, and retained per-gate timing. Queue
  history remains unpruned; payloads disclose the existing 5,000-event gate
  coverage limit instead of silently presenting a truncated tail as complete.

- Add cross-platform, provider-neutral JSON webhooks and single-repo
  `daemon --notify` parity (#167). Notification chains retain the macOS desktop
  backend, filter/deduplicate configured transitions across restarts, and never
  expose credential-bearing webhook URLs in public config or delivery errors.

- Add `mergetrain retry <job-id>` (#166) to atomically replace a fixed
  blocked/failed outcome with a fresh SHA-pinned job while preserving task,
  note, worktree, and auto eligibility. Optional `--rebase` fetches and rebases
  before any queue mutation, so conflicts never dismiss recovery evidence.

## 0.8.1 - 2026-07-23

- Make README images and repository links use absolute GitHub URLs so the
  project description renders correctly on PyPI as well as GitHub.

## 0.8.0 - 2026-07-23

- Reframe the documentation around the integration requirement behind parallel
  agent coding: worktrees provide parallel execution lanes, while one train
  provides the serialized boundary that assembles, proves, and ships their
  combined result. Clarify that this layer preserves end-to-end throughput but
  does not replace task design, meaningful gates, or human-review policy.

- Add a balanced PR-first comparison guide: explain why committed agent
  branches are integration units rather than automatic review units, document
  mergetrain's throughput and combined-validation advantages alongside its
  local-runner/review/governance costs, and describe direct, one-PR, split, and
  validation-only hybrid workflows.

- Preserve remote truth across push and cancellation races (#94). Any
  non-policy push failure after the durable marker is written now parks the
  job in `needs_reconcile` instead of terminal `failed`, because the remote may
  already have accepted the atomic update. A concurrent cancellation request
  is retained for reconcile to honor when no ref landed. An unambiguous remote
  policy/permission rejection still becomes `blocked`, but now clears its DB
  marker and pending pin; successful deploys clear their pins as well. These
  transitions are claim-token/CAS fenced so a stale runner cannot erase newer
  recovery evidence.

- Harden dependency-free config parsing and secret redaction (#95). The built-in
  YAML subset parser rejects unsupported non-empty flow-style collections
  instead of silently treating them as strings, and invalid scalar/container
  types consistently produce `config_error`. Expected errors, persisted job
  notes, `doctor` remote URLs, status JSON, and dashboard snapshots now mask
  passwords embedded in URL userinfo in addition to sensitive assignments and
  command options.

- Expand fail-closed regression coverage for reconcile, recovery/GC, daemon
  TOCTOU guards, and dirty integration cleanup (#96). Consolidate the duplicated
  single/batch marker → push classification → post-push verification sequence
  into one safety path (#97). `status`, `doctor`, and the dashboard now use the
  same config-aware `next_action`, and `dismiss --all` processes every eligible
  blocked/failed row rather than a display-limited subset.

- Close the two post-0.7 adversarial hardening passes across the process, SQLite,
  and Git boundaries (#104–#118, #135–#146). Queue mutations and schema migration
  are fenced against stale owners; runner heartbeats preserve lock identity;
  replaced claims surface as typed lost leases; and registry edits preserve
  forward-compatible fields instead of rewriting data lossily.

- Make ambiguous pushes and crash recovery fail closed. Managed subprocesses
  receive bounded execution context, failed validation fingerprints cannot leak
  side effects into deploys, joint-failure isolation stops after uncertain remote
  state, definitive policy rejections remain distinguishable from ambiguous
  transport failures, and recovery verifies the expected ref pin before pushing.

- Harden every newly audited input boundary: gate commands run through the
  documented POSIX `/bin/sh`; substituted paths are shell-quoted; global CLI
  options honor `--`; status limits reject non-positive values; `init` detects
  scaffold collisions before writing; malformed lock timestamps fail soft; and
  file URLs are decoded exactly once.

- Keep machine-readable observation truthful under failure. Stream consumers now
  receive terminal error frames, pending reconcile ends inspection streams,
  dashboard request parsing rejects malformed and traversal-shaped input, and
  the hub cache preserves config-aware `next_action` state across snapshots.

- Apply one redaction and error taxonomy across CLI output, persisted notes,
  dashboards, and streams. Credential-bearing URL variants are masked, expected
  failures use stable machine codes, and branch resolution accepts qualified refs
  without silently selecting an ambiguous name.

- Raise the release-quality baseline with Ruff, mypy, coverage reporting,
  dedicated race/conflict state-machine tests, installed-wheel smoke tests,
  pinned publishing actions, Dependabot, `SECURITY.md`, and contributor guidance.
  CI continues to block on macOS, Linux, and Windows.

- Add an animated merge-train explainer, a static fallback, and updated recovery,
  configuration, agent-contract, and workflow documentation so the shipped safety
  model and its PR-first tradeoffs are visible before unattended use.

## 0.7.0 - 2026-07-21

- Never gc a live runner's worktree (0.9.0-prep). `gc --apply` listed and
  force-removed **every** mergetrain-prefixed worktree, including the
  integration worktree a running deploy was merging and gating inside, killing
  the run mid-deploy. `gc`, `doctor`, and `recover` now read the live runner
  lock's `worktree_path` and protect it (reported as `active runner worktree,
  skipped`, never removed).

- Unblock the documented first run (0.9.0-prep). mergetrain's own in-repo
  `.mergetrain/` state directory (queue DB, logs, worktrees) was left
  untracked, so the command that created it made the *next* `enqueue` fail the
  clean-worktree check — permanently. The state directory now self-ignores (a
  `.gitignore` of `*` written on first DB open), the dirty-worktree error names
  the offending paths, and `init --write` reports a `next_step` to commit the
  scaffold. A branch that already has a blocked/failed job now refuses
  re-enqueue with a typed `DuplicateActiveBranch` (`error.code:
  duplicate_active_branch`) whose message names the escapes, instead of a
  generic `queue_error` dead-end.

- Add `mergetrain dismiss` so a superseded blocked/failed job can be cleared
  non-destructively (0.9.0-prep). A blocked/failed job never lands and never
  self-clears, so it pinned `doctor`'s `next_action` to `fix_blocked_job`
  forever — hiding a ready validated train — and blocked re-enqueue of its
  branch; the only escape was `cancel`, which the operator docs classify as
  destructive. `dismiss <id>` (or `--all`) moves a blocked/failed job to the
  terminal `canceled` state, and by construction only ever touches
  already-failed outcomes — never queued or in-progress work — so an agent can
  run it unattended. The agent contract, the duplicate-branch error, the
  blocked-job notes, and the failure-modes recipe now point to it. The new
  `--json` surface is fingerprinted.

- Classify a policy-rejected push as `blocked`, not `failed` (0.9.0-prep). When
  the remote refuses the deploy push for a protected branch, a required pull
  request, a denied ref update, or a declined pre-receive hook, the job used to
  land `failed` — which tells an agent "the code is bad, rebase and re-enqueue",
  a wrong and self-perpetuating signal. It now parks `blocked` (a repo-config
  action, not a code fix), and `inspect --json` reports the stable
  `push_rejected` category so agents branch on that instead of regexing the
  note. Transient/infrastructure push failures still mark `failed`
  (`push_failed`). See [failure modes](./docs/failure-modes.md).

- Add `mergetrain verify` to discharge a crash-orphaned post-push verify
  (0.9.0-prep). A crash in the verify window finalizes the job `deployed` with
  `verify_status='unknown'`, and `doctor`'s `next_action` became a **permanent**
  `verify_reconciled_deploy` — no command could clear it, so it masked every
  lower-priority action forever. `mergetrain verify` re-runs the configured
  `deploy.verify` hooks against the recorded `deploy_sha` (assembled in a
  throwaway worktree) and records `succeeded`/`failed`, or takes
  `--ack succeeded|failed` for hooks that can't be re-run. `--job` targets one;
  the default resolves all unresolved. The new `--json` surface is fingerprinted.

- Make the auto-daemon report what actually **landed**, not merely what ran
  (0.9.0-prep). A sweep whose every job blocked on a conflict or failed its
  gates was indistinguishable from a green deploy — `daemon_tick` returned
  `processed:<n>` ("n ran") and the macOS notifier read it as "Train landed
  (n jobs)". Ticks are now graded by outcome: `landed:<n>` (all deployed),
  `partial:<d>/<n>` (some), or `no_landing:<n>` (nothing deployed —
  blocked/failed), and the notifications say so; a repo that keeps landing
  nothing notifies once, like a persistent error, instead of every tick.

- Make the recovery commands honor the contract-1 envelope and widen the
  fingerprint gate (0.9.0-prep). `reconcile`/`recover`/`unlock` returned
  `ok:false` with **no** `error` object when they ran to completion but found
  conflicts (exit 10), no lock (exit 5), or a refused force (exit 4) — using
  `ok` as an outcome grade, the exact thing contract 1 forbids. They now return
  `ok:true` (the command ran; the exit code carries the machine signal),
  `reconcile`/`recover` gain a graded `result` (`success`/`conflict`), and
  `unlock`'s `cleared` bool carries found-or-not — matching the `hub remove`
  precedent. Genuine errors (lock held, remote unreachable, bad config) still
  use the `{ok:false, error:{…}}` envelope. The golden fingerprint gate now
  also watches `recover`, `unlock`, `cancel`, and `hub status`, so their shapes
  can't drift silently before the freeze.

## 0.6.0 - 2026-07-21

- Document the machine contract (#44, Phase 4 — completes #44). New
  `docs/contract.md` enumerates every versioned surface, where
  `contract_version` lives, the contract-1 envelope (`ok`/`result`/`health`/
  the single failure shape), the additive-vs-breaking policy, the too-new
  config handling, and the 0.9.0 freeze linkage. The `agent-contract` payload
  gains a `machine_contract` boundary pointer, and `README`/`llms.txt`/
  `CLAUDE.md` point agents at it.

- Enforce the contract, two ways (#44, Phase 3 — the forcing function that
  makes the 0.9.0 freeze real). A checked-in golden **key-set fingerprint gate**
  (`tests/test_contract_fingerprints.py` + `contract_fingerprints.json`)
  captures the recursive key set of every agent-facing `--json` surface and
  each JSONL frame and fails CI on any un-bumped shape change, classifying it
  as additive (regenerate the golden) or breaking (bump `CONTRACT_VERSION`).
  And a **config preflight**: a `.mergetrain.yaml` whose `version:` is newer
  than this binary understands fails `enqueue`/`run-batch`/`run-next` closed
  with a `config_error` envelope, while `reconcile`/`recover`/`unlock` and all
  read-only commands stay permissive — so a rollback can never lock an operator
  out of crash recovery. `doctor` reports `next_action: upgrade_mergetrain` and
  `config_version_supported` in that state.

- Stamp `contract_version` on every machine-readable surface (#44, Phase 2).
  A single top-level integer (currently 1, from the new `mergetrain.contract`
  module) is injected at the one-shot JSON serializer (`dump_json`), at the
  HTTP `/api/snapshot` boundary (the dashboard-snapshot builder stays bare, so
  a hub payload's embedded per-repo snapshots carry no inner number), and as a
  new `stream_start` header re-emitted at the top of every `events --jsonl`
  stream (the existing `event`/`heartbeat`/`stream_end` frames are unchanged;
  dispatch JSONL on `type`). This is distinct from the product `__version__`,
  so a patch release never reads as a contract change.

- **Contract-1 JSON frame normalization (#44, Phase 1 — a deliberate breaking
  change to the `--json` envelope, made now because it is the last moment
  before the 0.9.0 API freeze).** `ok` now means exactly one thing on every
  command — "the command executed without raising an error envelope" — instead
  of four different things: `doctor`'s repo-health verdict moves to a new
  `health` field (`ok` is now always true when doctor runs); a completed run
  with a post-push verify warning is `ok:true, result:"warning"` (branch on
  `result`, never `ok`, for the outcome); `hub remove` is `ok:true` with the
  existing `removed` bool carrying found-or-not; `agent-contract --json` gains
  `ok:true`. `status --json` now carries `next_action`, so it and `doctor` are
  symmetric (CLAUDE.md tells agents to read either). All three failure shapes
  collapse into one envelope `{ok:false, error:{code,message,retryable},
  next_action?}` — the deploy-reconcile block now reports
  `error.code:"reconcile_pending_deploy"` instead of a bespoke
  `result:"blocked"`/`blocked_reason` shape. Exit codes are unchanged.

- Verify and support Windows (issue #33): the full suite now runs on
  `windows-latest` in CI as a **blocking** check. Fixes a real
  cross-platform bug — `owner_liveness` used `os.kill(pid, 0)`, which on
  Windows is `signal.CTRL_C_EVENT` and sent a real Ctrl-C to the probed
  process instead of checking existence (it would have disrupted the daemon,
  hub, and crash recovery); it now probes via `OpenProcess`/
  `GetExitCodeProcess`. A killed gate/command also returns promptly on
  Windows now (the stdout/stderr drain join is bounded instead of waiting up
  to 10s when `TerminateProcess` leaves a pipe read blocked). The rest of the
  work was test-fixture portability. `docs/install.md` now lists Windows as
  tested.

## 0.5.0 - 2026-07-21

- Harden the 0.4.0 hub after an adversarial review (issues #47–#51): make the
  `--no-daemon` opt-out a real guarantee (samefile registry identity, an
  advisory lock around registry mutations, fail-safe flag parsing, and a
  sweep-level exclusion for aliased duplicate entries); give both daemon loops
  a clean stop (a signal during the inter-sweep wait no longer triggers one
  more deploying sweep) and bound every git subprocess so one hung repo cannot
  starve a whole sweep; keep read-only observation honest (safe sqlite URI
  escaping, no schema migration on an idle sweep, documented WAL sidecar
  limit); stop the snapshot cache serving stale runner liveness / `next_action`
  or pinning stale entries; and fix `hub daemon --notify` dedup so a failed
  delivery is retried, dedup state persists across `--once`/cron runs, and a
  changed error re-notifies.

- Escalate joint-failure isolation from linear to bisect (issue #38): when a
  train of more than 3 jobs fails its gates, the runner now bisects subsets
  (O(log n) gate runs instead of O(n)) to pin the failure. Jobs that fail
  alone finish `failed`; jobs that pass alone but fail together finish
  `blocked` as a named **semantic conflict**, with partner SHAs in the note
  and a new machine-readable `conflict_with` column (schema v7) listing the
  partner job IDs. Surviving jobs are re-run as a fresh train — bisection
  only removes jobs, so nothing ships without a full gate pass over the
  exact final combination. Trains of ≤3 jobs keep the existing one-by-one
  isolation.

- Add `hub daemon --notify` (issue #32 Stage 0): desktop notifications for
  landed trains, sweep errors, and reconcile pauses, deduplicated to state
  transitions so a persistently broken repo notifies once. macOS
  `osascript` only, zero new dependencies; silent no-op elsewhere.

## 0.4.0 - 2026-07-21

- Add a per-repo hub-daemon opt-out: `hub add REPO --no-daemon` keeps a repo
  on the dashboard but excludes it from every `hub daemon` sweep (policy-level
  guarantee for repos that must never see unattended deploys); re-run with
  `--daemon` to re-enable. Excluded repos report the `excluded` outcome and
  show a "daemon off" chip on their card.
- Cache hub snapshots by file fingerprint: a repo's dashboard entry is reused
  while its config and queue database (including the SQLite `-wal`) have
  unchanged mtime/size, replacing a YAML parse plus a database open per repo
  per second with a few `stat` calls. Registry-derived fields (the daemon
  flag) bypass the cache, and error entries are never cached.
- Harden the hub for release: a corrupt or unreadable registry file degrades
  to a visible `registry_error` banner on a live page instead of killing the
  snapshot endpoint and freezing the dashboard; the drill-down hash routes by
  repo path instead of roster index, so removing a repo can no longer switch
  the view to a different repo silently; `llms.txt`/`llms-full.txt` document
  the hub commands and the 0.3.0 `needs_reconcile` recovery contract.
- Add `mergetrain hub status` (RFC #23 Phase 2): one machine-wide read of
  every registered repo's queue — per-repo lines for humans, the hub
  dashboard's aggregate payload with `--json` for coordinator agents.
- Add `mergetrain hub daemon` (RFC #23 Phase 1): the auto-only daemon across
  every registered repo, scheduled machine-wide. Each repo runs through the
  same per-tick policy as the single-repo daemon (only `--auto` jobs, that
  repo's own lock, gates, and reconcile pauses); `--concurrency` caps how
  many repos may run gates simultaneously (default 1, strictly serial), and
  per-repo failures are isolated so a sweep never stops at a broken repo.
- Add `mergetrain hub` (RFC #23 Phase 0): a machine-level repo registry
  (`hub add`/`remove`/`list`) and one read-only multi-repo dashboard with
  per-repo drill-down. The hub owns no queue state — every repo entry is
  read from that repo's own config and SQLite database.
- Add a read-only observer path to queue access (`connect(read_only=True)`):
  no directory creation, no database creation, no schema migration. The hub
  renders a repo with no queue yet as idle and a schema-mismatched or broken
  repo as an isolated error card.

## 0.3.0 - 2026-07-20

- Crash-safe reconciliation and recovery: after any crash, reconcile local queue
  state against the real remote git state and never mislabel a deploy. A durable
  per-job pending-deploy marker (committed `synchronous=FULL` before every push)
  plus a `refs/mergetrain/pending/<id>` pin ref let recovery ask the remote for
  truth — never marking `deployed` unless a push ref carries the sha, never
  re-pushing a landed deploy, never guessing when the remote is unreachable.
- Add `reconcile`, `recover`, and `unlock` commands with a typed exit-code
  contract; a marker-aware orphan split parks a possibly-landed push in the new
  `needs_reconcile` state instead of blindly re-deploying it.
- Hard-block deploy (`run-batch`, `run-next`, and the daemon) while any job
  awaits reconcile; add DB-only `doctor` `next_action` guidance for the new
  states and sweep stale `refs/mergetrain/pending/*` pins during `gc --apply`.

## 0.2.0 - 2026-07-20

- Add opt-in `integrate`/`push` human vocabulary and CLI aliases while keeping
  the `--deploy`, `deployed`, `deploy_sha`, database, and JSON contracts stable.
- Show exact atomic push refspecs in previews and distinguish Git completion
  from downstream provider verification or release.
- Add resumable `events --follow --jsonl` progress with heartbeat and terminal frames.
- Add structured job/train `inspect --json` outcomes and confined `logs --follow` access.
- Keep subprocess output out of structured events while publishing active log paths early.

## 0.1.0 - 2026-07-17

First public alpha release.

- Preserve exact validated train identity for a later approval-gated deploy.
- Rebuild validated trains on the current integration ref and reject changed task HEADs.
- Exclude validated-but-not-deployed branches from destructive GC.
- Fence batch claims and state transitions with unique lease tokens.
- Heartbeat, cancel, and time out long-running Git and shell subprocesses.
- Reject explicitly empty deploy refs and invalid queue timing at config load.
- Return truthful JSON outcomes and non-zero exit codes for blocked/failed jobs.
- Version SQLite migrations with `PRAGMA user_version`.
- Add a loopback-first, read-only live dashboard with SSE and polling fallback.
- Distinguish browser connectivity from runner activity and explain the current gate, command, scope, and Activity milestones.
- Record structured runner phases and explicit lock heartbeat timestamps.
- Redact lease tokens and local filesystem paths from dashboard payloads.
- SQLite-backed local deploy queue.
- Runner lock with PID liveness checks.
- Git worktree merge train execution.
- Configurable pre-push gates and post-push verify hooks.
- Atomic push refs.
- Auto-only daemon boundary.
- JSON-first agent contract, status, doctor, and GC output.
