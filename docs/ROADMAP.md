# alpi roadmap

Updated 2026-12-04. Current versions live in the changelogs. The Queue runs top to bottom; the creator
approves the next tasks from Proposed.

This is the task pool. [ARCHITECTURE.md](ARCHITECTURE.md) owns current state and
contracts; [CHANGELOG.md](../CHANGELOG.md), [desktop/CHANGELOG.md](../desktop/CHANGELOG.md)
and [mobile/CHANGELOG.md](../mobile/CHANGELOG.md) record what each version shipped;
[AGENTS.md](../AGENTS.md) defines the workflow that consumes this file.

## How this file works

Every task is one entry that one commit per product it releases can finish, with fixed fields
(decisions only need their question):

- **ID** — stable, never reused. Keep an existing ID when ARCHITECTURE, a
  changelog, a test or a sibling repository cites it.
- **type** — `bug`, `feature`, `chore`, `ui` (a visual change drawn as a board in
  [design/](../design/)), `verify` (evidence from a real device or environment),
  `deploy` (build, install or roll out outside the repository) or `decision`.
- **product** — `alpi`, `desktop`, `mobile`, `common` or `design`, one or more. A
  task that releases several products ships one commit per product, daemon first;
  a `common/` change releases both clients.
- **owner** — `agent` (finished in the repository and proved with tests) or
  `creator` (@soyjavi: an EAS build, a device check, a fleet deploy, credentials
  or a product choice).
- **priority** — `high`, `normal` or `low`. The Queue runs top to bottom in the
  creator's order; in the other lanes, order is priority, then position.
- **depends** — IDs that must finish first.
- **accept** — what proves it done. Agent tasks need evidence a test or command
  can show.

Lanes:

- **Queue** — approved agent tasks, in the order they will be done. Only the
  creator moves a task here, with two exceptions that enter at the top: a bug the
  creator reports, and a red pipeline on `main`.
- **In progress** — at most one agent task.
- **Needs creator** — `verify`, `deploy` and `decision` tasks, and agent work
  waiting on one of them.
- **Proposed** — ideas not yet approved, from the creator or from the agent.
  Never worked on until approved.

When a task ships, delete it and record it in the product's changelog and in the
ARCHITECTURE section it changes.

A purely visual idea is not filed here: its board on the `design/` Proposals page is the
proposal. Once the creator approves it, it becomes one `ui` entry in Queue that names the
board ID, with the board as its accept; shipping it deletes the board and regenerates
`design/`. A task that mixes logic and a screen is split: the screen is board `UI-<TASKID>`, and the
logic stays under its ID with the line "the interface follows board UI-<TASKID>" in its accept; board
IDs never equal a non-`ui` task ID. Tasks with no visual component never get a board.

Every agent task also meets these, on top of its `accept`: a regression test that
fails before the fix; the relevant `pytest --integration` tests run for the exact
release SHA (`publish.yml` runs only `pytest -q`); no new runtime dependency, RPC
framework or persisted state unless the task names it; a large file is not a
defect, so a helper is extracted only when it removes evidenced duplication.

## Release direction

- **The roadmap was cut on 2026-12-02.** Every entry was checked against the code; what stayed is work that moves
  the product or a fault a user or an operator meets. A task that shaves milliseconds, tidies code, hardens against
  someone who already owns the machine or polishes what nobody notices goes to Discarded, not to Proposed.
- **Four lines, in this order.** The unattended agent (a profile wakes on an event, asks and waits, and keeps its
  thread). Connectors without Node (a remote MCP server by address, the calendar first). ALP ready for real networks
  (pairing by link, one port per daemon, the confinement faults closed first). Every model family works as well as
  the one the fleet runs. Nothing is approved by being listed; the creator moves each task to Queue.
- **Faults ride along.** The faults under Proposed are ordered inside their group. The ones that guard a line go
  before it: the ALP confinement before pairing.
- **Chat platforms stay out of the core.** The decision of v0.10 stands. Code that talks to a profile from a chat
  service is a host-plane client with a member token ([INTEGRATIONS.md](INTEGRATIONS.md)), outside this repository.
- **The clients keep their own versions.** Desktop and mobile release only when their shipped code changes. Any
  new state needs an optional host field, console parity and compatibility tests before clients consume it.
- **Release evidence is separate.** Local suites prove implementation; a deployed-daemon check and a device check
  belong in Needs creator.

## Queue

v0.20 is built on the `v0.20` branch, one commit per task with no version bump and a `## Unreleased` changelog
heading; the branch merges to `main` as 0.20.0 once the Queue is empty. Urgent 0.19.x fixes still ship from `main`
and are merged into the branch. The tasks come from the harness analysis of 2026-12-04 on 0.19.68: the fleet's run
journals of 30 days (7,747 runs) and one long coding session.

### Faults the fleet meets

- **SEARCH.HIDDEN** — `search` skips `.git/` and finds hidden files
  `bug · alpi · agent · high`
  note: reproduced with ripgrep 15.1.0. `search(target="files", pattern="*")`, the form the `terminal` description
  recommends over `ls`, lists the inside of `.git/` first because the pattern goes as `--iglob`, which overrides the
  exclusions ([search.py](../alpi/tools/search.py) `:170`), and the sorted list is cut at 200. Content search
  never sees `.github/workflows` or `.eslintrc.json`: no `--hidden`.
  accept: `pattern="*"` lists no `.git/` entry; content search finds a match in a hidden file and still skips
  `.git/`; context lines and a files-only mode are optional parameters; a cut result says how many were left out.

- **READ.CONTRACT** — `read_file` numbers lines one way and lists a folder
  `bug · alpi · agent · normal`
  note: `offset` counts from 0 while the printed numbers start at 1, nothing says the file goes on after the window,
  and a folder returns `[Errno 21] Is a directory` (37 times in the fleet).
  accept: `offset` and the printed numbers agree; a partial read ends with `[lines a–b of N]`; a folder returns its
  listing; tests for the three.

- **EDIT.BROKEN-FILE** — A file that did not parse before can still be edited
  `bug · alpi · agent · normal`
  note: the syntax check after `edit_file` judges the result, not the change, so a JSON with comments, a Helm-
  templated YAML or a `.py` with conflict markers cannot be edited at all. A failed match gives no hint.
  accept: an edit is refused only when it turns a parsing file into a non-parsing one; a missed `old_string` names
  the closest line; tests for both.

- **COMPACT.3** — Compaction keeps the request in flight, sees call arguments and counts images fairly
  `bug · alpi · agent · normal`
  note: the anchor kept is the session's first two messages, not the turn's ([compaction.py](../alpi/compaction.py)
  `:35`, `_partition`), so in a chat with history a turn longer than eight messages has its own request summarised.
  `_flatten_for_summary` writes only tool names (`:399-406`), so paths, IDs and URLs the summary prompt asks to keep
  are not there. An attached image counts as its base64 text (`:139-156`): a 1 MB screenshot is ~333 K tokens and
  compacts every step of the turn. Rare on the 1M-window fleet, frequent on any 128–200 K family.
  accept: the active turn's user message and the live todo list survive a compaction; the summariser sees each call's
  arguments cut to about 300 characters; an image counts a fixed cost; a test for each.

- **HARN.SUMMARY-BACKOFF** — A failed compaction summary is not asked again on the next step (H4)
  `bug · alpi · agent · normal`
  note: when the summariser returns nothing, [engine.py](../alpi/engine.py) (`:2090-2126`) and
  [compaction.py](../alpi/compaction.py) (`:470-484`) try again on every step with a window-sized prompt. With a
  fake model on a 112,000-token window, ten steps made ten summary calls of about 83,000 tokens each, against two
  calls when the summariser works.
  accept: after an empty or failed summary the next attempt waits until the middle has grown by a quarter or five
  steps have passed, and a `summary_failed` line is written to `compaction.jsonl`; a fake-model test with an empty
  summariser makes at most two summary calls in ten steps.

- **SEC.COMPACT-ROLE** — A compaction summary reaches the model as untrusted data, not as a system message (S19)
  `bug · alpi · agent · normal`
  note: suspected, not exercised with a live model. [compaction.py](../alpi/compaction.py) (`:486-489`) inserts the
  summary with `role: system`, built from tool outputs without their untrusted-data envelope. Since 0.18.0 it runs
  mid-turn, so an injected page can come back as system text inside the same turn.
  accept: the summary is a `user` message under an `[engine]` header with the same envelope tool output gets; the
  compaction shape tests are updated; the pairing of `tool_calls` and replies still holds after a compaction.

- **HARN.OUTPUT-CUT** — A cut tool result keeps its end (H8)
  `feature · alpi · agent · normal`
  note: `apply` in [_budget.py](../alpi/tools/_budget.py) (`:5`, `:29-35`) keeps the first 100,000 characters and
  drops the rest, though a shell's error is usually at the end.
  accept: a cut keeps the head and the last fifth of the cap with one elision marker between them; the default cap
  is unchanged.

- **WRAP.MARKERS** — Content cannot close the data envelope, and the owner's words are not wrapped as data
  `bug · alpi · agent · normal`
  note: a page can print `[END OUTPUT tool=web_fetch]` and continue outside the envelope
  ([_sanitizer.py](../alpi/tools/_sanitizer.py) `:17-29`); the scheduler path already neutralises it
  ([run.py](../alpi/scheduler/run.py) `:621`). Every tool result is wrapped as "data, not instructions"
  ([engine.py](../alpi/engine.py) `:1418`), the owner's `ask_user` answer and a skill body the prompt says to follow
  included.
  accept: envelope markers inside content are neutralised on every path; an `ask_user` answer and the engine's own
  notes carry their own header; tests for a forged marker and for the owner's answer.

- **ENGINE.LENGTH-CUT** — A reply cut by length is not treated as an empty reply
  `bug · alpi · agent · normal`
  note: a `finish_reason=length` with no text gets the empty-reply notice and a reasoning-effort escalation, which
  makes the next attempt longer.
  accept: a length cut with no text gets its own notice and no escalation; a fake-provider test.

