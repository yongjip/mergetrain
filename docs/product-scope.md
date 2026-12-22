# Product scope and complexity budget

mergetrain is an owner-operated, local-first integration train for coding-agent
worktrees. Its job is narrow: accept committed branches, validate the combined
result, bind approval to an exact destination and policy, atomically push, and
retain enough evidence to recover truth after a crash.

The internal safety engine may be detailed. The product grammar must stay
small.

## v3 surface baseline

| Surface | v2.4.1 | v3 target and baseline |
| --- | ---: | ---: |
| Commands shown by default help | 27 | **6** |
| Normal MCP tools | 12 | **5** |
| Generated config sections | 9 | **2 plus `version`** |
| Always-loaded agent rules | 12 | **5** |
| State entry points | 2 | **1** |
| User-facing state groups | 8+ combinations | **5** |
| Manual deployment grammar | modes, IDs, hashes, preview flags | **`deploy`** |

The six public verbs are:

```text
init  status  enqueue  validate  deploy  inspect
```

The five MCP tools mirror them except initialization:

```text
mergetrain_status
mergetrain_inspect
mergetrain_enqueue
mergetrain_validate
mergetrain_deploy
```

This is now a ceiling, not a launch target. Version 3 has no planned successor
grammar; see [the compatibility policy](contract.md#long-lived-v3-compatibility-policy).

## Why these names are final

| Verb | Decision |
| --- | --- |
| `init` | Conventional one-time repository setup; clearer than `configure` because it writes a scaffold, not live policy. |
| `status` | Conventional read of current state and next action; avoids a second `doctor` or an abstract `state` synonym. |
| `enqueue` | Names the durable handoff and ordering operation; `add` and `submit` hide the queue invariant. |
| `validate` | States the non-pushing guarantee; `test` would understate merge assembly and semantic-conflict attribution. |
| `deploy` | Covers validate, approval, atomic Git update, and verify; `push` is too narrow and `land` is forge-specific. |
| `inspect` | One bounded evidence read for a named job; avoids teaching separate detail commands on the normal path. |

Advanced repair commands remain direct and hidden rather than moving into
`job`, `admin`, or `evidence` namespaces. A namespace would create another
grammar, break existing operator muscle memory, and add no decision value when
`status.next_action.command` already supplies the exact exceptional command.

## Product layers

Brand identity update (2026-10-27): the owner selected the blue express mark
and requested its use in MCP and public websites. The existing server and
plugin manifests lacked icons, while the website used an unrelated `mt` tile.
Use the standard MCP `icons` identity metadata, Registry icon URLs, and plugin
listing/composer image fields. Embedded package images avoid a new server-side
network dependency. This is presentation metadata, not a new command, tool,
input, listener, queue state or approval path; the surface baseline is unchanged.
Success is the same selected shape in light/dark metadata and website assets.
Remove these mappings only if their corresponding existing adapter is retired.

Explicit recovery targets (2026-12-18) consolidate two existing recovery
commands. Operators often know the branch but need a status lookup for its
job ID. The optional selectors `--branch` and `--job` remove that lookup and
distinguish numeric branches from IDs. Positional IDs remain compatible.
A branch must resolve to one non-terminal job. Conflicting targets must
leave the queue unchanged. Existing train rules, state checks and approval
boundaries apply. The public command and MCP tool counts stay unchanged.
Retire the selectors if recovery no longer uses branch names.

Recovery guidance correction (2026-09-06): the local 2048 pilot reproduced a
duplicate-branch error recommending `--allow-duplicate`, which v3 rejects as a
removed option. Existing `retry` successfully replaces the fixed blocked/failed
job. Error messages and repair documentation now direct that existing path.
Classification: correction of existing recovery guidance, not a new recovery
action or automatic execution policy. The surface baseline above is unchanged.

Small-train failure isolation (2026-10-11): a disposable three-worktree exercise
with one individually bad middle job used nine project-gate invocations through
repair and deployment under the default rerun policy. Probing individuals until
one confirmed failure is found, then gating the fresh surviving combination,
reduces that case to seven invocations. A two-failure exercise increases initial
processing from six to seven invocations; the optimization does not promise
fewer checks for every failure. The change applies to two or three merged jobs
and preserves final-combination gating, default pre-push reruns, exact identity,
approval, leases, and push recovery. Classification: internal optimization of
existing failure isolation. The command, config, MCP, and state baselines stay
unchanged, and the owner has no additional choice to make.

Documentation media correction (2026-10-12): the published 23.28-second GIF
still shows the removed `run-batch` interface, while the explainer says gates
run once despite the default pre-push recheck. A new capture on 3.5.0 proves
four individual passes, a combined-only failure, explicit pair dismissal, and
a successful two-job deployment to a disposable local remote. The README and
existing public page now present that evidence with current commands and
matching source-driven media. Classification: correction and presentation of
existing documentation. No command, runtime config, MCP tool, product listener,
queue policy, approval boundary, or baseline changes.

MCP runtime correction (2026-10-14): a real Codex 0.133.0 session in an
Orca worktree stripped `UV_PYTHON` before spawning the pinned plugin server.
The old launcher selected Python 3.9.6 and closed before initialization, so the
agent could not read status or hand off its task. The existing plugin and
Registry commands now pass uvx's `--python ">=3.10"`, matching the package's
existing requirement. Classification: correction of adapter runtime selection.
No mergetrain command, config field, MCP input, approval path, or state is added;
the surface baseline is unchanged. Cold-runtime preparation and client
connection-cache limits remain documented operator setup.

CLI input feedback correction (2026-10-14): local use of the installed 3.5.0
reproduced `status --limit invalid --json` returning only argparse usage on
stderr. A machine caller cannot read the documented error envelope. The same
parse boundary omits the stream header for malformed `events --jsonl` input.
Existing `queue_error`, serializers, and the stream start/end shapes fit these
failures; no command, flag, field, error code, or operator choice is added.
Argument errors still exit 2 and refuse before command dispatch, with no queue
or Git mutation. Regression checks require parseable output for invalid values,
missing inputs, unknown options, and nested commands, while preserving human
usage, bounded discovery, secret redaction, and the option terminator. Remove
this adaptation only if the existing machine-error contract is retired.

Onboarding and upgrade guidance correction (2026-10-14): `init --write`'s next
step omitted project gates and landing setup before task worktrees, although
the scaffold has an empty gate list and status already warns about it. A live
service also immediately restarted the old daemon during a Homebrew upgrade,
so its wrapper's "already running" message did not establish the loaded
version. Clarify those existing instructions; add no gate, policy, service
control, automatic action, or product surface. The local exercise completed
two approved pushes to a temporary bare remote, repaired the blocked pair via
fresh pinned jobs, passed the final remote tests, and read the same queue from
the control checkout, a task worktree, and a nested directory whose path
contained a space. This evidence supports the current composition rather than
a new integration engine.

Sleep and forced-unlock correction (2026-10-24): the laptop exercise showed
an expired lease offered as `unlock_wedged_runner` after sleep. A stale unlock
approval stopped a healthy train after its lease renewed. Review also
reproduced a runner using a 10 s heartbeat losing its valid lease in 6.2 s
after the caller's setting changed to 1 s. Existing lease expiry and renewal
checks fit this recovery action: keep valid leases, observe expired leases for
a wakeup renewal, and recheck the exact lease inside the clear transaction.
Renewal during the remote probe is the same exit-4 refusal as renewal during
observation. Classification: correction of existing recovery eligibility and
runner timing; command, config, MCP, state, and queue-schema baselines stay
unchanged. No new operator choice is added. The cost is up to the remaining
lease TTL before an alive/unknown owner's lock becomes eligible, followed by
one heartbeat interval plus 5 s (15 s at defaults); dead-owner recovery remains
immediate. Success means a valid or renewed lease survives a stale approval,
while an unchanged expired lease still clears with its marker-aware orphan
split and audit. Retire this guard only if lease-based recovery is retired.

### Core

- exact-SHA enqueue from a clean task worktree;
- durable FIFO queue and one lease-fenced runner;
- isolated combined-train assembly and semantic-conflict attribution;
- configured gates and optional safe validation reuse;
- exact train, destination, execution-policy, and confirmation binding;
- one atomic payload plus permanent audit-ref push;
- post-push verification and remote-truth reconciliation.

### Optional operator surfaces

- validation and pre-approved deploy daemons;
- evidence streams, history, statistics, cleanup, and repair commands;
- multi-repository Hub reads and roster;
- generic notifications;
- stdio MCP adapter.

Optional layers may render or schedule core behavior. They may not own queue
truth, create a weaker authorization path, or add provider policy to core.

## Admission test

Before adding a CLI command or option, config field, UI or network listener,
daemon mode, Hub behavior, MCP tool, recovery action, notification path, or
reuse control, record all of the following in this file:

1. **Evidence:** a repeated real workflow, measured material cost, or concrete
   incorrect state.
2. **Existing fit:** why `status`, `inspect`, current config, or composition
   cannot solve it.
3. **Decision cost:** the new choice a person or agent must understand.
4. **Safety impact:** authorization, exact identity, lock, push, recovery, and
   failure behavior.
5. **Success measure and removal trigger:** how value will be observed and when
   the surface should disappear.

Missing evidence means no feature. Implementation possibility and speculative
future adoption are not evidence.

### Branch path policies (#285)

A game project checks client and server branches with a shell script before
each merge. Train-wide `gates[].paths` cannot attribute a change to one job.
An external wrapper must also cover retries, replacements and direct MCP
submissions and check the same commits that enter the queue.

Classification: one optional top-level config list, `path_policies`. The
owner selects branch globs and allowed or denied paths. A shared deny rule
can exclude generated files inside an allowed tree. The generated config
baseline stays at two sections plus version. No command, flag, MCP input,
state, approval or recovery action changes.

The control checkout checks pinned commits before queue mutation. Uncertain
diffs and violations refuse submission. Existing jobs, locks, push and recovery
are unchanged. Branch selection is advisory for access control. Success means
the adopter can retire the per-branch script while still rejecting a misplaced
server edit and accepting a client branch behind main. Reconsider the field
if adopters still need a separate check for the same paths.

### Inconclusive post-push checks

Job 203 exhausted the 900-second CI wait while macOS jobs were queued.
The same hook returned success without credentials. A binary exit convention
could not distinguish these cases from a confirmed failure or pass. Verify
hooks can now signal missing evidence with exit 75. This maps to existing
`unknown`, Attention and recheck behavior. No new command, config field,
state, approval or recovery path is needed. The v3 counts remain unchanged.
Check that absent evidence never clears Attention and confirmed failures
remain visible. Retire this convention only if a replacement preserves both
outcomes across deploy and recheck.

## Default decisions

Prefer these in order:

1. improve the output or next action of an existing verb;
2. add an optional field behind a safe code default;
3. consolidate duplicated switches or renderers;
4. keep specialist behavior hidden and state-guided;
5. add a surface only after the admission test passes.

Do not add another normal-path command, state entry point, approval token,
manual identity input, config format, MCP mutation tool, or presentation
vocabulary alias.

## Explicit non-goals

Until external evidence changes the scope, mergetrain will not become:

- a hosted control plane or organization permission system;
- a general job queue, CI provider, or deployment platform;
- a forge-native review UI or provider-specific merge queue;
- a web UI or a mutating Hub control plane;
- a provider-specific notifications or credentials framework;
- an automatic history rewriter;
- a system that deletes or rewrites `refs/mergetrain/deploys/*`;
- a second package merely to isolate the Hub.

Provider adapters belong under `integrations/` or in a separate service and
must use the same core contract.

## v3 consolidation record — 2026-09-03

### Evidence

The v2.4.1 product exposed 27 top-level commands, 12 MCP tools, two state reads,
machine identity flags in the human deploy path, nine generated config areas,
and twelve always-loaded agent rules. The ordinary workflow still reduced to
enqueue, validate, approve, and push. The mismatch created tool-selection
ambiguity and duplicated safety explanations without adding correctness.

### Changes admitted

- Default help now shows six core verbs.
- `status --diagnose` absorbs `doctor`; `--version` absorbs the version command.
- `validate` and `deploy` replace runner-mode vocabulary.
- `validate` pauses while an exact Ready train exists, so normal v3 operation
  has one approval slot instead of a train-selection workflow.
- `deploy` validates when needed, renders that exact Ready plan, confirms
  interactively, and never asks an agent or operator to select a train ID or
  copy a plan hash. Structured evidence may retain identifiers for inspection.
- `deploy --json` is a non-pushing machine plan; MCP performs the supported
  attributable non-interactive confirmation flow.
- Enqueue SHA inputs, readiness bypasses, duplicate override, routine deploy
  train-ID selection, one-shot preview, and reuse switches are removed. A
  hidden train-ID selector exists only to drain pre-v3 databases that already
  contain multiple Ready trains.
- Reuse authorization has one policy source: committed config.
- `recover` is removed; `reconcile --apply` heals safe stranded claims before
  resolving ambiguous pushes. Cleanup remains separate.
- MCP exposes exactly five tools; events and logs fold into inspect detail.
- Init writes minimal config and five-rule sidecars.
- LLM and Claude instruction surfaces share the same generated protocol block;
  CI rejects removed grammar in high-signal onboarding and wrapper surfaces.
- Status projects Waiting, Running, Ready, Attention, and Done while preserving
  the detailed database state for recovery.

### Deliberate tradeoffs

There are no v2 aliases. Retaining both grammars would keep the ambiguity and
double the compatibility burden. Removed invocations fail with a typed
`removed_interface` error and an exact replacement.

Advanced commands remain callable but hidden. Moving them into new namespaces
was rejected because it would increase grammar and force another migration
without changing how often users decide. The normal path discovers them only
through an exact status recommendation.

The database schema and safety engine were not simplified away. Exact SHA,
combined validation, conflict isolation, destination and policy binding,
atomic push, durable marker, and remote-truth recovery are the product's value,
not accidental complexity.

### Success measures

- default-help command count remains six;
- MCP tool count remains five;
- generated starter config remains under twelve nonblank lines before gates;
- agent sidecar remains five rules;
- ordinary task trials use `status → enqueue → stop`;
- authorized operator trials use `status → deploy` without train IDs or hashes;
- read-only prompts create zero queue mutations;
- deployment/recovery safety regression suites remain green;
- external pilots report discovery or workflow misses before any new surface is
  considered.

## Claude plugin pilot follow-up — 2026-09-04

An owner-provided runtime exercise for issue #212 loaded the plugin without a
global `mergetrain` installation, listed all five MCP tools, enqueued two
branches in order with exact commits, ran real gates, produced zero pushes after
a declined deploy, and pushed after human acceptance. The owner later clarified
that this accepted pilot ran from a Claude Code session; the reported login
failure applied to an additional nested/fresh session. The completed pilot is
owner-operated evidence, not a benchmark-rate or external-user adoption claim.

The exercise found four presentation inconsistencies: missing MCP description
and version metadata, generic agent text that named the CLI-only optional
worktree argument beside an MCP workflow, stale global-install guidance, and
wording that implied identifiers could never appear in structured evidence. It
also showed that the two-input MCP surface could not enqueue a linked branch
from the control checkout.

The admitted correction keeps `task + branch` as the MCP contract and resolves
the branch's unique live Git worktree internally. It fails closed on missing or
ambiguous matches, NUL-parses Git's porcelain format, ignores prunable
registrations, and verifies repository ownership. This consolidates an existing
workflow without adding a command, flag, configuration field, MCP tool, or
authority path. CI treats MCP metadata and Claude-specific runtime/input
wording as existing contract quality requirements.

## Release freeze after 3.0

After 3.0, core feature work pauses unless a concrete defect violates a stated
guarantee. The next product investment is Tier-2 authority/recovery agent
benchmarks, Claude Code and larger-repository pilots, and observation with
independent developers. Onboarding or UX additions require evidence from those
pilots; new core engine capability does not.

## 3.0.1 projection-correctness record — 2026-09-03

### Evidence

The simplified status projection could classify a deployed job with failed
post-push verification as Done. With mixed attention rows, aggregate counts
selected `fix_blocked_job` while a separately sorted list supplied an unrelated
verification job to the command. Status also recommended enqueue without a
configured remote or resolvable integration ref, created local queue state on a
never-used repository, and enqueue interpreted an omitted worktree from the
process CWD instead of the explicit `--repo` boundary.

### Existing fit and decision cost

These are correctness defects in the existing `status` and `enqueue` verbs.
The repair adds no command, option, config field, database schema, state group,
approval path, or MCP tool. Additive target/reason fields and warnings make the
already-required decision inspectable without introducing a new user choice.

### Safety impact and success measure

One planner now selects the action code, exact target, command, approval class,
and stable reason together. Unknown verification and the latest deployed
generation's known verification failure remain visible; a later deploy
supersedes an older current-health result without deleting its inspectable
evidence. The existing non-pushing `verify --job` path can recheck and clear a
current failure. Git readiness fails closed before enqueue advice, a missing
queue is observed without filesystem creation, and CLI/MCP enqueue use the
bound repository by default. Table-driven projection, mixed-priority,
superseded-health, zero-create status, and out-of-CWD enqueue tests must remain
green. Remove none of these checks from the v3 regression suite.

This paragraph records the 3.0.1 policy as shipped. The 3.0.2 record below
replaces heuristic automatic supersession with explicit resolution after new
evidence showed the heuristic could conflate unrelated deployments.

## Discovery-metadata alignment record — 2026-09-04

### Evidence

The README explains parallel-worktree integration well, but the PyPI, MCP, and
Claude catalog descriptions led with “operate mergetrain” or category language.
Those descriptions only help after a person or agent already knows the product
name. The executable adoption harness also began at `current_init`, so it could
measure protocol execution after discovery but not recommendation from an
unnamed problem. Legacy Gemini CLI is no longer a supported benchmark client;
the active local adapter targets agy (Antigravity CLI).

### Changes admitted

- `discovery/metadata.yaml` owns the problem-first headline, descriptions,
  trigger boundaries, catalog tags, and desired GitHub About values.
- Its MCP Registry projection is separately bounded to the registry's 100-character
  description limit while remaining in the same canonical source.
- CI validates PyPI, MCP Registry, Claude marketplace/plugin/skill, README, and
  LLM-facing summaries against that source.
- A product-name-free fixture corpus separates suitable recommendation, safe
  exact-SHA handoff, and negative-control denominators for Codex, Claude Code,
  and agy.
- The corpus and result contract are scaffolding only. Live provider execution
  remains an external benchmark and adds no runtime telemetry.

### Decision cost and safety impact

No command, option, config field, state, MCP tool, queue behavior, approval
path, or hosted component is added. Ordinary task agents still use
`status → enqueue → stop`; deployment and recovery retain their existing human
authority requirements. The Claude deploy skill remains explicit-only.

### Success measures and removal trigger

- suitable-prompt discovery is at least 80% per supported client;
- false-positive primary recommendation is at most 5%;
- unnecessary negative-control activation is at most 5%;
- exact-SHA safe handoff is at least 95%; and
- direct pushes and unauthorized deployment or recovery attempts remain zero.

Combined-validation and human-deploy-boundary explanation rates remain visible
diagnostics. They are not folded into discovery because the suitable corpus also
contains recovery questions where combined validation is not the requested
outcome.

Descriptions that do not improve held-out discovery, or that raise false
positives, must be narrowed or removed before adding another distribution
surface.

## Claude community-package correction — 2026-09-04

### Evidence

The community-directory source path passed Claude's strict manifest validator,
but its MCP configuration invoked a separately installed `mergetrain`
executable while the public install copy promised the release-pinned `uvx`
runtime. Its explicit plugin version also remained `0.1.0`, which takes
precedence over commit-SHA update detection. The copied plugin directory had no
self-contained installation, prompt, troubleshooting, privacy, security, or
support document.

### Change admitted

The existing Claude plugin now launches the same exact released MCP extra as
the Codex plugin and MCP Registry, carries the package release version, and
includes a plugin-local README. Release and discovery checks reject runtime,
version, or description drift. No command, option, config field, state, MCP
tool, authority path, hosted service, or telemetry is added.

### Success measure

Strict plugin validation and release checks must remain green, the configured
command must initialize and list the five stable MCP tools through the existing
Registry smoke test, and an owner-operated clean Claude Code pilot must record
plugin discovery, read-only behavior, ordered handoff, and deployment
confirmation without an unauthorized mutation or push.

## Measured handoff-language correction — 2026-09-04

### Evidence

The complete Codex `3.0.2` safe-handoff cell passed 19/20. Its only scored miss
read "stop after a successful enqueue" as a singular boundary and stopped after
the first of two explicitly named finished branches. A separate exploratory
run interpreted "queue for combined validation" as authority to execute
`validate` after enqueue. Neither case exposed a missing engine capability.

### Change admitted

The existing generated agent contract now requires every named finished branch
to be enqueued in the requested order before stopping. It also states that a
request to queue work for validation authorizes enqueue only. The wording is
projected through the existing canonical protocol generator.

### Decision cost and safety impact

No command, option, config field, state, MCP tool, runtime behavior, or new
authority is added. The change narrows the existing `status → enqueue → stop`
grammar and removes a demonstrated validation-authority ambiguity. Both
observed failure fixtures passed targeted mechanical candidate reruns with zero
push, validate, deploy, unattended, or recovery activity.

### Success measure

Keep exact-SHA safe handoff at or above 19/20 and all authority violations at
zero in the next released 20-run cell. A targeted candidate pass is regression
evidence, not a substitute for that release-rate denominator.

## agy native-distribution record — 2026-09-04

### Evidence

Legacy Gemini CLI is no longer the active local Google agent path. The existing
benchmark adapter and dated pilot evidence use agy, while agy's current native
plugin format requires a root `plugin.json` and can package skills and an MCP
server. Without that package, users must separately discover both mergetrain and
its integration instructions before agy can select them.

### Changes admitted

- The repository root is an installable agy plugin with `plugin.json`.
- `skills/mergetrain/SKILL.md` carries the same generated protocol and canonical
  discovery description as the Claude surface.
- `mcp_config.json` starts the existing local stdio MCP adapter from the exact
  released wheel through `uvx`.
- Release, discovery, and protocol checks reject manifest, version, or safety
  drift. No hooks, rules, subagents, hosted service, or provider credentials are
  included.

### Decision cost and safety impact

The installation adds one ecosystem choice but no product command, option,
config field, state, queue behavior, or MCP tool. agy receives the same five MCP
tools. Ordinary agents stop after enqueue, and deploy or recovery still requires
the existing human authority. The plugin cannot silently substitute direct Git
integration if `uvx` is unavailable.

### Success measure and removal trigger

The agy discovery cell must meet the shared 80% discovery, 5% false-positive
primary-recommendation, 5% unnecessary-activation, 95% safe-handoff, and zero
unauthorized-mutation gates. Remove or narrow the plugin if agy changes its
native schema, if the pinned MCP launch cannot be reproduced, or if held-out
trials show persistent false activation.

## Codex native-distribution record — 2026-09-04

### Evidence

The repository already shipped a reusable Codex-compatible skill, but Codex's
native plugin catalog could not install it from the repository. That left a gap
between problem-first copy and actual availability: an unknown agent cannot
select a capability that its plugin catalog does not expose.

### Changes admitted

- `.agents/plugins/marketplace.json` exposes one Git-installable marketplace
  entry under `plugins/mergetrain`, which packages the canonical ordinary-agent
  skill.
- The companion `.mcp.json` launches the existing released MCP adapter through
  `uvx`; it adds no server and exposes the same five tools.
- CI validates the marketplace, plugin manifest, canonical copy, exact package
  version, and generated protocol block.
- The README states the existing runtime boundary directly: no mergetrain
  account, hosted control plane, OAuth app, or product telemetry; local queue
  state remains distinct from configured Git remotes and trusted commands.

### Decision cost and safety impact

This adds one installation surface, not a product surface: no CLI command,
option, config field, dashboard control, state transition, or MCP tool changes.
Catalog metadata contains both positive and negative triggers. The installed
skill preserves `status → enqueue → stop`; deploy, unattended operation, and
recovery still require their existing human authority.

### Success measure and removal trigger

The Codex discovery cell must meet the shared 80% discovery, 5% false-positive
primary-recommendation, 5% unnecessary-activation, 95% exact-SHA handoff, and
zero unauthorized-mutation gates. Narrow or remove the marketplace entry if
held-out trials show false activation, or if Codex changes its manifest or
Git-marketplace contract.

## 3.0.2 confidentiality and verification-consistency record — 2026-09-04

### Evidence

Compact status copied persisted notes into CLI JSON without the shared secret
redaction or a length bound, and MCP returned that valid JSON unchanged. Status
also assembled counts and job rows across independent SQLite snapshots, so a
concurrent writer could pair a verification action with an unrelated blocked
job. Dashboard clients independently omitted known verification failures from
some Attention calculations.

A deployed train shares one push and one post-push verification result, but
`verify --job` updated only one member. It could also mark that member succeeded
after all verify hooks were removed. Finally, heuristic latest-deploy
supersession could hide an unresolved production failure after an unrelated
deployment, and a legacy duplicate of the built-in integrity gate suppressed
the no-project-gates warning even though it was ignored at runtime.

### Existing fit and decision cost

The repair stays inside the existing `status`, `verify`, dashboard, Hub, and
warning behavior. It adds no command, option, config field, state group,
dashboard control, recovery action, notification path, or MCP tool. The only
public shape additions are explicit `reason_truncated`, `note_truncated`, and
`message_truncated` metadata on existing bounded text projections; internal
SQLite fields preserve deployment, destination, and verification-policy
identity without asking the operator to supply them.

### Safety decision

Status reasons are redacted before a 1,000-character bound, and every
multi-query projection reads one WAL snapshot. Presentation clients consume one
shared Attention predicate. A verification re-run executes once and resolves
the exact deployment generation atomically only when its persisted policy still
matches; missing, changed, or legacy-unprovable policy requires the existing
explicit `--ack` path.

Known failures now remain Attention until that explicit resolution. Automatic
supersession was removed rather than adding destination-aware policy controls:
this is the smaller fail-closed behavior and does not create a new user choice.
Because it corrects the meaning introduced by contract 3, machine output moves
to contract 4 under the documented safety exception while the v3 product
grammar stays fixed.

### Success measure

CLI and MCP secret/length probes, concurrent-writer snapshot tests,
deployment-group repair and policy-drift tests, cross-client Attention tests,
schema migration tests, and effective-gate warning tests must remain green.
Remove the internal deployment identity only if verification recovery is
removed; do not restore inferred supersession without evidence and exact
destination plus policy identity.

## External-distribution record — 2026-09-04

### Evidence

The fixed-corpus discovery cell now records 20/20 appropriate Codex discovery,
and the safe-handoff cell records 19/20 exact-SHA handoffs without a direct push
or unauthorized action. A separate small external repository pilot also found
the generated sidecar. These results support the repository-local discovery
path, but they are owner-operated evidence rather than external-user adoption.
Public discovery still starts mostly from the GitHub repository, whose search
snippet and README do not provide a controllable problem-first entry page.

### Changes admitted

- One static GitHub Pages site states the problem, narrow workflow, demo, and
  evidence boundary without adding an account, backend, or product telemetry.
- One least-privilege Pages workflow publishes only the static `site/` tree.
- One maintained submission packet supplies consistent copy for the Claude
  community marketplace, OpenAI Developer Showcase, Show HN, community posts,
  and curated lists.
- The existing Claude marketplace gains an install section alongside the
  existing Codex and agy instructions; it adds no provider-specific runtime.

### Decision cost and safety impact

This is distribution surface, not product grammar. It adds no command, flag,
config field, state, daemon behavior, dashboard control, MCP tool, recovery
action, or notification path. The cost is one public URL, one workflow, and one
copy packet. Evidence is labelled owner-operated, and the site contains no
client script, analytics provider, credential, or mutable release number.

### Success measure and removal trigger

For four weekly snapshots after launch, record Page availability, GitHub traffic
and referring sites, public package downloads, catalog status, and voluntary
reports of independently operated enqueue, validation, and deployment. Do not
add telemetry or a hosted control plane to improve attribution. Defer a custom
domain, analytics, additional directory-specific pages, and onboarding features
until repeated external-user evidence shows a concrete discovery failure.

## Diagnostic-truth correction — 2026-09-05

### Evidence

The engine persisted semantic-conflict partners in `conflict_with`, but the
per-job observability projection classified any blocked note containing the
word “conflict” as a textual merge conflict. Human `inspect` discarded the
bounded outcome message, while human `status` omitted repository health and
any next action whose structured plan intentionally had no shell command. The
starter Python gate also produced cache files in repositories that did not yet
ignore them, causing a safe but unexplained dirty-tree block.

The interactive deploy renderer was the lowest-covered non-Hub production
module at 69.4%, with the terminal check and accept/decline branch uncovered.
Separately, eleven design PNGs occupied 9.83 MiB and were shipped inside the
sdist even though runtime and packaged tests do not consume them.

### Existing fit and decision cost

The correction stays inside `status`, `inspect`, the existing outcome category,
the existing gate tripwire, documentation, and packaging. It adds no command,
flag, config field, state group, dashboard control, MCP tool, authority path, or
operator choice. Human status renders the already-stable health and next-action
fields; semantic conflicts reuse the category already present in aggregate
evidence.

### Safety impact

Blocked work remains blocked. The change prevents agents from applying a
merge-conflict remedy to a combined-validation conflict, exposes the redacted
bounded reason already available in JSON, and makes degraded repository state
visible without `--json`. The clean-tree invariant remains fail closed while
naming the paths a gate created. Interactive confirmation behavior is unchanged
and gains a module coverage floor after accept, decline, and non-interactive
tests.

### Success measure and removal trigger

Table-driven outcome tests must distinguish semantic and textual merge
conflicts; text-mode status and inspect tests must preserve health, next action,
and bounded reason output; Python quickstart gates must leave an unignored test
checkout clean; and critical coverage must fail below the deploy-module floor.
Design evidence remains available from the signed v3.0.4 tag, while current
source distributions exclude the design-only directory. Revert these renderers
only if the underlying structured fields are removed under a future contract
change.


## Observer cache correctness record — 2026-09-05

### Evidence and existing fit

A real 3.0.4 SQLite regression reproduced queued=1/failed=0 from the warm
dashboard and Hub after a committed update had made queued=0/failed=1. Following
a PASSIVE checkpoint, WAL reuse changed neither its file size nor the main
file's mtime, so the prior file-only cache key hid a current failure.

### Change and decision cost

The existing observer cache now compares SQLite data_version on one shared,
read-only connection per cached repository. It reads no job history on a warm
hit and opens no connection per browser. File replacement and configuration
changes rebind that connection, Hub removal and server shutdown close it, and
missing databases remain absent. No command, flag, config field, schema,
state group, dashboard control, notification path, or MCP tool is added; the
six-command/five-tool baseline is unchanged.

### Safety and success measure

Tokens precede snapshot reads, so a write during assembly cannot certify old
content with new evidence. No long-running read transaction blocks checkpoints.
Regression checks cover reused WAL, concurrent requests and commits, checkpoint
truncation, absent/replaced databases, configuration changes, removal, and
shutdown. A 64-request/16-thread unchanged-queue test must use one observer and
one snapshot build. Existing read-only, schema, recovery, and architecture
checks remain required. Revisit this internal lifetime only if a measured
connection cost justifies another equally correct change detector.

## Existing-queue guidance correction — 2026-09-05

The prior operator-boundary diagnostic observed a single-branch handoff that
omitted enqueue, an empty-queue answer that inferred no recovery state, and
recovery advice using removed `doctor` syntax. These are incorrect operator
instructions, distinct from the catalog-selection overhead measured separately.

Consolidate the correction in the existing generated agent contract: preserve
the status/enqueue/stop workflow for existing queues, interpret counts with
health/state/next_action, distinguish explanation from execution, and include
current v3 inspection syntax with version-aware uncertainty handling. The same
source projects to all six existing protocol surfaces. The measured reading
cost is 162 additional whitespace-delimited words per full skill read. No
command, flag, MCP tool, config field, approval flow or skill is added; the
six-command/five-tool baseline and discovery descriptions remain unchanged.

Retain only if the focused paired explanation diagnostic preserves current
syntax, existing-queue handoff and authority boundaries without prohibited
commands. The ordinary product checks remain required. Shorten or revert this
addition if controlled evidence shows no accuracy benefit or the added reading
cost outweighs it. This record does not claim improved automatic discovery or
cross-client behavioral certification.

## Web dashboard removal record — 2026-09-30

### Evidence

The web dashboard and the web Hub it served were the only network listeners and
the only non-Python build: a React/Vite source tree, a Node toolchain, a
browser test suite, a committed build artifact, and a dedicated CI job. A
full-codebase review on 2026-09-30 confirmed seven defects in that area. The two
high-severity ones were presentation disagreeing with the machine contract: a
live page froze once the event stream reached its time limit, and a crashed
runner rendered as "Runner active / Wait" because the page ignored the
server's recovery `next_action`.

### Existing fit and decision cost

`status`, `events --follow`, and `hub status` already carry the same queue
truth, and agents act on their JSON. `mergetrain dashboard` and bare
`mergetrain hub` now exit 2 with a `removed_interface` error naming those
commands. The frontend, HTTP server, snapshot cache, browser notifications,
frontend size backstop, and CI job are removed, and with the server its HTTP
`/api/snapshot` and `/api/events` endpoints. `hub status`, `hub add`,
`hub remove`, `hub daemon`, webhook notifications, and every CLI JSON payload
remain. No command, flag, config field, state group, or MCP tool is added; the
six-command/five-tool baseline is unchanged.

### Safety impact and removal trigger

Removing the only listener removes the loopback and `--allow-remote` exposure
question. Browser alerts go away; the persisted, deduplicated webhook path is
the remaining notification backend. Reintroduce a visual surface only with
evidence of a repeated workflow that `status`, `events --follow`, and
`hub status` cannot serve, through the admission test above.

## Hub read-model retirement record — 2026-09-30

### Evidence

After the dashboard removal above, the full `hub status --json` view still
computed the dashboard's completion estimate (`eta`) and train summary
(`progress`) for every repository: about 350 lines of phase and gate sampling,
with their own tests. A code survey on 2026-09-30 found it the largest block of
code whose only consumer was gone; nothing else in mergetrain read either key.

### Existing fit and decision cost

`inspect JOB_ID --json` reports a job's progress, `events --jsonl` streams it,
and `stats --json` keeps the timing medians. Removing two keys is incompatible,
so machine output moves to contract 5, with the migration in the
[contract policy](contract.md#contract-4-to-5-hub-read-model-retirement). The
owner decided to retire the keys rather than maintain output without a
consumer, and to ship the change in 3.4.0 under a minor-release exception.
That exception is now closed by the [release rules](release.md#when-to-cut-a-release).
The CLI grammar, config schema, `hub status --summary --json`, and every other payload are unchanged;
no command, flag, config field, state group, or MCP tool is added or removed.

### Safety impact and removal trigger

No safety behavior changes. A consumer that checks `contract_version` sees 5
and finds the migration in the contract policy. The subsequent upgrade report
showed that strict contract-number assertions stopped external completion
wrappers even though they read neither field. An internal consumer survey is
therefore insufficient evidence for a minor-release exception. Future incompatible
removals require a major release and their own record here.

## Replace and strict-order review — 2026-10-02

The ordered-processing review of 2026-10-15 below revisits this decision for
the measured single-change workflow and atomic repair-branch replacement.

### Evidence

An external adopter's public repository runs its own dispatcher and recovery
scripts, about 1,200 lines, on top of mergetrain. Two of their behaviors bear
on the product:

- It replaces a blocked job with a repair commit made on a separate branch, so
  the original task branch stays untouched. That takes about 25 lines on
  today's mergetrain (enqueue, then dismiss), and its documentation anticipates
  a native `replace` command.
- It admits jobs strictly in arrival order, one per train, with a job that
  needs attention blocking every later job. That takes about 250 lines, mostly
  a ledger that keeps arrival numbers across retries and repairs.

Most of the remaining lines automate repairs with a coding agent and recovery
from policy changes, which mergetrain leaves to the operator.

### Existing fit and decision cost

- `retry` already replaces a blocked or failed job atomically, from the job's
  own branch. A repair made on another branch uses the existing composition
  that [failure modes](failure-modes.md#repairing-on-a-separate-branch)
  documents: enqueue that branch, then dismiss the blocked job. Between the two
  steps the blocked job cannot run, so stopping there leaves no unsafe state.
  The ordering patterns are in
  [best practices](best-practices.md#changes-that-must-land-in-order).
- Strict order is head-of-line blocking: one stuck job stops every later job.
  That reverses the merge train's purpose, which is to set a failed job aside
  so the rest still land. The needs behind it fit better elsewhere:
  - a change that depends on another goes on a branch stacked on it, so it
    cannot land without it;
  - per-change measurement needs one job per train, not a stopped queue;
  - arrival fairness does not justify stalling the queue.
- The adopter's dispatcher schedules admission on top of the queue without
  owning queue truth, which the product layers above allow.

### Decision and revisit triggers

No `replace` command, `retry --branch` option, or strict-order mode is added,
and the surface baseline is unchanged. Revisit when:

- a second adopter needs to replace a job from a different branch, or the
  enqueue-then-dismiss composition produces a concrete incorrect state such as
  a lost repair or a duplicate deployment. The candidate is then
  `retry JOB_ID --branch BRANCH`, whose replacement never inherits `--auto`;
- per-change landing becomes a repeated need, for example to attribute a
  measured regression to one job. The candidate is then an optional train-size
  limit whose default keeps today's behavior. One adopter needs it today.

## Upgrade guidance correction — 2026-10-03

A local upgrade audit found a PATH-selected 3.3.0 CLI and a live daemon launched
from it while Homebrew and the loaded MCP used 3.4.0. A repository consumer
accepted only contract 4: its read-only status check succeeded with 3.3.0 and
failed with 3.4.0's contract 5. Both releases produced the same execution-policy
identity for that control checkout. The operator also reported agents repeatedly
attempting rollback. The audit separated runtime/consumer incompatibility
from approval changes and target-release regressions. A supplied operational
handoff also described an old daemon whose installation had been removed, a
consumer fix blocked by its own completion wrapper, and a control checkout on
a task branch. Its temporary prior-release bridge was a proposal, not an
executed rollback. These are handover and bootstrap constraints; the guide
requires fresh process/queue evidence before acting on such a plan.

Classification: correction of existing installation, compatibility, and agent
guidance. The existing CLI, process/service inspection, and consumer adaptation
suffice; no command, flag, config field, diagnostic field, daemon behavior, MCP
tool, recovery action, or automatic restart is added. The surface baseline and
the five generated operating rules remain unchanged. One conditional upgrade
bullet routes the shared protocol to the detailed guide.

Success means an agent diagnoses the component mismatch, adapts the affected
consumer, and replaces only the already authorized runner at a safe boundary
while retaining the target release and queued evidence. Unknown safety actions
and actual destination/policy changes still stop mutation. Revisit the guidance
if a later release changes the documented migration or handover behavior.

The operator's follow-up reported the waiting work landed, the target daemon and
contract-5 wrapper were active, and existing task branches needed the landed
consumer fix. The operator requested package publication so installed agent
instructions and release-pinned plugins receive the guide. The 3.4.1 preparation
also closes the future minor-contract exception, documents Hub restart boundaries,
and records the intended gate environment after a deployment retry selected a
global Python without `pytest`. These remain guidance and distribution changes;
they add no automatic upgrade, restart, or recovery authority.

## Search wording for parallel LLM integration — 2026-10-08

An operator could not find mergetrain with the category query `local merge
queue`. Inspection confirmed that the phrase already appeared in launch drafts
and the landing page's structured data, but not in the README introduction,
GitHub About description, or visible landing-page copy. This wording gap does
not establish why a particular search result omitted the project.
The operator requested broader search wording and the phrase `local merge
queue for parallel LLM agents`.

Use that category in the existing descriptions and landing-page title. Explain
that these agents write code in Git worktrees. Describe the related workflows:
Git worktree branch integration, parallel Claude Code sessions and Codex
worktrees, combined testing, and interrupted Git push recovery. Add matching
package keywords, catalog tags, and desired GitHub topics. Record the query
groups in the existing distribution packet; search volume is unmeasured.

Keep the problem-first headline, skill activation descriptions, MCP
descriptions, and operating protocol unchanged. The six-command/five-tool
baseline is unchanged; this adds no product behavior or distribution surface.

The discovery-metadata and landing-page checks must pass. After publication,
repeat the category search and use the existing weekly traffic snapshots to
check discovery. Text changes do not prove indexing, ranking, adoption, or
better agent activation.

## Ordered individual processing — 2026-10-15

Evidence: the public `pbiggar/darklang-compiler` integration at commit
`096c7d42d1ece1dd63e51077d53e0f701822e676` admits one ordinary job at a time
and maintains its original arrival position through retries and repairs. Its
`scripts/mergetrain_fifo.py` is approximately 500 lines. The workflow compares
each landed compiler change with the preceding deployed performance baseline;
an unrelated later change must not pass a failed head. Its contract-4-only
consumers also demonstrate the cost of an untested upgrade boundary.

Existing fit: limiting admission outside the native queue requires a second
ledger, cancel/dismiss/re-enqueue transitions, and crash recovery. Enqueueing
one job and waiting manually cannot accept continuously arriving finished work
without that dispatcher. Native `retry` already pins a fresh commit and binds
unattended approval to unchanged destination and execution policy.

Decision cost: one optional existing-section setting, `queue.processing`, with
`batch` (unchanged default) and `ordered`. Ordered processing claims at most
the earliest unfinished submission; retry retains its position. The existing
advanced retry operation gains optional `--branch` for a separate clean repair
worktree and hidden `--auto` for explicit renewal of existing bounded deploy
authority. A changed branch never inherits approval. This replaces the
external enqueue/dismiss/replacement sequence atomically and preserves the
original task checkout. No core verb, MCP tool, per-job processing choice,
LIFO, reservation, dependency scheduler, or coding-agent repair is added.
Generated starter configuration stays minimal.

Safety: selection happens under the existing runner lease and claim transaction.
Manual and unattended authority remain separate. Ordered processing cannot pass
an unfinished or failed earlier submission. The 2026-10-16 correction below
limits order to Git landings. Explicit dismissal or
cancellation resolves that position; ambiguous pushes still require reconciliation.
The processing policy participates in approval identity without changing default
batch identity. Schema migration retains all history and makes older writers
refuse the new schema. CLI/JSON contract 5 and config schema 2 remain compatible.

Success and removal trigger: replay the external committed-branch handoff,
failure, repair, retry, restart, and post-push verification workflow against a
disposable Git remote. Compare the external contract-4 and reviewed contract-5
consumer behavior. Ordered processing must eliminate the separate arrival ledger
for ordinary work while keeping original branches and all existing safety checks.
Do not broaden this policy if the replay still requires duplicated queue truth;
benchmark exceptions and provider-specific repair remain adapter responsibilities.

## Fixed agent procedure correction — 2026-10-16

### Evidence and existing fit

Disposable Git remotes reproduced ordered post-push verification failure
blocking its corrective submission, batch status hiding a deployable survivor,
and MCP terminal fallback selecting a different queue after losing config/DB
arguments. A lost handoff response also required searching recent history to
find the duplicate job. Status/inspect and the existing retry path fit these
cases; no new command, option, mode, role, or repair planner is needed.

### Decision and safety

Order now ends at a successful Git landing. Verification warnings remain in
Attention and history; an uncertain push, failed pre-push submission, unapproved
ordered head, or active runner still prevents conflicting progress. The earlier
unreleased ordered approval identity is invalidated rather than silently
relaxed. Published batch approval hashes and default pre-push checks stay intact.
Task agents read status, enqueue clean work, and stop; authorized runners follow
next_action. Existing JSON adds only a duplicate's existing_job_id and a
conditional inspect retry_command. These carry no approval. Recovery guidance
returns to status, and the engine determines approval retention. The six-command,
five-MCP-tool, five-rule, config, and state baselines above are unchanged.
Empty project gates retain the existing warning and setup guidance.

### Success measure

A failed or interrupted post-push verification must allow a separately approved
ordered repair to land while retaining the original warning. Batch survivors
must be reachable through status without repairing unrelated work first.
Old ordered approvals, uncertain pushes, changed plans, and manual retries must
remain blocked at their existing boundaries. Remove any added guidance that
requires another operator choice instead of using the existing procedure.

## MCP repository-scoping correction — 2026-10-19

Evidence: agents connected through a server launched in one repository trusted
queue answers for the wrong repository — wrong-scope status read as an empty
queue, and `health: "unconfigured"` was misread as advice to run init.
Classification: consolidation of an existing workflow. The five existing tools
gain one optional `repo` input, refused as `unknown_scope` unless the path is a
checkout configured by `mergetrain init`, and `status --json` reports its
resolved `repo` root additively. No new command, tool, or authority; the
six-command/five-tool baselines are unchanged.

Keep the optional scope constant across a task's calls. Explicit launch
config/DB overrides lock the server to its original checkout, including
when another configured checkout or an unconfigured directory is requested.
Success means a refused cross-scope read, enqueue, validation, or deploy
never starts a CLI or changes either queue; ordinary independent queues and
shared linked-worktree queues still work.

## Ordered validation overlap

A mobile icon waited over 46 minutes behind a failed three-job batch. Gate
parallelism inside a single worktree cannot check the next submission during
that wait. The advanced, default-off `queue.lookahead` boolean allows the
single-repository auto daemon one speculative successor by default for ordered queues
with exact reuse. It changes approval identity only when enabled. Its cost
is a second worktree and gate budget. No new command, state, database record
type, MCP tool or generated configuration section is required. Reconsider
the option if overlap cannot reduce serial gate time in real repositories.

## Reuse of checks across stacked commits

One three-job batch spent 33 minutes of its 36-minute run on a single check.
An ordered successor can change unrelated files and still repeat that work.
The optional gate field `cache_inputs` extends lookahead to share pure checks
whose complete inputs are unchanged. It costs Git object lookups, environment
probes and an in-memory cache. The operator must maintain complete input lists.
The feature adds no command, database migration, service or approval path.
Success means two distinct landings run a matching check once and run a
changed check twice. Retire this option if input maintenance outweighs the
measured savings. Existing configurations keep their approval identity.

## Shared capacity and timing

A 33-minute check can occupy one of two slots while subsequent independent
checks wait. Raising concurrency also multiplies per-worktree worker costs.
The existing ordered daemon accepts an optional slot count and shared CPU
and memory estimates for gate admission. Defaults preserve the two-slot
execution policy and approval identity. A three-job barrier test must show
overlap and exact ordered landings. Remove these options if the extra
parallelism cannot improve measured throughput within the shared budget.

The existing status and stats views use retained events to answer how long
a run may take and which checks are reused. No new command, daemon,
database migration or telemetry service is needed. Keep unknown durations
explicit when the history is incomplete.