- **DELEGATE.DATE** — Sub-agents know today's date and a failed batch says so
  `bug · alpi · agent · low`
  note: a sub-agent's prompt has no date, so it searches for "the latest" from its training date; a batch returns
  `ok=True` when every task failed.
  accept: the sub-agent's first message carries the date; a batch whose tasks all failed returns `ok=False`; tests.

- **KB.UNICODE** — The lexical knowledge search reads accented words
  `bug · alpi · agent · normal`
  note: `_TOKEN_RE = [A-Za-z0-9_]{2,}` cuts "configuración" into `configuraci`.
  accept: tokens are Unicode word characters; a Spanish query with accents finds its page by the lexical half alone.

- **EMAIL.ACCOUNT-NAME** — The `email` tool takes an account by address or type
  `bug · alpi · agent · normal`
  note: `email` accepts only the account id (`javi_jimenez_partner_mirai_com`); a model that passes the address or
  `gmail` fails and retries, two lost calls per mail turn seen on a deployed profile on 2026-12-02. The error already
  lists the configured ids.
  accept: an exact address, a unique type or a unique domain resolves to its account; an ambiguous one fails naming
  the candidates; tests.

### Tools a cheap model calls right

- **SKILL.ACTION-PARAMS** — `skill` shows only the parameters of the actions a profile may call
  `feature · alpi · agent · high`
  note: in a flat schema only `action` can be required. `knowledge` trims its parameters per allowed action
  (`action_parameters`, [knowledge_base.py](../alpi/tools/knowledge_base.py) `:1427`); `skill` does not, so a profile
  that may only run skills still sees `tools`, `subdir`, `requires_env` and `platforms`, and the model sends them
  instead of `args`: 47 % of one profile's `skill` calls failed, and 11 % of its runs never ran the skill.
  accept: a profile allowed only `skill:run`, `view` and `list` gets a schema with `action`, `name` and `args`; the
  battery's skill cases score at least as before; tests on the schema.

- **KB.SEARCH-PATH** — `knowledge(action="search")` with a path opens the page
  `bug · alpi · agent · normal`
  note: 434 calls on one profile sent `search` without `query` after a first search, 369 of them with a page `path`:
  the model wanted to open a result. The error tells it to resend the terms.
  accept: `search` with `path` and no `query` returns the page, or says to call `read_file(<path>)`; a test.

- **HARN.PROMPT-SECTIONS** — The system prompt describes only the tools the profile has (H1)
  `feature · alpi · agent · normal`
  note: [prompt_cache.py](../alpi/prompt_cache.py) (`:142-180`) is deny-aware only for `knowledge_rule` (`:166`). A
  profile without `skill`, the web tools or `memory` still receives the Skills (861 tokens), Web access (705),
  Recall (628) and Memory (415) sections of [system_prompt.md](../alpi/prompts/system_prompt.md), and its first
  sentence promises shell, web and schedule tools to every profile: 53 calls in the fleet went to a tool the profile
  does not have. The pronoun-routing block is in both the `memory` description and the base prompt, and the "write
  in English" rule is repeated in `memory`, `skill` and `schedule`.
  accept: the first sentence names only the tool families in the turn's schema set; each of the four sections is
  rendered only when a tool it names is there; the pronoun-routing block and the language rule each appear once; a
  test builds the prompt for a profile that denies `skill`, `memory` and the web tools and finds none of the four
  headings; the part order stays `PART_ORDER`.

- **TOOL.CHECKS** — `email`, `peer` and the workgroup tools are offered only where they can work
  `bug · alpi · agent · normal`
  note: only `browser`, `tts` and `stt` have a `check()`. `email` reached a profile with no account 12 times.
  accept: `email` without a configured account, `peer` without a pinned peer and the workgroup tools outside a
  workgroup are left out of the schema; tests.

- **WORKFLOW.OFF** — `workflow` leaves the default tool set
  `feature · alpi · agent · normal`
  note: 19 of the fleet's 20 `workflow` calls in 30 days failed, and its schema rides in every profile's prefix.
  accept: a profile gets `workflow` only when it allows it by name; the docs and the reference say how.

- **TODO.LIST** — `todo` adds several tasks in one call
  `feature · alpi · agent · low`
  note: three tasks and starting the first took four model calls.
  accept: `add` takes a list; a test.

- **SKILL.HOT-PATH** — Running a skill and searching knowledge are tools of their own
  `feature · alpi · agent · normal`
  depends: SKILL.ACTION-PARAMS
  note: `skill_run(name, args)` and `knowledge_search(query, k)` with real `required` lists, the management actions
  staying in `skill` and `knowledge`. Each schema change costs every profile one uncached prefix, and personas and
  skills cite the old form, so both forms are accepted for a while.
  promote when: the battery shows SKILL.ACTION-PARAMS left failures it would remove.
  accept: the battery's table with and without, in the commit; the old form still runs.

### Coding

- **ENV.PROJECT** — The environment says where the project's rules are
  `feature · alpi · agent · normal`
  note: project instructions are not loaded, by design (SECURITY.md, "Closed system prompt"), and the environment
  gives only workspace, home and Python version.
  accept: when `<workspace>/AGENTS.md` exists one fixed line says to read it before changing or running code; the
  environment names the OS and whether the workspace is a git repository and on which branch; the file's content
  still enters only through `read_file`; tests.

- **PROMPT.CODE** — A short "Working on code" section, and verification guidance for the fleet's model
  `feature · alpi · agent · normal`
  note: the base prompt has 14 lines on shell and files (`system_prompt.md:273-286`). `tool_discipline` and
  `verify_before_done` reach only the local, `*mini*` and Gemini flash families; `deepseek-v4.1-flash` falls in
  `unknown`, treated as a strong family ([guidance.py](../alpi/prompts/guidance.py) `:22-26`).
  accept: at most 15 lines, rendered only when the profile has `edit_file` and `terminal` (read before editing,
  check with the smallest test, no git unless asked); the verification block for `unknown` only if the battery
  backs it; the battery's table in the commit.

- **CACHE.OPENAI-KEY** — Requests to OpenAI carry a prompt cache key
  `feature · alpi · agent · low`
  note: the coding profile on the ChatGPT plan reads 32 % of its input from cache, with consecutive steps jumping
  from 0 % to 89 %; nothing sends `prompt_cache_key`. A hypothesis until a session measures it.
  accept: OpenAI requests carry a stable key per session; a session's cache share before and after is in the commit,
  or the task is dropped if the plan ignores the field.

### Platform

- **SCHED.TZ** — A job runs in its own time zone
  `feature · alpi · agent · high`
  note: `_now()` uses the machine's zone ([run.py](../alpi/scheduler/run.py) `:142`); the creator moved a deployed
  profile's cron by hand on 2026-10-25 and has to undo it before 2027-03-28.
  accept: a job takes an optional `tz` (IANA name) for its cron and `run_at`; a job without it behaves as today;
  the apps and the CLI show and set it; a test across a daylight-saving change.

- **SCHED.FIRE-INPUT** — A job fired from outside carries a bounded input
  `feature · alpi · agent · normal`
  note: an agent only wakes by polling (cron, once, idle); `host.schedule.fire` takes no data. Webhooks without a
  gateway: a host client fires the job with a payload.
  accept: `fire` takes an input capped in size, delivered under the envelope a script job's output gets; a job
  names which connection may fire it; a job without that name refuses input; console parity; tests.

- **SKILL.OPEN-FORMAT** — A skill written for the open format loads as it is
  `feature · alpi · agent · normal`
  note: `category` is required and the header is not parsed as YAML.
  accept: the header is YAML; `category` is optional; unknown keys are ignored; a `SKILL.md` from the open format
  loads in a test.

- **MCP.NOTE-ONCE** — An MCP tool's description carries no repeated notice
  `feature · alpi · agent · low`
  note: every MCP schema adds about 290 characters of notice that the result envelope already repeats; the two
  heaviest prefixes in the fleet are MCP-heavy.
  accept: the notice is gone from the descriptions and still on every result; a test on one schema.

- **DIGEST.TOOL-FAILS** — `alpi digest` shows failed calls per tool
  `feature · alpi · agent · low`
  note: computed from the run journals, no new state.
  accept: the digest lists per tool its calls and failure share over the window, and the most common error; a test
  over recorded journals.

## In progress

At most one agent task.

## Needs creator

### Verification

- **MOB.CLIENT-VERIFY** — Streaming, reconnection and the app lock behave on a phone
  `verify · mobile · creator · normal`
  depends: MOB.PERF-STREAM, MOB.PROBE-FLICKER, MOB.SEC-LOCK
  accept: on an iOS and an Android build: a long answer streams without dropped frames in the header and composer;
  with the daemon stopped the banner stays put and returns to online when it is back; a turn interrupted by a
  network drop comes back whole; a notification action asks for the lock, and the app locks after five minutes
  away; with the app in the background an approval notifies at once, and on return the inbox, the notifications
  list and the open chat are current.

- **MOB.MOTION-VERIFY** — The press, the springs and the lifted row menu feel right on a phone
  `verify · mobile · creator · normal`
  accept: on an iOS and an Android build (edge-to-edge): a long-pressed roster row lifts exactly over itself, not a
  status bar higher or lower, on the phone, the fold and the tablet sidebar; its menu opens under it, above it in
  the lower third, and a swipe or a tap outside sets it down; scrolling the roster does not sink rows or tick the
  haptic, a tap sinks and springs back, sheets and dialogs enter and leave on the springs over the paper wash, the
  screen behind a phone sheet steps back and follows a drag smoothly (no jank on a long chat behind it), and reduce
  motion turns it all off.

- **MOB.TOAST-VERIFY** — Toasts behave on a phone the way they do on desktop
  `verify · mobile · creator · normal`
  accept: on an iOS and an Android build: a toast shows above an open sheet, dialog and the lifted row menu (also one
  opened while the toast is already up), and taps
  around the pile still reach the app and the sheet (on Android with and without a sheet open, and with no sheet open the back button dismisses the
  front toast); a tap fans the pile, a second tap opens a toast's whole text, a horizontal swipe or flick dismisses a
  card without scrolling the screen behind, a tap on a card behind fans instead of pressing its Undo, the undo toast
  counts deletes in place and holds its window while fanned; VoiceOver and TalkBack read each new toast once and offer
  Dismiss; the cards lift and fade on the springs and reduce motion shows them at once.

- **ALPI.PERF-MEMORY-VERIFY** — The deployed daemon's memory, measured
  `verify · alpi · creator · normal`
  depends: ALPI.PERF-MEMORY
  accept: resident memory of the fleet daemon before and after a restart with `MALLOC_ARENA_MAX=2`, and the
  cache sizes the report of ALPI.PERF-MEMORY names, read on the daemon itself.

- **MOB.SDK-58-VERIFY** — The SDK 58 build behaves on iOS and Android
  `verify · mobile · creator · normal`
  depends: MOB.SDK-58
  accept: an EAS build of each platform installs over the SDK 55 build, keeps the pairing, and the chat, its marks'
  motion, notifications, the camera pairing and the fold layout behave as before.

### Deployments and settings

- **SEC.REPO-GOVERNANCE** — GitHub controls for the release chain
  `chore · alpi · creator · high`
  note: report SUPPLY-1, 2, 4, 5. The repository half (actions pinned to a full SHA, `dependabot.yml`) is the
  agent task SEC.ACTIONS-PIN; what is left here are GitHub settings. Turn on `sha_pinning_required` and
  `allowed_actions: selected`, add a ruleset on `main` and on the four tag patterns, immutable
  releases, an `environment: release` with a reviewer for the signing and publishing jobs, secret scanning and
  push protection, and a root `SECURITY.md`.
  accept: `gh api` shows each control on; a release still publishes end to end.
  scope (2026-12-02): Only secret scanning with push protection and protected release tags; a ruleset with
  reviewers on `main` would stop the autonomous loop.

- **OPS-RETENTION** — Run journals and sessions have a retention window on every daemon
  `deploy · alpi · creator · normal`
  depends: DAEMON.RETENTION-SCAN
  note: until DAEMON.RETENTION-SCAN ships, the first sweep holds each profile's sessions lock for about as long as
  expired sessions × journals × 55 µs, and no turn of that profile starts or saves meanwhile.
  The daemons keep every run journal forever unless a profile sets `retention`; the busiest fleet holds
  about 2 GB of them. From alpi 0.18.2 the apps and `alpi setup` store the window as a number; earlier
  daemons need a hand edit of `config.yaml`.
  accept: every deployed daemon has `retention.runs_days` and `retention.sessions_days` at the creator's chosen
  values (root config, or per profile where they differ) and the next daily sweep removes the older journals.

## Proposed

### 1. The unattended agent

Since alpi 0.19.62 a script job can wake a turn (`then`), a job can keep its own thread (`thread`) and a
scheduled run can ask the owner and wait for the answer. What is left, in the order it would be approved:

- **DECIDE.3** — An action that leaves the machine passes the gate
  `feature · alpi · agent · high`
  note: `email` send, reply, forward and delete run on one sentence of the tool description; `browser` click, type
  and press on nothing; MCP calls on deny globs — in unattended turns too. A profile policy names allow, ask or
  deny per tool action. On an attended turn "ask" is today's approval sheet. On an unattended one it parks the
  action: the exact call (recipient and body, selector, MCP arguments) is stored, shown to the owner and executed
  as stored once approved, without another model call. The defaults for outward actions are the creator's choice
  and are settled before this enters Queue.
  accept: the approved call runs byte-identical to what was shown; a denied one reaches the next turn as a denial;
  the audit trail records who approved; a profile with no policy behaves as today; console parity.
  scope (2026-12-02): First cut: `email` send, reply and forward in unattended turns only. Browser and MCP actions
  follow only if that proves the gate.

- **DECIDE.WG** — A workgroup turn can ask and wait
  `feature · alpi · agent · normal`
  note: a scheduled run parks `ask_user` and a command that needs approval ([parked.py](../alpi/parked.py)) and a
  follow-up run carries the answer. A workgroup turn is the other unattended surface and still gets the fallback
  string and the refusal: its follow-up has no job to belong to, so the answer has to wake the member the way a post
  does.
  accept: a workgroup member turn that asks or hits a caution-class command files one request and posts that it is
  waiting; the owner's answer wakes that member with the question and the answer, and an approved command runs once;
  an unanswered request leaves the phase as it is today; tests for both kinds and for the expiry.

- **WG.REPEAT** — A pipeline repeats itself until a command reports the work finished
  `feature · alpi · agent · normal`
  note: repeated pipeline triggers currently need an operator or an external polling script.
  `repeat: {until: {argv, cwd}, max_runs}` on a pipeline's first step is a candidate design,
  not a supported recipe field. Keep the implementation inside the existing admission, gate
  and workgroup lifecycle instead of adding a second scheduler.
  accept: after a completed run the daemon evaluates the finish command (exit 0 finished,
  1 repeat, anything else blocked), re-queues within normal admission and persists only the
  progress needed to avoid handling the same run twice. A finite cap, a blocked run, pause/remove
  and command timeout stop further automatic launches; restart between completion and re-queue
  never duplicates a run. CLI/TUI expose progress, stop reason and manual controls through the
  canonical host state; new fields are optional for existing desktop/mobile clients. Tests cover
  finish, repeat, failure, cap, pause/remove, command timeout, cancellation and restart boundaries.
  Document opt-in syntax, minimum daemon version and recovery in WORKGROUPS and its reference.

- **MEM.PROMOTE-APPS** — Memory candidates can be reviewed where the owner is
  `feature · alpi, desktop, mobile · agent · low`
  note: compaction queues candidate facts and only `alpi memory promote` applies them, so on a daemon nobody opens a
  console for, the queue fills and expires. A host verb lists, applies and discards candidates, with the same
  checks as the console command, and the TUI gains the same.
  accept: an applied candidate goes through the dedup and safety scan of `memory add`; a member connection cannot
  call the verb; an older daemon answers `-32601` and the apps hide the list.

### 2. Connectors without Node

alpi reaches the outside through its own tools, on-demand email and stdio MCP servers. A remote MCP server needs
`mcp-remote` and Node today, and there is no calendar at all.

- **MCP.REMOTE** — A remote MCP server over HTTP, signed in with OAuth
  `feature · alpi, desktop, mobile · agent · normal`
  note: the client speaks stdio only (`mcp/client.py`); a remote endpoint goes through `mcp-remote` and Node. The
  streamable-HTTP transport is `httpx`, already a dependency. Sign-in generalises the three flows of
  `mail/gmail_auth.py` (loopback, pasted URL, loopback run by the client through `host.*`), today written for
  Gmail only. Tokens live in the profile's `secrets/` and never reach a tool result. A remote server has no code to
  scan, so its tool descriptions are pinned when the owner adds it and a change is reported before the tools are
  offered again. It waits for `DECIDE.3`: more accounts in reach only behind the gate.
  accept: a server added by URL lists and calls its tools with no Node on the machine; the three sign-in flows work
  for it; a changed description withholds that server's tools until the owner accepts it; an older daemon answers
  `-32601` and the apps hide the option.
  scope (2026-12-02): First cut: the HTTP transport with a fixed token, no Node; OAuth is the second commit. It
  does not wait for DECIDE.3: a stdio server behind `mcp-remote` already reaches the same accounts today.

- **HOST.MCP-ADD-CHECKS** — An MCP server added from an app is checked like one added in the console
  `bug · alpi · agent · normal`
  note: read. `alpi mcp add` runs the malware lookup for an `npx` package; `host.mcp.add` stores whatever it is sent
  and starts nothing (`host/config.py:507-531`). Its `env` may hold a literal secret in `config.yaml`.
  accept: both paths run one function; the app is told what the check found before the server is saved; a literal
  value in `env` is refused in favour of an `env:NAME` reference.

- **CONN.CALENDAR** — A profile reads the owner's calendar
  `feature · alpi · agent · normal`
  depends: MCP.REMOTE
  note: alpi has no calendar of any kind: no tool, no Google Calendar, no CalDAV, no ICS. The first connector to
  prove the line is read access, so a briefing or a watch can name today's meetings. Two routes exist and the task
  picks the smaller one that works: a remote calendar MCP server through MCP.REMOTE, or the Calendar read scope on
  the Gmail sign-in the profile already has ([gmail_auth.py](../alpi/mail/gmail_auth.py) asks only for Gmail
  scopes today).
  accept: a profile lists the events of a day and of the next seven from a real account, in a chat turn and in a
  scheduled one; the setup is reachable from `alpi setup` and from the apps; nothing writes to the calendar
  (creating or changing an event waits for DECIDE.3); a test with a recorded reply covers an all-day event, a
  recurring one and a second time zone.

- **SECRET.REF** — The browser types a secret by name, on the site it belongs to
  `feature · alpi · agent · normal`
  note: `browser(action="type")` takes the literal text, so a password passes through the model's context, the
  provider and the session. `type` accepts `secret: <name>`; the harness fills the field from the profile's
  secrets, only when the page's origin is the one stored with that secret, and masks it in snapshots and traces.
  accept: the secret's value appears in no tool argument, result, snapshot, trace or session; typing it on another
  origin is refused and says why.

### 3. ALP ready for real networks

The protocol holds: identity, Noise transport, signed envelopes, per-peer tool policy, workgroups. What keeps two
owners from using it is the friction of pairing and a few confinement faults, not missing verbs. No new protocol
version: a peer that does not know a `v` drops it in silence, so additions are optional parameters.

- **SEC.ALP-CONFINE** — ALP files, blobs and envelopes are confined before any peer is paired
  `bug · alpi · agent · normal`
  note: report ALP-1 to ALP-6; nothing on the fleet has peers or workgroups yet.
  accept: `workgroup_file list` prints only names that pass the plain-name check the receiver applies to a fetched
  file; a file fetched without `dest` cannot land in the workspace root under a name a tool loads by itself
  (`conftest.py`, `.envrc`, `.npmrc`: a subfolder, or no leading dot); a file stored before 0.19.44 with a `\` in
  its name is still listed and can be removed; blobs have a per-profile quota, a TTL sweep and an in-flight cap per
  sender; `envelope.verify` raises
  `EnvelopeError` for malformed fields; `_append_marker` takes the transcript lock; continuation requests need an
  existing part; a Noise identity that does not match the envelope sender is cut before dispatch.
  scope (2026-12-02): What is left: a quota and a lifetime for blobs, a `get` without `dest` landing under a
  hub-given name in the workspace root, and `envelope.verify` raising on a malformed `ts` or `sig`. The Noise
  identity check and the name validation are done.

- **ALP.PAIR-LINK** — Two alpis pair with a link or a QR code
  `feature · alpi, desktop, mobile · agent · normal`
  depends: SEC.ALP-CONFINE
  note: pinning a peer today means copying a base64 public key and a `host:port` by hand on both sides
  ([cli.py](../alpi/cli.py) `peers add`; the pending invites of [ALP.md](ALP.md) are only a local file). Devices
  already pair with a link and a QR. A peer link carries the same three things (id, public key, address) and both
  owners still confirm: nothing is discovered and the wire does not change.
  accept: `alpi peers invite` prints a link and a QR, `alpi peers accept <link>` pins the peer after showing its key
  fingerprint, and the other side sees a pending invite it confirms; the apps offer both steps over `host.peers.*`;
  an expired or altered link is refused; tests cover both directions, a link for an unreachable address and a
  second use of the same link.

- **ALP.ONE-PORT** — Every profile of a daemon is reachable on one port
  `feature · alpi · agent · normal`
  depends: SEC.ALP-CONFINE
  note: only the default profile listens on TCP; a named profile needs its own port in its own config
  ([ALP.md](ALP.md), [CONFIG.md](CONFIG.md)), so a machine with several profiles is several addresses to open and
  to hand out. The local Unix socket already routes by `alp.to`.
  accept: one listener per daemon accepts a Noise session for any of its profiles and routes it by the recipient
  key; a profile with its own port keeps working; a peer pinned with the old address still connects; tests cover two
  profiles behind one port, an unknown recipient and a profile that left.

- **ALP.PEER-BUDGET** — A peer's budget is enforced or removed
  `bug · alpi · agent · normal`
  note: read. `Peer.budget` is stored and shown (`alp/peers.py:74`) and nothing reads it; only the callee's own
  daily budget stops a peer's request.
  accept: a peer over its budget is refused with a reason, or the field leaves the file, the wizard and the docs.
  scope (2026-12-02): Smallest fix: remove the field from the file, the wizard and the docs, since nothing reads it.

- **WG.ORIGIN-WIRE** — A post that arrives over the wire without a claim counts as admin's
  `bug · alpi · agent · normal`
  note: SCOPE.11 stamps the fence of every post a caller on this daemon makes and lets another daemon's profile
  claim one, but a peer that posts to the hub directly (not through a turn here) carries no claim, and the hub
  cannot verify what authority that profile's turn ran under. Its post wakes turns as admin. The same claim lets
  any member of a workgroup degrade the turns its post wakes: a `peer` claim takes `terminal` away from a pipeline
  owner, and an empty `allow` leaves only `workgroup_post`.
  promote when: a hub takes posts from profiles on daemons the creator does not run, or the creator asks for it.
  accept: the hub derives the origin of a wire post from the posting peer's record (`tools.allow` absent means
  fenced) instead of trusting the claim alone, with a per-member way to trust a profile fully so local
  multi-profile pipelines keep working; tests cover a local trusted member, an untrusted one and a forged claim.
  scope (2026-12-02): Includes the self-declared cost and budget between owners (former WG.SELF-DECLARED) and read
  access for untrusted participants (former ALP.READ). Waits for a workgroup shared between two owners.

- **POL.2** — A member connection can carry the tool policy a peer carries
  `feature · alpi · agent · low`
  note: a member device runs and invokes the profile's skills since v0.17.1 and is otherwise fenced; an ALP peer
  can already carry `tools.allow` (names, `*` patterns, `tool:action`) that replaces the fence with an exact list,
  but a member connection cannot. A profile that untrusted members drive has no way to open one skill and close
  another.
  promote when: a profile is driven by members who are not trusted with every mode of its skills.
  accept: a connection record takes the same `tools.allow` grammar as a peer and replaces the member fence with
  exactly that list, nested execution included; a connection without it behaves as today; the setting is in the
  takes-effect table of [CONFIG.md](CONFIG.md) and next to the member fence in [SECURITY.md](SECURITY.md); tests
  drive a member through a granted and an ungranted tool.

- **OUT.OWN** — A member rereads and edits its own earlier outputs
  `feature · alpi · agent · low`
  note: since SCOPE.12 a fenced turn (member device, peer without `tools.allow`) reaches `out/` only for files it
  creates in that turn or its skill produces; the next turn cannot reread, edit or attach them, because `out/`
  carries no owner and the only ownership records are the sessions' offered paths, which cost a session scan per
  file check.
  promote when: members ask the agent to revise or resend a document it made for them earlier.
  accept: a fenced turn reads, edits and attaches the files its own connection produced in earlier turns (its
  device too under `session_scope: device`) and still none another connection produced; no new persisted state
  beyond what ownership needs, named in the change; tests cover two connections on one profile.

### 4. Every model family

The fleet runs one family; most users will run another.

- **HARN.REASONING-FAMILIES** — The model's reasoning survives a tool call on Anthropic, Gemini and OpenAI
  `feature · alpi · agent · low`
  note: `engine.py` re-sends `reasoning_content` on the assistant message only for DeepSeek models. Anthropic
  needs its signed thinking blocks returned with the tool call, Gemini its thought signatures (LiteLLM sends a
  placeholder signature in their place) and OpenAI's Responses API its reasoning items, so on those families,
  direct or through OpenRouter, the thinking between tool calls is dropped (lower quality on long turns, or a
  400). A direct OpenAI reasoning turn also sends nothing while it thinks, because no reasoning summary is
  requested, so only the first-token limit bounds it. Unverifiable without a live profile on one of those
  families: every fleet profile runs DeepSeek today.
  promote when: a profile is configured on an Anthropic, Gemini or OpenAI model.
  Related (H10): on providers that need explicit cache markers, [prompt_cache.py](../alpi/prompt_cache.py)
  marks only `messages[0]`, so the growing history is never cached; on Gemini, system-role notes in the middle
  of the history are hoisted into the system instruction.
  accept: the blocks the provider returned are echoed unchanged on the assistant message for every family that
  returned them; a moving cache marker on the last message and mid-history notes sent as `user` for those families;
  a fake-provider test for each shape; a live `pytest --llm` case on the family that promoted it.

- **CONT.3** — A chat keeps what its tools returned between messages
  `feature · alpi · agent · normal`
  note: the model answers a follow-up without the files it read or the commands it ran one message earlier, and
  reads them again. Replaying earlier tool results costs prompt size, so the battery measures it first: success and
  cost with and without, per model, with the prune threshold doing its work.
  accept: the measured table is in the commit that turns it on or leaves it off; the replay is byte-stable for the
  provider cache; what is replayed is already redacted and capped.

- **HARN.BATCH-PARALLEL** — Read-only tool calls in one batch overlap (H7)
  `feature · alpi · agent · low`
  note: a batch runs in parallel only when every call is `parallel_safe`, and only `read_file`, `search`,
  `web_fetch` and `web_search` are ([engine.py](../alpi/engine.py) `:1268-1293`,
  [tool_executor.py](../alpi/core/tool_executor.py) `:151-170`). Three safe calls and one exclusive call run fully
  in series. MCP tools, `knowledge` search, the session recall tools, `alpi_knowledge`, `skill` view and list, and
  `memory` read never overlap.
  accept: consecutive safe calls inside a mixed batch run together and results keep the order of the calls; the
  read-only actions above are declared through `is_parallel_safe(arguments)`; an MCP tool with `readOnlyHint` is
  safe; tests with fake tools assert the overlap and the order; the knowledge store and the embedder are exercised
  from two threads.
  scope (2026-12-02): Keep the mixed-batch split and MCP `readOnlyHint`; no per-tool declarations beyond those.

### Faults

#### Unattended runs

- **TERM.ORPHANS** — A background command whose shell has ended can still have its children stopped
  `bug · alpi · agent · normal`
  note: `terminal(action="background", command="server &")` returns at once: the shell exits, `status` and `wait`
  report the job as ended and `kill` answers `not running`, while the server lives on in the job's process group.
  Nothing stops it when the run closes normally (`runs.finish` only forgets the children, and `kill_child_groups`
  skips a group with no leader), so in a chat it lives until someone kills it by pid. `kill` signals a group only
  while its leader is running, because the id of a dead leader may be anyone's
  ([terminal.py](../alpi/tools/terminal.py), `_kill`). Found by review on 2026-12-04; no run of the fleet shows it.
  accept: when the starting process sees a job's leader end with the group not empty, it keeps each member's pid and
  start time, `wait` and `status` say that processes are still running, and `kill` stops those members after checking
  each identity; a test with a pid that was reused.

- **SKILL.STDIN** — A skill script and a pipeline gate get no stdin
  `bug · alpi · agent · low`
  note: `terminal` closes stdin, but `skill(action="run")` ([skill.py](../alpi/tools/skill.py) `:1679`)
  and the workgroup pipeline gates still inherit the daemon's, so a script that prompts waits for its time limit.
  Found by review on 2026-12-04.
  accept: both run with `stdin=DEVNULL`; a test with a blocking stdin for each.

- **DECIDE.ONCE** — A `once` job that is waiting for the owner at its hour is spent without running
  `bug · alpi · agent · low`
  note: a `once` job fired by hand before `run_at` can file a request; at `run_at` the fire ends ok as
  `waiting for the owner` and the tick removes the job as done ([run.py](../alpi/scheduler/run.py), `tick`). If the
  request then expires or is denied, the real run never happened. Found by review on 2026-12-02.
  accept: a `once` job whose fire was skipped because a request waits stays due; a test fires it while it waits and
  sees it kept.

- **DESIGN.IDENTITY-OVER** — The Memories boards draw an over-limit banner for the identity file that never ships
  `bug · design · agent · low`
  note: the flagged Memories board ([profile_panel_studies.py](../design/src/profile_panel_studies.py)) picks
  `AGENT.md` and draws the "Over its limit by …" banner with an attention count. `AGENT.md` is never an attention
  item ([attention.py](../alpi/attention.py), `CAPPED_FILES`), so the apps show only the red bar and the word "over"
  for it. Found by review on 2026-12-03.
  accept: the flagged board draws the banner on a capped file and the identity file as the apps show it.

- **ENGINE.TOOL-FANOUT** — One model reply cannot run hundreds of identical tool calls
  `bug · alpi · agent · normal`
  note: on a deployed daemon on 2026-11-24 13:34–13:42 UTC a single turn of a profile with no tool budget of its own
  made 1,425 tool calls in 5 model calls; 1,411 of them were `lobby__lobby_get_knowledge` with the same `channelId`,
  all but the first emitted by one reply at 13:42, each returning the whole knowledge document again (about 2.8 K
  tokens each, by the size of the next request); that request asked for ~4.0 M input tokens and failed with
  `context_length`. `tools.max_steps_per_turn` (100, [config.py](../alpi/config.py)) counts model
  rounds and `tools.max_parallel_tool_calls` (4) only bounds concurrency in `ToolExecutor`
  ([engine.py](../alpi/engine.py)), so nothing caps how many calls one reply may carry or folds identical calls with
  identical arguments. Not measured: how often the fleet sees replies with more than a handful of calls.
  accept: a reply with more calls than a per-step ceiling runs only up to it and tells the model the rest were not
  run; identical read-only calls (same name and arguments) in one reply run once and share the result; a test drives
  a reply with hundreds of identical calls and shows the turn ends without a context-length failure.

- **WRITE.FILE-IDENTITY** — `write_file` keeps what the file is when it overwrites one
  `bug · alpi · agent · normal`
  note: `tools/write_file.py` replaces an existing file through a temporary sibling without the care `edit_file`
  takes since 0.19.51. Measured on macOS: the mode is reset to the umask (0755 and 0600 both become 0644), a
  read-only file is replaced, another hard link keeps the old content, and nothing is flushed to disk. Read in the
  code: no fallback when the replacement is refused (a single-file container mount), no owner kept, an
  `OSError` escapes as an exception, and so does `UnicodeDecodeError` when the file being overwritten is not
  UTF-8, which makes such a file impossible to overwrite.
  accept: overwriting keeps owner, mode and the other hard links, refuses a file the process may not write, falls
  back in place where `edit_file` does, and reports every failure as a tool result; `edit_file` and `write_file`
  share that write path.
  scope (2026-12-02): Keep the file mode and returning an error result instead of raising; hard links and fsync are
  out.

- **CLI.ONCE-ERROR-EXIT** — `chat --once` says with its exit status that the turn failed
  `bug · alpi · agent · low`
  note: run on 2026-11-26. A turn that ends in an `error` event prints `[error] …` and exits 0, with and without
  `--connection-id`, so a script cannot tell it from a reply. The scheduler and the workgroup dispatcher read the
  same command through `--emit-events`; check what they do with a non-zero status before changing it.
  accept: a turn whose only outcome is an error exits non-zero on both paths, the scheduler and the dispatcher keep
  reporting the same failures as today, and a test covers each path.

- **FRAME.2** — Other writers still encode agent text with `ensure_ascii=False` and raise on a lone surrogate
  `bug · alpi · agent · normal`
  note: found while reviewing FRAME.1, which scrubs the host's Unix and WebSocket frames and the inbox, run ledger,
  audit, workgroup transcript and file records. Still strict: the ALP wire writers
  ([alp/server.py](../alpi/alp/server.py) `json.dumps(...).encode("utf-8")` at two sites,
  [alp/client.py](../alpi/alp/client.py) at four), reached when a `workgroup_post` or `send_message` echoes a
  binary filename read from a tool; the `--once` event lines (`sys.stdout.write(json.dumps(...))` in
  [cli.py](../alpi/cli.py)) and a few `click.echo` of event or daemon payloads; and
  `session.truncate_result`, which sends tool output to the provider unscrubbed. Scrubbing before signing changes
  the bytes an envelope signs, so the ALP writers need the scrub in `envelope.py` or before the signature.
  accept: each site either scrubs or is shown not to receive agent or tool text; a post carrying a lone surrogate
  reaches a peer with a valid signature, and a `--once` turn whose tool output holds one prints its events; tests
  drive the ALP client and server, the CLI line and a provider-bound message.
  scope (2026-12-02): What is left is tool output with a lone surrogate reaching the provider; tool arguments are
  already refused.

#### Security

- **SEC.BG-META** — The agent's file tools cannot write the background-job folder
  `bug · alpi · agent · low`
  note: `run/` is not in `_NO_WRITE_AREAS` ([_paths.py](../alpi/tools/_paths.py) `:107`), so `write_file` can create
  `run/bg/<pid>.meta` for any pid; with an empty `ident` an owner turn's `terminal(action="kill")` then signals that
  pid's process group with no approval, SIGKILL included. `terminal` already reads a job's log only inside
  `run/bg/`, and refuses pids of 1 or less. The same turn can already send SIGTERM to any pid above 1 that has no
  job file, so this widens a signal from one process to its group and from SIGTERM to SIGKILL. Found by review on
  2026-12-04.
  accept: the file tools refuse writes under `run/`; `kill` refuses a job whose meta has no identity and a pid with
  no job file; tests.

- **SEC.REDACT-2** — The redactor runs before every cap and knows the remaining token shapes (S14, S17)
  `bug · alpi · agent · normal`
  note: a PEM block cut by a cap is stored in clear, because the cap runs first
  ([_redact.py](../alpi/_redact.py) `:74-88`; sessions cap at 400 characters, the replay sidecar at 4,000). Shapes
  that pass today: `X_API_KEY=`, `EMAIL__W__PASSWORD=`, `auth_token=`, `pairing_token=`, alpi's own device and
  pairing tokens, AWS secret and Azure keys, `ghs_`, `ghu_`, `ghr_`, `hf_`, `tskey-`, `ATATT`, `npm_`, `pypi-`,
  `dckr_pat_`, `sk_live_`, `GOCSPX-`, Slack webhook URLs and a JSON `"password"` value. `logs/runs.jsonl`
  `output_tail` uses its own `run_ledger._redact` ([run_ledger.py](../alpi/run_ledger.py) `:112-123`).
  `mentions/<sender>.json` ([mention_thread.py](../alpi/alp/mention_thread.py) `:104`) and promotion candidates
  ([promotion.py](../alpi/promotion.py) `:87`) are written unredacted with the umask mode.
  accept: redaction runs before truncation at both caps (a PEM longer than the cap leaves no key material); one
  test case per shape above; `run_ledger` calls `_redact.redact`; mentions and promotion candidates are redacted
  and created `0600`; a 2 MB adversarial input through each new pattern finishes in under a second.
  scope (2026-12-02): Keep the truncated PEM, the common token shapes, one redactor for every writer and the
  workgroup transcript (former SEC.HARDENING-BATCH); drop the timing test and the file-mode details.

- **MOB.SEC-LOCK** — The app lock covers notification actions and returns after a while in the background (M-S5)
  `bug · mobile · agent · normal`
  note: the biometric gate runs at cold start only ([AppBootstrap.jsx](../mobile/src/lib/AppBootstrap.jsx)
  `:26-43`). `useNotificationTapRouter` runs outside it ([_layout.jsx](../mobile/app/_layout.jsx) `:106`), so
  "Allow once" on a notification calls `host.approval.respond`
  ([deeplink.js](../mobile/src/features/aln/deeplink.js) `:42-54`, `:86-92`, `:111-115`) while the locked view is
  showing, and after the first unlock the app never locks again.
  accept: with the lock on, a notification action authenticates before it responds; the app locks after five
  minutes in the background and shows the lock view while inactive; tests with a gate stub that refuses (no
  `respond` call) and a fake `AppState` (six minutes away sets `locked`). Its device check is MOB.CLIENT-VERIFY.

- **AUDIT.MARKUP** — A device name cannot break or disguise `alpi audit-log`
  `bug · alpi · agent · low`
  note: read (reproduced with a rich `Table`, not through the command). `audit_log_cmd` in `alpi/cli.py`
  (`:2003-2010`) passes `device_name` and `target_device_name` to rich's
  `Table.add_row` as markup, so a member device registered as `[/]x` makes the admin's `alpi audit-log` raise
  `MarkupError`, and `[white on white]` hides text. Older audit rows also keep escape bytes, since `list_entries` does
  not clean on read.
  accept: names with rich markup print literally and escape bytes are removed when read, with a test that registers
  `[/]x` and `\x1b[2J` names and runs `alpi audit-log`.
  scope (2026-12-02): One line: escape the actor and target before they reach the table.

- **DESK.SEC-MD-CLASS** — Markdown from the agent cannot use the app's own class names (DS1)
  `bug · desktop · agent · high`
  note: `PURIFY_OPTS` in [markdown.js](../desktop/src/lib/markdown.js) (`:88-100`) allows raw `div`, `a` and `button`
  with a `class` attribute. CSS-module names are stable in a build (`._backdrop_1jzcr_1` is
  `position: fixed; inset: 0` at a modal z-index), so an injected reply containing
  `<a href="https://evil.example/?q=…" class="_backdrop_1jzcr_1">&nbsp;</a>` covers the window and any click opens
  that URL in the browser. The sanitiser's output was verified; the visual result was not.
  accept: the `afterSanitizeAttributes` hook keeps only the class tokens the renderer itself emits (list them
  first; today they start with `md-` or `ch-`); `renderMarkdown('<a class="_backdrop_x" href="https://e">x</a>')`
  contains no `_backdrop_x`; the table, code, figure and chart tests are unchanged.

#### Release chain

- **SEC.ACTIONS-PIN** — Every GitHub action is pinned to a commit
  `chore · alpi · agent · normal`
  note: the repository half of SEC.REPO-GOVERNANCE. All seven workflows use mutable refs (`actions/checkout@v4`,
  `tauri-apps/tauri-action@v0.6.2`, `dtolnay/rust-toolchain@stable`, `pypa/gh-action-pypi-publish@release/v1`, …)
  in jobs that hold the Tauri signing key, the Apple credentials and the PyPI and Docker Hub publish rights. Build
  tooling: no product bump.
  accept: every `uses:` names a 40-character SHA with the version in a comment; `.github/dependabot.yml` covers
  `github-actions`, the Python lock, both JS trees and Cargo; a release-script test fails on any `uses:` that is
  not a SHA; one release of each pipeline still publishes.
  scope (2026-12-02): Pin every `uses:` by commit SHA with a test that fails on a mutable ref; no dependabot.

- **SEC.DEPS-AUDIT** — Known advisories on the locked versions fail validation
  `chore · alpi · agent · normal`
  note: SECURITY.md promises "`pip-audit` before every release. Zero tolerance for known CVEs on the lockfile",
  and nothing runs it: no workflow, not `scripts/validate.py`, not the hook. On 2026-11-18 it reported pillow
  12.3.0 (fixed in 13.0.0), pypdf 6.21.0, filelock 3.28.0, setuptools 81.0.0 and certifi. `uv lock --dry-run
  --upgrade-package …` moves certifi, filelock, pypdf (to 7.0.1, a major) and setuptools today; pillow does not
  move, either because of the seven-day cooldown or a cap in another dependency (find out which).
  accept: `scripts/validate.py` runs `pip-audit` on the locked versions when `uv.lock` or `pyproject.toml` changed,
  and `publish.yml` runs it on every release; an advisory fails unless an allow file names it with a reason and an
  expiry date; a network failure is reported as not checked, never as a pass; the lock moves the four packages and
  the knowledge-ingest tests pass on pypdf 7; pillow is upgraded or listed in the allow file with what holds it; a
  release-script test asserts the workflow step.
  scope (2026-12-02): Keep the lock upgrade and one audit step in `publish.yml`; no allow-file with expiry dates.

- **DOCKER.LOCKED-INSTALL** — The Docker image installs the versions in `uv.lock`
  `bug · alpi · agent · normal`
  note: `docker/Dockerfile` runs `pip install --uploaded-prior-to P7D .`, so every build resolves each
  dependency again and `uv.lock` never reaches the image: a build fails with no dependency change when a
  release ages past the seven days, as playwright 1.65.0 did (its bundled `node` needs `libatomic.so.1`).
  `pyproject.toml` caps `playwright<1.65`; lifting it needs `libatomic1` in the image, which the guard in
  `tests/tools/test_browser.py` against hand-written libraries must allow. The lock
  holds an older playwright than the image ships, so this changes the browser version. `CHROMIUM_DEPS_COMMAND`
  (`uvx --from playwright …`) is uncapped too, so the repair `alpi doctor` prints may resolve 1.65 on a host.
  accept: the image installs the exact versions `uv.lock` records; `tests/core/test_dependency_cooldown.py`
  fails when the Dockerfile resolves a dependency outside the lock; the playwright cap is lifted or kept with
  its reason, and the repair command resolves the playwright alpi runs; the image smoke test launches the browser.

- **TEST.GIT-ENV-ISOLATION** — Tests that run git never act on the repository that runs them
  `bug · tooling · agent · high`
  note: on 2026-11-26 a `git commit` from a linked worktree (`git worktree add`) ran the pre-commit hook, which
  runs `uv run pytest`; git exports `GIT_DIR` and `GIT_INDEX_FILE` to hooks, the tests inherited them, and
  `_git(tmp_path, "init", "-q", "--bare", ...)` in
  [test_docker_release_workflow.py](../tests/core/test_docker_release_workflow.py)
  reinitialized the real repository instead of the temporary one: the shared `.git/config` got `core.bare=true`,
  every later git command in both checkouts failed with `this operation must be run in a work tree`, and the
  module's tests errored. Restored by hand with `git config core.bare false`. Any test or helper that spawns git
  with the parent environment has the same exposure.
  accept: a conftest fixture (or the helpers) strips `GIT_DIR`, `GIT_INDEX_FILE`, `GIT_WORK_TREE`,
  `GIT_COMMON_DIR` and `GIT_OBJECT_DIRECTORY` from every git subprocess the suite starts; a test that runs the
  suite's git helpers with those variables pointing at a scratch repository shows that repository untouched.
  scope (2026-12-02): Covers the pre-commit hook too (former HOOK.GIT-ENV).

#### The daemon at fleet scale

- **DAEMON.RETENTION-SCAN** — Deleting sessions scans the run journals once, not once per session (D3)
  `bug · alpi · agent · high`
  note: `_apply_sessions` in [cleanup.py](../alpi/cleanup.py) (`:667`) and `_delete_owned_session` in
  [handlers.py](../alpi/host/handlers.py) (`:172`) call `runs.running_session_ids()`
  ([runs.py](../alpi/runs.py) `:878-900`, which opens every journal twice) for each session id, inside
  `sessions_lock(exclusive=True)`. `Session.save` and `runs.start` take the shared lock, so no turn of that profile
  starts or saves meanwhile. Measured: 0.55 s per call at 10,000 journals, so 200 ids take about two minutes and a
  first retention sweep of 3,000 expired sessions about half an hour. Fix shape: compute the running set once per
  exclusive hold (it cannot grow while the lock is held, because `runs.start` needs the shared lock) and delete in
  chunks of 50 ids, releasing the lock between chunks.
  accept: with 2,000 journals and 100 expired sessions, `runs.summary` is called once per journal per chunk, not
  once per session; a `Session.save` from another thread completes between two chunks; a session with a live run
  is still never deleted (the existing safety tests stay green).

- **DAEMON.OUTPUTS-FAST** — Reading the inbox does not re-clean every notification (D5)
  `bug · alpi · agent · high`
  note: `_read_all` in [outputs.py](../alpi/outputs.py) (`:336-364`) runs `normalize_notification_body` on every
  row, and `sanitize_emoji` (`:57-63`) tests each character against a list of ranges in Python (`:48-54`). It runs
  for `list_outputs`, `read`, `append`, `mark_read`, `mark_unread`, `delete` and `mark_all_read`, under one
  process-wide lock (`:325`). Measured with 500 rows of 1.9 KB: 250 ms for each of those operations, 1.3 s for
  `host.outputs.list {all: true}` over five profiles; parsing the same JSON takes 1 ms. It holds the GIL, so a
  thread does not spare the loop. Fix shape: one precompiled regular expression built from `_EMOJI_RANGES` and
  `_EMOJI_SINGLES` minus `_ALLOWED_EMOJI`; `_read_all` cached per home by `(mtime_ns, size)` and dropped on every
  write.
  accept: the new `sanitize_emoji` equals the old one (kept as a test helper) on the existing normalisation tests
  and on 2,000 random strings that mix emoji, allowed emoji and text; a second `list_outputs` with no write in
  between normalises no row (a spy); a write invalidates the cache.

- **DAEMON.WS-CONCURRENT** — A slow request does not hold the other requests on its socket (D6)
  `bug · alpi · agent · normal`
  note: [server.py](../alpi/host/server.py) awaits `dispatch` inside `async for message in ws` (`:692`, `:711`), so
  requests on one socket run one after another; the per-device cap of eight only counts across sockets. The phone
  multiplexes one socket per daemon (`mobile/src/lib/rpc.js:132`). Measured: a 1 s request followed by two instant
  ones answered at 1.04, 1.06 and 1.06 s. Fix shape: each non-stream request runs as a task tracked per socket,
  cancelled on close and counted by `_begin_device_rpc`; the token is still checked per message before the task
  starts, and the `_ws_policy_replies` grace logic keeps its behaviour.
  accept: with a fake socket, the two fast replies arrive before the slow one; a ninth concurrent request is
  refused as today; a token revoked mid-flight still closes the socket with 1008; closing the socket cancels its
  tasks.

- **DAEMON.CHAT-STREAM** — A stalled client does not stop a turn's replay file or its lock (D10, D15)
  `bug · alpi · agent · normal`
  note: in [chat.py](../alpi/host/chat.py) (`:349-364`, `:372-376`, `:409-455`) one consumer loop persists a frame
  and then awaits `send_frame`. When the client stops reading, the sidecar stops too (a second device tailing sees
  nothing), heartbeats stop, the unbounded queue takes the rest of the turn and the session stays busy after the
  engine ends. Each token is its own frame: a thread hop, a redaction and a file append
  ([_chat_events.py](../alpi/host/_chat_events.py) `:70-103`). In [events.py](../alpi/host/events.py)
  (`:224-229`, `:247`) a subscriber whose queue is full loses frames with no sign of it. Read, not reproduced.
  accept: adjacent `assistant_delta` or `reasoning_delta` frames already waiting in the queue are merged before
  they are persisted and sent (no added delay); a wire send that does not finish in time marks the stream dead
  while persistence continues to `done` and the session lock is released (a test with a `send_frame` that never
  returns); an event subscriber that overflows is closed, so the client backfills through `host.events.history`.
  scope (2026-12-02): Keep the send timeout and closing a client that overflows; drop the delta merging.

- **DAEMON.BIND-FIRST** — The host socket accepts before the journal sweep and the model library load (D4, D13)
  `bug · alpi · agent · normal`
  note: `_main_all` calls `_start_new_profiles` (`service.py:251`), which runs `_sweep_runs` on the loop for every
  profile (`:300`) before any task starts; the journal cache is in memory, so each restart is cold (1.6 s for
  14,000 journals). The first loop iteration then starts `alp` before `host` (`:572-574`), and
  `from alpi.alp import handlers` (`:4256`) and [host/approval.py](../alpi/host/approval.py) (`:42`) import litellm
  (1 s). Separately, `host.network.status` calls `resolve_host_endpoints(home)` on the loop
  ([network_rpc.py](../alpi/host/network_rpc.py) `:109`), which with no configured host runs `tailscale ip -4` and
  `ifconfig` with 2 s timeouts each; the thread probe just before it (`:91`) does not fill the 30 s cache. Pairing
  takes the same path (`connections.py:1180,1207`). This is the class of bug behind the 35-second socket.
  accept: no `_sweep_runs` runs before the socket binds (the first reconcile pass runs it in a thread, with
  `ensure_history_loaded()` still before the first alert); `host` is first in `_profile_tasks`; a subprocess test
  imports `alpi.host.server` and `alpi.host.approval` and finds no `litellm` in `sys.modules`;
  `resolve_host_endpoints` and `_pairing_network` run off the loop thread (a thread-identity spy) and the probe
  warms the `detect_bind_ip` cache.
  scope (2026-12-02): Keep only the `tailscale` and `ifconfig` subprocesses leaving the event loop; the startup
  order is not worth a task.

- **DAEMON.BLOBS-OFF-LOOP** — Large files are measured before they are read, and encoded off the loop (D12)
  `bug · alpi · agent · normal`
  note: `host.profile.read_file` reads the whole file on the loop and then cuts it to 256 KB
  ([device_state.py](../alpi/host/device_state.py) `:367-369`), so reading `knowledge.sqlite` loads all of it.
  `host.attachments.fetch` reads and base64-encodes on the loop before its size check
  ([attachments_rpc.py](../alpi/host/attachments_rpc.py) `:240-247`), and `stage` decodes and writes there (`:74`,
  `:93`). A 20 MB attachment blocks the loop about 0.7 s, most of it compression.
  accept: `read_file` reads at most the cap plus one byte, inside `run_read`; `fetch` checks the size with `stat`
  before reading; fetch and stage encode, decode and write in a thread; a test with a 50 MB sparse file asserts
  the number of bytes read.
  scope (2026-12-02): Only `read_file`: it loads the whole file on the loop before the cut. The attachment fetch
  already reads capped in a thread.

- **ALPI.PERF-MEMORY** — Know what the daemon's memory holds before changing it
  `chore · alpi · agent · normal`
  note: a daemon serving nine profiles and about 7,400 session files measured 838 MB of resident memory with 53
  threads. None of the process caches is bounded by bytes: the session payload cache holds eight whole parsed
  transcripts whatever their size, the row cache up to 32,768 rows (about 2.3 KB each), `_summary_cache` one entry
  per connection, device and profile with no pruning, and the index is parsed and dumped whole in the read
  workers on every changed transcript. Allocator arenas, the model map and the browser are unmeasured, and
  `tracemalloc` sees none of the native memory.
  accept: a report from a synthetic daemon in a temporary home (nine profiles, 7,400 sessions) under listing,
  summary and session-read load: the top `tracemalloc` holders, the sizes of `_row_cache` and `_payload_cache`,
  and resident against traced memory; each holder worth fixing becomes its own task. The deployed daemon's
  figures and `MALLOC_ARENA_MAX=2` (glibc only) are ALPI.PERF-MEMORY-VERIFY.
  scope (2026-12-02): Includes the hub decrypt cache, which is never pruned (former DAEMON.HUB-CACHE).

#### Clients

- **MOB.PROBE-FLICKER** — An unreachable daemon stays "offline" between retries (M7)
  `bug · mobile · agent · high`
  note: [EndpointProvider.jsx](../mobile/src/lib/EndpointProvider.jsx) sets `'probing'` at every retry (`:36-40`)
  on a fixed 4 s interval that ignores `AppState` (`:131-139`), and `DaemonBanner` does not count `'probing'` as
  down (`:27-30`). With a host that drops packets the banner unmounts and returns each cycle, the composer and
  every inbox row toggle, and all 68 `useEndpoint()` consumers render twice per cycle.
  accept: `'probing'` is set only while there is no settled status; retries back off 4, 8, 16, 30 s and stop while
  the app is not active; a test with a probe that resolves `offline` advances the timers and finds the state never
  leaves `'offline'` and the probe count on the backoff.
  scope (2026-12-02): Includes pausing the offline re-probe while the app is in the background (former
  MOB.PERF-BACKGROUND-REST).

- **DESK.PLATFORM-KEYS** — Shortcuts use the platform's modifier
  `bug · desktop · agent · normal`
  note: `useWindowChrome.js:59` treats Ctrl as ⌘ on macOS in the capture phase, so Ctrl+K/N/F/O/1–9 in the
  composer trigger app shortcuts instead of editing text (same in `useTranscriptSearch.js:44`,
  `ManageSessionsModal.jsx:198`); `lib/shortcuts.js` shows ⌘ on Windows and Linux, which the release builds.
  accept: macOS matches `metaKey` only, Windows/Linux `ctrlKey`; labels say Ctrl off macOS; tests per platform.

- **MOB.PERF-STREAM** — A streamed token re-renders the last message only (M1, M2)
  `bug · mobile · agent · normal`
  note: deltas are merged per animation frame, but `setPendingTurn` lives in the chat screen
  ([useChatSend.js](../mobile/src/hooks/useChatSend.js), [chat/[id].jsx](../mobile/app/chat/[id].jsx)), so each
  frame re-renders the screen, the header and the composer (neither is memoised). The other messages are not
  redrawn: `TurnBlock` is memoised and keeps its turn object. The last message is:
  [RichText.jsx](../mobile/src/components/RichText.jsx)
  segments the whole answer again and recreates every block, about 185 for an 8 KB reply, parses each chart's JSON
  and redraws its SVG ([Chart.jsx](../mobile/src/components/Chart.jsx)) at up to 60 Hz. `held` in
  [Fold.jsx](../mobile/src/components/Fold.jsx) is a new array per render. The followed turn
  ([useTurnFollow.js](../mobile/src/hooks/useTurnFollow.js)) takes the same path.
  The screen also reads the turn for the follow stub, the live turn, auto-read and the header mark, and
  `visibleWindow` ([chatWindow.js](../mobile/src/lib/chatWindow.js)) builds a new item per cell on every frame, so
  each mounted `EnterOnce` renders again too.
  accept: the pending turn lives in a store read with `useSyncExternalStore`; the screen selects `isStreaming`,
  `error`, `cancelled` and what those four readers need, and the list subscribes to the turn; a window item keeps
  its object while its turn does; `RichText` reuses an equal block and renders
  through a memoised `Block`, so an unchanged chart is neither parsed nor drawn again; `held` is memoised; a test
  pushes 100 deltas with a fake `requestAnimationFrame` and finds the render counts of the header and composer
  flat and only the last cell rendered again, and a second one does the same through the followed turn, which
  publishes on a timer. Its device check is MOB.CLIENT-VERIFY.

- **DESK.DELETE-WORKGROUP** — "Delete workgroup…" opens the confirmation
  `bug · desktop · agent · low`
  note: `Sidebar.jsx:437-442` styles the item as danger but only opens the workgroup's settings, the same as "Open
  settings"; the profile item passes `intent: "delete"` and `ProfileDetail.jsx:618` opens its confirm from it,
  while `WorkgroupDetail.jsx:666-684` owns a `ConfirmDelete` that receives no intent.
  accept: the workgroup target carries `intent: "delete"`, `Settings.jsx` forwards it and `WorkgroupDetail` opens
  `ConfirmDelete` on arrival; a test clicks the item and finds the confirm.

- **MOB.SDK-58** — The phone moves from Expo SDK 55 to SDK 58
  `chore · mobile · agent · normal`
  note: mobile 0.10.5 sits on the last SDK 55 patches (React Native 0.83.10, reanimated 4.2); SDK 58 ships React
  Native
  0.88, React 19.3, reanimated 4.7 with worklets 0.13 and svg 15.16. Step one SDK at a time (56, 57, 58) with
  `npx expo install expo@^<n> --fix`, each step's upgrade guide, `expo-doctor` clean and the suite green; the native
  modules and config plugins must survive `expo prebuild`. The device check is MOB.SDK-58-VERIFY.
  accept: `mobile/package.json` on `expo ~58`, `npx -y expo-doctor@latest` passes every check, `npm ci --dry-run`
  passes,
  the mobile suite is green and `npx expo prebuild --clean --no-install` succeeds for iOS and Android.

#### Documents and adoption

- **DOCS.DRIFT** — The documents say what the project does today
  `chore · alpi · agent · normal`
  note: docs only, no product bump. `AUDIT.2` is cited six times, [SECURITY.md](SECURITY.md) `:658` among them, and
  is not in this file. [AGENTS.md](../AGENTS.md) (`:18-21`) still gives Hermes as the reference codebase, which the
  creator retired on 2026-10-13. AGENTS.md (`:71`), this file's header and
  `alpi/knowledge/references/architecture.md` (`:197`) say one commit per product, while the creator's rule since
  2026-11-15 is one commit per task whatever it releases. AGENTS.md says tests use isolated temporary homes but not
  that `ALPI_HOME` alone does not isolate a script. [QUICKSTART.md](../QUICKSTART.md) is missing from the
  documents table. From the code reading of 2026-11-20: [ARCHITECTURE.md](ARCHITECTURE.md) calls `notify` a
  "native push" (`:151`, `:2060`) though the phone polls; its `send_message` paragraph and AGENTS.md (`:113`) name
  a tool and gateways (telegram, matrix, webhook) that were retired in v0.10; `alp/tasks.py` says the hub "stays
  zero-knowledge" while it decrypts the whole transcript on every post; `prompts/system_prompt.md` says memory is
  frozen at session start, and in the apps it is read again on every message.
  accept: every `AUDIT.2` citation names an existing entry or is removed; the Hermes paragraph and the three
  commit-per-product sentences match the creator's current rules (ask before rewording them); the "Live
  environment boundaries" section says a hand-run script sets `HOME` and `ALPI_HOME`; the table lists
  `QUICKSTART.md`; the 2026-11-20 sentences say what the code does; `grep` finds none of the stale strings.
  scope (2026-12-02): AGENTS.md still names Hermes as the reference codebase; the creator retired it on 2026-10-13.

- **SK.2** — Safe skill import
  `feature · alpi · agent · low`
  promote when: users repeatedly exchange skills outside their own profile.
  accept: `alpi skill import <dir|zip>` previews, scans and installs; a skill
  that fails the scan is not installed.

## Discarded — don't relitigate

| Decision | Reason |
|---|---|
| Small daemon and harness timings (DAEMON.SUB-IO, DAEMON.FOLD-ONCE, DAEMON.YAML-CACHE, HARN.MCP-START, HARN.SMALL-WASTE, HARN.COMPACT-BATCH, RUNS.JOURNAL-FIELDS, ALP.ADMIT, BROWSER.IDLE-CONTEXT, MOB.PERF-IMAGES) | Cut on 2026-12-02: milliseconds, unmeasured or speculative. Reopen one with a measurement from a real daemon or device. |
| Hardening with no realistic attacker (SEC.MEMBER-ORACLES, SEC.SANDBOX-HOME, SEC.TERMINAL-LEFTOVERS, SEC.TOOL-BOUNDS, SEC.BACKUP-LINKS, SEC.MCP-BOUNDS, SEC.OLD-MINORS, SEC.COMPOSE-HARDEN, SEC.SKILL-ENV, SEC.SCRIPT-JOB-SHARED-TEMP, SEC.DOCKER-RULE-MOUNTS, BROWSER.STATE-EDGES, DESK.SEC-PATHS, MOB.SEC-INTENT, MOB.SEC-CLEARTEXT, MOB.SEC-MINORS) | Cut on 2026-12-02: each needs someone who already owns the machine, a hostile daemon the user paired with, or a model attacking its own turn. A text scan of shell commands cannot win against an agent that can write a script. |
| Client polish (DESK.FILTERS, DESK.A11Y-FOCUS, DESK.SIDEBAR-MENU-KEYS, DESK.RECIPES-INVALID, COMMON.MOTION-TOKENS, COMMON.EMPTY-STATES, COMMON.COPY-TERMS, COMMON.RELATIVE-TIME, MOB.LIST-REFRESH, MOB.REDUCE-MOTION, MOB.SHIPPED-PARTS, MOB.HAPTICS, MOB.TYPE-WEIGHTS, MOB.BIOMETRIC-ROUTE, MOB.BACK-FALLBACK, MOB.RADIO-CHECKED, MOB.ROSTER-STALE, MOBILE.FAILED-ONESHOT, MOBILE.PAIR-LINK-QR-TOKEN, DESIGN.CHATGPT-PLAN, DESIGN.NOTIF-VIEW, CHART.1, CHART.PNG, BRAND.D1) | Cut on 2026-12-02: consistency and polish nobody reported. A fix of this size rides with the next change to its screen. |
| Test and tooling hygiene (TEST.APPROVAL-ORDER, TEST.TUI-CLOCK, TEST.PY313, TESTS.EVENTS-HISTORY, CI.GENERATED-DRIFT, HARN.DEAD-CODE) | Cut on 2026-12-02: no user effect; `scripts/validate.py` and the hook cover the generated files. |
| Edge cases nobody met (SCHED.RESTART-TICK, SCHED.FIRE-DROPPED, SCHED.NOAGENT-EDGES, CLI.STREAM-DEADLINE, EXEC.DOCKER-USER, HOST.RUNS-ADMIN, TTS.ONLINE, BROWSER.NEW-HEADLESS, CONT.2, CONT.4, MEM.RECALL-MEASURE) | Cut on 2026-12-02: suspected, half fixed already, or reachable by no client. Reopen with a reproduction. |
| Parked features with no request (KB.10, KB.12, TIER.1, SK.3) | Cut on 2026-12-02: nobody asked, or `tools.write_paths` and `tools.deny` already cover it. |
| Operations that are not product tasks (OPS-CONN-POLICY, OPS-CRED-SWEEP, SKILL.RUN-STRAY-ARGS-VERIFY, HARN.018-VERIFY, HARN.019-VERIFY) | Cut on 2026-12-02: checklists of the creator's runbook, or readings of versions the fleet no longer runs. |
| Binding an admin connection to its device for session text (SCOPE.D1) | Cut on 2026-12-02: an inconsistency between two read paths with no deployment that combines a remote admin and `session_scope: device`. Decide it when one exists. |
| A deployed profile on the ChatGPT plan (PROV.CHATGPT-PLAN-FLEET) | Cut on 2026-12-02: the fleet runs on OpenRouter. The provider works from the desktop; verify the rest when a deployed profile is meant to use it. |
| Listing sessions or runs by opening only the rows a limit returns (DAEMON.LIST-LIMITS) | Since alpi 0.19.59 a warm session listing opens no file; applying the limit earlier would break the order by content date and the ownership filter, and no app calls `host.runs.list`. |
| Caching a profile's session overview on the directory's modification time (DAEMON.SUMMARIES-SCAN) | About 35 ms per summary request off the event loop at 7,400 sessions after alpi 0.19.59; the cache would have to be kept per connection and device view and trust a directory timestamp. Not noticeable. |
| Proving a daemon's identity to the phone (SEC.MOBILE-IDENTITY) | The phone trusts the id `host.version` reports, so a daemon the user pairs could claim another one's id and share its notification state. Closing it needs a host key, a signing RPC, verification in JS with new dependencies and a migration of the notification state, for an attack that requires the user to pair a malicious daemon; alpi's users pair only daemons they run. Reopen if pairing third-party daemons becomes a supported use. |
| Vendor subscription OAuth outside an official flow | alpi respects every provider's ToS: a subscription tied to a vendor's own client is for that client, and reversing its private OAuth flow is a ToS violation and an account-ban risk. alpi uses OpenAI's documented Sign in with ChatGPT for open-source tools and nothing else; Anthropic forbids third-party tools from offering Claude.ai login or routing requests through plan credentials, so Claude runs on API keys. |
| A generic OpenAI-compatible endpoint with its own key (PROV.COMPATIBLE-ENDPOINT) | Discarded by the creator on 2026-11-27. alpi offers the providers it tests and keeps current; other vendors are reached through OpenRouter and local servers through Ollama. |
| Remote push to a closed phone (Live Activity, approval pushes; MOB.LIVE-ACTIVITY) | alpi puts no relay or third-party service between a daemon and its apps. APNs and FCM only take messages signed with the app's own keys, so reaching a closed phone needs a relay (Expo's push service or one the creator runs) between every daemon and every phone. The phone hears from its daemons through its own stream and poll, while the app runs and when the OS wakes it. |
| Chat-app gateways (Telegram, Matrix, Signal, WhatsApp, Discord, …) | Retired in v0.10 — third-party chat bridges add attack surface and upkeep; the desktop/mobile/terminal apps are the surface, and email is an on-demand tool. |
| Smart-home orchestration | Device protocols and physical-world policy belong in Home Assistant / MCP / user skills, not core. |
| LangGraph / CrewAI / AutoGen as core | Graph frameworks do not match Alpi's profile/workgroup runtime and pull toward hosted observability. |
| Image generation as a core tool | Useful via MCP or user skills, but a built-in provider surface would turn Alpi into a creative-tool platform. |
| Mixture-of-agents runtime | Expensive research pattern; workgroups cover explicit multi-profile collaboration. |
| RL / fine-tuning hooks | Research infrastructure, not a personal-agent product surface. |
| Cost telemetry per skill / tool | Per-profile daily ledger is enough while skills are sparse and user-owned. |
| Browser anti-bot depth / camoufox | Cat-and-mouse and heavy dependencies; current Playwright posture is enough until a real user hits a wall. |
| Go / Bubbletea rewrite | No upside over the Python stack and LiteLLM ecosystem. |
| Heavy TUI chrome / rich.Live inline UI | Tried; Textual minimal TUI is the maintained shape. |
| SQLite `state.db` for sessions | Plain JSON remains fast and inspectable at current scale. |
| Separate conversation export schema | Host JSON-RPC session verbs are the contract; add export only for a second real consumer. |
| Pending approval files / skill approval gate | Removed; scanner + inline tool flows are lower friction. |
| Regex shell sandbox / workspace wall | False security without OS sandboxing; use real sandboxing and sensitive-path denylist. |
| `.bak` sibling on every `write_file` | Too much workspace clutter; backups stay limited to memory and skill files. |
| Profile identity wizard / starter packs | Profiles are shaped through chat and examples, not binary templates. Unrelated to the shipped `setup → Identity` screen, which only sets the ALP public bio. |
| Default skills bundle | Runtime capabilities are first-class tools; skills are user-owned. |
| `alpi run "<prompt>"` | Covered by `alpi chat --once "<prompt>"`. |
| Auto-reflect on Ctrl+C / post-session `/reflect` | Unsafe or redundant; inline memory/skill updates are the path. |
| TUI accessibility pass | Desktop is the right accessible surface; terminal APIs are weaker. |
| `duckduckgo-search` | Deprecated; migrated to `ddgs`. |
| True multi-root knowledge index | Partitioning the `knowledge.sqlite` tables by root is a large change for a use case nobody has; the single-root index names the one bundle it holds, refuses to be replaced by another, and `force=true` retargets deliberately. |
| Renaming the `okf_*` SQLite tables | Internal and never rendered; the rename runs the transactional drop and rebuild path, so the only bar left is an observable benefit and there is none. |
| Hard-rejecting page shrinks in `maintain` | Consolidating is legitimate; `maintain` reports `bytes_before`/`bytes_after` per written page instead of blocking. |
| Root-relative fallback in the knowledge link resolver | Would pass lint while breaking the links in Obsidian, GitHub and VS Code; page-relative stays canonical (KB.5). |
| Renaming the `type` frontmatter key | Invalidates every existing page over a Hugo layout-key collision that will likely never matter; the docs note the collision instead (KB.7). |
| Defining what "OKF" stands for | The acronym was coined without a referent; writing an expansion now would invent a retroactive justification. It is gone from every model- and user-facing string; only the `okf_*` table names keep it. |
| Longer-context embedder or smaller chunks (KB.15) | Measured on a 13.5K-chunk bundle with 81 queries: all-MiniLM-L6-v2's 128-token cut loses no answers because hybrid search (bm25 over the full chunk) finds the page and the agent reads the file; 12-line chunks cost +39% index size, bge-small 10x indexing CPU. |
