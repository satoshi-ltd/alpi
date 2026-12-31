# Architecture

Living technical reference for alpi at HEAD. Describes only what currently
ships — historical decisions live in commit messages, planned work lives
in [ROADMAP.md](ROADMAP.md).

Audience: any developer (or LLM) reading this codebase from cold.

## What alpi is

alpi is a local-first personal AI agent. It has a Textual TUI in the
terminal, a Tauri desktop app and an Expo mobile app that
talk to the daemon over the host plane (Unix socket locally,
WebSocket remotely), an on-demand `email` tool (IMAP / Gmail) the
agent calls to read and send mail,
inline-learning memory, scanner-gated live skills, multi-provider LLM
support via LiteLLM, read-only research, write-capable delegation,
scheduling, MCP integration, and ALP for private agent-to-agent links.

The architectural constraint is sovereignty: state is local, identities
are per-profile, network trust is explicit, and operational surfaces
stay small enough to audit. The product is intentionally not a generic
agent suite, marketplace, or hosted router.

## Principles

alpi is published by [Satoshi Ltd.](https://www.satoshi-ltd.com/)
and inherits the company's six operating principles (Privacy by
Design, User Sovereignty, Security First, Open Source, Zero
Knowledge, Digital Sovereignty). See **Why alpi exists** in
`README.md` for the mapping between principle and code. The conventions below are the engineering expression of those
principles — not separate from them.

- **Focused.** Every feature earns its keep. No over-engineering. Maps to Satoshi's "constraint breeds coherence" heuristic.
- **Solid base.** Core loop, memory, tools, paths, scanner before surface features.
- **User in control.** No destructive action without explicit OK. No silent migrations. Expression of **User Sovereignty**.
- **Python stack.** No Go rewrite (loses LiteLLM, tests, no upside).
- **Compatibility.** Apps can meet an older daemon. They ignore unknown frame kinds, tolerate missing optional fields and hide unsupported actions. Session readers normalize older records.
- **Closed protocol, own transport.** ALP is not A2A / MCP-over-network / gRPC. Every verb we don't ship is an attack surface we don't own. Expression of **Privacy by Design** + **Security First**.

## Code conventions

Contributor rules — no human-facing comments inside `alpi/`, English only,
every comment must carry a "why" — live in `AGENTS.md` at the repo root.

## CLI surface

Common entry points are listed below. Run `alpi --help` for the full command list and `alpi <group> --help` for its subcommands.

```
alpi                           launch the TUI
alpi -c / --continue           resume the last session in the TUI
alpi -p <name>                 profile flag, combinable with any command

alpi chat                      alias for `alpi`
alpi chat --once "<text>"      one-shot turn to stdout (pipe-friendly; status 1 when the turn only ended in an error)
alpi chat --once ... -c | --session <id>   continue the last / a specific session (one-shot)
alpi chat --once ... --connection-id <id>  local-only delegated turn visible live to that connection;
                                           exits 1, with no reply, when the daemon refuses the request or its stream ends before `done`
alpi chat --once ... --var NAME=VALUE  a variable the skills of the chat read (repeatable)
alpi chat --once ... --emit-events     INTERNAL — scheduler subprocess contract
alpi chat --once ... --no-save         INTERNAL — do not write a session file

alpi setup                     interactive menu: model / email / voice / MCPs /
                               peers / workgroups / sandbox / service /
                               health check / cleanup /
                               delete profile (non-default only)

alpi doctor                    live health check (IMAP login,
                               Gmail token refresh, MCP handshake, service PID);
                               exits 1 on any failure, 0 otherwise

alpi audit                     whole-install security posture scan
alpi audit-log                 bounded administrative activity by device

alpi logs                      tail every subsystem log merged by timestamp
  --source {service|schedule|agent|approval}  restrict to one subsystem
  -n N                                         last N lines (default 100)
  -f                                           follow mode (poll every 1s)

alpi profile list              list profiles, mark the active one with its shape glyph
alpi profile show [name]       draw the profile's object as half-block art with its model and path
alpi profile create <name>     bootstrap a new profile tree
alpi profile remove <name>     delete after safety checks + confirm

alpi daemon install|uninstall                  register / unregister the service unit
alpi daemon start|stop|restart|status          lifecycle of the single per-machine daemon
alpi activity                  pending requests, failures, active work and scheduled jobs
alpi runs list|show|follow|cancel              inspect or stop a run
alpi outputs list|show|unread|read-all         inspect or mark inbox items
alpi schedule list                             jobs for this profile
alpi schedule run-once                         check for due jobs
alpi schedule fire <id>                        run one job now
alpi schedule waiting|answer                   inspect or answer a parked request

alpi approvals list            what this profile runs without asking, and until when
alpi approvals remove <entry>  ask again before it (refused in an agent's shell)

alpi peers list                list pinned ALP peers for this profile
alpi peers key                 print this profile's ALP public key
alpi peers add <id> <pubkey>   pin a peer (prefer the wizard for capability selection)
alpi peers remove <id>         unpin a peer
alpi peers tools <id> [--allow …|--clear]  show or set the only tools an inbound turn from that peer may run
alpi peers ping <id>           live probe via link.ping

alpi workgroup list                                list workgroups (hub-of + member-of)
alpi workgroup show <wg_id>                        detail + decrypted transcript
alpi workgroup create <name> --member <id>         hub-side create, granting the invited peers
alpi workgroup join <hub_peer_id> <wg_id>          subscribe to a peer-hosted workgroup
alpi workgroup post <wg_id> <text>                 encrypt + post, declaring the turn's cost
alpi workgroup pull <wg_id>                        fetch new posts and decrypt; cursor advances
alpi workgroup pause|resume|leave <wg_id>          membership ops
alpi workgroup kick <wg_id> <member-id|pubkey>     hub-only; rotates the group key
```

**Shape rules:** containers (profile, peers, workgroups) get `list/create/remove` (or `add/remove`). The daemon gets `start/stop/restart/status/install/uninstall` under `alpi daemon`; the same lifecycle is also reachable from `alpi setup → Services → Daemon` (default profile only) so users have one canonical place. The first `alpi setup` auto-installs the daemon — no opt-in step. Scheduler, ALP, workgroups, and host are fixed daemon capabilities; their useful controls live with jobs, peers/workgroups, connections, and network settings. Interactive wizards live exclusively under `alpi setup`; never add a per-feature wizard command.

**Command ordering.** `cli.py::_OrderedGroup` puts its preferred commands first, beginning with `chat`, `setup` and `doctor`, then sorts the remaining commands alphabetically.

**Start-up cost.** `cli.py` and the `alpi.tui` package import neither `alpi.engine` nor `litellm` at module level: `Engine` is imported inside `_run_once_with_authority`, the daemon imports it in `serve_all` before any thread starts (the CLI skips its background update check for `alpi daemon …`, and `serve_all` starts that check after the import), and `alpi.tui.AlpiApp` resolves on first access, so commands that only read files or call the daemon (`--version`, `runs list`, `schedule list`, `daemon status`, `profile list`) start in well under a second. `tests/core/test_cli_cold_start.py` fails if a top-level import brings them back.

**`alpi/ui.py`** is the shared interactive layer. It owns the prompt_toolkit menus and input prompts. Helpers: `banner`, `menu`, `text`, `password`, `confirm`, `row`, `ok/fail/warn/dim/saved/cancelled`. The close item is added automatically with value `None` (callers treat `None` as "out").

**Menu close wording**: top-level (`alpi setup`) → `Exit`. Sub-menus (`Email:`, `MCP servers:`, `Manage saved keys`) → `← Back`. Wizard aborted mid-flow → `cancelled`. Mixing `Exit/Back/Cancel` in one context is a bug.

## File layout

```
alpi/
├── __init__.py             __version__
├── cli.py                  entry point, --continue, --profile resolution
├── engine.py               turn runner, interrupt flag, tool loop
├── llm.py                  litellm stream() / complete() wrappers
├── session.py              Turn / ToolLog dataclasses, save/load
├── prefix_diag.py          hashed conversation affinity + request-shape diagnostics
├── memory.py               MemoryStore (3 files, two-tier dedup, .bak)
├── home.py                 profile path resolution
├── config.py               YAML load/save, defaults, deep merge
├── ui.py                   shared wizard/menu primitives
├── service.py              the one daemon: per-profile tasks, launchd / systemd unit
├── ledger.py               daily spend ledger + the profile cap gate
├── outputs.py              persistent inbox JSONL store (notify + schedule failures)
├── status.py               canonical /status rows (TUI + apps share this)
├── prompts/
│   ├── default_agent.md
│   └── system_prompt.md
├── providers/              metadata for the model picker
│   └── {anthropic,openai,google,groq,openrouter,ollama,chatgpt}.py + model catalogues
├── tools/
│   ├── base.py             Tool ABC + ToolResult
│   ├── _state.py           per-turn emit / interrupt / usage, isolated per thread
│   ├── _paths.py           resolve_path + sensitive-path denylist
│   ├── _guards.py          terminal denylist, SSRF, prompt-injection scan
│   ├── _budget.py          per-result char cap for LLM context (100K default, per-tool override)
│   ├── _osv.py             OSV malware query for PyPI/npm names before skill/MCP install
│   ├── _sandbox.py         OS-level sandbox wrapper (opt-in)
│   ├── skill.py            the skill tool: mutations, scanner, quota
│   ├── search.py           content + filename search (rg + stdlib fallback)
│   ├── research.py         read-only sub-agent (depth: fast/normal/deep)
│   ├── terminal.py         run/background/wait/status/output/kill
│   ├── notify.py           notification to the owner's apps
│   └── … (read_file, write_file, edit_file, delete_file, todo, web_*, schedule,
│         memory, session_search, email, config)
├── tui/                    Textual app, widgets, screens, theme
├── speech/                 on-device speech to text: ctypes engine, model downloads, worker, built libraries
├── scheduler/              cron + once jobs, hosted by the alpi daemon
├── mail/                   multi-account email: accounts, IMAP+SMTP, Gmail + OAuth
├── mcp/                    MCP client (stdio JSON-RPC) + registry
├── alp/                    Alpi Link Protocol (spec: docs/ALP.md)
│   ├── keys.py            Ed25519 identity at {home}/alp/secrets/alp_key.{pem,pub}
│   ├── envelope.py        build/sign/verify JSON-RPC envelope + replay cache
│   ├── peers.py           {home}/alp/peers.yaml load/save + capability check
│   ├── server.py          Unix-socket listener, fail-closed dispatch
│   ├── client.py          one-shot call with typed errors (TargetOffline, RemoteError)
│   ├── handlers.py        link.ask / link.cancel — engine integration
│   ├── mention.py         @peer parser + executor (shared by TUI + host chat)
│   ├── pending.py         pending invites store (unpinned-sender capture)
│   └── setup.py           `alpi setup → Peers` wizard
├── host/                   control plane for desktop / mobile clients (default profile only)
│   ├── server.py          Unix-socket JSON-RPC server (no envelope, no Noise — fs perms = trust)
│   ├── handlers.py        read verbs (host.workgroup.transcript, host.sessions.*)
│   ├── read_pool.py       isolated executor for roster and pipeline-state reads
│   ├── chat.py            host.chat.send/delegate (streaming) + host.chat.cancel
│   ├── runs.py            host.runs.list + host.run.{read,cancel}
│   ├── config.py          config mutation verbs (providers, peers, mcp, email, …)
│   ├── connections.py     connection identities, device credentials, migration
│   ├── connection_context.py request-scoped connection/device attribution
│   ├── admin_audit.py     bounded audit trail for administrative mutations
│   ├── attachments_rpc.py stage uploads in, serve produced files out (scoped)
│   ├── network_rpc.py     bind status and the ordered WS/WSS pairing routes
│   ├── probes.py          host.email.probe, host.peers.ping, host.model.ctx_window
│   ├── schedule.py        host.schedule.{list,remove,set_paused,set_tz,fire,fire_input}
│   ├── outputs.py         host.outputs.{list,read,mark_read,mark_unread,mark_all_read,delete}
│   ├── daemon.py          host.daemon.{restart,update}
│   ├── device_state.py    device-facing profile state for the apps
│   ├── events.py          host.events.subscribe + thread-safe emit() for daemon-pushed updates
│   ├── workgroup.py       transcript decryption (hub + member shapes)
│   └── sessions.py        plaintext session list / read
└── knowledge/              `alpi_knowledge` answer packs (hand-maintained)
```

### Execution spine

Every engine turn creates one immutable `RunContext`, one `ToolExecutor`, and
one `ExecutionWorld`. Context variables bind those objects across nested tool
calls without adding parameters to every tool. The executor is the only
registry dispatch seam: direct model calls and nested calls therefore use
the same denylist, member restrictions, availability checks, execution world,
and durable journal. A call to a name that is not a tool answers `unknown tool`
with the names the caller's own schema holds (its denies, tool list and fences
applied; `decline` left out, since only relay turns get it), never the whole
registry.

Tools are exclusive by default. Only classes that explicitly declare
`parallel_safe` can overlap; an MCP tool does when its server marks it
`readOnlyHint: true` (calls to one server still go one at a time, so the
overlap is with other servers and with native reads). Inside a model batch, each run of two or more
consecutive safe calls overlaps (a call with unusable arguments or of a tool refused for the rest of the turn ends the run), started when the loop reaches it, so an
exclusive call before it has already run and one after it waits; a single
safe call between exclusive ones runs alone. Results and emitted
states are replayed in original call order, preserving provider transcript
determinism.

A call runs only with the arguments the model actually sent. The engine,
`delegate`, `research`, the workgroup wrap-up handoff and the memory reviewer
decode them through `alpi/tools/_args.py`: empty or `null` is `{}`, raw control
characters inside strings are accepted, and one JSON-encoded layer around an
object is unwrapped. Anything else never reaches the tool and answers one of:

- `arguments for <tool> are not valid JSON: <reason> (char <pos> of <len>); the call did not run.`
- `arguments for <tool> are not valid JSON: <reason>; the call did not run.` —
  a key given two different values, nesting deeper than 100 levels, a string
  holding an unpaired surrogate or a number out of range (`NaN`, `Infinity`,
  beyond ±1.8e308): values a tool, the logs or a strict JSON reader would
  mishandle. A key repeated with the same value is kept once.
- `arguments for <tool> are not a JSON object (got array); the call did not run.`
- `arguments for <tool> are missing (required: …); the call did not run.` — a
  tool with required parameters got empty or `null` arguments; an explicit
  `{}` still reaches the tool.

Only the last call of a reply cut at the output-token limit adds that the limit
cut it off. A batch holding a refused call runs serially. The assistant message
sent back to the provider carries the arguments as dispatched: the raw string
when it is already a strict JSON object without repeated keys equal to them,
canonical ASCII JSON otherwise, `{}` for a refused call, so a provider that
parses history never sees a broken payload.

Right after decoding, a top-level argument sent as a JSON string is decoded
when its schema admits objects or arrays and not strings (`type`, a type list
or `anyOf`/`oneOf` branches), so a stringified `knowledge` object or `todo`
`items` list reaches the tool, the events and the journal as the structure the
schema declares. A string whose JSON would be refused above stays a string. A
parameter that admits strings, or one without a readable type, passes through
untouched.

Each turn writes `runs/<run_id>.jsonl` with bounded, redacted events (an unpaired surrogate in
any persisted text, journal or saved session, and in every frame the host sends a client over the Unix socket or a
WebSocket, becomes U+FFFD): the
start record (pid, model, input), tool starts / states / ends, `model_state`
when it changes, `usage`, every `assistant_done` (only the one closing the
turn carries `final=True`), errors and the finish outcome. Streaming deltas
are never journaled — the reconnect replay is the sessions sidecar — so
`alpi runs show` and `host.run.read` return an operational timeline, not the
stream. Terminal command text is omitted everywhere, including the steps of a
`workflow` call a model still sends from an old session (the tool no longer
exists and answers `unknown tool`); `steps` or step arguments that are not
structured are dropped from the record. Local operators use `alpi runs list|show|cancel|follow` or `/runs`; paired
clients use `host.runs.list`, `host.run.read`, `host.run.cancel`,
connection-scoped like sessions.

Cleanup offers completed journals older than 30 days plus the oldest beyond
200 MiB per profile, skipping anything completed within the last hour;
nothing is deleted on its own. A **run sweep** runs at profile start and
every 30 s from the daemon's maintenance loop, off the scheduler's thread
pool and wrapped so a failure in it never ends the loop. One scan of `runs/`
stats every journal and reopens only those whose size or mtime changed since
the last pass or that were running then (`_journal_status_cache`), so a
profile with thousands of closed journals costs one `stat` each. The scan
feeds two rules in order. `reconcile_stale` closes journals whose pid is gone
as `interrupted` (reason `dead`), so a dead child is reported within about a
minute. `reconcile_silent` judges a *scheduled* run that has written nothing
for longer than its timeout plus `SILENCE_GRACE_S`: the `timeout_s` the scheduler
recorded in `run.started` (from `ALPI_RUN_TIMEOUT_S`), else the job's current
timeout, else `MAX_RUN_TIMEOUT_SECONDS` for a deleted job or an invalid value; silence is wall-clock, but the sweep must
also have watched it hold for the grace on the monotonic clock before acting,
so a wedged child is reported roughly ten minutes past its timeout and a clock
step alone never fires it. A live pid is killed only when it is provably this
run's process — `run.started` records `pid_start` from `/proc/<pid>/stat`, the
sweep requires it to match, and never targets its own pid or its parent's.
Anything alive it cannot vouch for (a recycled pid, a pre-0.14.50 journal, a
host without `/proc`) is reported once and left untouched, journal included: a
`run.finished` written under a live writer would be followed by that writer's
own records and the run would read as running again. Runs without a job are
never judged by silence. The scheduler closes the journal of a child it ends
itself (it hands the child `ALPI_RUN_ID`), so its own timeout yields one alert
rather than one from the scheduler and one from the sweep. Each reported row
files an error output and raises `schedule.failed`, the path a live failure
already uses.

`ExecutionWorld` keeps filesystem resolution and terminal shell execution under one
run-scoped abstraction. `local` preserves the previous behavior. `docker`
wraps processes in an ephemeral container while bind-mounting the same
absolute workspace/profile paths, so file tools and subprocesses observe one
namespace. Foreground containers are force-removed on timeout; background
terminal jobs are refused so a detached container cannot outlive its run.
Dedicated workers such as skill scripts and speech transcription remain
host-side; this backend is not a whole-agent filesystem sandbox.

Runtime state (skills, sessions, memories, logs, ALP peers, keys)
does not ship with the package — it's generated per profile under
`~/.alpi/`. The `alpi/knowledge/references/` directory holds the
answer packs the `alpi_knowledge` tool serves; there is no bundled
skill namespace.
See Profile home layout immediately below. The `skill` tool
(`alpi/tools/skill.py`) manages user-created skills
that live at `{home}/skills/<category>/<name>/`.

## Profile home layout (`~/.alpi/` or `~/.alpi/profiles/<name>/`)

```
~/.alpi/                     default profile root
├── .env                    API keys, IMAP/SMTP credentials, allowlists
├── config.yaml             model + tools + tui + mcp
├── memories/               USER.md, MEMORY.md, AGENT.md (+ .bak)
├── skills/<category>/<name>/    SKILL.md + scripts/ + references/ +
│                                 assets/ + secrets/ (0700) + state/ +
│                                 .gitignore
├── recipes/<id>.yaml        saved workgroup recipes owned by this hub profile
├── sessions/<id>.json      compact turn-based session log (TUI / desktop / `--once`)
├── knowledge.sqlite        sqlite-vec derived indexes for knowledge,
│                            session recall, and workgroup recall
├── mentions/<sender>@<conversation>.json  @-mention threads per sender and originating conversation (cap 20 turns), receiving side; <sender>.json for callers that send no conversation
├── run/                    background process registry, schedule pids
├── alp/                    ALP state — keypair, peer list, socket, pid
│   ├── peers.yaml         pinned peers (pubkey + allow + optional address)
│   ├── alp.sock           Unix-domain socket, 0600, only while listener runs
│   ├── alp.pid            listener pid
│   └── secrets/alp_key.{pem,pub}   Ed25519 identity (private 0600, public 0644)
├── host/                   control-plane state (default profile only)
│   └── host.sock          Unix socket the local desktop connects to (mobile uses the WebSocket)
├── outputs/                persistent inbox for proactive agent messages + schedule failures
│   └── outputs.jsonl       JSONL store (≤500 rows, atomic compaction)
└── logs/                   service.log (daemon-wide; lives only at the root, NOT
                            duplicated per profile), agent.log + approval.log
                            (per profile — only the default profile's pair is at
                            this level), ledger.json, compaction.jsonl, runs.jsonl

~/.alpi/profiles/<name>/     same layout MINUS service.log; agent.log + approval.log
                             are emitted under each profile's own logs/
```

## Core systems

### Engine loop (`alpi/engine.py`)

Per turn: append user message → loop {compaction check → LLM stream → emit deltas → exec tool calls → append tool results} until the LLM stops emitting tool calls OR `max_steps_per_turn` is hit. The configured value (default 100 model iterations) is literal for every provider and budget. Hitting it does not drop gathered work: normal chats get one tools-off best-effort wrap-up; detached workgroup turns get one `workgroup_post`-only handoff. `interrupt_requested` is polled at three checkpoints (between iterations, mid-stream, between tool calls), and a provider call that fails while it is set ends the turn as interrupted, keeping any text already streamed, not as an error. A model that fails otherwise surfaces its error: a turn never moves to another model on its own. A turn lock serializes concurrent runs so a delayed `research` tool from the previous turn can't bleed into the next. Each streamed model call of a turn, the max-steps wrap-up included, goes through a loop guard (`alpi/runaway.py`) on its text and its reasoning: sixty short lines (up to 120 characters) cycling through at most twelve values each seen three times in a periodic order (a single repeated line needs 120), three hundred words drawn the same way from at most eight, or 480 characters repeating one unit of up to sixty that contains a letter (a unit that is a whole line needs 120 repeats); litellm's own repeated-chunk error counts as a trip; a text past `runtime.max_reply_chars` (default 80,000, `0` off) is cut too. Lines and words are compared ignoring case and punctuation, and lines or words without letters never trip it. A trip closes the provider request from the thread that reads it, books the call with tokens and cost estimated from the prompt and the streamed text (`cost_source: estimate`, `plan` on the ChatGPT plan; the provider sends no usage for a call cut short) and keeps the text before the loop plus `[reply cut: the model started repeating itself]` (or `[reply cut: it reached the output limit]` for the character cap). A text reply the provider ended at its length limit gets the latter note. When nothing is kept, no note is added and the empty-reply path runs; once its re-prompt is spent, the note is delivered alone (never in a workgroup dispatch, which keeps its handoff nudge). `runtime.max_output_tokens` (default `0`, off) sends `max_tokens` on these streamed calls, except the ChatGPT plan's.

**Compaction runs before every model call of the turn**, not only at its start, so a long tool loop never grows the prompt until the provider rejects it. When the estimate passes `trigger_ratio` of the model's window, `alpi/compaction.py` first truncates oversized tool outputs, then prunes the tool outputs already behind the kept tail (`TOOL_PRUNE_*`: head and tail of each kept, the middle elided) and only summarizes the middle with the fast tier when those two passes leave the prompt above the trigger; when the kept head and tail alone exceed the trigger and the middle is too small to matter (under twice the summary floor), or the middle is only the previous summary plus a message or two, no summary is spent because none could help. The kept tail is aligned so it never opens on a tool reply whose calling assistant message was summarized away; when no calling message exists, one stub names every leading reply. Below the trigger, the same prune runs on its own once the prompt passes `compaction.prune_after_tokens` (default 120,000; `0` off) and the pass frees at least `PRUNE_MIN_SAVED_TOKENS` (20,000): on a 1M-token window the trigger is 750,000 tokens, so without it a long tool loop re-sends every old result on every step. It calls no model, keeps the tail intact, and waits for a worthwhile batch because each pass breaks the provider cache once. Every pass that changed the prompt, and every summary that was asked for and came back empty, is one line in `logs/compaction.jsonl` (`trigger`: `auto`, `manual` or `prune`) and one `auto_compact` event. A summary never costs the request being worked on: when the last real user message (an `[engine]` note does not count) falls in the summarised part, it is taken out of the summarised part and kept word for word right after the summary, unless it is itself more than 15 % of the window (a pasted log), in which case it is summarised like the rest. The session's open todos follow as an `[engine]` note written at that moment. The transcript the summariser reads shows each tool call with its arguments, redacted and clipped to 300 characters, since that is where paths, ids and URLs are. An attached image counts a fixed 1,500 tokens in every estimate, not the length of its base64. When the summariser is asked and returns nothing, one `summary_failed` line goes to `logs/compaction.jsonl` and the next automatic attempt waits five compaction passes that reach the summary stage, or until the conversation has grown by a quarter of the part that was to be summarised, and never once the prompt is past 90 % of the window; the cheap passes keep running meanwhile, a summary that succeeds clears the wait, another session does not inherit it, and `/compact` ignores it. The summary enters the conversation as a `user` message under an `[engine]` header, wrapped in the same untrusted-data envelope a tool result gets (injection warning included): it is a model's digest of pages and files, and as a `system` message a line planted in one of them would speak with the harness's voice. Its header says that what it reports the user asked for or ruled out still stands, and that what it quotes from tools, pages or files is data.

**Every request is made encodable where it is built.** `llm.stream` and `llm.complete` pass their messages through `_sendable`, which replaces lone surrogates with U+FFFD in every string of every message: a tool result, an engine note that quotes a tool's error, the footer that lists changed files, the system prompt. A file name read off a disk or a page cut in the middle of a character would otherwise make the request impossible to encode and end the turn, and every later request of the session with it. A message that is already clean is passed as the same object.

**One reply runs a bounded batch of calls.** Before anything runs, the calls of a model reply are cut down (`tools/_batch.py`, used by the turn loop and by the `delegate` and `research` sub-agents): a read-only call (`is_parallel_safe`) that repeats another call of the same reply, same tool and same arguments, with no call that may change something between them, is dropped; any other call sent with the same arguments more than three times is dropped from the fourth on (an MCP tool is never treated as read-only, so this is the rule that folds a reply of identical MCP reads); and so is every call after the first 32. What is dropped never enters the conversation, neither as a call of the stored assistant message nor as a result, so a reply of a thousand calls cannot come back as a thousand results; one `[engine]` note after the batch tells the model how many repeated, how many were identical and how many were not run.

**Two actions are tools of their own.** `skill_run(name, args)` and `knowledge_search(query, k, path)` are what the model sees in place of `skill(action="run")` and `knowledge(action="search")`: a schema of two or three parameters instead of an action among a dozen with every parameter of the others in view. They are shortcuts, not tools in the registry (`_policy.SHORTCUTS`): `tools.schemas()` adds one when its action survives the profile's denies, a peer's `tools.allow` and the member fence, and takes that action out of the parent's enum (the parent goes when nothing else is left); the engine rewrites a call to its parent before any check, so denies, fences, events, journals, `tools.list` and the digest see `skill` and `knowledge` as before, while the conversation keeps the name the model used. `tools.deny: [skill_run]` denies `skill:run` (by that exact name; a `*` pattern does not reach a shortcut), and a peer's `tools.allow` names `skill:run`, never the shortcut. The `action` form keeps working for personas and skills that cite it.

**Repeated tool failures are a hint, not an escalation.** Consecutive failures are keyed by tool, arguments and error text: the same call failing three times in a row injects one `[engine]` user note that repeats the error and asks for different arguments or another route, and five identical failures exhaust that call for the turn: the same tool with the same arguments is refused without running, while a call with other arguments still runs. Five more failures of the tool after that with no success between them, refusals included, exhaust the whole tool; a refusal feeds neither the note nor the escalation. One tool failing three times in a row with the same non-empty error while its arguments change gets its own note, once, asking the model to read what the error names before another variation; it is never exhausted (`terminal` is exempt, its error being an exit status rather than a cause). The one-way escalation (effort raised to `high` when it was lower, else the `deep` tier) stays for three consecutive failures with three different keys, which is what a model that does not understand the task produces, but such a same-error run holds it back until its fifth failure, so the note always goes first (also when one parallel batch jumps past five); a mixed streak does neither. Every note the engine injects into the turn (these, the time checks, the open-todo, relay and empty-reply nudges, the wrap-up instruction) is also emitted as an `engine_note` event and kept in the run journal as `agent.engine_note`; no client, gateway or `--once` consumer reads it.

**An empty final reply is fine when something was delivered.** A chat or scheduled turn that ends without text after a successful `notify`, `email(action=send)`, `attach_file` or `pdf`, or a silent scheduled job (`ALPI_SILENT_JOB=1` from the scheduler), closes as complete; a detached workgroup turn keeps its handoff nudge. Otherwise the model is re-prompted once; the effort escalation on that re-prompt applies only to attended chat, never under `ALPI_PLATFORM=cron` or in a workgroup dispatch. A reply cut at the output limit before any text (`finish_reason: length`) is the exception: the limit went on reasoning, so its re-prompt asks for a short direct answer and never escalates, which would only spend more; if that one is cut the same way, the turn ends with the cut note as its reply.

**One tool call is bounded.** `ToolExecutor` runs a call under a deadline of `tools.call_timeout_s` (default 600 s, `0` disables), shortened to the soft turn budget left when the scheduler or a workgroup dispatch set one and more than 30 s of it remain (closer to the deadline, and past it, the plain cap applies so wrap-up calls are not cut to nothing). A call past it returns a transient failure (the engine moves on; the tool's thread is left to finish or die with the process) and is journaled as such. Tools that bound themselves declare `call_timeout_exempt` (`ask_user`, `peer`, `research`, `delegate`, `terminal`, `workgroup_post`).

**A shell command is bounded and what it printed survives.** `terminal` runs every command under bash when the host has it at `/bin/bash` or `/usr/bin/bash` and under `sh` otherwise (the same inside both sandboxes; the Docker backend asks the image for bash first), in a session of its own, with no stdin (a command that asks a question reads end-of-file), so one signal reaches everything its shell spawned. A foreground `run` that outlives its `timeout` (120 s by default) has its process group killed and returns the last 8,000 bytes of stdout and of stderr captured until then, with a closing line that says it was stopped; draining the pipes after the kill is itself bounded, because a grandchild that left the session can still hold them. A `background` job writes to one log under `run/bg/`, and `wait`, `status`, `output` and `kill` take its pid: a pid of 1 or less is refused, and a job's log is read only when it sits in that folder. `wait` blocks until the job ends or its `timeout` passes (the same default as `run`), sends the same sign-of-life as a foreground command, stops when the turn is interrupted, and returns the output written since the previous `wait` (the last 8,000 bytes of it, with the offset of what it left out) plus the exit code or the signal that ended it; a job that did not exit 0 is a failed call. The exit code is known only to the process that started the job, which keeps the child per profile home, records the code in the job's `.meta` file and reaps finished jobs when the next one starts; a job another process started is seen ending (a zombie counts as ended) without a code. `output` returns the end of the log, or with `offset` the log from that byte on and the next offset, and never moves what `wait` has read. `kill` signals the job's process group, waits up to five seconds and sends SIGKILL to what is left; for a job another process started it cannot see past the leader, so once that leader ends the rest of the group gets SIGKILL at once. A job's group is signalled only on proof that it is the job's: the leader is still running and is either this process's own child or of the identity its job file recorded (a job file with no identity is trusted in an owner turn, never for a member). A leader that has ended is reported as not running, since its id may belong to anyone by then; what it left behind is handled process by process. When the process that started a job reaps its leader (a `server &` whose shell returns at once), it lists the members still in the job's group and keeps each one's pid and start time in memory, never in the job file: `wait` and `status` then say that the shell has ended and which pids are still running, and `kill` signals each of those by its own pid, only while it still has the recorded start time, with SIGTERM and then SIGKILL after five seconds. While one recorded member is still alive and still in the group, the group is listed again on every such call, so a process that joined it after the shell ended (the server a launcher starts late) is reported and stopped too; once no recorded member is left in the group nothing more is added, and a process that moved to a session of its own is followed only if it was recorded before it left. A pid the system has given to another process is left alone, and a new job never inherits the list of an earlier job that had its pid. The list does not survive a daemon restart, and a job another process started has none. Outside jobs, an owner turn can still send SIGTERM to one pid above 1 that has no job file.

Events emitted to the UI sink: `user`, `reasoning_delta`, `assistant_delta`, `assistant_done`, `tool_start`, `tool_state`, `tool_end`, `usage`, `error`, `done`, `interrupted`. The TUI consumes them; the scheduler subprocess consumes a subset via JSON-lines.

A model-provider failure reaches every surface as one plain sentence, never as the provider's
exception text. `alpi/llm_errors.py` classifies the exception chain (litellm class, HTTP status,
text) into `context_length`, `insufficient_credit`, `auth`, `forbidden`, `model_unavailable`,
`content_policy`, `rate_limited`, `timeout`, `provider_unavailable`, `bad_request` or `unknown`.
The `error` event carries `text` (the sentence), `code` (the class) and `detail` (the redacted,
500-character technical text, also logged and kept in the run journal). `host.chat.send` frames
carry `text` and `code`; `detail` reaches the TUI, `--once` (`[error] text (detail)`, or the
`detail` key of the JSON event) and the scheduler, whose failed-job message reads `agent error:
text (detail)`. ALP peer replies carry only the sentence. Chat-level codes such as `busy` share
the `code` field.

Requests on one WebSocket overlap: each plain request runs as its own task, so replies can arrive in another order
than the requests were sent (clients match them by `id`); a stream and a change of connection policy keep the
socket's order. The per-device limit on requests in flight still counts them: past it a request is refused with
`too-many-requests`. A revoked or evicted device, and a daemon that stops, have the requests in flight cancelled; a
client that just disconnects does not: what it asked for is finished and audited.

The apps put the daemon's own protocol errors in plain words through one shared map,
`common/plainError.mjs` (fixtures in `common/plainError.fixtures.mjs`, exercised by both clients):
`too-many-connections`, `too-many-requests`, `forbidden`, `method-not-found` and the close reasons
`Authorization changed`, `Device authorization revoked`, `WebSocket capacity reached`, plus the
transport failures, become a sentence; anything else is shown unchanged. Both clients retry a call
or a stream refused with `-32029 too-many-connections` once after 1.5 s before showing it.

Host chat forwards `usage` with `context_tokens`; it is non-zero only for the
main completion whose input becomes `Session.last_ctx_tokens`. Side-model usage
still carries accounting fields but cannot move a client's conversation meter.

**Cross-turn resume.** The TUI keeps its engine across messages. A regular host chat turn starts
a fresh engine and a resumed `chat --once` also loads its history from disk. Both paths use
`cli.py::_hydrate_from_path`, as does the TUI when a session is reopened. Editing an earlier
message on the ordinary engine path rebuilds the kept turns in `host/chat.py`.

A saved turn is replayable if it has an assistant reply, a produced file or a successful human
clarification (`session.py::turn_replayable`). On resume the engine reconstructs the user message
with its attachment names and saved host context, eligible question and answer pairs, then the
assistant text with paths to produced files. Other tool results stay in the log. A follow-up edit
can reuse a file path directly. To recover the contents the model has to read the file again.

The system prompt for each turn is assembled in a fixed order (`PART_ORDER` in `alpi/prompt_cache.py`): `AGENT.md` (agent profile — voice, style, identity) → base prompt (`system_prompt.md`, rendered against the tools the profile's schema set holds: its first sentence names only the families present among files, shell, web and schedule, and the Memory, Recall, Web access, Deep research and Skills sections are each left out when none of the tools they name is there (Web access follows `web_search`, `web_fetch` and `web_extract`; Deep research follows `research`); "Working on code", at most 15 lines on reading before editing, checking with the smallest test and leaving git alone unless asked, is rendered only for a profile with both `edit_file` and `terminal` (`_SECTION_NEEDS_ALL`), the `### Running commands` rule (call `terminal` with the literal command) only with `terminal` and the `### Asking the user` guidance only with `ask_user` (`_SUBSECTION_TOOLS`, which drops a `### ` subsection inside a kept section); the prompt is built from the profile's own denies, so a peer or relay turn whose allowlist is narrower still reads the profile's sections; `_SECTION_TOOLS` maps heading to tools) → environment block (host Python and system, workspace, profile home, path rule, and for the workspace or, without one, the working directory: its git branch read from `.git/HEAD`, shown only when the name fits a short safe alphabet, and a fixed line pointing at `AGENTS.md` when that file exists and the profile has `read_file`, whose content is never loaded; the system line adds that `terminal` runs in a Linux container under the Docker backend; a branch switch changes the cached prefix once, and an engine that lives across turns, like the TUI's, keeps the branch it started with) → system time → **platform hint** (per-surface guidance when `ALPI_PLATFORM` is set: `cron`; empty for TUI and the apps) → turn guidance → the self-knowledge rule pointing the model at `alpi_knowledge` (dropped when that tool is denied) → **skills index** (dropped when `skill` is denied) → **profile roster** (default profile only: every other profile on the machine with its `public_bio` and paused state, only the profiles in a scoped member device's `profile_scope`, hand-made directories whose name is not a valid profile name skipped, at most 40, bios cut at 200 characters, scanned for injection like the memory files) → `USER.md` → `MEMORY.md`. A rule is stated once: the pronoun routing between `AGENT.md` and `USER.md` lives in the base prompt's Memory section (the `memory` description keeps the examples), and "persisted content is written in English" lives in the base prompt's Conversation section, not in the `memory`, `skill` or `schedule` descriptions. Providers that need an explicit marker (Anthropic, including through OpenRouter) get LiteLLM's `cache_control_injection_points` on `messages[0]` from `cache_kwargs_for_model`; an `openai`-prefixed model at OpenAI's own endpoint never does (the host is judged as LiteLLM judges it, from `api_base`, `litellm.api_base` or `OPENAI_BASE_URL`), because LiteLLM would turn the marker into OpenAI's explicit mode, which switches off its automatic prefix cache (and the `/v1/responses` bridge drops the breakpoint anyway), so an OpenAI model reads its cache with no marker at all; a gateway behind the same prefix keeps it.

The scheduler (`alpi/scheduler/run.py`) sets `ALPI_PLATFORM=cron` so scheduled jobs run knowing no user is present and that a question or a command needing approval is filed for the owner instead of asked live; a profile without `ask_user` is told instead to say in its reply what is missing and end the run. That overwrite would otherwise erase the deployment runtime, so it also carries `ALPI_DEPLOY_RUNTIME`, which `alpi/runtime.py` prefers: `ALPI_PLATFORM` is the turn origin, `platform_id()` is the runtime, and a job inside a container still reads as Docker. Each fire runs as a subprocess capped at `job_run_timeout(job)` seconds — `job.timeout` if set, else `DEFAULT_RUN_TIMEOUT_SECONDS` (900). `parse_run_timeout` is the one duration contract for `schedule(add|update)`, execution, `schedule list` / `host.schedule.list` (`run_timeout`, or `null` plus `timeout_error`) and the silence watchdog: a whole number of seconds in `[30, 86400]`; booleans, fractions, non-finite and out-of-range values are refused, and a bad stored value fails the fire with `invalid stored timeout` instead of being clamped. Fires of one profile run serially, so a long timeout also delays that profile's other due jobs. The cap is a stuck-process backstop for unattended runs, not the cost guard (`budget.daily_usd` is) and not a hint that jobs must be short; heavy jobs (deep research, multi-step publishing) opt into a longer budget via `schedule(add|update, timeout=…)`. The scheduler passes the child a soft budget via `ALPI_TURN_BUDGET_S` (the cap minus a ~10% reserve, floor 60s); when the engine crosses it, normal jobs get one tools-off best-effort reply and detached workgroup turns get one `workgroup_post`-only handoff. The hard subprocess timeout remains the last-resort kill if finalization itself stalls.

Cron jobs with `no_agent: true` skip the LLM entirely. The `prompt` is shlex-tokenized and exec'd directly (`shell=False`), inside the terminal's OS sandbox when `tools.terminal.sandbox` is on (the job is refused when the sandbox is on and cannot be built); `${ALPI_HOME}` expands to the profile home and the profile's `.env` overrides inherited env keys so skills find their declared `requires_env`. A form-based allowlist enforces that the command is `python[3] [flags] <script>` or `<script>` invoked directly, where `<script>` is an absolute path (normally written with `${ALPI_HOME}`) that resolves to `<home>/skills/<category>/<name>/scripts/…`; a relative path is refused whatever folder it is checked from; the script must exist as a regular file (not a symlink), the only interpreter flags accepted are `-u -B -I -E -s -O` (alone or joined, as `-uB`), so no inline code (`-c`, `-m`, `-Bc`…) can ride in a job, the interpreter is `python`, `python3` or `python3.N` (a bare name, or an absolute path outside the profile home, the workspace and temp folders), resolved on the job's own `PATH` and run by that absolute path at every fire; a refusal names the interpreter, what it resolves to, and says to write an absolute interpreter outside those folders such as `/usr/bin/python3`, which a job needing a pyenv, conda or uv environment inside the workspace must do. The job's `PATH` itself drops every entry that is empty, relative, or under the profile home, the workspace or a temp folder (on macOS the whole `/private/var/folders` tree, which the terminal sandbox lets the agent write), so a bare `python3` resolves only outside them and a script run through its shebang (`#!/usr/bin/env python3`) and everything it spawns never find a program the agent planted there. A job left with no folder at all on its `PATH` is refused before it starts, since an empty `PATH` would search the current folder. Other executables are rejected, at `schedule(add)` and `schedule(update)` time and again inside the scheduler before every exec, so a job stored with a refused shape stops running. Use this for deterministic skills (sync, file processors) — saves both tokens and the agent boot latency per fire.

**A script job can wake a turn.** A `no_agent` job may carry `then`, a prompt. The script runs on the job's schedule with no model call; when it exits 0 and printed something, one agent turn runs with `then` followed by the output, cut at 8,000 characters and wrapped as untrusted tool output. A script that prints nothing costs no model call and files nothing; a non-zero exit is the script failure it always was (`script rc=…`), while a turn that fails after a good script says `the script ran, its follow-up turn failed: …` in `last_run_message`. The `then` prompt passes the same threat scan as any scheduled prompt, before the script runs. With `notify: true` the turn's reply is what reaches the owner, not the script's raw output. That turn feeds the provider pause like any agent run (a quiet script does not), and while the provider is paused the script still runs but its turn is skipped: the fire ends silent with `the script reported, its turn was skipped: the provider is paused` and that output is not kept.

**A job can keep its own thread.** By default a scheduled run starts with no memory of the last one and saves no session. A job with `thread: true` runs on the session `job-<id>`: each run sees the user text and the final reply of its latest 20 runs, and the session is trimmed to those. It is a daemon-owned session like any scheduled run; removing the job removes it.

**A scheduled run can ask and wait.** In a scheduled turn `ask_user` and a caution-class or unreadable `terminal` command no longer end in a fallback or a refusal: the turn files one request under `parked/<request_id>.json` in the profile (0600, at most 50, kept seven days), the tool result tells the model to end the turn, and the run ends ok with `waiting for the owner: …`. The request is announced as an ordinary `clarification.request` or `approval.request` event carrying `parked: true`, `job_id`, `job_title` and `grants`, and it is listed by `host.clarification.pending` / `host.approval.pending` until it is answered or 24 hours pass, across daemon restarts. An answer through the usual `respond` verb (or `alpi schedule answer`) starts one follow-up turn of the same job on the session of the run that asked, with the question and the answer; when the job is running or the profile is paused the follow-up waits for a later scheduler tick, and an answered request whose follow-up never started is picked up after a restart. A follow-up that was cut off mid-run (the daemon stopped, the process was killed) is not run again, because an approval is good for one run: the next tick closes it and reports the job as failed with `the follow-up of the owner's answer was cut off before it finished and was not run again`. An approved command runs once in that turn, and only if it is byte-for-byte the command stored when the owner answered, in the same working directory; a denied one is not run. `always` saves the pattern the daemon itself reads from that command, never one named in the file; `session` counts as `once`, so `grants` never offers it here. Before it publishes a request the scheduler rebuilds it from the fields it accepts (it sets the job, the run, the depth and the dates itself and reads the pattern and severity of a command again), then seals it, and seals it again on each change of state, with an HMAC whose key lives in `secrets/parked.key`: a file that is not sealed is never listed, answered or followed up. The file tools refuse `parked/` for reading and writing, the terminal guard classes a command that names it as a credential path, the same as `config.yaml`, and a terminal command where `schedule` is followed by `answer` is refused, quoted or not (a command that assembles either word (a variable, a substitution, brace or glob expansion, `xargs`) is not caught). What this does not stop is what nothing stops today for `config.yaml` either: with the OS sandbox off, a script the agent writes and runs can read and write any file of the profile, and any local process can call the daemon's socket as the owner. A request nobody answers expires and the job goes on as before; an answer after that is recorded and refused with `late: true`. A run files at most one request: a second `ask_user`, or another command needing approval in the same run, is told that the run already waits and to end the turn. A command a `delegate` subagent tries is filed under the run like the parent's own, and the `delegate` result tells the parent turn that the run now waits and to end. While a request of a job waits, a fire of that job (scheduled or `alpi schedule fire`) runs nothing, its script included, and ends silent as `waiting for the owner: …`. A `once` job is not spent by such a fire: the scheduler passes over it in silence while the request waits, and it runs once the request is answered (after the follow-up of the answer) or expires. A job asks the same thing only once while it waits, a chain stops at three follow-ups, and a command longer than 2,000 characters or carrying something the redactor would hide is refused as before instead of being written to disk (a secret the redactor does not recognise is stored and shown as typed, like any command a live approval shows). When more than 50 requests exist the settled ones go first; a waiting one is never dropped to make room. Workgroup turns still refuse.

### LLM transport (`alpi/llm.py`)

Thin wrapper over `litellm.completion`. alpi only ever imports the package (`import litellm`, then `litellm.utils.X`): a thread that does `from litellm.utils import X` while another is inside the first `import litellm` leaves it half-initialised and the CLI dies with a circular-import error. `stream()` is a generator yielding `{text_delta, reasoning_delta, tool_calls_delta, finish_reason}` per chunk plus a final `{final, tool_calls, input_tokens, output_tokens, cost_usd, finish_reason}` whose `finish_reason` is the last one the provider reported (litellm reports `stop` when a stream closes early, so only `length` proves a cut); the `stream end` breadcrumb logs it. `complete()` is the non-streaming variant (`research`, `delegate` and the background passes); its `Completion.finish_reason` carries the same signal. Both retry a transient failure `runtime.max_retries` times with a jittered backoff (`stream()` only while no visible text reached the consumer, or always for a detached workgroup turn) and both stop one request at `runtime.stream_max_duration_s` with `ProviderStreamDeadline`, which is never retried in place: a request that used its whole allowance is not asked again by the transport, though `is_transient` still reports it as transient so turn-level recovery (workgroup re-dispatch) treats it as an outage. `complete()` takes `rt` like `stream()` and reads the profile's `runtime` config itself when a caller passes none; a caller's own `timeout` wins over the deadline as the HTTP timeout, and the wall-clock deadline holds either way. `_silence_litellm()` runs at import time to mute LiteLLM's startup banner via FD-level redirect (Textual is sensitive to stdout pollution).

Both entry points pass the request through `_with_openrouter_extras` (attribution headers and the usage-cost request) and `_provider_bound`, which adapts it to the other providers. A named Ollama endpoint resolves to LiteLLM's `ollama_chat/<model>` at the server root (`config.resolve_model`), so the call goes to Ollama's native `/api/chat`, the only route that reads a context size; the request carries the `num_ctx` that `ctx_window.resolve` budgets against (the Modelfile's value, else the model's maximum capped at 32,768; one answer per server root, and a lookup that failed is retried after 30 s instead of kept), and the model is entered in LiteLLM's table when it is resolved so no capability check asks a default local server. Ollama streams each tool call whole, one per chunk, so on that route `stream()` gives every call its own slot instead of joining fragments by index, and a stored tool call is sent typed, with empty arguments when its own are not a JSON object, because LiteLLM's Ollama route fails the whole request on one that is not. On a direct Gemini model an effort LiteLLM would refuse for that id is left out instead of failing the turn.

A `chatgpt-plan/<model>` id does not go through LiteLLM. `providers/chatgpt.py` holds OpenAI's Sign in with ChatGPT for open-source tools: a PKCE authorization against `auth.openai.com` with a `127.0.0.1` callback, a client registered at the first sign-in and reused afterwards, an ID token verified against OpenAI's published keys (issuer, audience, expiry, nonce), and one credential record per profile in `secrets/chatgpt.json` (0600, inside the area the file tools never open and the macOS sandbox denies for a home named `.alpi`; the Linux sandbox binds the whole home). The local listener answers only the request that carries the attempt's `state`, so another page or process reaching the port cannot end the sign-in, and the issued client is saved as soon as that request validates, so a failure later in the same attempt does not register alpi twice. The machine's `ext_agent_host_id` lives apart, in the root's `secrets/chatgpt-host`, so a credential moved to another machine never carries it. `access_token` renews the hourly token under a file lock, because refresh tokens rotate and the daemon and a CLI may both hold the profile. `providers/chatgpt_responses.py` turns the chat-shaped request into the one that route accepts (`POST https://api.openai.com/v1/responses` with `store: false` and `stream: true`, the leading system prompt as `instructions`, later system notes as `developer` messages, function tools grouped in one namespace with `strict: false`, the reasoning summary requested, no sampling or length fields) and turns the event stream back into the chunks `stream()` normalises, so the watchdogs, retries and usage accounting are the same: a dropped connection, a 5xx, `server_error` and a rate limit are retried, and a token refused before its expiry is renewed once. Its errors carry OpenAI's code and request id: a reached plan limit and a refused sign-in are never retried and surface as `insufficient_credit` and `auth` with their own sentences, which also opens the provider pause. The apps sign in through four admin-only verbs. `host.providers.chatgpt_begin {profile, port}` starts an attempt whose callback is `http://127.0.0.1:<port>/auth/callback` on the client's side, keeps its state, nonce and PKCE verifier in the daemon for ten minutes or until the profile signs out through the daemon (one attempt per profile) and returns the address to open, without the ID-token hint. `host.providers.chatgpt_finish {profile, callback}` takes the address the browser ended on, accepts it only if it carries that attempt's state, does the exchange and returns the new state, and fails with `superseded`, leaving no session, when the profile signed out while it ran (the registration is gone, or the record's `ended` count moved), so a sign-out during the exchange or the model read is not undone; desktop gets the address from a loopback listener in its Rust side, the phone from the person. `chatgpt_status` and the `provider_chatgpt` object of the profile detail (`signed_in`, `email`, `plan_declined`, `registered`, `models`) say who is signed in and never carry a token; `chatgpt_logout {profile, forget}` ends the session and clears a model that ran on the plan; the apps send `forget`, which also deletes the registration so another account can sign in. `chatgpt_finish` gives a profile without a model the plan's first one and reports it as `model_set`. Both clients open only an address under `https://auth.openai.com/` and send `finish` and `logout` once with a long timeout, because the daemon talks to OpenAI inside them and a second `finish` would find the attempt spent; desktop's wait for the browser is cancellable and a new attempt ends the one before. A client hides the option when the profile detail has no `provider_chatgpt`. The prefix is `chatgpt-plan` and not `chatgpt` because LiteLLM owns a `chatgpt/` provider that starts its own device login when any helper is asked about such an id; capability questions (window, vision, effort) are answered for the matching `openai/` id. A direct Anthropic or Gemini model gets a tool-only assistant turn with no text at all, because LiteLLM turns the stored empty string into a placeholder sentence on Anthropic and an empty part on Gemini. A direct OpenAI model at OpenAI's own endpoint carries `store: false`, because LiteLLM moves a reasoning call with tools to `/v1/responses`, which keeps the response unless told not to. The prompt-cache marker goes to the providers that need one (`prompt_cache.cache_kwargs_for_model`): not to OpenAI at its own endpoint and not to Gemini, which cache a stable prefix by themselves; on Gemini the marker would list and create a billed cache object before every call. Each ChatGPT plan request carries `prompt_cache_key`, a hash of the system prompt and the first user message: the same through a conversation while both stand, so the provider's cache is hit from one step to the next; a model that refuses the field is asked again without it. A direct `openai/…` model with no custom endpoint gets the same key through `extra_body`, unmeasured.

### Memory (`alpi/memory.py`)

Three files: `USER.md` (facts about the user), `MEMORY.md` (env quirks, commands, incidents), `AGENT.md` (the agent's own profile — tone, style, identity, language). `§` entry delimiter, char limits `USER_CHAR_LIMIT = 3000` / `MEMORY_CHAR_LIMIT = 5000` (see `alpi/memory.py`; `AGENT.md` is free-form prose with no cap: `AGENT_CHAR_LIMIT = 12000` is an advisory budget behind the usage percentage, the consolidate hint and the ops digest's memory-pressure line, the whole file always reaches the prompt). Dedup has two outcomes (`memory._match_entry`). A **repeat** is an entry whose text is inside an existing entry word for word (case and trailing punctuation ignored, accents only on Latin letters): it reinforces and is not written, since nothing is lost. A **similar** entry is a guess: text inside an existing entry that is not whole words (`port 80` in `port 8080`, an unspaced script), an existing entry inside the new one, or 70% of the smaller entry's content words shared. It is not written either, but the tool answers `NOT ADDED`, quotes both entries and takes `distinct: true` on a second `add` to store a different fact. The set of writes skipped without `distinct` is the one the overlap rule always skipped; what changed is that the model is told. The flag counts only for a text the tool already refused as similar in the same process (`tools/memory.py::_refused`), so a model that sets it by habit, or the post-turn reviewer, which never sees a tool result, writes nothing extra. The cross-file check honours it the same way, and `alpi memory promote` uses it for a candidate approved one by one, not under `--apply-all`. `AGENT.md` stanzas match by the similar rule and are refused. `.bak` snapshot before every mutating write. Approach C: every mutating call returns the full current state of the target file so the agent sees its own write in the same turn.

**v2 quality metadata.** Each entry carries a trailing `<!-- alpi-meta conf=... captured=... reinforced=... -->` comment that is stripped before the entry reaches the system prompt. `conf` is `low` / `normal` / `high` (default `normal`). A repeat or a similar write reinforces the entry it matched (bump `reinforced`, upgrade `low → normal` at ≥ 2) instead of appending a paraphrase. Low-confidence entries with zero reinforcements expire after `LOW_CONFIDENCE_MAX_AGE_DAYS = 30` (constant in `alpi/memory.py`; keep it fixed unless operational traces justify tuning). The memory tool's safety scanner (`scan_memory_content`) keeps only the skill scanner's prompt-injection, literal-secret and runnable-payload patterns (`_MEMORY_LABELS`: common forms of piping or decoding to an interpreter, env dumps, secret env sent by curl/wget, exfiltration webhooks, socket and `/dev/tcp` shells, fork bombs, `rm -rf` on home), so a fact naming `.zshrc`, `crontab`, `~/.ssh` or `ngrok` is stored while a payload `AGENT.md` would carry into unattended turns is not, and adds invisible/bidi unicode detection (U+200B–200F, 202A–202E, 2060, 2066–2069, FEFF) to block Trojan-Source vectors; `_operational_warning` surfaces non-blocking warnings when a write looks like session state (`chat_id`, `session_id`, ISO timestamps).

**Batch writes.** `memory(action="add", entries=[...])` accepts a list of entries for the same target in a single call. Each entry runs through cross-file and same-target dup checks independently; entries that collide are skipped with a per-line note, the rest land in one write. Replaces the pathological pattern of one `add` call per fact (16 calls in a single turn observed in real sessions).

**Post-turn reviewer.** When `memory.review_interval > 0` (default 0 = off), `alpi/review.py` spawns a daemon thread after each turn that snapshots the user/assistant text and asks the LLM whether anything durable should be added. The reviewer is constrained to `memory(action="add", ...)` — never `replace`/`remove` — to prevent it from deleting unrelated entries on a bad pass.

**Promotion queue (`alpi/promotion.py`).** Auto-compaction never writes to `USER.md` / `MEMORY.md` / `AGENT.md` directly. After every fired compaction the engine runs a second short LLM call against the summary (system prompt `CANDIDATE_PROMPT`) and pushes any durable facts as **candidates** into `<home>/memories/promotion_queue.jsonl`. On enqueue, each candidate is annotated with the same preview warnings the memory tool computes at write time — operational-state heuristic, cross-file duplicate check, safety scan. The queue is bounded (`MAX_PENDING = 200` per profile) and pending entries expire after `MAX_AGE_DAYS = 30`. Per-record fields in the JSONL: `id` (8-char hex), `created_at` (unix ts), `source` (`compaction` | `reviewer` | `manual`), `session_id`, `model`, `target` (`USER.md` | `MEMORY.md` | `AGENT.md`), `text`, `confidence` (`low` | `normal` | `high`), `warnings` (list of strings).

Two memory tool actions surface the queue, both safe for the agent to call: `promotion_list` (read-only) and `promotion_discard(id)` (drops a candidate without writing). **There is no agent-callable apply.** The only path that writes to durable memory from the queue is the CLI `alpi memory promote` — interactive review with `[a]pply / [d]iscard / [s]kip / [q]uit` per candidate, plus `--apply-all` / `--discard-all` for unattended sweeps. This keeps the human-in-the-loop gate genuine: the agent cannot promote facts on its own regardless of how the prompt is framed. If the underlying memory add fails (safety scan, duplicate), the candidate stays in the queue so the operator can fix and retry.

### Path resolution (`alpi/tools/_paths.py`)

Single entry point `resolve_path(path)`:

1. `expanduser()`.
2. Relative paths root at the active workspace (`cfg.workspace` or `cwd` fallback).
3. Resolve symlinks.
4. Reject if the resulting path matches any sensitive-path entry (denylist below) — `ValueError`.

Denylist: `/etc/`, `/boot/`, `/sys/`, `/proc/`, `/usr/lib/systemd/`, `/System/`, `/private/etc/`, the docker sockets, `~/.ssh/id_*`, `~/.ssh/authorized_keys`, `*_key`, `*_ed25519`, `*.pem/.p12/.pfx`, `~/.aws/{credentials,config}`, `~/.gnupg/`, `~/.netrc`, `~/.npmrc`, `~/.pypirc`, `~/.pgpass`, `~/.config/{gh,gcloud}/`, shell rc/login files (`.bashrc`/`.zshrc`/`.zprofile`/…), `~/Library/Launch{Agents,Daemons}/`, profile `.env`/`config.yaml`, and skill `secrets/` dirs. Both pre-resolve and post-resolve forms are checked (macOS `/var` → `/private/var` symlink case).

On top of that denylist, `_always_private_area` applies to every caller, admin turns included: read and write are refused under a profile's `secrets/`, `alp/secrets/` and `host/` (except reads under `host/attachments/`, where staged chat uploads live), and write is refused under `schedule/`, `memories/`, `logs/`, `runs/`, `sessions/`, `recipes/` and `alp/peers.yaml`. The error for `memories/` and `schedule/` names the owning tool (`memory`, `schedule`). The member fence (`private_areas_fenced`) runs first and keeps its wider list and its own message; inside `host/` it opens, for reading only, the uploads attached to the running turn of a remote device that the caller's own connection staged (`_own_upload_path`: the caller's source is `remote`, the resolved path is one of the turn's attachments, and `caller_owns_upload` accepts the `.owner` marker of its staging folder, never the marker itself). The engine clears the turn's attachments when the turn ends, so the opening ends with it. `is_read_denied` applies the read half, so `search` never returns those files.

**`edit_file` refuses the edit that breaks a file, not the file that was already broken.** The syntax check for `.py`, `.json`, `.yaml` and `.toml` runs on the result and, when it fails, on the text before the edit: the edit is refused only if that one parsed, and an edit that leaves a broken file broken says so in its result. An `old_string` that is not found keeps the error `old_string not found`, which is what the repeated-failure logic keys on, and adds a hint to the output: the first line of `old_string` the file does not have, with the line that differs from it only in whitespace or, failing that, the closest line and its number.

**`read_file` speaks in the numbers it prints.** Lines are numbered from 1, only `\n` ends one (as for `search` and `edit_file`), and `offset` is the number of the first line wanted (0 is read as 1). A read that does not cover the whole file ends with `[lines a–b of N]` and, when lines remain, the offset to continue from; an offset past the end says how many lines the file has. The read stops at a whole line before the per-result budget would cut it, so that closing line is never the part that is lost. A folder returns its entries, folders first, 200 at most, each filtered through the sensitive-path denylist; an entry that cannot be examined is listed by name.

**`search` sees a project's hidden files and never the inside of `.git`.** Both modes run ripgrep, falling back to a stdlib walk, and drop the noise folders (`.git`, `node_modules`, `.venv`, `build`, `dist`, caches) unless `include_noise` is set. Hidden folders are entered, except when the root is the user's home folder or above it, where they are other tools' credentials and caches; a dotfile the pattern names is still listed there. In file mode the pattern and the exclusions go to ripgrep with the same flag (`--glob`), because every `--iglob` is applied after every `--glob` and a matching glob un-hides a file: an `--iglob` pattern would outrank the exclusions and `*` would list the inside of `.git`. Case-insensitive matching is folded into the pattern (`*.py` becomes `*.[pP][yY]`), so the exclusions stay exact, and ripgrep runs from the root, since it reads a glob with a slash against its working folder. In content mode the pattern goes after `-e` and the root after `--`, so a pattern that starts with a dash is never read as an option. Content mode takes `context` (lines around each match, printed as `path-line-text`) and `files_only` (`path:count` per file). A result cut at `limit` ends with how many files or matching lines were left out, counted with a second `rg --count`. A folder ripgrep cannot read costs a closing note on a line or file listing, not the matches found elsewhere; a root that does not exist is an error. Every result is filtered through the sensitive-path denylist.

`suggest_similar_paths(target)` lists the parent directory and fuzzy-matches siblings by basename substring/prefix. Used by `read_file`, `edit_file`, and `search` to turn dead-end errors into actionable suggestions.

`alpi/tools/_lint.py::lint_content(path, content)` runs a parser-based syntax check before every `write_file` / `edit_file` lands on disk. Parsers by suffix: `.py` → `ast.parse` (stdlib), `.json` → `json.loads` (stdlib), `.yaml`/`.yml` → `yaml.safe_load_all` (PyYAML, already a dep; every `---` document is parsed, so Spring and Kubernetes multi-document files pass and a broken later document is reported at its line in the file), `.toml` → `tomllib.loads` (stdlib on every supported Python version). Other suffixes pass through. Failures return a one-line error with the source line/col and the write is refused — the original file (if any) is untouched. Catches the class of bug where a malformed `jobs.json`, `config.yaml`, or skill script silently breaks a downstream consumer.

`alpi/secrets_io.py::safe_write_secret(path, content, mode=0o600)` is the canonical write path for any credential file. It uses `tempfile.mkstemp` (O_EXCL + 0o600 at creation, random unique name in the target dir), then `os.replace` onto the target — no TOCTOU window where the file exists at umask perms, and a stale `<target>.tmp` lingering at looser perms cannot compromise the write because the helper picks a fresh random name. Used by `model_selector._atomic_write_env` (.env writes), `mail/gmail_auth._save` (gmail token), `alp/pending.save` (pending-peers yaml), and `alp/keys.create` (ALP private key). `open_private(path, truncate=False)` is the append (or truncate) counterpart for logs and JSONL stores: it opens 0600 and tightens an existing looser file. The subsystem and daemon loggers (`_log.PrivateRotatingFileHandler` + `RedactingFormatter`), the replay sidecar, `outputs.jsonl`, `host/events.jsonl` and `alp/turns.jsonl` write through it after `redact()`.

`edit_file` reads the target without newline translation and searches a copy with plain `\n` endings for `old_string` (its own endings made plain too), because `read_file` shows lines without theirs; one line ending in the file never stands for two in the search, and the search is linear in the file. Offsets map back to the file, so everything outside the match stays byte for byte. The `\n` and `\r\n` of `new_string` are written as the first line ending at or after the start of the match, else the last one before it, else `\n`; a lone `\r` is written as given. An ending that would fuse with the one beside it (a `\n` after a lone `\r`) is written as another kind, and an edit that cannot avoid the fusion is refused. The lint gate sees the content with plain newlines. The edit is staged in a hidden temporary sibling (`.<first 64 characters of the name>.<random>.tmp`, 0600), flushed to disk, given the target's owner, group and permission bits through its descriptor, and atomically replaces the target before the mutation is recorded, so the path gets a new inode on every such edit: a process that holds the file open, or a container that mounts that one file, keeps the old content until it reopens it. A failure while staging (a full volume, a quota, an I/O error) is reported and leaves the original whole. The target is written in place instead, not atomically, when a replacement would not keep what the path is: it has other hard links, BSD flags, extended attributes or an ACL (`os.listxattr` on Linux, where the SELinux label alone does not count and an NFSv4 server that lists `system.nfs4_acl` on every file means always in place; the C library's `listxattr` and `acl_get_file` on macOS, where `com.apple.provenance` alone does not count because the system puts it on whatever a downloaded app creates), the parent directory takes no new entry (`EACCES`, `EPERM`, `EROFS`, `ENAMETOOLONG`), the staged copy cannot take the owner or does not end with the mode, or the replacement is refused (`EBUSY` on a single-file mount, `EXDEV`, `EPERM`, `EACCES`). A path that is not a regular file, is not text in the process encoding or is not writable by the process is refused with its reason. No `.bak` is created.

`write_file` overwrites an existing file through that same write path, so the file keeps its owner, mode and other hard links and falls back to an in-place write under the same conditions; it refuses a file the process may not write and a path that is not a regular file, and it overwrites a file that is not text (what the file held is read only for the change record). Content is written as UTF-8 bytes exactly as given, on every platform. A new file is staged beside its path and moved into place with the process's default mode. Every failure, from a full volume to content that is not valid text, comes back as a tool result; one that happens during an in-place write says the file may now be empty or incomplete, because that write is not atomic. A read-only file is refused by its mode bits as well as by access, so the refusal also holds for root. Where the profile is fenced (`tools.write_paths`, a member device, a peer), a file with another hard link is refused: written in place it would change a name the fence never checked.

### Tool registry (`alpi/tools/__init__.py`)

`register(cls)` adds a `Tool` subclass to the dict, `schemas()` emits the OpenAI function-calling shape, `execute(name, args)` runs by name with full error capture. The registry is assembled from the sibling tool modules in `alpi/tools/__init__.py`, including the Playwright-backed `browser` tool. `knowledge` registers first so durable user/workspace recall has one canonical surface.

`tools.deny` takes whole tools (`terminal`, `github__*`) and single actions (`knowledge:ingest`, `knowledge:*`). A denied action leaves the tool's `action` enum, and the parameters only that action reads leave with it when the tool declares `action_parameters` (`knowledge` does: a search-only profile sees `action`, `query` and `k`; `skill` does: a profile that may only run, view and list skills, which is what denying `terminal` or `write_file` leaves, sees `action`, `name`, `args` and `file`, not the authoring parameters a cheap model would fill in place of `args`; the same pruning follows a peer's `tools.allow` and the member fence, whatever narrowed the action list); a tool whose every action is denied is dropped. The executor refuses a denied action, and any spelling of `action` outside the trimmed enum, naming the ones still allowed, so a stale context cannot reach it. Denying `write_file` also denies `pdf`, and denying `write_file` or `terminal` denies every `skill` action that writes skill files (`create`, `edit`, `patch`, `add_file`, `remove_file`, `delete`, `reset_state`, `set_meta`): a skill's scripts run through `skill run`, so authoring one would write and run code past the deny. `run`, `view`, `list`, `validate`, `test` and `invoke` stay, so a profile keeps the skills its operator installed, and the refusal says why. `tools.write_paths` lists the folders a profile's file tools may write in (relative entries root at the profile home): `resolve_path(for_write=True)` refuses any resolved path outside them for every caller, before the workgroup phase scope is checked; `knowledge` checks its bundle root the same way before `ingest`/`maintain` write and skips the `index` repair outside them; a non-empty list denies the same `skill` authoring actions. `tools.read_paths` is the same limit for reading: `resolve_path` refuses a read outside the folders, `edit_file` asks for both, `knowledge` checks its bundle root for every action, `is_read_denied` hides what a listing, a search or a similar-name hint would show from outside, and the files attached to the turn stay readable. `terminal`, MCP servers and installed skill scripts are outside both. Schemas are paid on every cold prefix, so a tool description carries its operating rules and points manuals (layout, conventions, examples) at `alpi_knowledge`; `tests/test_tool_schemas_cacheable.py` caps the total.

What `browser` returns after every action is a view built by `tools/_browser_view.py` from one page-wide `page.aria_snapshot(mode="ai", boxes=True)`, which is why `pyproject.toml` requires playwright 1.64 or later. That snapshot gives every element a ref (`e12`, or with a frame and navigation prefix such as `f2e12`) and includes the content of iframes. Playwright resolves a ref only against the latest snapshot it took, and a locator-scoped snapshot makes it forget every ref outside that locator, so the tool only ever takes page-wide snapshots and does its filtering on the text. The view drops link URLs, bounding boxes and unnamed `generic` / `group` / `rowgroup` wrappers, and prints a ref only on what can be acted on (an interactive role, or an element with a pointer cursor). A page whose view fits 12,000 characters is returned whole; a longer one is reduced to the elements that intersect the viewport, under a `view: screen N of M` line counted in scroll steps (`scroll` moves 80% of the viewport, so consecutive screens overlap). An iframe on screen brings its whole content, because boxes inside a frame are relative to that frame, and a row with no box or an empty one follows its parent. A single line is cut at 4,000 characters, and a screen that still exceeds the cap is cut at a line and says how many lines were left out. The screen count follows the document's own scroll: an application that scrolls an inner container is shown as it is on screen, and `find` reaches the rest. `find` searches the whole snapshot, frames included, and returns up to 40 matches with their refs and, for links, their URLs.

The snapshot is text a page partly controls, so the parser is strict about it. Lines are split on the newline only, because an accessible name may hold U+0085 or U+2028. Playwright single-quotes a whole line when the name holds a YAML-special sequence such as `: `, and the parser unwraps it. Ref and box are read only from the attribute run right after the name, never from the name or the trailing text; in everything printed, `[ref=` inside page text becomes `[ref:` and control and line-break characters become spaces; the title, tab titles, dialog messages and download names in the header are reduced to one line. The viewport size comes from Playwright, and a scroll position the page reports as anything but a finite, non-negative number means the view is built without it.

`click`, `hover`, `type`, `select` and `upload` take a `ref`. Before acting the tool takes a fresh snapshot and refuses a ref that is not in it, with the current view, instead of waiting for an element that left the page; it also refuses any target when the active tab is not the one the last view showed, so a tab that opens late cannot receive a ref chosen elsewhere. `role` + `name` (and `text` for `click` and `hover`) are still accepted: they are matched against the snapshot, an exact name wins over a partial one, and when several elements remain the call fails listing each with its ref and touches nothing. `click` does not wait inside Playwright for the navigation it starts; after any action the view is taken when the tab is quiet: no navigation of its main frame pending, no `xhr` or `fetch` request started by that action still in flight, and two snapshots 150 ms apart equal, for 2 s at most. A navigation still pending after 10 s is given up: the result carries the URL, the notes and a line saying there is no view yet, and nothing else, because Playwright holds every call into a page (snapshot, title, script) until its pending navigation ends. For the same reason a snapshot is first tried for 5 s; a tab that is not loading gets the full 30 s on the second try, so a very large page is slow rather than unreadable, and a `snapshot` asked while the tab is still loading answers with the same no-view line. Content a page renders on a bare timer is not waited for; `wait` polls the snapshot for a text for up to 15 s. What the page did on its own is listed above the view, and returned with the error when the action fails. A dialog is dismissed unless the action carries `dialog: "accept"`, and its note is recorded before it is answered. `press` and `scroll` are refused like a ref when the active tab is not the one last shown; `find` prints the same header as a view and counts as one. A page the site opens becomes the active tab, the view lists the tabs when there is more than one, `tab` switches by number, and when the active tab closes the one that opened it is active again.

Each profile has its own browser session. One Chromium process serves the whole daemon on a single thread, started under a lock so two profiles that use the browser first at the same moment still share it, and every profile home that uses `browser` gets its own Playwright context in it: its own tabs, cookies, storage and cache, and its own pending downloads and trace. An action is served for the home of the turn that called it. Page events arrive whenever any call pumps Playwright, so one may arrive while another profile is being served: a popup, a request, a download or a dismissed dialog is then recorded in the session it belongs to, and its note is reported by that profile's next result that prints a view (a session keeps its last 20 notes). `close` and `logout` end the caller's context only, and Chromium stops when the last one closes. A session's cookies are saved to its home's `browser/state.json` (0600, written atomically) after every successful action that changed them, so a login survives a killed process; the rest of its storage is read on `close`, when the daemon stops (`serve_all` closes the browser itself after the workers, because under PID 1 the daemon is a forked child that ends with `os._exit` and runs no exit hook) and when any other process exits normally, and carried over in between, because reading it costs a hidden page for every origin the session ever visited. The exit hook is registered after Playwright is imported: exit hooks run last-registered first, and greenlet's own hook ends the sync API. The browser thread is a daemon thread for the same moment, when a thread pool already refuses work. A saved session that cannot be read, or that Chromium does not accept, is moved to `browser/state.json.unreadable` and the profile starts signed out with a note; a `state.json` that is a symlink is moved the same way, unread. A session file without the `per_profile` mark was written while every profile shared one session, so whose sign-ins it holds is unknown: it is moved to `browser/state.json.shared`, never loaded. `logout` deletes the session file and both set-aside copies, and fails, naming the file, when one of them is still on disk afterwards. When Chromium or the Playwright driver has died, the next action of any profile drops every session and starts the browser again, and each profile is told on its next use; saved cookies are kept. `Browser.is_connected` stays true when only the driver died, so an action that fails with a closed target or connection probes the browser with a throwaway context, and that action reports the failure. The cookies are not read after an action that failed, because that read has no timeout and a frozen Chromium would hold the one browser thread. The file tools refuse that file to every caller. `tools.browser.allow_local`, the trace folder and the download folder are read in the caller's context, because the browser thread carries none.

A download is saved only when it comes from the tab that received the last `click` or `press`, or from a tab opened since, or when it is the answer to a `navigate` to the file itself; and never when the turn may not call `write_file` (the profile's `tools.deny`, the dispatch denies or the caller's tool policy). A click or key press arms its tab once it has gone through, and `navigate`, `back` and `tab` disarm every tab; each of those five first settles what is already pending under the rule in force until then. So a download a page starts by itself before any click, or in another tab, is cancelled and reported, not credited to the next action; one the armed tab starts later, a countdown for instance, is saved by whichever action runs next. Chromium writes `<guid>.crdownload` into a private temporary folder and renames it when complete or removes it when the transfer fails, which is the only completion signal that does not block, so the tool polls that folder, which every profile's context shares, for the files of its own downloads only: a file above 50 MB or unfinished after 60 s is cancelled. A finished one is copied to the workspace's `.browser-downloads/` under a sanitised name (no directories, no leading dot) created with `O_EXCL`, so it never overwrites. `upload` resolves its `path` through `resolve_path` in the caller's thread, so the read denylist and the member fences apply to what can be sent to a site; the download folder and the `write_file` check are evaluated in the caller's context for the same reason, since the browser runs on its own thread. The URL guard is a context-level route, so it sees the first URL of every request in every tab and frame; Playwright does not call it again for the target of a redirect.

The interactive `browser` can record its own context with `trace_start` before navigating and `trace_stop` after the workflow. Navigation, form fills and clicks keep the same cookies and recording; capture does not replay the workflow in a separate browser. Trace files under the workspace's `.browser-traces/` contain bounded request/response metadata, sanitised JSON projections and action outcomes, with checkpoints after actions. No headers, cookies, form values or query values are stored; URL path segments that contain a digit or a symbol are masked, plain-word segments are kept. Financial values and enumerated states survive; other body values use per-recording keyed references. Unknown or excessive response lengths omit bodies explicitly. A complete trace requires successful navigation, no failed actions, no pending, failed or error-status (4xx/5xx) document/API requests, no trace truncation or write error and a visible confirmation checked by exact accessible role/name on stop. This proves those observations, not hidden server correctness. Closing the browser during recording saves an incomplete trace. Existing browser network and workspace guards still apply.

A tool's `check()` is what keeps `schemas()` honest: an unavailable tool is never offered to the model, so the probe has to test the thing that actually fails at call time, not a proxy for it. A probe also covers setup: `email` needs a configured account, `peer` a peer pinned in `peers.yaml`, and `workgroup_post`, `workgroup_file`, `workgroup_search` and `index_workgroups` a profile that hosts or is subscribed to a workgroup, or a turn the daemon dispatched from one (`ALPI_WORKGROUP_DISPATCH`, `ALPI_WORKGROUP_MEMBER_TURN`). Those tools set `setup_gated`, so `alpi doctor` lists them as information and the digest leaves them out instead of warning. Answers are cached for 60 seconds per tool and per profile home, since one daemon serves several profiles, and the engine renders its system prompt with its own home bound for the same reason. A write of `config.yaml`, `peers.yaml`, the subscriptions or a workgroup's `meta.yaml` drops the cache of the process that wrote it (`home.forget_tool_availability`), so setup done through the daemon shows on the next turn and setup done by another process within a minute. The workgroup probe tests existence only (`alp/workgroups/*/meta.yaml`, then the subscriptions), so one unreadable workgroup never hides the tools from the healthy ones. `browser` is the cautionary case — probing only `import playwright` advertised the tool on every slim Linux image, where playwright downloads the browser on demand and then cannot launch it because the distro never installed Chromium's load-time libraries. It now `dlopen`s one soname per Debian package family (`_CHROMIUM_SONAMES`, Linux-only, ~2 ms when they are absent) and reports the missing set plus `chromium_deps_command()` — a `uvx --from playwright==<the installed version> …` invocation: `uvx` because `uv tool install` links only alpi-agent's own entry points and a bare `playwright` is not on `PATH`, pinned so the repair resolves the playwright alpi runs.

The image installs exactly the versions `uv.lock` records (`uv export --frozen`, then `pip install --require-hashes --no-deps`, and the project itself with `--no-deps --no-build-isolation` on the locked setuptools), so its playwright is the suite's; `scripts/check_image_lock.py` compares every installed version with the lock in the `image` job of `pull-request.yml` and before `publish-docker.yml` pushes. The system libraries still cannot be held to that list by a unit test, so `docker/Dockerfile` derives the packages from its own playwright (`playwright install-deps chromium-headless-shell`) instead of carrying a hand-written copy, and `publish-docker.yml` launches the real headless shell in the built image before anything is pushed. `pyproject.toml` keeps playwright below 1.65: from that release the driver's own `node` needs `libatomic.so.1`, which the base image lacks, so `install-deps` cannot even start. `ensure_chromium()` installs with `--only-shell` because `chromium.launch(headless=True)` runs `chrome-headless-shell`; the full Chromium build was never used, and `_wanted_chromium_dirs()` now tracks only the shell so an existing profile's stale full build is pruned (~640 MB reclaimed per profile).

### Knowledge recall (`alpi/core/` + `alpi/tools/knowledge_base.py`)

Per-profile semantic search over synthesized user/workspace knowledge. The
source of truth is Markdown under `<workspace>/knowledge/`; SQLite under
`<home>/knowledge.sqlite` is only a rebuildable derived index. Raw source files
and attachments are read only as inputs for synthesis; alpi does not copy them
into a durable documents store.

- `knowledge_search(query, k=5)`, the same as `knowledge(action="search", …)` — hybrid sqlite-vec + FTS search over knowledge pages; page-level results with `path`, `title`, `type`, `tags`, `updated_at` (the page's frontmatter date as `YYYY-MM-DD`, empty when it is not ISO), `snippet`, `score`, `links`. The index holds one bundle and says which. Only `query` is searched: a search without it is refused with the call to resend, even when text arrived in another parameter, so a misplaced argument never runs as a guessed search. The one exception opens a result: no `query` and a `path` that names a Markdown file inside the bundle the index holds, or the default bundle when nothing is indexed (relative to the bundle, to the workspace, or absolute), returns `{path, content}`, including `index.md`, `log.md` and a page the indexer could not parse; with a `query`, such a `path` leaves the bundle root alone. The ingest-only flags (`force`, `apply`, `ocr`) carry no schema default. Use `alpi_knowledge` for questions about alpi itself.
- `knowledge(action="ingest", …)` — the explicit learn path: resolve a file or a current-turn attachment, extract text (PDF / DOCX / EPUB / HTML / text, OCR on request), have the LLM synthesise durable Markdown pages, update `index.md` and `log.md`, lint, refresh the index. The raw file is not copied. The synthesiser reads the first 12,000 characters of the source; ingest and maintain results carry `source_budget {available, used, truncated}`, and the same object is in the prompt so a cut source is not presented as whole. A DOCX keeps its tables in document order, one line per row with cells joined by ` | `, empty rows skipped and a merged cell read once.
- `knowledge(action="maintain", …)` — LLM-wiki maintenance: every proposed page is validated before any is written, an existing page is replaced only when the synthesiser saw its full body, and the result reports `bytes_before` / `bytes_after` so a legitimate shrink is visible.
- `knowledge(action="lint", path?)` — required `index.md` / `log.md`, minimal frontmatter (`type`, `title`, `tags`, `updated_at`, `sources`), relative links, orphan pages.
- `knowledge(action="index", path?, force?)` — incremental by a sha256 fingerprint of each page's text (stored in `okf_files.fingerprint`, added in place to an older index): a page whose fingerprint is unchanged is skipped even when its mtime moved, a page whose text changed is re-embedded even when its size and mtime did not, and a page whose chunks are unchanged but whose metadata moved (tags, type, `updated_at`, `sources`) is refreshed without calling the embedder (`refreshed_pages`); `force=true` rebuilds the `okf_*` table family inside one transaction and is the only way to retarget the index at another bundle.

Supported ingest formats: markdown / text / source / configs (stdlib read),
HTML (`html2text`), PDF (`pypdf` for text-layer, RapidOCR fallback when
`ocr=true` and pypdf extracts < 50 chars), DOCX (`python-docx`), EPUB
(`ebooklib`), images (`PIL` + RapidOCR — only with `ocr=true`). OCR backend is
`rapidocr-onnxruntime` (ONNX port of PaddleOCR, no torch dependency). The
PDF/image/OCR extraction primitives live in `alpi/extract.py` and are shared
verbatim with the chat-attachment path (`alpi/attachments.py`); the DOCX/EPUB/
HTML readers and the chunker live in `alpi/tools/workspace.py`, a support
library, not an agent-facing recall surface.

**Shared store primitive (`alpi/core/store.py`)**. `open_store(home)` returns a `sqlite3.Connection` with the sqlite-vec extension loaded. Designed to host other shapes later (workgroup search, future entity memory) — they bring their own table schemas.

**Embedder (`alpi/core/embed.py`)**. `Embedder` Protocol; default `FastembedEmbedder` wraps the ONNX export of `sentence-transformers/all-MiniLM-L6-v2` (384-dim, ~90 MB, no torch). Numerically equivalent to the original sentence-transformers checkpoint but ~10× lighter at runtime. Lazy-loaded under a `threading.Lock` so concurrent first-touch calls serialize on a single model instance instead of racing.

The bundle uses minimal YAML frontmatter, relative Markdown links,
and required `index.md` / `log.md`. It is never auto-injected into the system
prompt; access happens only through `knowledge` tool output.

Links resolve relative to the page holding them, the way GitHub, Obsidian and VS
Code resolve them, and that is the only form alpi writes. The link graph reads
more than it writes: bare, angle-bracketed and percent-encoded destinations,
`[[wikilinks]]` (by path, or by page name when it is unambiguous) and CommonMark
reference links, while links inside fenced blocks or code spans are examples, not
edges. `maintain` also repoints a proposed link that is written from the bundle
root onto the page it plainly means. Two rules are alpi's own rather than
Markdown's, and are the usual reasons an imported vault fails `lint`: every page
needs an inbound link, and the `type` frontmatter key collides with Hugo's
reserved layout key if the same tree is published with Hugo.

### Session recall (`alpi/tools/recall.py`)

Recall over **past conversations**, the conversational-memory peer of knowledge recall, in three layers: lexical find (`session_search`, term counts over `sessions/*.json`), exact browse (`session_read`, no model call), and opt-in semantic search (`index_sessions` / `recall_sessions`) for fuzzy "when did we discuss X / what did we decide about Y".

- `session_search(query)` — lexical first layer; returns the tail thread of matching sessions, active session excluded.
- `session_read(session?, phrase?, start?)` — browse layer, no embedding/LLM call: lists recent sessions, or opens a windowed turn slice around an exact phrase or `start` index (paged). Pairs with `session_search` (find → open the window).
- `index_sessions(force?)` — **opt-in** (sessions are never auto-indexed): walks `<home>/sessions/*.json`, builds a per-turn transcript (`user:`/`alpi:` lines), chunks + embeds with the same `core/embed.py` + sqlite-vec primitives as the knowledge index, into a **separate table family** (`session_files` / `session_chunks` / `session_vec` / `session_meta`) in the same `knowledge.sqlite`. Incremental (mtime/size skip); the active session is excluded. A pass — incremental, `force`, or the rebuild an embedder change triggers — runs in one write transaction, so a failure part-way leaves the previous index searchable, and readers keep seeing it until the new one commits. A session file that cannot be read stops a forced or embedder-change rebuild, keeping the previous index; an incremental pass skips it and keeps its old rows.
- `recall_sessions(query, k=5)` — cosine MATCH → `[{session_id, when, snippet, score}]`, active session excluded. Index rows carry the session's `connection_id` and `device_id` (an index built before either column is migrated in place, device ids backfilled from the session files before the first query; a versioned `device_backfill` count of device-less rows in `session_meta` commits with the backfill, so an interrupted pass, a completed legacy backfill or rows written by an older alpi rerun it without rebuilding embeddings; a session whose file cannot be read is stored as `?unverified`, which no device matches under `session_scope: device`, and is retried on every query, without writing while it stays unreadable, until the file reads; a query that cannot migrate fails instead of answering unfiltered), and results pass the same `can_read_session` check as `session_search` (the widening search stops at sqlite-vec's k limit of 4096), so a member sees its connection and a device under `session_scope: device` its own and deviceless sessions.

**Forgettable.** Recall is a derived view, so forgetting is real: deleting a session (`host.sessions.delete` → `host/sessions.py::delete_session`) purges its rows via `recall.forget_session`, and `index_sessions` orphan-sweeps any tracked session whose file is gone. No auto per-turn injection — retrieval is explicit, like the workspace tools.

### Workgroup transcript search (`alpi/tools/workgroup_search.py`)

The third retrieval surface on the same store: semantic search over **hub-owned** workgroup transcripts. Workgroups are hub-owned by design, so this is **profile-local and hub-only** — the hub decrypts its own transcript and indexes it; there is no cross-peer / federated search and no global "search all my peers' workgroups". Two tools:

- `index_workgroups(workgroup_id?, force?)` — **opt-in**: decrypts each hub-owned transcript via `host/workgroup.py::decrypt_transcript` (key-history aware, so posts written before a rekey still index), groups consecutive posts into ~2 KB chunks tagged `[seq · ts · author]`, embeds, into a **separate table family** (`workgroup_files` / `workgroup_chunks` / `workgroup_vec` / `workgroup_meta`) in the same `knowledge.sqlite`. Posts that don't decrypt (rotated-out key, AEAD failure) are skipped. Incremental (transcript mtime/size); empty `workgroup_id` indexes all hub-owned workgroups on the profile. Like the session index, each pass (scoped or global `force`, or an embedder-change rebuild) is one write transaction: a failure leaves the previous rows searchable. A workgroup that fails to decrypt stops a global `force` or embedder-change rebuild, keeping the previous index; incremental and scoped passes list it under `failed_workgroups` and keep its old rows.
- `workgroup_search(workgroup_id, query, k=5)` — search is scoped to one workgroup (brute-force cosine over that workgroup's chunks, so per-workgroup ranking is exact rather than a filtered global KNN). Returns `[{workgroup_id, seq_start, seq_end, when, authors, snippet, score}]`; never returns group keys, ciphertext, or filesystem paths.

**Forgettable.** Removing a workgroup purges its index in both delete paths — the host RPC (`host/workgroup_admin.py::_remove`) and the CLI (`alpi workgroup remove`) call `workgroup_search.forget_workgroup`; `index_workgroups` orphan-sweeps any tracked workgroup whose directory is gone. No auto-injection into workgroup turns. ALP encryption/transcript behaviour is untouched — this only reads through the existing decrypt path.

**Removal tombstones (`alp/secrets/subscriptions.removed.d/`).** Removing a
workgroup writes an empty marker named by its id in every local home, so a
stale in-memory copy or a hub-side auto-join heal cannot resurrect it.
Markers never cross machines and expire after `TOMBSTONES_KEEP_DAYS` (2) once
the id is gone from `subscriptions.yaml` and `alp/workgroups/`; `setup →
Cleanup` offers the expired set under *Workgroup tombstones*.

**Asset prefetch (`service.py::_prefetch_assets`).** Scheduled at boot + 600 s,
past the client-reconnection rush. Gated by `runtime.prefetch` on the root
profile: `auto` (default) fetches the embedding weights only when some
profile has `knowledge.sqlite` and Chromium only when some profile leaves
`browser` un-denied; `all` forces both; `off` — the default in Docker —
skips it. Every asset still loads lazily on first use, so `off` costs
latency, never functionality. A successful Chromium install prunes stale
builds of the headless shell.

### Skills

Live under `<home>/skills/<category>/<name>/`. Required `SKILL.md` plus optional `scripts/`, `references/`, `assets/`, `secrets/` (mode 0700, gitignored, scanner skipped), `state/` (gitignored, scanner skipped, runtime persistence). `.gitignore` auto-written on create with `secrets/\nstate/\n`.

**Live by default** — there is no pending-approval stage; the scanner and the sandbox are the guarantees.

Frontmatter (auto-populated on `create`): `name`, `description`, `category`, `version`, `origin: agent|user`, `created_at`, `requires_env`, `tools`, `keywords`, optional `output_schema`. 13 fixed categories including `miscellaneous` as the fallback. `secrets/` is filesystem state, not frontmatter: it is created lazily when a skill writes a secret file. `output_schema` is one-line JSON and uses a deliberately small subset (`type`, `properties`, `required`, `items`, `enum`) so the runtime stays dependency-light.

**Security scanner** (~50 patterns, `_DANGER_PATTERNS` in `alpi/scan.py` — the shared scanner library used by skills and scheduled prompts; memory and knowledge-base writes use only its prompt-injection, literal-secret and runnable-payload subset): destructive shell, credential exfiltration, prompt injection, persistence (cron/launchd/systemd/authorized_keys/sudoers/shell rc), reverse shells, tunneling, obfuscation (base64/eval/exec/compile), process exec, hardcoded credentials (API keys, OpenAI sk-, GitHub ghp_, AWS AKIA), system-password-file paths, deep traversal. Runs on every `create`/`add_file`/`patch` for files NOT in `secrets/` or `state/`.

**Atomic writes** everywhere (tmp sibling + `os.replace`). `.bak` next to SKILL.md on every edit/patch. **Quota**: max 40 agent-owned skills, enforced at `create`.

**Auto-injected into the system prompt** (`skills_index_block(home)`): every session start, all installed skills are listed by category as `name: description` entries, prefixed by a directive that says "check this list before reaching for general tools". Without this nudge, mimo-class models routinely went straight to `web_search`/`terminal` even when a perfect skill existed.

**TUI integration**: when a `terminal` command's path matches `.alpi/(profiles/<p>/)?skills/<cat>/<name>/...`, `arg_hint` rewrites the ToolCard label as `skill: <name>` (or `skill: <name> · <script>` when the script is the full path). Tool name stays `terminal`; the rewrite is display-only.

**Execution: `skill_run(name, args)`**, the same as `skill(action="run", name=...)`. Single canonical ad-hoc path. If `scripts/run.py` exists the action validates the skill, then spawns the script via `subprocess.run` with `cwd` = skill dir, `env += {ALPI_HOME, ALPI_SKILL_NAME, ALPI_SKILL_DIR, ALPI_VARIABLES}`, 600s timeout, and the skill's `requires_env` checked up-front. If the skill declares `output_schema`, stdout must be JSON and is validated before the call succeeds. Scripts are normal Python; built-in tools and MCP methods are not importable Python APIs. No script → SKILL.md is returned with a `[skill X has no scripts/run.py — follow these instructions]` prefix so the agent follows the prose and calls the real tools. A call to a scripted skill that carries another action's keys and no `args` runs nothing when SKILL.md documents a call with `args` and none without, and is answered with that call (the first `skill(action="run", name=…, args=[…])`, with the requested action); otherwise, and whenever `args` is given, stray keys are ignored. Scheduled prompts should call this action instead of reimplementing the skill by hand; the scheduler still enters through `alpi chat --once --emit-events --no-save`.

**Structured composition: `skill(action="invoke", name=...)`**. Same subprocess/runtime path as `run`, but stricter: the callee must ship `scripts/run.py`, must declare `output_schema`, and stdout must satisfy it. This keeps skill-to-skill composition machine-readable and prevents prose-only skills from pretending to be callable subroutines.

**Scripted harness: `skill(action="test", name=...)`**. Thin validation layer over the same runtime path. It exists so chat/scheduler/desktop can exercise a scripted skill and verify its declared `output_schema` without inventing a second testing runtime. If a CLI wrapper lands later, it should call this action instead of duplicating logic.

### Research (read-only sub-agent, `alpi/tools/research.py`)

Spawns a sub-agent with a read-only toolset (`web_search`, `web_fetch`, `web_extract`, `read_file`, `search`). Returns a single synthesised report; the main agent never sees the intermediate tool trace. Its first message, like a `delegate` sub-agent's, ends with the same date-and-time block a user turn carries (never the system prompt, which is the cached prefix).

**Depth tiers** instead of a numeric `max_steps`: `depth="fast"|"normal"|"deep"`. The step ceilings are product constants (`DEPTH_STEPS_DEFAULTS`, 8 / 15 / 30). Locks the model to three buckets (fast = single-answer, normal = comparative, deep = exhaustive); `fast` and `deep` double as the model-tier names, so a depth also picks the matching tier when the profile configures one.

**Synthesis fallback**: when the budget runs out, research forces one final no-tools `llm.complete()` with "stop investigating, report now". Avoids the "[research gave up]" footgun where the main agent retries the whole thing.

**A failed model call keeps the findings**: research is exempt from the per-tool deadline, so each of its model calls carries the transport's own deadline and retries. When a call still fails (investigating or synthesising), the result is the partial report: the sub-agent's last notes and bounded excerpts of what its tools returned, under a header naming the failure. Only a call that fails before anything was gathered returns an error. `delegate` does the same with the notes and tool results of the work it had done.

**Cost cap**: `tools.research.max_usd` (default 1.0 USD, `0` = none) bounds one call, a whole `tasks` batch included, through one `_CallBudget` that every worker charges through a wrapper of the usage sink, so it counts the research model's completions and the model calls its own tools make (`web_extract`); a model that reports no cost is bounded by the step ceilings only. Before each investigation step, and before each tool call of a step's batch, the sub-agent stops once spend reaches 75% of the cap (the rest is the synthesis reserve; the calls skipped answer the model with an error), and before the synthesis once it reaches the cap; it also stops when today's spend reaches 90% of `budget.daily_usd`, so the main turn can still answer. A stop with something gathered returns the report (or, when the reserve is gone, the notes the model wrote and bounded excerpts of what its tools returned, each with its source) with a one-line truncation note; a stop before the first call is an error. The cap is checked before a call and charged after it, so calls already in flight finish: the overshoot is at most one call per running worker (three).

**Interrupt**: polls `tool_state.is_interrupted()` between iterations and between tools; returns `[research: interrupted]` on the first hit. **State label** during execution: `<depth> · step N/M`; while an inner tool runs its own `emit_state` label gets auto-prefixed with `step N/M · …` via a wrapped `_emit` installed for the duration of each tool-call batch (restored in a `finally`).

**Batch mode**: `tasks: [{brief, depth}]` up to 3 runs concurrently — see the Delegate section below for the shared ThreadPoolExecutor design (same pattern applies here).

### Attachments (`alpi/attachments.py`)

`host.chat.send` accepts `attachments: [{path, mime?, name?}]`. The engine validates them (`att.validate` — magic-byte sniff for image/PDF, NUL/control-ratio guard for binary-as-text, per-type size caps, allowlist: images `png`/`jpeg`/`webp`, PDF, and text/source incl. `py`/`js`/`ts`/`tsx`/`go`/`rs`/`sh`/`sql`) and turns them into OpenAI content-parts (`build_content_parts`): images → base64 `image_url` data parts, text/source → inline text parts, PDFs → text extraction (bounded by `tools.attachments.max_text_tokens` → chars at ~4/token; default auto = half the active model's context window, no page cap). A **scanned** PDF (extractable text below `SCANNED_PDF_TEXT_FLOOR`) falls back by model capability: vision-capable → rendered page images; text-only → **RapidOCR** text (capped at `SCAN_MAX_PAGES`), so a profile with no knowledge base and no vision can still summarize a scan. PDF text/render/OCR mechanics are shared with the knowledge tool via `alpi/extract.py`. Images on a text-only model are **not** OCR'd — they degrade to a path note telling the model it can't see them. A guidance text-part tells the model the files are inline so it doesn't reflexively call filesystem or knowledge tools to "find" them.

**Per-turn only.** Bytes live only in the in-memory message. `session_metadata` is itself bytes- and **path-free** (`{name, mime, size}`), but the engine re-adds a **best-effort local `path`** to each persisted chat-turn attachment so clients can thumbnail history — the path may be unfetchable from another client (outside `host.attachments.fetch` roots) or after a staged file's TTL, so this is preview replay, not durable storage. The validated turn attachments (`{name, path, mime}`) are also published to a runtime-only `ContextVar` (`tools/_state.set_turn_attachments`) so a tool can resolve a turn's files. Remote clients (mobile, or desktop pointed at a remote daemon) can't hand the daemon a local path, so they upload bytes via the `host.attachments.stage` RPC (type-aware caps, content validated 1:1 with send) which writes to a TTL-swept temp dir and returns a daemon-side path. `host.attachments.fetch` serves a remote member only what its connection staged (a `.owner` marker beside the upload; a missing, unreadable or malformed marker refuses access) or a path that appears in a session its connection owns, and under `session_scope: device` only its own device's: a turn's `attachments` or `output_attachments`, a tool's args or result, or the assistant's text, never a path the user typed (a path the user also wrote is not offered even if the agent repeats it), and only exact paths: a file named only in the assistant's text with a space or a parenthesis in its name is not offered, and one the agent lists or reads on its own becomes offered. `alpi/host/offered_paths.py` keeps that set per session and rebuilds it only when the session file changes. Admins and the Unix socket are not narrowed, and the roots and the secrets denylist still apply first. `host.chat.send` applies the same owner rule to a remote member's attachments: only an upload its connection staged (its device too under `session_scope: device`) can be attached, and a missing, unreadable or malformed marker refuses it; a remote admin is checked against the staging area only.

**Durable.** `knowledge(action="ingest")` is the bridge from per-turn input to permanent knowledge. It reads an attachment or source file, synthesizes Markdown pages under `<workspace>/knowledge/`, updates `index.md` / `log.md`, and refreshes the profile-local derived index in `knowledge.sqlite`. The raw source is not copied into a durable documents directory. There is **no auto-learn**: attachments stay one-turn unless the user explicitly asks to learn/remember/save/index/compile one.

### PDF documents (`alpi/tools/pdf.py`, `alpi/pdf/`)

`pdf` turns Markdown (the `markdown` argument or a `.md` file at `path`) into a PDF written as a new file in `<home>/out/` and returned as `{"out": …}`, so it rides on the reply like `attach_file` (it is a producing and a delivery tool). Everything is in-house with no dependency beyond `markdown-it-py`: `alpi/pdf/ttf.py` reads the bundled Geist TrueType fonts (regular, bold, italic, bold italic and Geist Mono, SIL OFL, in `alpi/pdf/fonts/`), `alpi/pdf/layout.py` lays out headings, paragraphs with inline styles (bold, italic, code, a line through `~~struck~~` text), nested lists, quotes, tables (each column at least as wide as its longest word when the page allows, wrapped cells, split across pages with a header repeated when it takes under a third of the page), code blocks, rules, ```chart blocks as tables, `http(s)`/`mailto` links as clickable annotations and `<!-- pagebreak -->` on A4 with a footer (title, page n / m), and `alpi/pdf/writer.py` writes PDF 1.7 objects with each used font embedded whole as a CIDFontType2 (Identity-H) plus a ToUnicode map, so the text is selectable and searchable. A character no bundled font has becomes `?`, symbol emoji are dropped and a few common symbols map to ones Geist has (✓ → √, ✗ → ×). The target goes through `resolve_path(for_write=True)`, so member fences, `tools.write_paths` and phase scopes apply; it never overwrites (`name.pdf`, `name-2.pdf`, …). The title is the `title` argument or the first `#` heading's text. Limits: 150,000 Markdown characters, 300 pages, 20,000 cells per table or chart (a chart is measured before its cells are built), 60 levels of nesting, 20 MiB; the layout runs before the target is reserved, so a refused or failed render leaves no file and no member turn output behind. Denying `write_file` also denies `pdf`.

### Vision (`alpi/tools/read_image.py`)

`read_image(path, question)` runs the current (or override) model in multimodal mode on an image and returns a text answer. `path` can be a local file OR an `http(s)` URL — URLs go through `check_url()` for SSRF (metadata hosts + private IPs blocked, redirects re-validated via httpx `event_hooks`).

Magic-bytes sniff accepts PNG / JPEG / GIF / WebP / BMP plus SVG (text-sniff for `<svg`); rejects bytes that don't match a known header even if the extension agrees. 20 MB cap on file and on download payload.

No pre-flight vision-capability check — LiteLLM's `supports_vision()` is wrong for `openrouter/...` prefixes and would bounce real vision models. If the call fails we surface the error with a hint pointing at `/model` when the message mentions image / vision / multimodal.

**Model override** via `tools.read_image.model` in config (surfaced as Vision
model by `alpi setup`, desktop and mobile). When set, `read_image` and browser's
opt-in screenshot analysis try the override first; on failure the tool retries
with the main model and prefixes the answer with `[fallback: <override>
unavailable, used main model]`. Clearing it restores main-model fallback. This
route is deliberately tool-scoped: chat image attachments are multimodal parts
of the main turn and are not silently moved to the override.

Same usage / cost plumbing as research and delegate. Images are auto-resized before upload (see CONFIG.md → `tools.browser.vision`).

### Delegate (write-capable sub-agent, `alpi/tools/delegate.py`)

Sibling to `research`, but can mutate: spawn a focused sub-agent with a chosen toolset, get back a summary. Used when a task would otherwise flood the parent context (multi-file refactors, fetch+parse+write pipelines, skills that generate several output files, iterative debug loops).

**Toolsets** (callable presets via the `toolsets` param, default `["file", "web"]`):
- `file` → `read_file`, `write_file`, `edit_file`, `search`
- `terminal` → `terminal`
- `web` → `web_search`, `web_fetch`, `web_extract`

**Blocked for sub-agents**: `delegate` (no recursion), `memory`, `skill`, `schedule`, `notify`, `email`, `session_search`, `session_read`, `todo` (shared global state). `research` is not in any preset either — if you need deep investigation inside a delegate task today, do it in the main agent first and pass findings via `context`.

**Budget**: `max_steps` is a per-call tool parameter, defaulting to 30 and clamped to `MAX_STEPS_CAP = 100`; a non-positive or unparseable value falls back to the default. It's a ceiling, not a target — the sub-agent stops when done.

**System prompt** is built from a single template plus the workspace root (when set): relative paths resolve under workspace, absolute paths go where the goal says, and the sub-agent is explicitly warned not to invent `/workspace/...` style roots.

**Prompt-cache contract.** `messages[0]` is the stable system prefix and tool
schemas are sorted by name. Volatile `# NOW`, workgroup, skill-hint, and relay
state is composed once into the user turn's persisted `host_context` suffix,
so normal history growth is append-only across live calls and every rehydrator.
OpenRouter calls carry a hashed affinity for the logical conversation; other
providers receive no OpenRouter-only fields. `prefix_diag.py` compares bounded
request-shape hashes per conversation and records causes, never prompt text.
Caching and diagnostics are best-effort and cannot fail a provider call.

**Batch parallel mode.** Both `research` and `delegate` accept `tasks: [...]` (up to 3) and run them concurrently via `ThreadPoolExecutor(max_workers=3)`. Isolation is provided by `_state.py`: `_emit`, `_interrupt_getter`, `_usage_sink` are `contextvars.ContextVar`, so each worker thread sees its own values without racing on module globals. Workers re-seed `interrupt_getter` + `usage_sink` from the parent context (Python's `ThreadPoolExecutor` doesn't propagate ContextVars automatically) and install a per-task prefixed `emit` so TUI progress lines read `[i/N] <tag> · <msg>`. Results aggregate into one markdown report with per-task sections; per-task failures are captured inline as `[failed: <error>]` instead of aborting the batch. Cap is hardcoded at 3 — bumping would need a config knob *and* would multiply LLM cost linearly; not a default worth moving. A batch in which every task failed is a failed call for both tools: `ok=False`, the first task's error in the error text and every task's failure in the output; one success is enough for `ok=True`.

### TUI (`alpi/tui/`)

Textual 8.2.x. Layout: `AlpiTopBar` (identity: version, profile, workspace) + chat scroll (`VerticalScroll.anchor()` auto-follows new content) + a bottom dock holding the completion popup, the multi-line composer (`ChatInput`, a `TextArea`) and the `StatusLine` (model · ctx % · cost · budget · sandbox · unread inbox · prompts waiting, then context-aware key hints).

**Theme** (`themes.py`): `build_theme(accent, dark)` returns a Textual `Theme` whose background, surfaces, ink and status colours come from `alpi/palette.py`, a mirror of `common/tokens.mjs` kept honest by a parity test. `surface` (the chat input, floating panels, code fences and table heads) is the `fill` tone, `#262626` dark and `#f2f2f2` light, so it never equals the background; `panel` is `bgElev` in dark and `fill` in light, where `bgElev` is the background itself. Every grey of both themes, in the console and in the apps, is an equal-channel neutral, so the only colour on any surface is a profile's. `palette.resolve_accent` maps an unset or legacy brand accent (`#c8a24e`, `#8a5a0a`) to the mode's token (`#f3efe6` dark, `#14110c` light, the brand ink); a chosen colour, amber included, is kept. The console (`ui.py`, `alpi profile list`) goes through the same resolver. Registered in `AlpiApp.__init__` (not `on_mount` — child widgets read `theme_variables` during their own mount).

**Marks in the console**: the console wears the same identity as the apps. `python3 scripts/sync_marks.py` generates `alpi/mark_shapes.py` from `common/agentMarks.mjs` and `common/workgroupMark.mjs` (outlines flattened to polygons, eye positions, expressions, the still pose per state, the honeycomb cells) plus `LEGACY_SHAPE` from `design/src/agent_marks.py`; `--check` fails when the generated file is stale, and the pre-commit hook runs it whenever one of those sources changes. `alpi/fold_art.py` rasterises a mark into half-block cells (`▀ ▄ █`, two pixels per cell) in one flat colour with the two eyes of the idle still pose filled in the paper ink of the console theme (`palette.EYE_INK`, white on light, black on dark, parity-tested against `markEye`; the eye cells are a half block with that background): a profile's mark is its `tui.shape`, in its accent's body tone (`fold_art.body_colour`, the same `markTone` as the apps: a pale accent a step deeper on light so the white eyes hold 3:1, the accent itself on dark); the default profile is Twin (`alpi-twin`, `alpi-twin-small` below 24 px) in the brand ink of the theme (`palette.BRAND_INK`, parity-tested against `common/shapes.mjs`), never an accent; the workgroup honeycomb draws its three cells. The art sits beside the title of the `alpi setup` menu and beside `alpi profile show`, whose name line uses `name_colour` (the same `nameTone` as the apps: the accent one step darker on light, lighter on dark, at least 4.5:1). A one-cell marker in the accent marks the active entry in `alpi profile list`, the TUI list rows and the status line, picked from a glyph map (round `⬤`, squircle `⯀`, drop `⧫`, dome `⯊`, pill `⬮`, clover `✤`, cloud `ɷ`, bean `◗`, pebble `⬬`, arch `⋂`, heart `❥`, bell `⍾`, honeycomb `⬢`, Twin `⍥`). Only a UTF-8, truecolor TTY without `NO_COLOR` draws marks; anywhere else every mark falls back to the single-colour `◆` (and `◇` for an inactive profile). Menu cursors (`ui.POINTER`) and the tool-hint chip are status marks and stay diamonds. `alpi/appearance.py` names a pair by colour and shape (`blue bell`; the default profile is `twin (brand mark)`); `/shape [shape] [colour]` accepts the shape names only (`/shape bell blue` saves `bell`; `/shape shield` is refused), `alpi setup → Appearance` lists the shapes by name, both save the shape name in `tui.shape`, and both refuse the default profile ("the default profile always wears the alpi brand mark in the brand ink").

**Steps** (`StepsGroup` / `ToolCard` in `widgets.py`): each turn's tool calls collapse into one `▸ N steps · Xs` row that shows the live step while running. It expands to one card per call: a family glyph (file, terminal, globe, search, link, memory, chip — `tool_hints.tool_family`), the argument summary, the result hint and the duration; a card opens to the pretty-printed arguments and an output excerpt. A failed call stays closed like any other; the group head counts it (`N failed`). `ask_user` answers render as their own line, not as steps. `Ctrl+O` toggles the last turn's reasoning and steps.

**Assistant streaming**: `AssistantMessage` streams into a cheap `Static` (flushed every 150 ms) and swaps to a `Markdown` widget once when the reply lands. Very long user messages render as plain text instead of Markdown.

**Reasoning surface**:
- While the model thinks, the spinner reads `Thinking…` with elapsed seconds (`Preparing a step…` while tool calls stream).
- When the first tool call or answer token arrives, reasoning deltas and any pre-tool prose collapse into one `▸ Thought for Xs` row per turn (`ReasoningBlock`), expandable to the text. Live turns time it in-process from turn start; replays use `Turn.reasoned_s` and the consolidated `Turn.reasoning` (same segment dedupe as `common/reasoningSteps.mjs`).
- `tui.show_reasoning` (default `true`) hides the block when `false`; data is still persisted, the engine still emits.

**Persistence contract** (cross-surface). The engine consolidates the whole turn's reasoning — `reasoning_delta` thinking + the inter-tool prose — into **`Turn.reasoning`** (str), and records **`Turn.reasoned_s`** (float) = the reasoning span from turn start to the first tool boundary, or to the first final-answer text token when there are no tools; it **excludes both tool execution and final-answer streaming** so the duration isn't inflated by a long-running tool or a long reply. Desktop, mobile and the TUI render a collapsible "Thought for Ns" block from `Turn.reasoning`, falling back to joining `ToolLog.reasoning` for turns logged before the field existed. `ToolLog.reasoning` (first tool of each batch) remains the legacy per-tool fallback.

**Slash commands** come from one registry (`alpi/tui/commands.py`) that drives `/help` and the completion popup (`/` or `@peer`, with descriptions): `/help`, `/activity`, `/status`, `/model`, `/new`, `/clear`, `/compact`, `/sessions`, `/outputs`, `/runs`, `/memory`, `/skills`, `/tools`, `/mcps`, `/peers`, `/diff [since]`, `/shape [shape] [colour]`, `/attach <path>`, `/attachments`, `/clear-attachments`, `/quit` (alias `/exit`). `/new`, `/clear` and resuming a session rebuild the system prompt from `config.yaml` and the memory files on disk (`/clear` keeps a session-only `/model` choice, `/new` drops it), so a tool denied, a skill changed or a memory written meanwhile reaches the next turn's prompt as well as its schema. Panels are `FloatingPanel`s on the overlay layer docked above the composer, dismissed by Esc or click-outside. `/activity` calls `host.activity.list` over `host.sock` (needs you / running / scheduled) and answers listed approvals and questions via `host.approval.respond` / `host.clarification.respond`; without a daemon it says so. Configuration verbs (workspace, email, sandbox, …) live in `alpi setup` — the TUI is for chat and inspection.

**Approvals and questions** raised by the in-process engine are prompt panels that cannot be dismissed by a click or by opening another panel. They queue (the first shows `+N queued`), show a live countdown to the engine deadline (60 s approval, 300 s question), and Esc answers deny / cancel immediately. An approval offers only the answers in its `grants`, worded as in the apps: Allow once, Until you quit this console, From now on, Deny. `/activity` opens a parked request with its job and the time it waits until, and there Esc leaves it waiting. A prompt that times out, shown or still queued, leaves a line in the transcript.

**Interrupt**: sending a new message, Esc, or Ctrl+C stops the running turn; each also resolves any open prompt so the tool thread never blocks. `engine.interrupt_requested` is polled at 3 points; long-running tools (`research`) poll `tool_state.is_interrupted()`. Skipped tool calls get a `[skipped — user interrupted]` tool message to preserve OpenAI's pairing invariant. `/quit` interrupts first, then exits. `/clear`, `/new` and `Ctrl+L` refuse while a turn runs.

**Keys**: Enter sends; Ctrl+J (or a trailing `\` then Enter) adds a line — Shift+Enter too on terminals that report it (CSI-u); pasted newlines are kept; ↑/↓ recall sent messages from an empty composer; Tab completes. Esc answers a prompt, closes the popup or a panel, or stops the turn. Ctrl+C stops the turn, and quits on a second press within 2 s. Ctrl+O toggles details, Ctrl+L starts a new session (same as `/clear`), Ctrl+Y copies the last reply (pbcopy/wl-copy/xclip/xsel/OSC-52 fallback chain).

### Daemon (`alpi/service.py`)

One alpi daemon per machine, every profile inside. A single
launchd plist (`com.alpi.daemon`) on macOS or systemd-user unit
(`alpi-daemon.service`) on Linux supervises one Python process
that hosts every profile under `~/.alpi/` (default plus each
`profiles/<name>/`) on the same asyncio loop. Per-profile tasks are
independently guarded — a crash in one profile's scheduler leaves
siblings untouched. Tasks are named `<profile>/<capability>` (e.g.
`doc/schedule`, `builder/alp`) so logs + `asyncio.all_tasks()` stay
readable. These are internal capabilities, not configurable services:

- **schedule** — cron tick loop.
- **alp** — ALP **listener** (inbound). Serves the full protocol
  on a Unix socket plus optional Noise_XK on TCP: `link.ping`,
  `link.ask`, `link.cancel`, `link.put_blob` / `link.get_blob`
  **and** every `workgroup.*` verb.
- **workgroups** — the **poller** (outbound). Holds `workgroup.pull` open
  for active subscriptions, uses staggered nonblocking probes for idle
  or paused mirrors and 15-minute probes for subscriptions with no post
  in a day (the hub poller on the same daemon wakes them through
  `alp/wakes.py` when it sees the transcript move; a remote hub's members
  wait for the next sample), decrypts new posts, and dispatches an autonomous
  agent turn when a post mentions this profile or opens a `#task`.
  Sibling preempt watcher ticks ~6× faster to abort in-flight
  responses when a new `#task` lands. Independent from `alp`
  because direction and lifecycle are different — outbound vs
  inbound, periodic vs reactive — so a poller crash (timeout
  against a dead hub, decrypt failure on a malformed post) doesn't
  take the listener down. Workgroups is ALP; this task is its client half.
- **host** — *default profile only*. The control-plane Unix socket
  (`~/.alpi/host/host.sock`) the desktop / mobile client uses to
  drive the daemon. Refused on non-default profiles fast — the
  client always targets default's socket and reaches sibling
  profiles via the `profile` param on each verb.

Before starting a profile's capabilities, the daemon binds legacy QA rewind counters
and retained checklists to that workgroup's latest pipeline trigger. Workgroups without
a `meta.yaml` are pruned from these tables. Trigger admission also migrates before opening
a new run, including when the daemon is stopped. A workgroup whose run cannot be read keeps
its state untouched without holding back the profile, and a trigger on it is refused.
Hub post validation, baseline hashing and transcript admission run in a worker thread
under one transcript lock. Peer post admission and cost settlement also wait for that
lock outside the event loop, and a peer post re-checks membership and pause under the
lock. Baselines include generated output files the phase's globs own, excluding Git
internals, `.astro` operational logs and non-regular files.

All capabilities start for every profile; the host plane is default-only.
Jobs and workgroups retain their own enabled/paused state, and access control
lives in peer grants and connection roles/scopes.

`alpi.service.serve_all(root)` is the foreground entry point
called from `alpi daemon start` and from the supervising unit's
ExecStart. It:

1. Walks `~/.alpi/` (default + every `profiles/<name>/`) to
   discover profiles.
2. Configures the root logger at `~/.alpi/logs/service.log` (stderr
   only when it's a TTY, to avoid double-writes under launchd).
3. Sets the process title to `alpi (daemon, N profiles)` via
   `setproctitle`.
4. Writes `~/.alpi/service.pid`.
5. Spawns the fixed task set for every profile and waits. `_guard_task`
   hands each one to `daemon_tasks.supervise`, so a crash leaves siblings
   running and the crashed task starts again after 5 s, doubling up to
   5 minutes; a run that lasts 5 minutes resets the count. The third
   failure in a row files one `error` output and `schedule.failed` with
   `kind: daemon` for the task's profile, and the first run that then lasts
   5 minutes files an `info` output saying it recovered. A task that returns
   without raising is left `stopped`. Each task's state (`running`,
   `restarting` with `failures`, `last_error` redacted and capped, and
   `retry_at`, or `stopped`) is written to `~/.alpi/service.tasks.json`
   (0600) with the daemon's PID, removed on exit. A `CancelledError` the
   task raises without being cancelled (a server closed from elsewhere)
   counts as a failure, not a shutdown.
6. SIGTERM / SIGINT cancels every task cooperatively; PID file
   removed on exit.

**PID 1 (`alpi/pid1.py`).** Inside the image `alpi daemon start` is PID 1
(`ENTRYPOINT ["alpi-docker"]`, no init). The console entry (`alpi/__main__.py`)
forks there, before `alpi.cli` or any dependency is imported: a thread alive in
PID 1 at the fork is absent from the child while every lock it held stays
taken, so a module it was importing never finishes loading in the daemon and
the daemon's first use of it never returns. The child imports and runs the CLI.
The entry recognises `daemon start` behind the global options (`-p`,
`--profile`, `-c`, `--continue`, combined short flags) and `--` separators; a PID 1 that reaches the command any other
way forks later, from the command itself, with the update check deferred to
the child, and `pid1.run` names on stderr any thread it forks with. PID 1
stays a minimal init — `waitpid(-1)` in a loop, SIGTERM / SIGINT / SIGHUP /
SIGQUIT / SIGUSR1 / SIGUSR2 forwarded to its only child, exit code mirrored
(128 + signal on a signal death) — and `serve_all` runs in the child, which
owns `service.pid` and `service.lock` as before. Every orphan in the container
(an exited `npx` wrapper chain, a `docker exec` session, the grandchildren of a
hard-killed turn) reparents to PID 1 and is reaped there, each one logged to
stderr. The reaper is deliberately not inside the daemon: a `waitpid(-1)` in
that process would steal exit statuses from `Popen.poll()` / `wait()` and from
asyncio's child watcher, which then report 0 or 255 for a child they never
saw exit. Outside a container `os.getpid() != 1` and the fork is skipped.
`pytest` covers the fork, the forwarding and the exit-code mirror; the PID 1
case itself runs in `publish-docker.yml`, which starts the built image,
asserts the daemon answers `host.version` on its socket and that init forked
with no live thread, leaves an orphan through `docker exec`, asserts no zombie
remains and that `docker stop` returns the daemon's exit code.

**Operational invariants of `serve_all`** (each one is the root cause of a real production incident; do not regress):

- `~/.alpi/service.lock` is held under an OS-level non-blocking lock (`fcntl.flock` on Unix, `msvcrt.locking` on Windows) for the daemon's lifetime; this guarantees one daemon per installation. A second `alpi daemon start` exits with a warning instead of racing the existing one.
- `~/.alpi/host/host.sock` is published BEFORE the TCP plane is resolved or enabled. TCP bind work (`resolve_host_tcp_bind`, `server.enable_tcp`) runs off-loop via `asyncio.to_thread` and is non-fatal — a TCP failure leaves the Unix socket up, so the local desktop (which talks to the daemon over `host.sock`) keeps working when network detection (Tailscale, LAN) is slow or blocked. Mobile and any remote desktop go through the WebSocket transport and *do* need TCP to come up.
- ALP TCP is auto-bound only on `default`, or on a profile with its own explicit `alp.tcp_port`. Other profiles stay Unix-only — otherwise every named profile would fight `default` for the same port.

**Active home isolation.** Because N profiles share one process,
tools that resolve their home via `home.get_home()` would all see
the same env vars and write to default's home. The engine wraps
each `run_turn` in a `home.set_active_home(self.home)` contextvar
binding (per-thread); `get_home()` consults this binding before
the env. Without it, another profile's memory tool would write to default's
`USER.md`. See `tests/core/test_home.py` for the isolation tests.

`daemon_status(root)` is the snapshot used by `alpi daemon status`
and by `alpi setup → Services → Daemon`: PID, uptime (via `ps -o
etime`), install backend (launchd / systemd / none), the profiles and,
while the daemon runs, `tasks` from `service.tasks.json` (ignored when its
PID is not the running daemon's). `alpi daemon status --json` prints it whole;
the plain form counts the running tasks and lists the others.

### Host plane (`alpi/host/`)

Control-plane for the desktop / mobile client. **Not** ALP — the
two share a profile but live on different sockets, with different
auth models. ALP is peer-to-peer (Noise on TCP, envelope-signed,
peers pinned in `peers.yaml`); host is client-to-daemon. JSON-RPC-shaped
over `~/.alpi/host/host.sock` with filesystem permissions as the trust
boundary; no peer identity, no envelope, no Noise handshake. Desktop
and mobile talk to this API; they do not read profile files directly.

Only the `default` profile hosts this plane — the client
always targets default's socket and reaches sibling profiles via
the `profile` parameter on each verb. `_run_host` refuses to bind
on any other profile even if the toggle leaks via manual config
edit.

`host.device_state` owns the device-facing profile state contract:
profile lists/summaries, bounded profile file reads, storage stats,
email status/config previews, skill lists, workgroup lists, workgroup
member rosters, config field edits, and local Ollama model discovery.
The desktop Tauri layer keeps its existing `invoke(...)` command names
for UI stability, but those commands proxy to `host.*` verbs instead of
parsing `~/.alpi` themselves. Mobile should use the same verb shapes
rather than inventing a separate state API.

Two transports, one dispatcher:

1. **Unix socket** (`~/.alpi/host/host.sock`, mode 0600). Local
   trust = filesystem perms. Used by desktop on the same machine.
   No token required.
2. **WebSocket** (`ws://<bind>:49200` by default). Used by mobile
   and any remote desktop. `network.host` drives the direct bind/address;
   the *bind* is derived from it (see `config` / `security`): empty →
   auto-detected Tailscale CGNAT (`100.64.0.0/10`) then private RFC1918
   LAN; a private/Tailscale IP → that IP; a hostname or an opted-in
   public IP → `0.0.0.0` (all interfaces); a public IP without
   `host.allow_public_bind` → refused (no TCP); Docker → `0.0.0.0`.
   Loopback is never a bind target. A `0.0.0.0` bind leans on the
   device token (and a firewall/NAT) for access control, so `alpi
   doctor` warns whenever the listener binds `0.0.0.0`. **Per-device token
   required** in every authenticated request's `params.auth_token`.
   `permessage-deflate` is negotiated by default
   (`ws_serve(compression="deflate")`); JSON-RPC payloads drop
   50–80% on the wire. Clients that don't negotiate fall back to
   raw. Mobile and desktop keep a persistent multiplexed WS pool
   per `(URL, token)` so RPCs don't pay a TCP+WS handshake
   every call — the dominant cost of "remote alpi feels slow" on
   Tailscale. Streams (`host.chat.send`, `host.events.subscribe`)
   open their own dedicated socket.

Bind and advertised routes are intentionally separate concerns.
The daemon chooses where the host-plane server listens; `Connections →
Network` stores an ordered `host.endpoints` list of complete `ws://` or
`wss://` URLs and chooses what the paired client should dial. Plain WS requires
a private IP literal; hostnames require WSS, and synthesized routes
pass through the same validator. WSS terminates
at a certificate-validating reverse proxy and forwards to the same daemon
listener; it does not create another authorization plane. On a normal Mac or
Linux install those often collapse to the same private address.
In Docker they do not: the daemon binds `0.0.0.0` inside the container
while the QR advertises a configured `host.endpoints` route or a safe private
IP derived from `ALPI_NETWORK_HOST`.

Wire shape (both transports):

```
{"id": "<reqid>", "method": "host.<noun>.<verb>", "params": {…, "auth_token": "<token>"}}
```

Unix socket payload omits `auth_token` — the local transport is
sovereign and bypasses token validation entirely. WS requires a valid token
except for one exact bootstrap verb: `host.connections.exchange_pairing` may
redeem a locally-created, high-entropy grant once and then the daemon closes
that socket. An empty or missing `connections.yaml` rejects every ordinary WS
request (fail-closed). The connection, role, profile scope and grant are
created locally over the Unix socket; remote bootstrap cannot choose them.

The daemon writes either a single response line or, for streaming
verbs (`host.chat.send`, `host.events.subscribe`), multiple frames
followed by a `done` frame and connection close.

This is distinct from ALP peer transport. `Connections` / host-plane remote
access configures how paired desktop and mobile clients reach their own
daemon (`host.*`). `Peer TCP listener` configures the optional ALP TCP
listener other alpis use for `link.*` and `workgroup.*`.

#### Connections and device credentials (`alpi/host/connections.py`)

The store lives at `~/.alpi/host/connections.yaml` (mode 0600). A connection
is the operational identity: `{id, label, role, profile_scope, status,
expires_at}`. `expires_at` (epoch seconds, optional) is judged on read, like
`host.token_ttl_days`: once it has passed, every device of the connection stops
authenticating (`connection-expired`), its live sockets drop on the next
authorization pass, `add_device` and pairing exchanges are refused, and nothing
is written; `status` stays `active`, so moving the end or clearing it brings
every device back without pairing (unless `host.token_ttl_days` lapsed for a device
meanwhile: an ended device does not refresh `last_seen`). An unreadable value counts
as no end. Its
`devices[]` each hold the SHA-256 digest of a separate opaque token
(`token_hash`; the cleartext exists only on the client) plus self-reported
client/name/version metadata and `last_seen`. Auth hashes the presented token
before the constant-time compare, so a copy of the file is not a credential.
Desktop and mobile may therefore share one
connection, its sessions and accounting, without sharing a credential.
`pairings[]` holds only hashed temporary grants and lifecycle metadata. A
pending grant expires after ten minutes; the first exchange marks it consumed
and appends exactly one device under the same file lock. Terminal metadata is
kept for seven days, capped at 50 entries per connection, and omitted from
`host.connections.list`.

The daemon resolves each token to `{connection_id, device_id, role,
profile_scope}` and binds that identity to the request context. A hit bumps
the device's `last_seen` at most once per minute. The engine persists
`connection_id` on new sessions; session list, read, continue, cancel and
delete reject sessions owned by another connection. The daily ledger records
input/output tokens and USD under `by_connection`; the run ledger records both
IDs. Local Unix/TUI/CLI activity uses the synthetic `host` connection.

Sessions also persist `device_id`. A connection's `session_scope` decides
whether that matters: `connection` (the default) shares every session among the
connection's devices; `device` lets a remote device list, read, continue,
cancel and delete only the sessions it created, drops other devices'
`session_changed` frames from its event stream and history, serves each device
its own `latest_session` preview in `host.profile.summaries` (the summary cache
is keyed by connection, device and profile), and narrows the agent's
`session_read` / `session_search` / `recall_sessions` tools the same way. Every session
records its device whatever the scope, so switching to `device` also hides a
device's earlier sessions from its siblings; sessions without a `device_id`
(saved by alpi before 0.15.20, or started by the daemon itself through the
scheduler or `host.chat.delegate`) stay visible to every device of the
connection. `ask_user` clarifications and command approvals carry the owner of
the turn that raised them: `host.clarification.pending` / `host.approval.pending`,
their `respond` verbs and the `clarification.*` / `approval.*` events follow the
same rule for member devices. Remote admins also receive, list and answer prompts
only from their own connection, but share them across its devices regardless of
`session_scope`. A prompt a scheduled job parked (`parked: true`) has no
connection of its own: the local owner and every admin connection receive, list and answer
it; members never do. Prompts without an owner are hidden from remote event streams and
history. The local socket can still handle every connection's prompts. Other
admin-role session reads are unaffected. A device
flagged `provisioner` (minted from a pairing grant that carried the flag) may
call `add_device`, `pairing_status`, `cancel_pairing` and `revoke_device` for
its own connection without the admin role; it cannot grant provisioning, revoke
itself, or reach any other admin verb. `host.token_ttl_days` never expires a
provisioner device of a member connection: it connects only when its front end
adds someone, so its idleness says nothing; revocation and a disabled connection
still cut it. On an admin connection the flag grants nothing and the device
expires like any other.

Sensitive mutations pass through one dispatcher audit boundary after their
handler returns. `admin_audit.py` writes only allowlisted identifiers and the
stable error envelope; it never serializes request params or handler results.
The bootstrap pairing exchange replaces its temporary context with the newly
created connection/device identity before writing. Authenticated admin denials
are recorded at most once per device/method/minute; invalid unauthenticated
traffic stays in operational metrics/logging so it cannot churn durable audit
history. `host.audit.list` is local/admin-only, cursor-paginated and filters an
identity whether it acted or was the target.

This boundary covers calls through `host.sock` and authenticated WebSockets.
Direct CLI/setup code paths still mutate their stores without crossing the
dispatcher and are not in this trail; they are not represented as synthetic
host-RPC events either.

Three trust tiers gate every WS call:

- **Unix socket** — sovereign. Used by the local CLI and the
  desktop running on the same machine; bypasses every role check.
- **WS admin** — full app-level CRUD + connection/device management
  (`host.connections.*`).
- **WS member** — chat, events, read-only views, schedule listing,
  workgroup post/read, voice preview, deleting its own chats
  (`host.sessions.delete` only removes sessions owned by the calling
  connection; any other id answers `not-found`). Admin verbs reject with
  `-32001 forbidden / "admin role required"`. A member's turn runs on the
  profile's model: `host.chat.send` answers a `model` override from a member
  with an `error` frame (`code: forbidden`), and `host.profile.detail` keeps
  only `voice_id` and `voice_auto_read` for a member (`models` is admin
  detail, as is `host.providers.ollama_models`), so the model, its reasoning effort, the budget and the skills are
  changed only by an admin; a member uses the skills the profile has.

The admin set lives in `_ADMIN_METHODS`; the strictly-local set
in `_LOCAL_ONLY_METHODS` (network admin only — no role unlocks
those over WS).

Lifecycle:

- **Create connection**: `host.connections.create(label, role, profiles,
  session_scope?, expires_at?, variables?)` creates the parent identity and a ten-minute one-time grant.
  `expires_at` must be a future timestamp at most a century ahead (`invalid-params`
  otherwise); `alpi setup` offers never or 1, 7, 30 or 90 days, ending at the
  close of that local day.
  The grant is embedded in the QR/link shown by `alpi setup → Connections → New
  connection`. The default role is `member`; the default scope is `connection`.
- **Add device**: `host.connections.add_device(connection_id, provisioner?)`
  creates another one-time grant under the same parent identity. `provisioner:
  true` needs the admin role and marks the device the grant mints; a
  provisioner device may call this verb, `pairing_status`, `cancel_pairing`
  and `revoke_device` for its own connection.
- **Exchange**: the client sends `host.connections.exchange_pairing` as its
  first unauthenticated WS message. The daemon atomically consumes the grant,
  creates the permanent device credential with its client/name/version
  metadata, returns it once and closes the bootstrap socket. Reuse returns
  `-32011 pairing-used`; expiry returns `-32011 pairing-expired`.
- **Observe / cancel**: local/admin callers use
  `host.connections.pairing_status` and `host.connections.cancel_pairing`.
- **Update / disable**: `host.connections.update` changes label, role,
  profile scope, session scope or `expires_at` (a timestamp sets or moves the end,
  `null` clears it, an absent key keeps it; any connection, including those made
  before the field existed). `host.connections.list` and `host.connections.summary`
  rows always carry `expires_at` (`null` when unset) and `expired`; clients offer
  the end only when the key is present. `host.connections.set_status` disables or enables every
  linked credential without deleting sessions or usage.
- **Use**: every WS request carries `auth_token`. Fail =
  JSON-RPC `{code: -32000, message: "auth-failed"}` and the
  connection closes; an ended connection answers `data: {reason:
  "connection-disabled", ended: true}`, so a client keeps its token as it does
  for a disabled one, and both apps read `ended` to say the connection ended and
  that an admin can give it a new end, instead of asking to have it enabled (an
  app that does not read it shows the disabled copy); the mobile app's auth-failed handler wipes
  its endpoint and bounces back to the pair screen.
- **Revoke / delete**: `host.connections.revoke_device` invalidates one
  device. `host.connections.delete` tombstones the parent and clears every
  linked token while retaining historical session/ledger attribution.
- **Policy change**: every WebSocket remembers the `role`, `profile_scope` and
  `session_scope` it authenticated under, and the authorization watcher closes it with `1008
  "Authorization changed"` on its next pass (`ALPI_HOST_WS_AUTH_RECHECK`) once the stored
  connection differs, whoever edited it: `host.connections.update`, the legacy `host.devices.*`
  verbs or `alpi setup connections`. An open stream, `host.events.subscribe` included, never
  outlives the policy it was opened under; clients reconnect and get the new one. A running chat
  turn on the closed socket is interrupted like on a revocation. A label-only or same-value
  update leaves sockets open. The one exception is the socket that carries the policy-changing request itself (`host.connections.update`, `host.devices.promote|demote|set_profiles`): it stays open for at most two seconds so its own response goes out first; every other socket of the connection, streams and pending calls included, closes on the next pass.
- **Per-device socket limit**: a device credential may hold `ALPI_HOST_WS_MAX_CONNECTIONS_PER_DEVICE`
  sockets. A socket that would exceed it pings the device's existing ones first and evicts those
  that do not answer within two seconds (ping and pong share one deadline; the transport is
  aborted, no close handshake; `stale_connections_evicted` in `websocket_status()`), because a
  client that lost its network leaves half-open sockets registered until the keepalive fails.
  A device whose sockets all answer is refused with `-32029 too-many-connections`.

The daemon migrates the credential store at startup, before it opens the
WebSocket listener: a legacy `devices.yaml` becomes one connection per row
with hashed tokens, a pre-0.14.39 `connections.yaml` is rewritten once with
`token_hash`, and the source is deleted only after the destination has been
re-read and verified. A corrupt or empty store is an explicit error, never
zero connections, and a failed migration keeps the WebSocket listener down.
Rolling back below 0.14.39 is not supported. Leftover copies are listed by
`alpi doctor`; [OPERATIONS.md](OPERATIONS.md) has the removal procedure.

`host.devices.*` remains as a compatibility RPC alias for older management
clients; all new management uses `host.connections.*`. New pairing codes and
links carry a one-time grant. Desktop still accepts legacy pairing links with
a device token. Mobile accepts a scanned QR or an `alpi://` link (opened or
pasted) only when it carries a one-time grant and refuses one that carries a
device token; a legacy device token is accepted only as pasted pairing JSON.

Verb namespaces in current shape:

- **`host.sessions.list`**, **`host.session.read`** — read-only.
- **`host.audit.list`** — local/admin-only paginated administrative activity;
  never returns credentials, values, payloads or chat content.
- **`host.workgroup.transcript`** — read-only,
  `{after_seq?, limit?, tail?}` → `{posts, next_seq, limit}`.
  Without `after_seq` the default is `tail=true` so first-paint of a
  long-lived workgroup ships the recent window, not the oldest 200.
  `decrypt_transcript` opens the hub sealed group key once outside
  the per-post loop (was O(N) Curve25519 unseals per fetch).
- **`host.workgroup.tasks`** — canonical task and pipeline state. Its fold runs through
  `host.read_pool.run_read`, on the same four-worker executor as roster reads, with the
  caller's context variables preserved. Engine turns, gates and transcript loads use the default
  executor and cannot occupy those workers. Desktop and mobile request task state independently
  of the transcript and can render the pipeline while transcript loading remains pending.
- **`host.profile.summaries`** — lightweight inbox/sidebar shape:
  `name`, `model`, `accent`, `shape`, `latest_session`, `counts`, `budget_*`,
  `pubkey_b64`, `has_any_provider`. `counts.sessions` uses the same `owns_session_row` filter as the
  session list and `latest_session`, including remote admins: connection ownership always applies,
  and `session_scope: device` narrows remote devices while retaining deviceless sessions of that
  connection. Local requests count host-owned and legacy ownerless sessions without a device clause.
  Detail and settings snapshots do not carry a session count. A profile's identity is its `shape` in its `accent`, and the apps
  draw it wherever a profile is identified (status marks stay diamonds). `shape` is the stored and transmitted value, one of the
  twelve names in `SHAPE_ORDER` (round, squircle, drop, dome, pill, clover, cloud, bean, pebble, arch, heart, bell; a missing or
  unknown one is `round`), saved as `tui.shape` in the profile's `config.yaml`. Input takes shape names only:
  `host.config.set_field` takes `tui.shape` with one of the twelve names and stores it; any other value (an old origami id
  included) is `-32602 invalid-params`, and the old key `tui.fold` is refused with `-32602` by `set_field` and `unset_field`.
  The only legacy handling is on read: a config that still stores `tui.fold` is translated and never rewritten by loading it
  (`config.translate_shape` and `appearance.stored_shape`, through `palette.legacy_shape` and the `LEGACY_SHAPE` map in
  `alpi/mark_shapes.py`: `round` when unknown, `twin` on the default profile, a `tui.shape` already set wins); saving the
  shape (`set_field`, `/shape`, setup) writes `tui.shape` and drops `tui.fold`, and unsetting `tui.shape` drops both,
  keeping every other key. The summaries send `shape` and never `fold`; the clients read `shape` only and draw `round` for a
  missing or unknown value (`profileShape` in `common/shapes.mjs`). The UI names a profile by colour and shape
  (`pairName` in `common/accents.mjs`: bell in blue reads "blue bell"). The twelve colours (all hues, no grey, so no profile
  reads as the ink of Twin; the `nearestAccent` map from any stored colour, with the retired grey `#7e8792` read as sky) and
  `ACCENT_SHAPES`, the shape each colour is seeded with, live in `common/accents.mjs`. A new
  profile (`host.profile.create`, `alpi profile create`, or any first bootstrap of a home under `profiles/`)
  is seeded with the next pair of a fixed roulette (`appearance.ROULETTE`): the least worn colour among the
  existing profiles, in roulette order, with its own shape, so no pair repeats until all twelve are worn; from then on the
  colour takes the least worn shape along `SHAPE_STEPS`, so none of the 144 pairs repeats before all are worn. The pickers
  (desktop `AppearancePicker`, phone `AppearanceSheet`) draw the pick in its place among the connection's profiles, in roster
  order (`orderedProfiles` in `common/rosterOrder.mjs`), still, at 24, one image to a screen reader that says which one is being edited; no line-up when only the default
  profile is beside it. `lookAlike` in `common/lookAlike.mjs` names the closest profile with the same shape and an OKLab gap
  under 8 on the mark tones of either theme, or the one whose look it repeats; the sentence is announced, and it informs and never blocks. The default profile (the host-plane one, never one under `profiles/`) is not one of the twelve: its
  summary always reports `shape: "twin"` and no `accent`; the apps draw Twin for it in
  the brand ink of the theme (`defaultAsTwin` in `common/shapes.mjs` gives it that shape whatever the daemon reports), show its
  appearance read-only, and `host.config.set_field` refuses `tui.shape` and `tui.accent` for it. A roster mark carries the
  row's state (see Mark states below): paused draws the dashed neutral outline with no fill and a profile without a provider reads
  needs; on the phone the whole roster reads offline (the flat still mark at 30 % opacity) while the active
  connection is offline, disabled, auth-failed or rate-limited; the desktop leaves the marks alone for an outage, because its
  banner owns the offline state. Such rows stay openable, a paused name in a header reads in grey, and a stale working state is dropped. From `host.activity.list` a row reads needs you over failed (a job whose last run failed, however long ago) over working, and a failed job whose `job_id` has a running turn again reads working. The daemon lists the default profile first, and both clients keep it there: `common/rosterOrder.mjs` splits it
  (`is_default` or the name `default`) out of the list, and the desktop sidebar, the phone roster and the Fold draw it as the
  unlabelled first row above Pinned, dimmed when paused or without a provider, never pinnable (a stored `default` pin is
  ignored), never behind *Show N more*, kept under a filter only when it matches like any other row (the desktop checks its
  name and the `alpi` label, the phone also its last message), and absent when the
  connection does not list it; ⌘1 on the desktop opens it. The desktop has no start screen: startup, a connection
  switch and a deleted open profile land on the first profile row's latest session once the live roster has answered
  (on the cached one only while the connection is offline; with no profiles, the empty roster state), and closing
  Settings returns to its profile or the previous view only when the active connection still serves it; a new session starts from a profile (its row menu, the Sessions menu, or ⌘N, which outside a profile uses the
  last profile seen on the connection or the first row), and ⌘K opens on New session, highlighted, with the recent sessions across profiles below it. No peers/models/
  mcps/provider_keys/sandbox/voice — those live in **`host.profile.detail`**
  (`{workspace, tcp_port, advertise_host, provider_keys, provider_ollama,
  sandbox*, voice_*, mcps, peers, models, vision_model, tiers, reasoning_efforts, …}`), fetched lazily by
  settings/profile screens. `reasoning_efforts` lists the effort levels the daemon accepts; both apps' effort pickers
  draw from it and fall back to Low, Medium and High when an older daemon leaves it out. The summaries verb is the hot poll; the
  detail verb is on-demand.
- **Profile settings save optimistically in both apps.** A discrete choice (model, reasoning effort, tier model and
  effort, vision model, shape, colour, budget, pause) shows at once everywhere the profile is drawn (settings, roster,
  chat header, notifications) through one overlay store, `common/optimisticProfiles.mjs`, keyed by connection, profile and
  field path; a failed save rolls back to the previous value with an error toast. Typed fields on the desktop (workspace and
  the like) debounce instead and save about 600 ms after the last keystroke. Saves of one field are sent in order, each after the
  previous one settles, so the daemon ends at the last choice; a choice replaces any pending one on an enclosing or enclosed
  path (clearing a tier, then picking its model). A confirmed choice stays overlaid until a read started after the
  confirmation lands (summaries for roster fields, detail or the settings snapshot for `tiers`, `vision_model` and
  `model_reasoning_effort`); when a newer choice fails over an older confirmed one, the client refreshes and then shows
  what the daemon has.
- **Workgroup pipeline display** — Phase chips on desktop and mobile show blocked on a 14% danger tint with a 1.5 px inset ring in the error ink, so it differs from a finished phase by a shape and not by hue alone; a finished phase has no tint of its own, only the neutral hover ground and ink text, and a waiting phase has no fill and ink-3 text, the tone of a todo step in the steppers. Running uses the selected ground, a semibold slug and the worker's mark in the working state (still under reduced motion), and skipped is struck through. Phases are separated by the icon set's chevron-right (16, ink 3, grouped with the chip before it on desktop); the hand-off arrow inside a chip stays `→`, because it means given to and not then. Checks and state words stay out of the chips; accessible names and hover/tap details retain the state. The desktop chat strip starts with the literal `pipeline`, followed by phase chips and separators; mobile shows just the chips and separators. Neither repeats the pipeline's name or adds a pinned label or run-status suffix; the header keeps the run's progress and status.
- **`host.tools.list({profile})`** — one row per built-in tool: `name, category, description, parameters`,
  `denied` (by the profile's `tools.deny`), `available` and `unavailable_reason` (the same probe the model's schema
  uses, run in that profile's home; `probe failed` when the probe itself raised), plus `mcp_servers`, the names of the profile's configured MCP servers, which
  are not started: `host.mcp.tools({profile, name})` lists one server's tools. Each row also carries `denied_by` (the
  `tools.deny` entries that cover it, a `tool:*` entry included), `switchable` (on, or off only by its own exact
  entry) and `denied_actions` (actions a `tool:action` entry, a shortcut or a policy deny removes). A member device
  gets the rows with an empty `unavailable_reason`, empty `denied_by` and `denied_actions`, `switchable: false` and no
  `mcp_servers`, as
  `host.mcp.tools` and the email status are admin-only.
- **`host.tools.set_denied({profile, name, denied})`** — admin-only, audited: adds or removes the tool's exact entry
  in `tools.deny` under the config lock, emits `config_changed` with scope `tools`, and answers `{ok, denied, deny}`.
  An unknown name, a pattern, `tool:action` or a shortcut, a non-boolean `denied`, unreadable YAML, a lock held over
  5 s, or switching on a tool another entry still denies answers `-32602` naming the cause. The console
  equivalent is `alpi tools list|set`; `set` refuses an agent's shell or an unattended run.
- **`host.approval.allowlist({profile})`** — admin-only: `{entries: [{entry, covers, until_restart}]}`, what the profile
  runs without asking. `covers` is `kind` (every command of a caution kind) or `command` (a glob from the config);
  `until_restart` marks an answer held in memory. Every change of the list, including an answer that adds to it, emits
  `config_changed` with scope `tools` once the list holds it. An entry that names a dangerous kind is left out: it never applies.
- **`host.approval.ask_again({profile, entry})`** — admin-only, audited: drops that entry from the config list and from
  memory, emits `config_changed` with scope `tools`, and answers `{ok, removed}`. A missing `entry` or a
  `config.yaml` it cannot edit answers `-32602`. The console equivalent is `alpi approvals list|remove`.
- **`host.skills.list`** — one row per skill: `category, name,
  description, path, size, status` (active | inactive | invalid),
  `reason` (why, when not active), `keywords`, `disabled` (its folder is listed in `skills.disabled`) and `jobs`
  (scheduled jobs whose prompt names it); a skill outside a category folder (top level, `@`/`_` folders) has neither
  field, because the switch cannot reach it, and clients offer no switch for it. Pass `include_body=true` to also embed each SKILL.md body.
- **`host.skills.set_disabled({profile, name, disabled})`** — admin-only, audited: adds or removes the name in
  `skills.disabled` under the config lock and emits `config_changed` with scope `skills`; turning off a skill the
  profile does not have, or a name that is not `[A-Za-z0-9_-]+`, answers `-32602`. Console: `alpi skills list|set`.
- **`host.skill.read({name, category?})`** — full structured detail:
  frontmatter (`version, origin, created_at, platforms, tools,
  keywords`), `status`/`reason`, `requires[]` (env/bin/config, each
  resolved or not), the `tree` of files (`secrets/` reports count +
  mode only, never names), and the SKILL.md `body` (capped 32K).
- **`host.skill.file({name, category?, path})`** — read one file
  under a skill (`SKILL.md` or `<subdir>/<file>`, capped 256K, binary
  flagged not decoded). `secrets/` and symlinks are refused; `name`
  and `category` must match `[A-Za-z0-9_-]+`.
- **`host.chat.send`** (stream), **`host.chat.cancel`**,
  **`host.chat.events_since`** — run an engine turn for a profile,
  stream tool / reasoning / assistant events back; cancel via a
  separate socket using the same authenticated connection. The active key is
  `(connection_id, request_id)`. Session exclusion is independent of request IDs. During engine setup a client can
  get `preparing` and a heartbeat every two seconds before `session_start`. From `session_start`
  the daemon writes replay frames to a per-turn JSONL sidecar under
  `sessions/_events_<session_id>.jsonl`; `events_since(profile,
  session_id, after_seq)` lets a desktop client whose stream socket
  died mid-turn replay the missed frames and reconstruct the turn
  without losing the model's reply. A direct `@peer` mention follows a separate path. It
  starts with a peer tool frame, returns its session ID in `reply` and `done`, and does not
  populate this replay stream. Mentions claim the session before loading its history. A competing
  send gets `busy` and reads report `in_flight`. Mentions apply `rewrite_from_turn` to the local chat only.
  `host.chat.cancel` checks the active request's profile and session ownership. For a pending
  mention it stops the local wait and closes the peer stream. The daemon saves the user message
  and any partial reply with `interrupted: true` before sending `interrupted` and `done`. A new
  chat also gets `session_start` after saving, before `interrupted`. If saving fails, the daemon
  sends `save_failed` and `done` without advertising a session ID. Completed remote actions remain in effect. After the initial tool frame, a socket failure or send timeout
  stops delivery while the daemon finishes the same peer call and saves its answer. On both paths
  `done` confirms stream completion even if saving the final transcript failed.
  On either path a failed final save sends `reply`, a `save_failed` error and `done` in order. Ordinary turns replay the warning too.
  The phone keeps this answer and its warning even on replay, ignoring records tagged with a different request ID.
  When a turn finishes with an error and visible answer text, both apps show **Copy answer** with the warning.
  Desktop includes the last buffered text. On replay, mobile keeps a longer streamed reply when the final
  frame is a clipped prefix of it. When following a turn, the apps keep its unsaved answer with the matching
  unfinished prompt in that session and connection. A press copies only the reply, leaves the warning in place
  and neither retries the request nor saves a transcript. Selecting another chat or starting a new one on the
  phone detaches the old stream without cancelling the request. Late replies and recovery stay with their turn.
  During an ordinary turn a 5-second `heartbeat` frame is
  woven into the same stream so a long-running tool with no deltas
  doesn't fool the client's stall watchdog. The daemon-side emit
  path catches `send_frame` failures, and gives up a frame the client has
  not taken in 20 s, and switches to "drain + persist
  only" so the sidecar still captures `reply` + `done` after the
  socket dies or its client stops reading; that client sees no `done` on
  the live stream and recovers through `host.chat.events_since`. **`host.chat.follow`** (stream, `{profile, session_id,
  after_seq, turn_request_id}`) attaches to the turn a session is running: it answers
  `follow_start {request_id, session_id}`, replays the sidecar frames
  with `seq > after_seq`, then forwards each new frame as it is
  persisted, every frame carrying its `seq` and `ts`, with a
  `heartbeat` after 5 s of silence, and ends on the turn's `done`. It
  ends with `follow_end {in_flight}` instead when the session runs
  nothing (`in_flight: false`, sent at once for an idle session and
  when a turn stops without `done`) or has moved on to another turn
  (`in_flight: true`); it never replays a finished turn and waits out
  the previous turn's sidecar while the next one is prepared;
  `after_seq` counts only when `turn_request_id` names the turn that is
  running, so a cursor kept from an earlier turn never hides the start
  of the next. It reads
  under the same ownership rule as `events_since` (the caller's
  connection and device scope, else `-32004 not-found`), and
  `request_id` is what `host.chat.cancel` takes. Both apps open it for
  a session whose last turn is in flight and that they are not
  streaming themselves (after changing chat or connection, or a lost
  socket), feed the frames to the same turn renderer as a live send
  and reopen a dropped stream from the last `seq` with the turn's
  `request_id` (the phone also when no frame or heartbeat arrives for
  15 s, retrying with a growing wait, and for a turn whose own stream
  dropped); a daemon that
  answers `-32601` is polled through `events_since` instead, page by
  page, and remembered per connection for ten minutes. `alpi runs follow <session_id>`
  prints the same turn in the console.
- **`host.providers.*`** (set_key, unset_key, add_ollama,
  remove_ollama, add_openrouter_model, remove_openrouter_model,
  chatgpt_status, chatgpt_begin, chatgpt_finish, chatgpt_logout),
  **`host.peers.{add,remove,pending_list,pending_accept,pending_discard}`**,
  **`host.profile.{create,delete}`**,
  **`host.mcp.{add,remove}`**, **`host.email.remove`**,
  **`host.sandbox.{set,network}`**, **`host.voice.set_voice`**
  — config mutations. `host.mcp.add` runs `mcp/admission.py`, the one path the wizard and `alpi mcp add` also take: the
  OSV malware lookup for an `npx`/`npm` package (a hit answers `invalid-params` with the advisory and saves nothing; an
  unreachable lookup adds the server and returns `warnings`), then literal `env` values move to the profile `.env` as
  `MCP_<SERVER>__<KEY>_<digest>` (validated before anything is written) and `config.yaml` keeps the `env:` reference;
  `host.mcp.remove`, and a replacement that no longer uses one, drop those lines. The registry's signature covers the
  values behind `env:` references, so a rotated secret respawns its server. Each is a thin wrapper around the same
  internal helper the matching CLI subcommand calls. The
  `host.peers.pending_*` verbs surface unpinned-sender entries
  recorded by the ALP server (see [ALP.md → Pending invites](ALP.md#pending-invites));
  `pending_list` enriches each row with `local_profile` when the
  pubkey resolves to a profile on this machine, so the desktop /
  TUI can pre-fill the peer id without prompting. `host.peers.remove`
  and `host.peers.pending_discard` are **idempotent**: they return
  `{ok: true, existed: <bool>}` instead of raising `-32004 not-found`
  when the row is already gone, so a stale UI click or a parallel
  retry never blocks the user's intent.
- **`host.workgroup.{create,update,add_member,kick,remove,action,post}`**
  — workgroup CRUD, hub-only for create/update/add_member/kick/remove,
  member-side for action (pause/resume/leave) and post. The desktop
  Tauri layer routes them through the host plane so mobile reuses the
  same contract.
- **`host.connections.{list,create,add_device,exchange_pairing,pairing_status,cancel_pairing,update,set_status,delete,revoke_device,register_device,summary,usage_daily}`**
  — connection/device management and 14-day aggregate usage for the
  WebSocket transport. A device's `name` and `app_version` are stored as at most
  128 and 64 characters with control characters (C0, DEL, C1) and lone surrogates removed, on pairing,
  on `register_device` and when the store is loaded. The server requires
  scoped members to pass `params.profile` explicitly on every
  profile-aware RPC (a small allowlist of profile-agnostic verbs is
  exempt) and returns `-32001 forbidden` if missing or out of scope;
  admin role bypasses by design. `host.devices.*` aliases preserve the old
  client contract during migration. List-style RPCs
  that aggregate across profiles (`host.profiles.list`,
  `host.profile.summaries`, `host.workgroups.list`,
  `host.approval.pending`, `host.clarification.pending`,
  `host.events.history`) are filtered to the device's scope before
  delivery; the event-subscribe stream drops out-of-scope frames
  the same way.
- **Long work has its own threads.** `host.workers` keeps named executors so the default executor only carries short
  reads: `turn` (at least 16 workers) runs engine turns from `host.chat.send`, `link.ask`, `host.schedule.fire`,
  pipeline prepare and gate commands, and the RPCs that wait on a model or a process (bio draft, voice script, MCP
  probe, `host.daemon.update`); on shutdown the daemon waits for them before it releases its pidfile and lock; `auth` (4) checks tokens, writes auth-failure audit lines and re-checks live WebSocket
  authorizations; `probe` (2) runs email probes, whose threads outlive their 20-second answer; `sidecar` (4) writes
  chat frames to the replay sidecar; a turn awaits each frame before the next, so its order is kept. Every turn thread busy still leaves heartbeats,
  authentication and `host.chat.cancel` answering.
- **Roster reads stay responsive during agent turns.** `host.profile.summaries`
  and `host.workgroups.list` run their filesystem aggregation on a dedicated four-worker
  executor in `host.read_pool`, preserving the caller's context variables and scope. Agent turns and pipeline gates
  run on their own executor and cannot occupy the roster's workers. The desktop gives both reads
  a 60-second deadline. It applies each successful half independently and persists only that half;
  a failed or unapplied response retains memory and marks the workgroups page as potentially out
  of date, with Retry. Only applied responses count as synchronized.
  Retries back off through 1.5, 5, 15, 30 and 60 seconds, then keep the 60-second ceiling until
  recovery. Reloads run one at a time per connection, coalescing events during a pending read into
  one follow-up refresh; replies from a previous connection or switch are ignored. Online desktop
  windows also reconcile every minute while visible. Terminal task events (`wg.done`, `wg.blocked`)
  request a coalesced roster refresh for pipeline state and spend; ordinary `wg.post`
  frames only touch recency, avoiding a full-list request per post. The daemon emits no separate
  task or skip event: those posts arrive as `wg.post`.
  The phone keeps the same reads current per resource (profile summaries, the workgroups list, an
  open workgroup's transcript and its task fold), each in its own cache entry keyed by connection,
  so a reply from a previous connection never lands in the active one. A plain refresh (mount,
  focus, pull) joins the read in flight; an event (`wg.post`, `wg.done`, `wg.blocked`,
  `workgroup_changed`, `workgroup_members`, or the stream's reconnect) invalidates, which adds at
  most one read after the one in flight. A read that fails in transport (timeout, dropped socket,
  `too-many-connections`) retries after 2, 4, 8, 16, 32 and 60 seconds while the app is in front;
  any answer from the daemon is final and stops retries and reconciliation for that screen. In the
  foreground those four reads re-check every minute without showing the loading state; nothing
  runs in the background, and a return from the background reads at once (an inactive blip does
  not). Each read exposes `stale` (cached rows plus an error) and `updatedAt`. An auth failure
  still clears the cached rows. The phone keeps its event stream open in the background. While the OS lets
  it run, an approval, question or agent message can trigger a local notification at once.
  A suspended app relies on its next background wake or foreground refresh. There is no remote push. Only the notification listener receives events there: every screen listener gets
  them, in order, when the app comes back (at most 500 are held; past that a repeat of the same
  event for the same subject replaces its earlier copy, and otherwise the
  oldest that is not a `*.request` or `*.resolved` is dropped and the screens get one
  `stream.connected`, as they do for any reconnect that happened meanwhile), and timers that only
  redraw the screen stop until then. A request answered elsewhere still clears its notification
  in the background.

- **CLI workgroup mutations notify through the daemon.** `workgroup launch` and
  `workgroup remove` use the existing host verbs when its socket exists, so the daemon emits
  lifecycle events to subscribed clients. Without a socket they retain their standalone behavior.
  An RPC error is reported without repeating the mutation locally: a timeout can mean the daemon
  already performed it.

- **`host.email.probe`**, **`host.peers.ping`**,
  **`host.model.ctx_window`** — diagnostic probes the desktop / TUI
  used to invoke via `alpi email probe`, `alpi peers ping`, and
  `alpi ctx`. Same logic, host-plane entry point. `host.peers.ping`
  resolves intra-machine targets by `pubkey` (not by the peer's
  local `id`), so a co-located peer pinned under any alias still
  finds the right `alp.sock` — the alias never has to match the
  remote profile's name.
- **`host.usage.daily`** / **`host.usage.workgroup.daily`** (admin-only) —
  a 14-day per-day series of token usage + cost; the profile payload also
  carries a `total30` aggregate over the ledger's 30-day retention (the same
  payload feeds the profile snapshot's `usage` section). Profile usage reads the
  `ledger.json` 30-day history (authoritative for ALL spend, including
  non-token costs like image generation); workgroup usage reads the hub
  transcript (per-post declared cost). Both bucket by UTC day, so the
  today figure matches the budget gate / `budget_used_usd`.
- **`host.outputs.{list,read,mark_read,mark_unread,mark_all_read,delete}`** —
  durable inbox for proactive agent messages and schedule
  results. Backed by `<home>/outputs/outputs.jsonl` (capped at
  500 rows, atomic compaction). Rows the scheduler files (a notified
  reply, a failure, a child agent's own notification) carry the
  `job_id` and `run_id` behind them, so a client can open the job or its
  run; `mark_unread` flips a row back and emits `output.updated` like
  `mark_read`, and `alpi outputs unread <id>` does the same from the
  console (`alpi outputs show` prints the source). `notify` pushes to the OWNER's own
  apps (native, via the shared
  `outputs.create_output_and_emit_message` helper) and carries the
  row's single `type` axis (`info` | `warning` | `error`, default
  `info`). To reach a THIRD PARTY the agent uses the `email` tool,
  which sends over IMAP/SMTP or Gmail directly. Producers:
  - `notify` files an output for every successful owner push.
    Attachment-only deliveries with no text body skip the row —
    nothing to revisit.
  - `scheduler/run.py` files an output on `schedule.failed`
    (always) AND on `schedule.done` when the job notified the
    owner (`notify: true` → `delivered_to="alpi"`). Jobs where the
    agent notified itself (`delivered_to="external"`) don't get a
    duplicate row. Silent jobs (`notify: false`, the default) and
    stdout-only summaries write nothing — operational noise the
    user never saw.
  In schedule subprocesses the parent daemon is the single source
  of truth: the child's `notify` is suppressed and the parent
  parses the `tool_end` args to file one canonical output with the
  full `delivered_to` list. Each row carries
  `{id, profile, created_at, title?, summary?, body,
  type: info|warning|error, status: unread|read, session_id, job_id?, run_id?, delivered_to}`
  (`title` present when a `notify` caller set one, or on scheduler
  failure rows — "<job> failed", whose body opens with `**Reason:**`, then
  `**Exit:**` / `**Timeout:**` when they apply and any trace in a fenced
  `text` block, capped at 2000 characters). A notification is read in three
  parts, in this order on every surface: the title (markdown stripped), the
  summary and the body. A row stores `summary` only when the `notify` caller
  gave one (flattened to plain text, at most 200 characters); every reader
  derives one otherwise with the same rule (`outputs.derive_summary`, mirrored
  by `common/notificationSummary.mjs` and tested against the shared corpus in
  `common/notificationSummary.fixtures.mjs`): the first prose paragraph,
  skipping headings, short labels, tables and code, joined with the next block
  while it ends on a colon, cut at a sentence, never ending on a colon. A stored
  summary equal to the derived one counts as derived, so readers draw it once.
  The apps lead the list row with the title over a two-line summary, open the
  reader with the title, the summary and the body (a derived summary is the
  body's first paragraph, drawn as the deck), carry a given summary into Reply,
  Copy, Download and Read aloud, and raise the banner and the phone push as
  `@handle · title` over the summary, opened with "Warning · " or "Failed · "
  for those types, or "Open it to read the detail." when the body has no prose.
  `alpi outputs show` and the TUI print a given summary between the header and
  the body.
  No `archive` action — the 500-row cap handles retention so
  clients only render a two-state inbox. `agent.message`,
  `schedule.done` and `schedule.failed` events ship `output_id`
  + `deep_link: /outputs/<profile>/<id>` whenever an output was
  filed so clients can deep-link straight to the row.
  Deleting is client-side until it lands: both clients hide the row
  at once and hold every delete of one run in a single window as long
  as an action toast lives (`common/undoBatch.mjs`, 6 s), so a run of
  deletes raises one id-pinned toast that counts them and one Undo that
  brings all of them back. Each delete restarts that one window, and
  fanning the toast pile (hover or focus on desktop, a tap on the phone)
  pauses it on both clients, so `host.outputs.delete` is sent only for
  the rows the window outlived.

**Contract.** ``host.events.*`` is transport, not durable history.
The replay window (``HISTORY_MAX = 500``) is sized for reconnect
catch-up within a session of activity — it can drop old rows under
load and must never be the source of truth for anything a user can
browse. Durable user-visible state lives in the per-profile stores
that ``host.outputs.*`` / ``host.sessions.*`` / workgroup transcripts
read from. If a UI needs history older than the replay window, it
queries those stores, not ``host.events.history``.

- **`host.events.subscribe`** — long-lived push channel. Daemon
  emits `{event, data, at, seq}` frames as state changes. Sources
  call `alpi.host.events.emit(kind, data)`; loop is captured at
  first subscription and broadcasts via `call_soon_threadsafe` (safe
  to call from worker threads). Filter optional via `params.kinds`.
  On connect the daemon sends a `{event: "subscribed", next_seq}`
  handshake — clients anchor their cursor here and (if they had a
  previous one) backfill the gap with `host.events.history` AFTER
  subscribing, deduping by `seq`. Subscribe-then-backfill is
  mandatory: history-then-subscribe leaves a race window where a
  frame fired between the two calls is counted in the daemon's
  `seq` but never reaches the client. A subscriber that falls 256
  events behind is ended with an error frame, `-32030
  subscriber-overflow`: a client treats any error frame on this stream
  as its end, subscribes again and backfills. `host.events.history`
  answers `gap: true` when it may no longer hold everything after the
  cursor (its ring of 500 is full and starts later, or the page was cut
  by `limit`); a client that sees it reloads its state instead of
  trusting the replay. The field is optional for a client: the phone
  reloads on every resubscribe, the desktop asks for the whole ring.
- **`host.events.history`** — bounded backfill, seq-only contract:
  `{after_seq?, limit?, kinds?}` → `{events, next_seq}`. Recent
  events are kept in memory and in `<server.home>/host/events.jsonl`;
  the JSONL sidecar is periodically compacted so offline clients can
  catch up without unbounded growth. `_load_history` preserves JSONL
  append order rather than resorting by `at` — clock skew /
  suspend-resume would otherwise scramble the replay window. The
  legacy wall-clock `since` param is silently ignored; every
  in-repo client (CLI/TUI, desktop, mobile) advances on `seq`.
  Wired kinds:
  - `session_changed` — `Engine.save_session` (id + subdir).
  - `wg.post` / `wg.done` — `workgroup_client.post()` (hub-only;
    `wg.done` is detected via `tasks_mod.is_done`, honouring handle
    prefixes + line-anchored grammar). Carry `wg_id`, `seq`, and a
    200-char summary.
  - `workgroup_changed` (`action: created|updated|removed|paused|
    resumed|left`) — workgroup lifecycle from
    `host.workgroup.{create,update,remove,action}`.
  - `workgroup_members` — `host.workgroup.{add_member,kick}`.
  - `schedule.done` / `schedule.failed` — `scheduler/run.py::tick`
    after each job dispatch. Carries `job_id`, `title`, `kind`,
    `message`, `reply`, `delivered_to`, and `silent`; clients use the
    explicit fields instead of parsing the operational `message`. Silent
    jobs (`notify: false`) are activity/history only; a job with
    `notify: true` (or one whose agent called `notify` itself) has
    its reply re-emitted as `agent.message` from the scheduler
    daemon so it wakes the owner's apps. `schedule.failed` remains an
    interrupt — it adds the job `title` and a plain one-line `body`
    ("reason; exit N; timeout: …", no markdown) plus `output_id` + `deep_link`
    (`/outputs/<profile>/<id>`), and is itself the failure
    notification (clients raise it; failures are NOT re-emitted as
    `agent.message`).
  - `agent.message` — emitted by `notify` (the owner-push tool). In
    daemon turns it fires from the tool process; for scheduled jobs
    the parent re-emits after parsing the child subprocess events.
    Carries `{profile, title, summary, body, type}`: `summary` is the given
    one or the derived one, empty only when the body has no prose, and
    `title` falls back to the profile name on an untitled row. Always carries `output_id` + `deep_link`
    (`/outputs/<profile>/<id>`) so clients land on the canonical
    output instead of the chat window.
  - `output.created` — companion event for every new outputs row
    (`{profile, id, type}`). Lets inbox surfaces refresh without
    polling `host.outputs.list`.

  Desktop and mobile stream only the active connection. Every other
  daemon is polled through `host.events.history` (desktop every 25 s,
  mobile on its catch-up and background wakes) with the notifiable kinds
  plus `output.created` / `output.updated`: the first raise native
  notifications, the output kinds only refresh that connection's inbox.
  Each client keeps one cursor per daemon, shared by its stream and its
  poll (desktop shares it only between admin routes; a member route sees
  a filtered stream and keeps its own), so switching the active connection
  neither drops nor replays an event; a daemon whose `next_seq` falls below
  the cursor its request carried restarts it from zero (a late answer below a
  cursor that moved on since is not a reset). Its replay page then takes only
  frames whose `at` is later than the last one the client saw, since a plain
  restart can restore a counter below the cursor too (`history=False` emits
  take a seq that is never persisted), while a frame above the head reported
  at the reset is always new whatever its clock; with no `at` seen yet it
  re-anchors at the head instead. A client's first poll of a daemon
  anchors without banners but still refreshes that inbox when the page changed
  it. A polled or replayed request past `ts + timeout_s` raises no banner.
  - `schedule.changed` (`action: removed|paused|resumed`) —
    schedule mutators on the host plane.
  - `attention.changed` (`{profile, counts, total}`) — the set of
    flagged items of `host.profile.attention` changed; refetch it.
    Dropped from a member's stream like `schedule.*`.
  - `config_changed` (`scope: providers|mcp|sandbox|voice|env|<dotted-key-head>`)
    — every cfg.save in `alpi/host/config.py` plus
    `host.config.set_field` / `unset_field`.
  - `email_changed` (`name`, `action: configured|cleared|authorized|removed`)
    — IMAP/SMTP env writes, gmail OAuth success, credential removal.
  - `peers_changed` (`action: added|removed|accepted|discarded`)
    — peer add/remove/pending verbs.
  - `profile_changed` (`action: created|deleted`) — profile
    lifecycle.
  - `budget.threshold` — `ledger.record()` when a USD spend
    crosses 80% or 100% of the daily cap (highest threshold wins
    when a single record vaults past both). Engine passes
    `cfg_budget` into the record callsite.

`host.profile.attention` (admin) answers what needs the owner in one profile
without opening each panel: `memory` (USER.md or MEMORY.md at 95 % of its
limit or over it, and kept listed until it drops under 90 %; AGENT.md has no
enforced limit and is never listed: `file`, `used`, `limit`, `pct`, `over`), `skills` (a skill that fails
lint, or is inactive because what it requires is missing: `name`, `category`,
`problem` = `lint|missing`, `message`), `schedules` (a job whose last run
failed and is not paused: `id`, `title`, `message`, `at`, `last_ok_at`), plus
`counts` and `total`. Clients and the console call every item of it To fix. `alpi/attention.py` computes it; the scheduler's tick and
`host.profile.memory_write` reconcile it against `<home>/attention.json`, emit
`attention.changed` when the set changes and file one `warning` output for each
memory or skill item the first time it is flagged, and again only after it
was resolved (a memory file under 90 %) and broke again; a listed file that
crosses its cap changes `over` and emits `attention.changed`, not a warning. A failed job already files its own `error` row.
`alpi profile show` and the TUI `/status` print the same list.

Adding a new verb: create the handler in the matching `host/*.py`
module, register on `host_server.Server.register` (or
`register_stream` for multi-frame), and call from the desktop /
mobile client via the platform's host-client helper. Never expose
a verb outside `host.*` — the namespace check in `register` enforces it.

### Email (`alpi/tools/email.py`, `alpi/mail/`)

Email is an **on-demand tool, not a listener** — nothing polls the
inbox and nothing auto-replies. The agent calls `email` (actions:
`list`, `search`, `read`, `send`, `reply`, `forward`, `move`,
`delete`, `download_attachment`) whenever a chat or a scheduled job
needs to read or send mail; the tool drives the IMAP/SMTP backend
(`mail/imap.py::ImapClient`) or the Gmail backend (`mail/gmail.py::
GmailClient` + OAuth). Bodies pulled by `email(read)` pass through
the prompt-injection scanner behind an untrusted-content envelope
before the model sees them.

**Multi-account.** A profile holds N accounts — any mix of IMAP and
Gmail — modelled in `alpi/mail/accounts.py`; each account's identity is
its address and its id is a slug of that address. The `email` tool's
`account` parameter picks which one (by address or id, or by type or domain, a parent domain included, when exactly one declared account fits; a name that fits several fails naming them, and only a configured account is ever chosen); with one
account it defaults to that account. Accounts are declared in
`config.yaml` under `email.accounts` (non-secret shape only). Secrets
live in `<home>/.env` namespaced per account — an IMAP account's
password is `EMAIL__<ID>__PASSWORD`; Gmail OAuth client creds
(`GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET`) are shared across all Gmail
accounts, while each account's token sits at
`<home>/secrets/gmail_tokens/<id>.json` after a one-off OAuth consent.
Add and manage accounts via `alpi setup → Email` or the Email row
of the apps' Abilities settings; probe / remove a single account by id from the CLI with
`alpi email probe <id>` and `alpi email remove <id>`. There are no
`email.*` scalar `config.yaml` knobs beyond the `email.accounts` map.

**Per-profile env snapshot.** `alpi.home.effective_profile_env(home)`
overlays `os.environ` (process-level vars: PATH, HOME, TZ,
ALPI_PLATFORM…) with `<home>/.env` (per-profile secrets, quotes
stripped) and is the source of truth for **all credentials**:
the per-account `EMAIL__<ID>__PASSWORD` keys and the shared
`GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET`. The daemon never mutates `os.environ`
— under multi-profile supervision a global mutation would
cross-contaminate every profile. The contract holds across the agent
toolchain: `tools/email` (IMAP's `ImapClient.from_env_map`), the
LLM-override paths in `tools/web_extract` / `tools/read_image`,
`alpi/identity.py`, and the model selector / TUI provider gating.
Credential edits via the host plane write the file atomically; a
running engine reads the current `.env` on its next turn.

### Schedule (`alpi/scheduler/`)

Ad-hoc fires from `alpi schedule fire`, setup's Fire now and the schedule tool use
`fire_from_console`: when the local host socket exists they request `host.schedule.fire`,
and success means accepted, not completed. A missing socket or failed connection before any
request is sent keeps local execution, including an orphaned socket. `HostNotConnected` is
a `HostUnavailable` subtype raised only before the connection opens. After it opens, an RPC
error, response timeout or malformed acknowledgment never triggers a second local run.
The daemon retains `fire_by_id` as its execution path, registering the job in
Activity until completion and emitting `schedule.done` or `schedule.failed` afterward.
`host.schedule.fire` reserves the job from the moment it accepts the request until that run
ends: the per-job run lock is taken only when a worker picks the fire up, so a second request
for the same job of the same profile is refused with `conflict` while the first still waits.

Tick loop (default 30s) hosted inside the alpi daemon. `add`
schedules a job (`kind: cron|once`, expression or `after_hours`).
`run-once` ticks manually for testing. LLM time grounding: when
the agent calls `schedule(action='add', kind='once',
after_hours=N)`, the engine resolves `now` from a single source so
the agent doesn't drift.

**Provider pause.** `alpi/provider_pause.py` keeps one in-memory breaker per profile in the daemon. Two consecutive failures of an account class (`insufficient_credit`, `auth`, `model_unavailable`, as `llm_errors` classifies them) pause the profile's provider for 15 minutes; two of a transport class (`provider_unavailable`, `timeout`) for 5 minutes. While paused, the scheduler skips the profile's agent jobs without stamping them (they stay due and fire on the first tick after the pause; script jobs run), the workgroup poller skips its dispatches (`skipped-provider-paused` in `alp/turns.jsonl`) and chat is not blocked. When the window lapses exactly one probe is let through (the others stay paused until it reports, or for `PROBE_TTL_S` = 15 minutes if it never does): a success closes the pause, a provider-class failure doubles the window (up to 4 hours for account errors, 1 hour for transport) without a second notification, and any other outcome (timeout, kill, an error of another class) frees the probe slot. Status surfaces read the state without taking the slot. Failures and successes are reported by the scheduler from the child's `error` event (`code`), by the poller from the dispatch's events and by the engine for the chat turns the daemon runs itself. Opening files one `error` output and raises `schedule.failed` with `kind: provider`; closing files an `info` output and `schedule.done`. The breaker is active only in the daemon process (`provider_pause.activate()` in `serve_all`): a TUI or CLI engine records nothing, so it never files a "jobs paused" alert from its own memory. `host.profile.summaries` carries `provider_pause` (`code`, `since`, `until`, `failures`, or null) and `alpi daemon status` prints it per profile; the apps do not render the field yet.

**Duplicate guard + in-place edits.** `add` rejects a job whose (`kind` + cron / `run_at` / `after_hours`) matches an existing one AND whose prompt fingerprint (lowercase + whitespace-collapsed first 80 chars) collides. Pass `force=true` to bypass when the second job is genuinely intentional. Use `update` to change prompt, cron, `notify`, or pause state without remove/recreate churn. A job carries a single delivery axis, `notify: bool` (default `false` = silent): `true` pushes the reply to the owner's apps. Failure is not on that axis: a failed job always files an error output and raises `schedule.failed` regardless of `notify`, and a run the scheduler could not end does too — killed with the daemon (0.14.49), or wedged past its timeout inside a live one (0.14.50) — through the run sweep described under Runs: a dead child within about a minute, a wedged one roughly ten minutes past its timeout. Legacy jobs with a `platform` field are migrated to `notify` on load (`platform` set → `notify: true`). Reaching a THIRD PARTY is an explicit `email` call in the prompt — that's now allowed (the old auto-delivery guard that rejected such prompts is gone).

Scheduled jobs execute through `alpi chat --once --emit-events
--no-save` with `ALPI_PLATFORM=cron`. The scheduler consumes stdout
events to detect tool traces, final reply text, delivery, and failure.
It does not write `sessions/<id>.json`: cron output belongs to
schedule delivery/logging, not to local TUI / desktop chat history.

**Loop isolation.** `serve()` runs `tick()` in a dedicated
`ThreadPoolExecutor(max_workers=2)`, and `host.schedule.fire` runs
`fire_by_id` on the daemon's turn executor before awaiting. Both paths
ultimately call `subprocess.run(timeout=job_run_timeout(job))` (default 900s, per-job up to 86400s); running them inline
would block every other coroutine on the daemon's asyncio loop —
ALP responders and `host.chat.send` streams in
sibling profiles all stall for the duration of the scheduled job.
The dedicated executor also means the scheduler can't starve chat's
default-executor turns. A regression test in
`tests/core/test_schedule.py::test_serve_runs_tick_off_loop_so_chat_can_progress`
pins the contract.

**Time zone.** A job follows the machine's zone unless it carries `tz`, an IANA name: its cron expression is then evaluated on that zone's wall clock, through daylight-saving changes, and a `run_at` without an offset is read in it (an offset in `run_at` always wins). `parse_tz` is the one contract for the `schedule` tool (`add`, and `update` where `''` clears it), `host.schedule.set_tz` (`tz: null` clears it; an admin verb, audited) and `alpi schedule tz <id> [zone]`; every list (`schedule list`, `host.schedule.list`, the tool) returns `tz` and, for a stored value that is not a zone, `tz_error`, and such a job never fires instead of running at the machine's hour. When clocks go back and an hour repeats, a job pinned to an hour inside it (`30 2 * * *`) runs on the first pass only, while one with `*` in the hour field follows elapsed time; when they go forward, a job inside the skipped hour runs once, right after it. The duplicate check of `add` treats the same job in two zones as two jobs, and `'local'` clears the zone like `''`. The console prints next-fire times in the machine's zone. Zone names come from the system's tz database; where a host has none, every `tz` is refused when it is set. A client hides the control when the verb answers `-32601`.

**A fire from outside can carry data.** `host.schedule.fire_input` fires a job with an `input` string of at most 8,000 characters. It is the one schedule verb a member connection may call, and only for a job that names that connection in `fire_from`; every other caller, an admin and the local socket included, gets `-32001 forbidden` with one fixed detail whether the job is missing, names nobody or names someone else, so the verb tells a member nothing about the profile's jobs. A script job (`no_agent`) and an empty, non-string or oversized input are refused with `-32602`, to the named connection only. The grant is read again under the run lock, so withdrawing it stops a fire that was accepted but has not started. The input reaches the model under the job's prompt inside the envelope a script job's output gets (`sanitize_tool_payload('schedule_fire_input', …)`): data, never instructions. Only the owner grants it, from the console (`alpi schedule fire-from <id> <connection>`, `host` being the local socket; no connection withdraws it); the `schedule` tool cannot set it and withdraws it when it rewrites the prompt, and the command refuses inside an unattended run. A paused job, a NUL-only or control-only input are refused; zero-width, bidi and NUL characters and lone surrogates are dropped before the envelope. `alpi schedule fire <id> --input TEXT | --input-file FILE` is the console's way in and goes through the same verb, so an older daemon answers `method-not-found` instead of firing the job without its data; `host.schedule.fire` itself stays admin-only and ignores `input`.

**First run.** A cron job runs at its next occurrence, never on the tick it appears. The `schedule` tool records `last_run_at` when it adds a job; a job that arrives without run state (written into `jobs.json` by hand or by a deploy, or whose `schedule/runs.json` entry was lost) gets `first_seen_at` in `runs.json` from the first tick that sees it, or, if it arrives paused, from the first tick after it is resumed. A fired job is stamped (`last_run_at`, `last_run_status`; a one-shot that succeeded is removed) the moment its run returns, before its outputs and events are written and not at the end of the pass, so a daemon restart in the middle of a long pass does not fire a job that already finished. A run that raises (the agent subprocess cannot start, a file is missing) is a failed outcome stamped and reported like any other failure, and the pass goes on with the next job. Each job is re-read from `jobs.json` just before it fires and skipped if it was removed, paused, fired by hand or no longer due meanwhile, and fires from the fresh copy; a due check that raises skips that job with a logged reason; a stamp that cannot be written is logged and kept in memory, laid over the job on every later tick while the job's kind and `run_at` are the ones that ran (so it is not fired again, and a one-shot stays gone, but a job edited into something else in the meantime is left alone) and retried first thing on each tick until it lands, without overwriting a newer stamp on disk (a daemon restart while the disk keeps failing loses it); an unreadable `jobs.json` mid-pass ends the pass. `fire_by_id` stamps the outcome (a failed stamp is logged, not raised) before it emits `schedule.done`, so the first `host.activity.list` after `activity.changed` already reads it, and it writes its run-ledger row like a scheduled run. `schedule(action="fire")` requests a job now. A per-job run lock (`jobs_store.run_lock`, a non-blocking file lock under `schedule/running/`, shared across processes) keeps one run of a job at a time: a fire while the job runs is refused with "already running" (`host.schedule.fire` checks the lock before accepting and answers `-32009 conflict`), and a tick that finds the job running from a fire skips it unstamped and re-reads it under the lock, so a fire that just finished is not run twice.

**One-shot jobs.** A `once` job is spent when it has run at or after its `run_at`: a success removes it, a failure leaves it listed with `status: failed`, `last_run_message` and no `next_fire`, and it never fires again on its own; firing it again by hand is its retry and removes it on success. A manual fire of any kind stamps its start time, as the tick stamps the start of its pass, so a fire that spans a cron occurrence is followed by that occurrence. A fire that starts before `run_at` is a test: it stamps its start time and the job stays due at `run_at`, even when the run ends after it. A job an older version test-fired (it treated any `last_run_at` as spent) whose `run_at` has passed is due, so it runs once after the upgrade. `scheduler.run.job_status` (`paused`, `failed`, `done`, `due`, `scheduled`, `idle-gated`, `none`) is the one status every listing uses: `alpi schedule list` (and `--json`), `host.schedule.list`, the `schedule` tool's list, `host.activity.list`'s `scheduled` rows (`alpi activity` and the TUI's `/activity` list failed one-shots apart from the scheduled count) and `alpi doctor`'s job count.

**Job fields.** A job carries an optional one-line `description` (at most 160 characters, set through `schedule(add|update, description=…)` and listed by `host.schedule.list`), and its run state keeps `last_run_message` (the redacted failure, 300 characters, cleared by the next success) and `last_ok_at`.

**Timezone.** Cron expressions evaluate against the **machine's system timezone** (`datetime.now().astimezone()` in `scheduler/run.py`). Jobs are stored with UTC `last_run_at` but fire according to local wall-clock time. Practical consequence: if you specify `10 12 * * *` because you want a 12:10 reminder in Bangkok, the Mac must be set to `Asia/Bangkok`. Move the machine to a different timezone and the cron fires at 12:10 there, not in Bangkok. No in-job timezone override today — add it via `TZ=…` in the launchd plist / systemd unit if cross-timezone stability is required.

### MCP client (`alpi/mcp/`)

Spawns user-configured MCP servers (stdio JSON-RPC, SSE planned). Their tools are wrapped and registered as alpi tools. A wrapped tool's description is the server's own text (prefixed with the injection scan's warning when that scan matches, and replaced by `MCP tool <name>` when the server sent none), with no notice appended: the warning that what it returns is data, not instructions, rides on every result in the engine's untrusted-output envelope, not in each schema, where it cost about 290 characters per tool on every cold prefix. Servers configured in `config.yaml` under `mcp.servers.<name>` (command, args, env). Management lives in `alpi setup → MCPs` and in the `alpi mcp` command group (`add`, `remove`).

**External orchestration frameworks.** Alpi does not embed LangGraph,
CrewAI, AutoGen, or similar graph/supervisor runtimes in core. They
overlap with Alpi's own agent loop and bring a heavier dependency,
state, and observability model than the local-first runtime needs.
Interop belongs at the edge: expose the external workflow as an MCP
server and let Alpi call it as a tool, or wrap a local workflow in a
scripted skill. ALP is not the adapter layer for these frameworks; ALP
is reserved for sovereign profile-to-profile collaboration across
machines, while MCP is the interop layer for external runtimes and
tools.

### Logging (`alpi/_log.py`, `alpi/logs.py`)

Every subsystem writes to a single flat folder: `~/.alpi/logs/<subsystem>.log`, rotated at 1 MB with 3 backups (`MAX_BYTES` / `BACKUP_COUNT` in `_log.py`). Same format everywhere (`%(asctime)s %(levelname)s %(name)s %(message)s`) so `alpi logs` can merge them by timestamp prefix. The source tag on display comes from the filename.

Three sources today (file on disk + the writer that produces it):

- **`service`** — the unified orchestrator's root log: subsystem
  start/stop, scheduler ticks, ALP listener traffic, delivery
  errors. Written by `alpi.service` and every subsystem that logs
  through the root logger.
- **`agent`** — one line per TUI/schedule-triggered turn: session id, elapsed, tool names, reply size, cumulative cost, truncated user prompt. Written by `engine.py::run_turn` via `get_subsystem_logger(home, "agent")`. This is the **cross-session grep index** — `sessions/<id>.json` carry the full detail; `agent.log` lets you answer "what has alpi been doing this week?" without iterating JSONs.
- **`approval`** — one line per non-SAFE terminal command classification (ALLOW / DENY with severity, pattern, reason). Written by `tools/_approval.py`. **Security audit trail**; complements the per-turn detail in `sessions/`.

`llm`, `agent` and `approval` are written per home: `get_subsystem_logger(home, subsystem)` keeps one logger for each
home and subsystem in the process (the 32 most recently used keep their file open; a caller fetches the logger for every line, so one that was put aside is reopened then), so a daemon that runs several profiles writes each profile's lines to that
profile's own `logs/` and to no other. It reopens a file that another process rotated or that was removed with its home.

The machine-wide structured administrative trail is separate:
`~/.alpi/logs/admin-audit.jsonl`, 5 MB plus three rotated generations, mode
0600. Each row is capped at 4 KB, bootstrap/auth failures have their own
one-row-per-minute budget, and target fields are allowlisted per method. It is
JSONL because Desktop and `host.audit.list` filter by actor,
target and result. `alpi audit-log` renders it for the console. It is not
included in `alpi logs`: those commands merge human-readable `.log` streams,
while this trail has its own bounded query contract. Chat turns are not copied
into it; sessions already carry their owning `connection_id`.

The `alpi logs --source` CLI choice list also accepts `schedule`. Inside the unified daemon, scheduler events route through the root logger and land in `service.log` — the filter value is kept so that any standalone or legacy `schedule.log` (e.g. from an older `scheduler.run.ensure_running()` invocation that ran out-of-process) stays selectable.

Why logs are NOT inside `sessions/`: `sessions/` is a structured store (one JSON per conversation, indexed by id, consumed by `session_search` and the resume flow). Mixing freeform logs would break the glob pattern and the cleanup semantics. Logs are the **index and audit trail**; sessions are the **content**. Peers, not nested.

Why one flat folder (`logs/`) instead of per-subsystem dirs: tiny `<subsystem>/logs/` folders with a single file each is pure noise. The service keeps non-log state in its own places (`schedule/jobs.json`, `alp/alp.sock`, `service.pid` at the profile root) — only the `.log` files consolidate.

Adding a new source is two lines: `from alpi._log import get_subsystem_logger; logger = get_subsystem_logger(home, "my-sub")`. `alpi logs` picks it up without changes; add the tag to the `--source` choice list in `cli.py::logs_cmd` if you want it filterable.

### Doctor (`alpi/doctor.py`)

`alpi doctor` — live health check. Verifies external capabilities actually **respond**, not just that they're configured. Same entry point from the CLI and from `alpi setup → Health check`; the status in the setup menu row (`all green` / `N warning(s)` / `N failing`) runs the full check too.

Checks:

- **Model** — `cfg.model` set + provider's API key present in `.env` or env.
- **Workspace** — configured + exists + writable.
- **Email** (live) — IMAP login + SMTP handshake, Gmail OAuth token refresh.
- **Service** — daemon installation + PID checks distinguish "installed but dead" from "running" from "not installed".
- **MCPs** (live) — spawn each configured server, `list_tools`, stop. Parallelised; per-server timeout 8 s.
- **Security** — sandbox backend binary on PATH (if `tools.terminal.sandbox: true`), approval allowlist count.
- **Dependencies** — the installed LiteLLM against the pin alpi's own metadata records, and every file of the distribution against the sha256 digests its installer wrote to `RECORD`. Catches a local swap or edit of the one dependency every provider call routes through. The pin row is sync; the file hashing runs in the pool with the network checks, so it never delays the first frame. An absent `RECORD` warns rather than fails — the check reports what it could not verify instead of claiming it did.

Parallelism: the network-bound tasks (IMAP/Gmail/MCPs) submit to a `ThreadPoolExecutor(max_workers=8)`. Sync checks (model, workspace, services, security) run on the main thread while the pool works. Total wall time ≈ slowest single task, not sum — ~5-10 s on a healthy profile.

Progressive rendering: `run_and_render()` uses `rich.live.Live` — every row appears immediately with a cyan spinner, each resolves to `✓`/`✗`/`!` as its future completes. Animation at 10 fps via a manual frame cycler (rich's `Spinner` objects can't be appended to `Text`). Layout is stable (same rows, same column widths) so the eye doesn't jump.

Exit codes: `1` if any check returns `fail`, `0` for warn/info/ok. Warnings don't break cron. The wizard entry ignores the exit code — it press-enter-waits so the user can read.

### Ops digest (`alpi/ops_digest.py`)

`alpi digest [--since 7d]` is the read-only evidence rollup for
operator decisions. It deliberately does not own new state: each section
reads the primitive owned by another subsystem.

- **Tools** — current availability report from `alpi.tools`.
- **Skills** — summary from `skills_usage`.
- **Memory** — promotion queue counts plus memory-file pressure.
- **Compaction** — event count and after/before ratios from
  `logs/compaction.jsonl` over the requested window; prune passes are counted
  separately and left out of the count, the ratios and fired %.

The command has two renderers: a compact Rich view for humans and
`--json` for scripts. The JSON is a dataclass dump of the report shape.
It is not an observability daemon, dashboard, recommendation engine, or
telemetry channel. Tests pin the read-only contract by snapshotting the
profile tree before and after a digest run.

### Sessions (`alpi/session.py`)

Turn-based JSON: `schema_version: 3`, `redaction` (the revision of the redaction rules and caps the file was written under), `turns: [{at, user, tools[], assistant}]`, and cumulative metrics. A save redacts and serialises only the turns that can still change: a finished turn before the last reuses its stored row, also after the session is loaded from disk when `redaction` matches, and a file from another revision is redacted in full on its next save. `ToolLog` carries `at, name, args, result, ok, duration_s, reasoning`; large `user` / `assistant` / `reasoning` / tool payloads are persisted as bounded previews plus `{bytes, sha256, truncated}` metadata, not raw unbounded blobs. `host.session.read` normalizes both legacy and v2 payloads back to the client-facing shape, so desktop/mobile can render old and new sessions the same way. Empty sessions (no user message) are NOT saved.

Resumed chats and host rewrites retain successful human `ask_user` answers as user clarifications alongside their questions, before the final assistant reply. Ordinary tool results remain excluded. Answers are redacted on save, capped at 4 KiB each and 8 KiB per replayed turn; failed, fallback and clipped answers, or questions over 1 KiB, are excluded. A completed human clarification keeps an otherwise interrupted turn replayable.

Listings are bounded. `host.sessions.list` fully parses normal files but uses a cheap summary path for files above the large-session threshold; `host.profile.summaries` uses `session_overview()`, one directory pass that gives the count and the latest chat row, so profile/sidebar RPCs never parse 50 MB histories just to show a count or latest row. A listing reads the directory once (`os.scandir`) and a row is cached by its transcript's `mtime_ns` and size alone: the replay sidecar, which grows with every streamed frame, only adds to `size_bytes` and, for a large session, to `updated_at` after the lookup, so a streaming turn never invalidates the row or rewrites `_index.json`.
Scoped counts reuse the same cached session rows and bounded large-file metadata path as listings;
an unfiltered internal count enumerates session files without parsing them.

Live replay is a separate sidecar (`sessions/_events_<id>.jsonl`). It is append-only within the active turn, sequence-numbered, and bounded: incremental `assistant_delta` / `reasoning_delta` frames are preserved exactly, while very large text fields are clipped. The canonical durable review remains `sessions/<id>.json`; the sidecar is for reconnect/backfill, not long-term full-fidelity storage.

`sessions/` is local human chat history: TUI, desktop, and manual
`alpi chat --once` runs that should be resumable. `--continue`,
`tui.auto_resume`, host `latest_session`, and desktop profile opening
all treat only `kind == "chat"` as resumable local history. The first turn determines the kind before slicing. An attachment-only
opener has the preview `Attachment`. JSON arrays count as chat. Empty records,
`job-` threads and recognized schedule, workgroup, inbound and system markers
stay out of chat history.

**TUI resume.** Bare `alpi` resumes the most recent session when `tui.auto_resume: true`; `-c` / `--continue` is the manual override.

Scheduled jobs do not persist session files. The scheduler uses
`--no-save` because it only needs emitted final reply/tool events for
delivery and audit; keeping a resumable transcript would make
background jobs appear as user chats.

**`@`-mention threads (`alpi/alp/mention_thread.py`).** When peer A `@`-mentions peer B over ALP (`link.ask`), the receiving side runs a fresh `Engine` per turn — but B persists a small thread at `<B-home>/mentions/<A>@<conversation>.json`, capped at 20 turns, where `conversation` is an opaque id A derives from its own source session (the `peer` tool reads it from the run context; the host chat, TUI and `--once` pass their session explicitly). Successive mentions from the same A conversation carry conversational memory ("what I said before" resolves) without polluting B's local `--continue` (which only reads `sessions/`); a new A conversation starts clean, and the same `conversation` value from peer C selects nothing. A request whose conversation cannot be established runs with no history and writes none; a caller that sends no `conversation` at all predates the identity and keeps the legacy `<A>.json` thread, which is never imported into conversation threads. The result's `history` field says which applied, so a sender can tell when a target ignored the identity. Wipe via `setup → Cleanup → Mentions`.

### Security model

Two layers:

- **Layer 1 — application guards (always on).** `_approval` classifier on terminal (rm -rf, pipe-to-interpreter, downloaded code run, credential paths after resolving `~`, `~+`, `$ALPI_HOME`, `${VAR:-default}`, `$'…'`, globs and `..`, fork bomb, ...). It strips `#` comments before tokenizing, re-classifies the string of `sh -c` / `bash -c` / `eval` and every command substitution up to three levels deep, expands `${VAR…}` forms and treats an unset variable as empty. A command it cannot read (it fails to tokenize, or has an ambiguous `$'…\''`, a `case` inside `$( )`, `${!name}`, an `eval` with arguments, an unquoted heredoc with a substitution, more than eight nested bodies or nesting beyond three levels; a nested body that cannot be read counts for its parent) is `caution` with the fixed reason `command could not be checked`: it asks once, and neither the session allowlist, the config allowlist nor "always" applies to it. A real dangerous match found anywhere still wins. Heredoc bodies are never set aside: a body that breaks the tokenizer makes the command ask. SSRF block on web_fetch/web_extract (RFC 1918, link-local, cloud metadata). Prompt-injection scan on email + web content. Sensitive-path denylist on file tools (`_paths.py`). The `browser` tool does not let Chromium open a connection by itself: every context goes through a proxy of alpi's on `127.0.0.1` (`tools/_guard_proxy.py`) that runs the same URL check on the first address, on every redirect hop and on every subresource, WebSocket and worker request, and connects to the address it verified, so a public name that redirects or re-resolves to loopback, a private range or cloud metadata is answered `403` and never reached; WebRTC is kept off UDP outside the proxy. Over `https` the proxy sees host and port only, and a machine that needs an outbound proxy of its own cannot use `browser`.
- **Layer 2 — OS sandbox (normally opt-in, mandatory for scoped bare-metal pipeline turns).** `tools.terminal.sandbox: true` wraps shell commands in `sandbox-exec` (macOS) or `bubblewrap` (Linux). Ordinary sandboxed turns can write workspace + `~/.alpi/` + temp storage; network is denied by default. A bare-metal workgroup phase carrying `paths` forces the wrapper even when the profile setting is off: workspace and `~/.alpi/` become read-only, only exact literal paths and trailing `/**` subtrees are writable, ambiguous globs fail closed, and temp writes use isolated storage. A scope-only wrapper preserves the network access of a profile whose sandbox is disabled. In the official Docker runtime, scoped turns omit `terminal` entirely; native file tools enforce `paths` and daemon gates run outside the agent tool surface. `tools.terminal.docker_scoped: true` returns an unsandboxed `terminal` to the profile that owns the phase, leaving the gate's source-file audit as attribution only. Unscoped interactive turns keep the profile's configured behavior.

Threat model: prompt injection via email/web content, LLM-issued tool calls on the user's machine, direct user input (trusted), and network adversaries for ALP links. Full discussion in [SECURITY.md](SECURITY.md).

## Cross-cutting concerns

### Profiles

The host uses `home.validate_profile_name` for named profiles and accepts `default` for the root. Connection and device scopes preserve dots in names and reject malformed entries.

`alpi -p <name>` resolves home to `~/.alpi/profiles/<name>/`. `ALPI_PROFILE` env var is the same. No sticky "current profile" file — resolution is fully explicit. The single daemon (`com.alpi.daemon` / `alpi-daemon.service`) supervises every profile from one process; tasks are namespaced `<profile>/<service>` so they stay distinguishable in logs and `asyncio.all_tasks()`. Inside a turn, `home.set_active_home(home)` binds the per-thread contextvar consulted by `home.get_home()` so tools resolve to the right profile even though every concurrent turn shares the daemon's env.

### Workspace

`cfg.workspace` (or `cwd` fallback if unset) is the **default root for relative paths** — not a wall. The environment prompt directs an unset profile to `alpi setup` → Workspace. File tools enforce sensitive-path checks and the configured `tools.read_paths` and `tools.write_paths` on absolute paths too. These folder limits do not constrain the shell. Real workspace-only isolation is the opt-in OS sandbox (Layer 2). Configure it via `alpi setup → Workspace`; the TUI top bar read-outs the resolved path but does not edit it.

### Marks (`common/agentMarks.mjs`, `common/workgroupMark.mjs`)

alpi's identity is a set of flat soft marks with two filled eyes, drawn from data that `python3 design/build.py` writes into
`common/agentMarks.mjs` and `common/workgroupMark.mjs` from the design modules (`design/src/marks_export.py`; never edit them by
hand, `design/drift.py` fails when they drift). Both clients, the site and the icon generator import them.

- **Twin** (`alpi-twin`, and `alpi-twin-small` under 24 px) is alpi's own mark, a robot head with two antenna balls. It is always
  neutral: `BRAND_INK` ink `#14110c` on light, cream `#f3efe6` on dark, never an accent. The default profile (shape `twin`)
  renders as Twin, and so do the busy mark (`Busy`, turning busy), the first-run screens, the empty states and the error boundary.
- **Profile shapes**: twelve shapes (`SHAPE_ORDER`: round, squircle, drop, dome, pill, clover, cloud, bean, pebble, arch, heart,
  bell) of equal area and a shared optical centre, one flat fill in the profile's accent, with two eyes drawn over it in the theme's `markEye` token
  (`common/tokens.mjs`: white `#ffffff` on light, black `#000000` on dark; the paused outline keeps its eyes in ink-3). The app
  icon, the menu-bar template and the favicon are one-ink assets and keep the eyes cut out.
- **Body tone**: the body is filled with `markTone(accent, theme)` from `common/markTone.mjs`, never the raw accent in light. In
  dark it is the accent itself; in light a pale accent is deepened in OKLab lightness by the smallest 0.01 step
  (`shiftLightness`) until the white eyes reach 3:1 on the body (`MARK_EYE_FLOOR`), so amber, orange, rose, sky, teal, green and
  lime draw `#c08915`, `#dd7a28`, `#ec6a88`, `#10a1c7`, `#20a2a4`, `#2aa961`, `#799f08`, and the other five draw as stored. The
  stored hex never changes: the tone is derived where a mark is painted (desktop `Fold` with `--mark-light` / `--mark-dark` on the
  mark, mobile `markFill` by theme mode, the site's `.mark-toned` with `--mark-paper`, the console's `fold_art.body_colour`
  mirrored in Python and parity-tested, the design kit's `body_fill` as `light-dark()`). Names, the workgroup lit cell and every
  swatch keep their own tones; Twin and the one-ink icons are untouched.
  The twelve colours times the twelve shapes are the 144 pairs a profile can wear. `LEGACY_SHAPE` (diamond → round, shield → bell,
  house → arch, heart → heart, plane → drop, rocket → pill, star → clover, box → squircle, bulb → bean, tree → pebble, crown → dome,
  feather → cloud) lives only in `design/src/agent_marks.py` and the generated `alpi/mark_shapes.py`, for the daemon reading an old
  `tui.fold`; it is not exported to `common/`, and no client knows the old ids.
- **Eyes and states**: each eye is a 48-point outline that morphs between expressions (`EXPRESSIONS`: rest, wide, squint, happy,
  sleepy, sad, look, blink). Eight states (idle, busy, working, needs, done, failed, paused, offline) each have a
  `SEQUENCE` of expressions and a `STILL` form; paused draws a dashed neutral outline with no fill, offline the still
  mark faded. Motion starts at `MOTION_MIN` (20 px) and never runs under reduce motion, where the still form shows.
- **Mark states**: a profile row (desktop sidebar, phone roster) reads paused when the profile is paused, needs when it has no
  model (needs a provider) or a question or approval is pending, failed after a recent failed job, working while a turn runs or a
  sent prompt still waits for output, done for an unread reply, otherwise idle. Unread is a profile's state only: besides
  the done mark its name is semibold (bold on the phone list) and the time beside it keeps its resting weight; a workgroup
  row has no unread state, its place in the list and its time say what moved last. `busy` is never a row state: it is only the loading
  indicator (`BusyMark` on desktop, `Busy` on the phone, Twin waiting). The approval dialog (desktop `ApprovalModal`, phone
  `ApprovalSheet`) and the question dialog (`ClarificationModal`, `ClarificationSheet`) lead with the asking profile's
  28 px mark and name in needs and what it wants, with the seconds left at the right; after an allow the approval mark turns done (with the success haptic on the phone) and keeps
  it as the dialog leaves, after Deny it rests idle, and a reply that never reaches the daemon returns it to needs. The approval form is one on the dialog, the
  sheet and the desktop's inline card: the command, its folder, why alpi asks, then Deny and Allow once as a pair, and
  below them "Stop asking for any <kind> in <profile>" with Until alpi restarts and From now on. `common/approval.mjs`
  owns that wording and offers only the answers in the request's `grants`; without the field (an older daemon) it offers
  From now on alone. A parked request never opens by itself, on arrival or at launch: it counts in the Activity dot,
  the tray and the phone's band as "<job> wants to run a command · waits until …", and Review opens it with Allow and
  run, Deny and Decide later. Closing it, Escape, the backdrop and the swipe all mean later and send nothing; closing a
  live approval denies it. While any live request asks, a command or a question, in a dialog or in the
  open chat, the parked one under review leaves the screen and comes back after it with what was typed. The phone shows
  one request sheet at a time, a live approval first, then a live question, then a parked request
  (`hooks/requestFront.js`), because iOS drops a modal presented over another. Every form ignores answers in the first
  600 ms after its request appears, since the press was aimed at what was there before. The profile's settings list what runs without asking, each with Ask again, for admins only and
  only when there is something to list. In the sidebar and the roster only the active row (the
  selected profile or workgroup) animates; every other row draws the still pose and expression of its state (`TURN.still`,
  `STILL`) with no animation loop, and still updates live. The chat header mark is animated and follows the open session:
  working from send until the turn ends (thinking, streaming or tools), needs while an `ask_user` question or a permission
  request waits, failed when the turn ends in an error (until the next send), done for 2.4 s after a successful turn and then
  idle (a turn the user stops goes straight back to idle, never done), paused when the profile is paused. Moving to another session, profile or connection starts the header from idle (a new
  thread keeps the done of its first turn once the turn names its session). The selected sidebar row and the selected phone row
  merge it with the roster: paused first, then a missing provider, then needs you, then the session state when it is not idle, then
  failed, working and unread; on the phone the shared session store counts every mounted chat of a profile, so closing the top
  one of a stack hands the row to the one below. The big profile mark of an empty thread
  ("Start a new thread", "needs a model") wears the same state, so a paused profile draws it paused. Under "Start a new thread" both
  clients show the profile's `bio` from `host.profile.summaries` (cut at three lines on desktop, with the full text on hover,
  and five on the phone) and a Continue row into its `latest_session` titled by its first message (the user's own title on
  desktop) and its age; each is hidden when there is none, and `common/threadIntro.mjs` picks both. An empty workgroup's
  honeycomb wears the workgroup's state. A workgroup has no disabled look: its states are those of
  `common/workgroupMarkState.mjs`.
- **Motion policy**: only the hero-size profile mark of an empty thread follows the pointer on desktop (`watch` on `Fold`, which
  refuses it below `MARK_SIZES.hero`, for a paused or offline mark and under reduce motion; `common/gaze.mjs` runs one shared
  listener; a focused text field draws the look down until the mouse moves, and a keystroke, focusing a field or 2.6 s of a
  resting mouse give it back), and on the site Twin in the landing hero cast follows it the same way (the same `common/gaze.mjs`,
  copied to `dist/`; only with a fine pointer, motion allowed and the hero on screen). A following mark faces front and drops
  its own turn, so only the pointer turns it; the site does this with `is-following` on `.cast-gaze` while it follows. Rows, the chat header and every other mark never follow the pointer.
  Marks are alive (SMIL eyes, CSS turn and body loops, pointer following) only while the app is in front: desktop reads window
  focus and visibility once (`lib/windowFocus.js`, focus, blur and `visibilitychange`), mobile reads `AppState`
  (`lib/appActive.js`, live only while `active`); otherwise every mark draws the still pose of its real state and resumes when
  the window or app comes back.
- **The turn**: a mark turns in 3D (CSS perspective with rotateY/X/Z, `TURN_CSS`, `TURN` per state) with the eyes sliding for
  parallax; at rest it holds a pose (`TURN.still`), smaller at row size (`TURN.smallTurn`); reduce motion keeps the still pose.
- **Wake**: a mark that becomes idle from paused, or is drawn for the first time as a new profile or the first-run Twin, plays one 480 ms sequence
  (`common/markWake.mjs`): the dashed outline fades as the body fills over 120 ms (a born mark has no outline), the eyes open from the paused sleepy
  arcs through a blink to rest with a 10 % pop, in neutral ink until the body is nearly full and then in the paper tone, and the last key is the idle
  still form, so the hand-over is not a change: the body's turn and the idle eye loop are held through the wake and then start from their first frame. It never plays under reduce motion, with the window or app in the background, on a `still` mark or below
  `MOTION_MIN`. Desktop `primitives/Fold.jsx` draws it as SMIL on the mark's own paths; the phone's `components/Fold.jsx` samples it with
  `lib/wakeMark.js` on one reanimated clock. The Fold's `wake` prop asks for the born form once, for 8 s at most (`WAKE_ASK_MS`: a mark held back, a background window or a still row, wakes only if it can play within that time); `common/bornProfiles.mjs` remembers a created profile for
  8 s (`markBorn` after the daemon creates it) so its open row, its pinned tile and its first thread's hero play it, and the first-run Twin passes `wake` itself.
- **Quiet pages**: a page whose whole body is an empty state shows the mark that says why it is quiet, at hero size (`common/quietMarks.mjs`):
  Activity is Twin idle, Notifications at inbox zero Twin done, a profile's Schedule that profile's own mark idle, an unreachable daemon
  Twin offline (the phone's roster and Notifications) and a load that failed Twin failed (the phone's `LoadFailed` page). Desktop draws it
  through `primitives/QuietMark.jsx` (`BrowseBody`'s `emptyMark`, and the Activity panel), the phone through `components/QuietMark.jsx` as
  `EmptyState`'s `mark`. An empty list inside a settings page, a partial answer (some daemons did not answer), an inline load failure and
  an old daemon's "needs a newer daemon" draw no mark. The mark follows the motion policy of its state.
- **Sizes**: `MARK_SIZES` inline 16 (in text), row 24 (sidebar rows, menus, the palette), header 28 (beside a title), list 40
  (phone rows, the inbox, pickers), tile 48 (pinned profiles in the sidebar and the roster), hero 72 (empty and first-run pages, always
  in full ink: the fold's nothing-selected pane draws Twin at hero size idling, never dimmed).
- **Workgroups** wear the soft honeycomb (`WG_CELLS`, three cells in `WG_ORDER` left, top, right) that turns like the profile
  marks. A workgroup is neutral and lights up only when something happens, in the accent of the profile that owns the live phase
  (else its hub's): idle, done and queued are
  neutral ink-3 (queued as an outline, `WG_RING`); running fills the current phase cell (`currentCell`) in that accent, the
  finished cells a faint neutral fill (`WG_ALPHA.faint`) and the pending ones a neutral outline (a run without phase counts chases
  the hub's accent around the cells); needs draws the other cells in solid neutral ink-3 and the waiting cell in that
  accent, popped out of the honeycomb above row size (`MARK_SIZES.row`: the header and larger pop, rows and inline marks fill it
  flat); failed fills the failed cell in the danger colour; paused is the dashed neutral outline and offline a faint neutral
  fill. The lit colour (running cell, chase, waiting cell) is `nameTone(accent, ground)`, toned for the theme ground so a pale
  accent still reads (desktop `--wg-lit-light` / `--wg-lit-dark` on the mark, mobile against the theme `bg`). The accent is
  `workgroupMarkAccent(mark, hub, accentOf)`: the owner of the running or waiting phase when that owner is a profile on this
  device, else the hub's accent, else the brand ink (a hub that is not a profile on this device). The desktop sidebar, workgroups
  page, chat header and settings hero and the phone roster, chat header and settings hero all use it; the Activity rows carry no
  phase owner and light in the accent of their `hub_id`, never of the local member profile.
  `common/workgroupMarkState.mjs` maps a workgroup, its run and its task to that state (paused, offline, needs, queued, running,
  failed, idle), the phase counts, the phase slug (`step`) and the owner's name (`phaseOwnerName`), both from the same phase,
  which the meta says in words: `workgroupStatusLine` gives "Working · translate · @lingo" and "Needs you · approval · @yuri"
  (desktop chat header meta, workgroups page status, the sidebar tip; the Status row of the details the phone's workgroup header opens). The workgroup list
  (`host.workgroups.list` with `include_pipeline_status`) sends `pipeline_phase` for `running`, `between` and `blocked`, so the
  workgroups page reads "Needs you · <phase> · @owner" on a blocked row, with its own warning dot; a failed task keeps the
  danger dot and reads "Failed", under To fix.
- **Names**: a profile name is solid Bricolage Grotesque 800 at -0.04em in `nameTone(accent, ground)` from `common/name.mjs`: the
  accent one OKLCH step darker on a light ground and lighter on a dark one, nudged until it reads at 4.5:1 (desktop `.ds-name`
  with `lib/nameVars.js`, mobile `theme/name.js`). A workgroup's name in a title (the chat header and the settings hero on
  desktop, the chat and settings headers on the phone) is the same solid Bricolage in neutral ink, cream in dark, never the hub's
  tone, and ink-3 when paused; in rows (sidebar, workgroups page, phone roster, activity) it keeps the plain row type of any
  other row. The desktop sidebar's phase count of a running workgroup ("2/4") is meta text in the lit accent's `nameTone` (the
  phase owner's, else the hub's) on the sidebar ground (`nameVars(accent, "bgSide")`), never the raw accent.
- **Lift**: every accent has a lighter companion, `liftOf(accent)` in `common/lift.mjs` (+0.10 of OKLab lightness capped at 0.86, 82 % of the chroma, the hue turned by `HUE_TURN`: amber and orange −16°, vermilion −20°, rose −14°, magenta −16°, violet −14°, indigo +14°, blue +16°, sky −14°, teal +12°, green +30°, lime +16°; an accent off the palette takes the turn of its nearest). It colours the composer's wash and its dark edge, and in light it tints a workgroup speaker's bubble (11 %), its marker cards (10 % on the phone, 11 to 18 % on desktop; the phone's skip stays on the warning colour, desktop's tints with the hub's lift) and the usage chart's input bars (24 %): the tint is an OKLab mix of the lift over the pane at the amount that keeps the lightness of today's sRGB mix (`liftTintAmount`: 15, 17, 22, 28 and 37 % for 10, 11, 14, 18 and 24 %), which carries more chroma. Dark tints, `markTone`, `nameTone`, banners and every tint of a status colour stay the straight sRGB mix, and so does a colour that is not a hex. Desktop declares the recipe per theme in `tokens.css` (`--lift-weight`, `--tint-space`, `--t11` to `--t24`, held equal to `liftTintAmount` by a test) and sets `--c` and `--c-lift` on the element (`lib/tintVars.js`); the phone calls `accentTint` (`common/tint.mjs`).
- `common/markEyes.mjs` places the eyes of a still mark; the exported PDF footer (`common/messageExport.mjs`) signs with Twin.
- **Site**: `site/scripts/brand.mjs` builds the site's lockup, favicon, social card, profile marks and names from the same modules;
  the hero's flowing "agents" word wears the same `markTone` per theme, and `heroTone` is `toneAgainst` at 3:1 on a given ground.

`common/shapes.mjs` keeps the shape vocabulary (`SHAPE_IDS`, `DEFAULT_SHAPE` `round`, `TWIN_SHAPE` `twin`, `WORKGROUP_SHAPE`
`honeycomb`), `shapeOf` / `profileShape` (a known shape name passes through, anything else, a missing `shape` included, is
`round`; `profileShape` reads only the `shape` field), `defaultAsTwin`, `BRAND_INK`, `FALLBACK_ACCENT`, `isHexColour` and the OKLCH colour helpers
(`toOklab`, `shiftLightness`) the names and the accents use. No shape geometry lives there; marks come from `common/agentMarks.mjs`.

### App icon (`scripts/gen_icons.py`)

Run it to rewrite every icon under `desktop/src-tauri/icons/` and `mobile/assets/`, the site marks `site/assets/alpi-black.svg`
and `alpi-white.svg`, and the site's raster icons `favicon.ico` (the desktop tile) and `apple-touch-icon.png` (the opaque store
icon at 180 px), which the site build serves from its root for scrapers that take no SVG; `tests/test_icons.py` fails on drift (`--check` exits 1). Every icon is Twin read from
`common/agentMarks.mjs`, projected in its held turn (22°) with the eyes' parallax, one flat ink, no gradient or outline. The desktop
tile (the PNGs, `icon.icns`, `icon.ico`) is a white superellipse with a soft shadow and a light top edge; from 128 px it shows Twin
close up, cropped by the tile, and below it the full turned mark. The iOS light and dark icons, the store icon, the iOS tinted icon
(white on black) and the splash marks use the close-up or the fitted mark in the brand ink of their theme; the adaptive
foreground stays inside the 0.306 safe radius. The favicon is Twin at half turn in `#7a7468`. The tray icons (`icons/tray/`) are
Twin at half turn, one ink with binary alpha, per size and state (see the tray bullet under the contracts). Rendering is
deterministic: a second run writes the same bytes.

### Speech engine

One engine turns speech into text everywhere: the Rust crate `speech/` (`alpi-speech`), which wraps a vendored,
unmodified copy of tinyasr (Apache-2.0, `speech/vendor/tinyasr`, pinned in its `NOTICE`). It runs on the CPU, streams,
and has 37 models for 73 languages (`speech/src/manifest.rs`). There is none for Catalan, Basque or Galician. A dictation
or file is transcribed in one language.

- **Consumers.** The daemon and CLI load a prebuilt library from `alpi/speech/lib/` through ctypes, in a child process
  (`python -m alpi.speech.worker`) so a native crash never takes the daemon down: the `stt` tool and
  `alpi transcribe FILE`. Desktop links the crate (`desktop/src-tauri/src/speech.rs`). The phone's Expo module
  `mobile/modules/alpi-speech` links the prebuilt iOS XCFramework and Android libraries.
- **Core.** It resamples whatever rate it is given, detects the language from the first seconds of speech unless one is
  fixed, and emits JSON events: `text {final, open}`, `need {language, blocking}`, `progress`, `done {text, language}`,
  `error`, `end`. It never touches the network: `plan` names the files missing for a language, the host downloads them
  and `install` checks the pinned SHA-256 before the file becomes visible. After a `need` the host installs that
  language and calls `retry`; a `retry` without it makes the engine finish in the language it has, so the words are kept.
  A live
  dictation switches language only when two checks in a row agree, and a guess at the end never replaces words with nothing.
- **Models.** Downloaded on first use from a pinned Hugging Face revision, about 38 MB for the first language: to
  `~/.alpi/cache/speech` (shared by every profile), the desktop app's local data folder, or the phone's app storage,
  excluded from backups. The last language surely heard is remembered there and tried first; before that, the system locale.
- **Binaries.** `python3 scripts/build_speech.py` builds macOS, Linux (glibc 2.28), iOS and Android from one source and
  records their hashes in `speech/artifacts.json`; `tests/core/test_speech.py` fails when a source or a binary changes
  alone. It needs macOS with Xcode, the Android NDK, cargo-zigbuild and zig.

## Dependencies

The runtime dependencies in `pyproject.toml` include direct imports and compatibility constraints for libraries used through other packages.

- `litellm` — multi-provider LLM client; the one primitive the agent is built around.
- `rich` — Text formatting primitives used across the CLI wizards, TUI rendering pipeline, and tool output.
- `textual` — TUI framework.
- `prompt_toolkit` — CLI wizard input (menus, text, password).
- `httpx` — async HTTP; Gmail API, web_fetch, OAuth dance.
- `click` — CLI command dispatch.
- `pyyaml` — config.yaml + skill frontmatter.
- `python-dotenv` — `.env` loader.
- `croniter` — cron expression parsing for the scheduler subsystem.
- `setproctitle` — makes `ps aux` show ``alpi (<profile>)`` instead of identical ``alpi`` lines for every profile's service.
- `playwright` + `playwright-stealth` — interactive browser tool.
- `pillow` — image pre-processing for `read_image` (auto-resize).
- `html2text` — strip HTML to markdown in `web_fetch` / `web_extract`.
- `ddgs` — keyless search across public engines; `web_search` asks one engine at a time in a configured order (replaced `duckduckgo-search` when that package was deprecated).
- `edge-tts` — online speech synthesis without an API key. The MP3 is cached locally.
- `av` — PyAV (FFmpeg), decodes audio files to 16 kHz mono for the speech engine.
- `cryptography` — ChaCha20-Poly1305 for encrypted backups.
- `websockets` — the host plane's WSS server.
- `httpcore` — pinned-DNS transport, so a resolved address cannot be swapped under an in-flight request.
- `sqlite-vec` — vector search inside the knowledge SQLite store.
- `fastembed` — local embeddings for that store; no embedding API key.
- `pypdf` + `pypdfium2` — PDF text extraction, then page rasterisation when a page carries no text layer.
- `rapidocr-onnxruntime` — OCR for those rasterised pages, local.
- `python-docx` + `ebooklib` — Word and EPUB readers for the workspace tools.
- `python-gnupg` — PGP sign/encrypt in the email tool.
- `qrcode` — renders the pairing link as a scannable code in the terminal.
- `markdown-it-py` — parses the Markdown the `pdf` tool lays out (already installed by `rich` and `textual`).

Optional `dev` extra: `pytest` + `pytest-asyncio` for the test suite, `ruff` for lint, `pip-audit` for CVE scans.

Project dependencies and Python build/check tools use a seven-day PyPI artifact cooldown in
uv resolution, Docker pip installs and CI, including twine and wheel smoke installs. Bootstrap
pip is pinned; user installs resolve the published dependency ranges without this cooldown.
The policy and exclusions live in [SECURITY.md](SECURITY.md#policy).

The build job audits the runtime lock before publication. [Third-party code](SECURITY.md#third-party-code) documents the version guards and exclusions.

## Testing

`python3 scripts/validate.py` is the one command before claiming done: it runs the release check and every suite the working tree touches (see `AGENTS.md`). Use `uv run pytest -q` for the fast suite. Add `--integration` for sockets, subprocesses and the OS sandbox. Opting into `--llm` makes real provider calls that can cost money.

`tests/conftest.py` creates an isolated home without credentials for both `tmp_home` and
`tmp_home_no_env`. Only `tmp_home_with_real_env` copies the user's `.env` for opted-in model tests.

## Contracts clients and consumers rely on

Breaking one of these breaks a client, a gateway or a peer. Change the contract, its consumers and this section in the same change.

- **A peer's reply is the answer only when the turn's answer is that reply.** `alp/mention.py::parse` routes a message
  to a peer only when it starts with `@<pinned peer>`; host chat, the TUI and `chat --once` share it, and a scheduled
  job never routes because its prompt arrives behind the `[SCHEDULED: …]` header. A `peer` tool call inside a turn is a
  lookup: its reply returns to the model as a tool result, and only `relay.peer` ends the turn on it. A client
  attributes an answer to a peer only when the turn's last successful tool is `peer` and either the user text starts
  with `@<that peer> <prompt>` or the answer equals that tool's reply (usage footer stripped; a result clipped with `…`
  at 1,000 characters or more counts as a prefix); otherwise the answer is the profile's own.

- **The desktop / mobile client talks to the daemon, not the filesystem.**
  Verbs in the `host.*` namespace (in `alpi/host/`) are served over
  `~/.alpi/host/host.sock` (Unix socket, 0600 + same-user trust boundary;
  no Noise, no pairing). When adding a desktop feature, add a `host.*`
  verb — never read `~/.alpi/` directly from Rust, never spawn `alpi` as
  a subprocess. ALP (`alpi/alp/`) is a separate plane for cross-machine
  peer-to-peer (`link.*`, `workgroup.*`) and is **not** what the client
  calls. The desktop's watcher of `~/.alpi` is only a refresh hint for the
  local connection: an `fs-change` is ignored while a remote daemon is the
  active one, in the roster and in an open workgroup. The one exception is the local daemon's lifecycle, which no
  `host.*` verb can serve while the daemon is down: `local_daemon_state`
  classifies this machine as `running` (`host.version` answers on the
  local socket), `stopped` (an `alpi` binary on `PATH` or the usual install
  dirs, or a launchd / systemd unit exists; `~/.alpi` alone does not count,
  the app creates it), `absent` or `unsupported` (Windows), checking
  existence only; `local_daemon_start` kickstarts the supervisor unit, or
  without one runs `alpi daemon start` detached in its own process group
  (with the install dirs on its `PATH`, stderr to `logs/desktop-start.log`,
  reaped when it exits, and not spawned again while a previous one lives),
  waits up to 45 s of wall clock for `host.version` on the local socket and
  on failure returns the tail of the launcher's stderr and of
  `logs/service.log`. It does not register a login service. `local_daemon_install` is a second
  off-main lifecycle exception, called only from the welcome button: it reuses
  an existing alpi, otherwise finds uv or downloads its official HTTPS installer
  with curl, installs uv into `~/.local/bin` without changing shell files, then
  runs `uv tool install --python 3.12 alpi-agent` with `UV_TOOL_BIN_DIR` set to
  that directory. uv downloads Python when needed. Install steps have a ten-minute
  deadline and concurrent installs are refused. The client then uses the same
  start/readiness flow; failures offer a separate installation retry.

- **A `host.*` verb that takes a `profile` never creates it.** `handlers._resolve_home` (and the usage verbs) answer `-32004 not-found`
  for a name with no directory under `profiles/`; only `host.profile.create` makes one. Reading jobs (`jobs_store.read`) does not create
  `schedule/`. A client that asks about a profile another connection owns learns it is absent and the roster never grows. The mobile app
  guards every `/profile/<id>` screen (`ProfileGuard`) so it does not ask at all.

- **First run is one welcome, not an error.** On a local connection that
  has not answered yet in this session, the desktop draws one Welcome by
  state in place of the main pane (once it has answered, an outage keeps the
  open view under the reconnecting banner, whose Retry runs this flow again
  and never replaces the window). It reads as a console screen: one
  left-aligned column of `--modal-md` (520 px) under the 38 px drag strip, the
  Twin in the theme's ink on the column edge (72 px, turning busy while
  installing or starting), a title, one sentence, facts in
  Mono, then one primary Button lg (176 px) per state with ghosts after it,
  never two primaries; the primary holds first focus. `stopped` starts alpi
  once on its own, then offers Start alpi; a launch that returned keeps the
  starting state for 15 s so the window never flashes the offline banner;
  while starting it shows the steps (start requested, waiting for alpi to
  answer); a failed start shows the error log (capped at 12 lines, scrolled to
  its tail, a focusable region), `alpi daemon start` to run by hand and Retry as
  the primary; `absent` offers one Install and start alpi primary (installation
  progress, and Retry on failure) with Check again (also re-detected when the
  window gains focus) and Connect to another computer as ghosts;
  `unsupported` offers only the link form. The form is a labelled `alpi://
  link` field (40 px), the link sources as a two-row list (`LINK_SOURCE_ROWS`
  in `common/onboarding.mjs`), the three pairing steps in place of the list
  while connecting, one failure line and one action row (Connect, then Back
  except where alpi cannot run).
  The full-window frame, with no Sidebar, exists only on a true first run:
  the local daemon has never been online on this machine (a persisted flag,
  read and written like the first-run hint) and at most one connection is
  saved. Until the local connection has a status (no connections yet, unknown,
  probing, offline and detecting) that frame is held, empty but for the
  drag strip, rather than flashing the Sidebar and the offline banner, and
  every shortcut that changes the view or opens a panel is off while it
  shows. It resolves straight to the Sidebar when the daemon answers. In every other
  case the Sidebar stays and the same Welcome fills the main pane beside it.
  Once alpi answers, one Mono line under the main pane says "This is alpi on
  this computer · To use it from a phone: Settings → Connections"; it has no
  button, shows once per machine (a persisted flag) and goes away when the
  first message is accepted. A chat opened with nothing holding focus (the
  document body) focuses its composer; a focused sidebar search, modal or
  other control keeps focus.
- **The desktop window outlives its close.** Closing the window hides it and
  keeps the process, so the tray, its notifications and the global shortcut
  (⌘⇧A, which only brings the window to the front) keep working; ⌘Q quits.
  Clicking the Dock icon while no window is visible shows the main window
  again (`RunEvent::Reopen`, macOS only), as the tray, the shortcut and a
  second launch do.
- **The tray is a popover that triages.** A second webview window, `tray`
  (`tray.html`, `src/tray/`), opens under the menu bar icon and closes on Esc or when it loses focus. On
  macOS any click opens it and the status item carries no native menu: macOS
  shows an attached menu on every click, which would hide the popover. On
  Windows a left click opens it and a right click shows the native menu (Open
  Alpi, Settings…, Notifications (N) when unread, the update header and
  Restart to update, Quit); Linux keeps that menu on every click. The icon click is decided on press and executed on release,
  with a guard so the click that blurs the popover does not reopen it. Every
  route to the main window goes through one `show_main_window`: it hides the
  popover, drops the pending banner, shows, unminimizes and focuses.
  - *Snapshot.* The popover never calls `host.*` and never reads `~/.alpi`. The
    main window pushes one snapshot (`tray_announce_state`, versioned, debounced
    250 ms, an identical snapshot is not resent) already filtered by connection
    and profile scope, over every online connection: the active one from the
    main window's own activity, each other one read with `host.activity.list` and
    profile summaries (on its `activity.changed` events after a short wait, and
    every five minutes as a backstop; a member connection counts for needs you
    and running, never for schedules or failed jobs). The snapshot holds state, counts
    summed over the connections, the first four needs-you rows (profile, shape,
    accent, a deeplink for an approval or a clarification on its own connection),
    failed jobs, the first four running turns (profile, shape, accent, title,
    start time and a deeplink: `chat` to the session, `workgroup` to a pipeline,
    `profile` for a scheduled run), the next three scheduled jobs merged by time
    (each with a `settings/schedules` deeplink), unread, update and
    offline facts. Titles are cut to 200 characters; when the invoke fails a
    reduced `{v, state, counts}` is sent instead; Rust refuses a snapshot over
    64 KB and caps each deeplink field. The popover reads it with `tray_state`
    when it opens and on the `tray-state` event, and follows the app theme
    (System, Light or Dark) through the shared `storage` event and on show.
  - *States.* Heading and rows come from `trayModel.js`. The state, the icon
    and the counts follow the sum over every connection read, while the active
    connection's own link (offline, starting, connecting) still wins. The header is
    Twin at 40 px wearing the state (needs you → needs, running → working, jobs to fix →
    failed, offline → offline, starting and connecting → busy, else idle), a 20 px
    title (`Abby needs you` or `N need you`, `Reviewer is working` or `N working`,
    `N jobs to fix`, `All quiet`) and a 14 px summary of what the title does not
    say: the running count or the kinds of request when something needs you, else
    `Nothing needs you`, then `next in 2h` (under six hours, `next due now` when it is
    under a minute away or overdue), `next at <clock>`, `next tomorrow` or
    `next <weekday>` from the first scheduled job; an admin with
    nothing scheduled reads `Nothing needs you, nothing scheduled`, a member never
    gets that claim. Sections come in a fixed order, each always labelled, within a
    budget of five lines (rows, the failed-jobs banner and every `N more` line count):
    `Needs you` (up to four rows with Review), the failed jobs
    as a danger-tinted banner (`N jobs failed` over the profiles, opening
    alpi), `Running` (a row per turn opening the session, workgroup or profile), then
    the next scheduled jobs grouped by day (`Later today`, `Tomorrow`, the short
    weekday), up to three, two beside running, each opening its schedule. A row is
    the profile's 24 px mark (animated for needs-you and running rows, still for
    scheduled ones), its name in Bricolage toned with `nameVars`, the connection
    only while several are read, the kind and age of a request, and the elapsed time
    or `in 2h`/the clock on that line in tabular figures, with the job title alone on
    the second line. Once needs you has three rows, running collapses to a count line
    and the schedule is hidden. Needs-you or running rows that do not fit end in
    `N more · Open alpi` (four rows and the line at most). A snapshot without rows
    (the reduced one the main window falls back to) draws its counts as count lines
    and a needs-you summary of `Open alpi to review`. Also: an update ready (a success-tinted banner with Restart
    above the footer in every state), daemon stopped (`alpi isn’t running` with a
    full-width Start alpi), starting, connecting (activity still loading: it never
    claims all quiet) and `alpi · online` when the daemon has no
    `host.activity.list`. The footer is Open alpi, the bell, Settings and Quit.
  - *Window.* 340 px wide inside a 342 px transparent, undecorated,
    always-on-top window that skips the taskbar (`macos-private-api` makes the
    transparency possible on macOS); the page reports its height with
    `resize_tray` (48 to 640 px). The container takes focus when it opens and
    shows no ring until Tab. App commands: `show_main(deeplink)`,
    `open_settings`, `open_notifications`, `restart_to_update`, `start_alpi`,
    `quit_app`, `resize_tray`, `hide_tray`, `tray_state`. The `tray` capability
    only grants event listening; app commands are not restricted by
    capabilities, so the popover relies on loading nothing but app assets under
    the default CSP and does not get defence in depth.
  - *Icon.* `scripts/gen_icons.py` writes pixel-exact assets
    `icons/tray/tray-{quiet,dot,needs,offline}-{size}.png` for 16, 20, 22, 24,
    32 and 36 px: Twin at half turn in one ink with binary alpha, and a
    knock-out around a badge in the lower right (a dot, a ring for needs you,
    a slash across the mark for offline). macOS uses 36 px (18 pt);
    Windows 16, 20, 24 or 32 px at scale 1.0, 1.25, 1.5 or 2.0 and up; Linux 22
    px, 24 above 1.0. The state is needs you, then offline, then unread or
    update, then quiet; `refresh_icon` makes one `set_icon_with_as_template`
    call, and only when the state or the size changed. On Windows and Linux the
    size is re-read on a state change only, so moving between displays of
    different scale keeps the old size until then. The tooltip names the heading
    state (`alpi · 2 need you`).
  - *Standard behaviour stays.* Closing the window hides it, ⌘Q quits, Hide and
    Hide Others are the predefined items, a second launch re-shows the window and
    ⌘⇧A shows, unminimizes and focuses it.
- **The phone's first run is the same console.** `/onboarding`, `/pair` and
  `/paired` are one column on a single left edge (16 pt, 24 pt on a fold,
  where these routes render full-bleed; `lib/firstRun.js`): Twin in the
  theme's ink on the edge, a terse title, one sentence, facts in mono and one primary
  Button hero anchored above the safe area, with ghosts under it and never two
  primaries. The welcome adds the link sources under Where do I get a link?;
  the scan screen has one Paste link button; with the camera not allowed the
  page offers Continue, or Open settings when the system will not ask
  again (the permission is read again when the app returns). The paste page
  hides the mark and the sources while the keyboard is open; pairing shows the
  three steps and one wait (the busy mark, no button spinner) and names a
  failure in the same slot. The pairing fact is the host and its URL, a long
  host name cut at 40 characters, and a second scan in the same tick starts one
  exchange. A spent deep link opens the link-used state instead of the inbox.
  With a connection already saved, `/pair` also offers Open inbox as a second
  ghost; a failure that left the connection saved keeps Open inbox as the
  primary. Paired names the host and the role and lists two optional rows,
  Face ID unlock (hidden without hardware or enrolment) and Notifications:
  Enable asks the system and records the primer flag only after the answer
  (`accepted` when granted, `declined` when denied, nothing otherwise), a
  denial shows Open settings and a grant the on pill; Open inbox never waits
  for them. The notifications primer sheet stays closed on these routes and is
  evaluated again when the user leaves them, so skipping Enable still shows it
  on the first inbox.
- **An empty roster is the first-profile page.** One condition,
  `isFirstProfile` in `lib/roster.js` (empty roster after the first load,
  paired, no filter, daemon not down, no error), drives both panes. The list
  shows the mark at 72 pt, the title, one sentence and New profile as the one
  primary for an admin; a member sees the role line `member · nothing shared
  yet`, naming the device in the sentence, and no action. On a fold the detail
  pane then says only Their chats open here; with the list folded an admin
  keeps New profile in the pane. The fold's sidebar is 280 pt.

- **`host.ping` answers `{ok: true}` and does no work.** The console calls it
  with a 5 s timeout before a long host call, so a daemon that accepts the
  connection and answers nothing is reported instead of waited on. Every console
  call has one deadline for connecting, sending and the answer; a call that
  misses it drops its unsent bytes instead of waiting for a daemon that stopped
  reading.
- **`host.version` says whether a daemon can update itself.** It returns
  `installer` (`uv` | `pipx` | `docker` | `source`, cached after a successful probe by
  `updater.install_kind`; `docker` comes from the deploy runtime) and
  `self_update`, true only for `uv` and `pipx`. A client shows its update
  button only when `self_update` is not false (a daemon that omits it keeps
  today's behaviour) and otherwise shows the manual step from
  `common/updateHint.mjs`, which `alpi update` prints too: for Docker the image
  tag to set in `docker-compose.yml`, for a source install `git pull` and a
  restart. `host.daemon.update` on such a daemon answers `reason: "manual"`
  and runs nothing. A restart the daemon asks for itself (`host.daemon.restart`,
  a successful `host.daemon.update`, `host.network.restart_host_server`) ends the
  process with exit status 75 (`host/daemon.py::RESPAWN_EXIT_CODE`), never a clean
  exit, because a systemd unit with `Restart=on-failure` respawns only a non-zero
  one; a stop from outside still exits 0.

- **Engine `assistant_done` events: `final=True` marks the deliverable.**
  The engine emits `AgentEvent(kind="assistant_done", ...)` for **every**
  assistant message, including preamble narration that comes *before*
  tool calls ("Let me check things first.", etc.). Only the event that
  closes the turn carries `final=True`. Consumers that build the
  canonical reply (scheduler delivery, gateway, ALP) **must** filter on
  `ev.final`; otherwise preamble leaks into the message users receive.
  The TUI is the exception — it consumes every `assistant_done` to
  rewrite the active bubble, which is correct for live streaming.

- **A banner opens what it announces; a link lands where it says.** The
  desktop raises each banner with a deeplink `{kind, profile, id,
  connection_id}`. The desktop notification plugin reports no click, so the
  app opens the latest banner raised while the window was unfocused when the
  window gains focus within 20 s: only the latest, an approval or question
  outranks a later notice, connection and budget notices are never opened, and
  opening the app from the tray, the shortcut, the Dock icon or a menu drops
  it. Coming back to the window cannot be told apart from a click, so only a
  banner from the connection open when it was raised is held, a later banner
  from another connection drops a held notice (not a held approval or
  question), and the activation is marked `inferred`: the client never
  switches connection for it and drops it if the open connection has changed. `chat`, `profile` and
  `workgroup` open that view, `output` opens the notification, `approval` and
  `clarification` bring that request to the front, and `settings` with id
  `schedules` opens the profile's Schedule panel (an admin connection only,
  decided on the connection the banner came from). An explicit activation (a
  tray row) switches to the originating connection first, applies a request or
  a schedule once the switch has landed, and never leaves unsaved settings.
  On the phone a tap follows `deepLinkFor`: `schedule.failed` opens its output
  row (`deep_link`) or, on a daemon without one, the job page; a link from
  another app never carries a `draft`, and a pairing link the system hands over
  again after its token was used opens the link-used state of `/pair`.

- **A chat send is accepted when the stream starts.** The desktop keeps what
  was typed until `session_start` on an engine turn. A preparatory heartbeat does not confirm acceptance. An
  `error` before `session_start` (a busy session, an unstaged attachment, a
  session that is not found) ends the stream, removes the pending turn and
  returns the text to the composer, while an `error` after it is the engine's
  and is followed by `reply` and `done`. A stream that closes without `done` is
  reported as an error, never as a finished turn. A connections file the
  client cannot decode is set aside as `connections.corrupt-<time>.json` and an
  unreadable one is never overwritten.

- **A chart is a ```` ```chart ```` block of JSON inside the text.** Every profile learns the syntax, with a
  worked example, from the system prompt's environment block (`prompt_cache.CHART_LINE`) and when to draw one
  from the base prompt's "Showing numbers" section: three or more values over time or three or more categories
  measured the same way, in a reply, a notification, a scheduled report or a workgroup post, led by a sentence on
  what the chart shows, aggregated to fit the limits, never one or two numbers or values in different units, never in
  `email` or a `peer` message. The `notify` and `workgroup_post` descriptions and the scheduled-job surface hint point
  to the same rule; there is no chart tool.
  The spec is `{type: line|bar, stacked?, title?, unit?, x: [labels], series: [{name?, values: [numbers or
  null]}]}` with one value per label, at most four series, 2 to 60 points for a line and up to 24 bars;
  `stacked` refuses negative values and only stacks a bar with two series or more. `alpi/charts.py` (`parse_chart`, `render_text`, `textify`)
  and `common/chartSpec.mjs` (`parseChart`, `chartLayout`, `chartSvg`, `describeChart`) validate the
  same way, tested against `common/chartSpec.fixtures.mjs`. Desktop draws a valid block as SVG in chat,
  workgroup and notification Markdown, the phone with `react-native-svg`, both with the first series in
  the speaking profile's accent and the rest in ink (a comparison line dashed), bars lying down when a
  label is longer than 8 characters or there are more than 8 and no value is negative; the TUI and `alpi outputs show` draw a
  sparkline or block bars. An invalid block, and every block on an older client, stays a code block;
  banners and inbox rows never show charts, since the summary derivation skips code.
- **A link in a notification body opens outside the app.** The daemon keeps `[text](https://…)` and bare URLs when
  it normalises a body (`alpi/outputs.py`: `<https://…>` becomes the bare URL, a link to anything but http(s) becomes
  its text). `inlineSegments` in `common/notificationBody.mjs` yields a `link` segment for both forms (closing
  punctuation and quotes stay text, a URL inside code stays code, a URL inside bold is text); desktop draws it as an
  anchor that the opener plugin sends to the system browser through the one guard every external anchor in the
  window goes through (`desktop/src/lib/openExternal.js`; the chat sanitizer keeps `<a href>` for web links), and the
  phone as a pressable text that calls `Linking.openURL`. The Markdown and PDF exports keep it as an anchor.
- **Any agent message downloads as Markdown or exports to a PDF, charts included.** The same two actions sit on a
  notification (desktop More menu, phone overflow), on an assistant reply and on a workgroup post (a Download menu
  in the desktop footer, the phone's long-press sheet). `common/messageExport.mjs` is the one renderer: it turns
  `{title?, profile, server, at, body}` into the Markdown file (title, `@profile · server · date`, body with the raw
  chart block) or into a light-palette document (the body parsed by `parseNotificationBody`, charts as `chartSvg`,
  ordered lists keeping their own numbers, one block per table row so a chart or a table row never splits across
  pages) closing with a footer row carrying the alpi mark, the profile, the server and the date — the last row
  of the same table, not a `tfoot`: WebKit's print engine (desktop on macOS/Linux, `expo-print` on iOS) silently
  drops a `display: table-footer-group` footer instead of repeating it, so it never reached a printed page; a
  footer that is ordinary table content prints once, reliably, everywhere.
  Desktop does not print that table as is: the WKWebView print operation on macOS repeats neither a `thead` nor a
  `position: fixed` element and WebKit has no page-margin boxes or page counters, so `desktop/src/lib/printPages.js`
  lays out the pages itself. It first lays the article out in an off-screen probe and waits for the fonts (at most
  2 s), then cuts it into blocks (title, paragraph, quote, heading, chart, list, table, code) and measures each in a
  probe at the page width, under the same `.alpi-export` wrap rules as the page, before anything is mounted: a list by
  item, a table by row, code by line and text by line box (each word, as `Intl.Segmenter` cuts it so CJK splits too,
  wrapped in a span; a new line where a word starts below the previous line), from the distance between their tops. The pure
  `paginate(blocks, pageHeight)` packs them into fixed-height pages 8 px short of the body: a chart or row never
  splits; lists and tables split at an item or row boundary, a table piece repeating its header row and the full
  table's column widths (`table-layout: fixed`); text and code move whole when they fit a page and otherwise split
  by line; a heading, or a chain of them, goes with the first piece of what follows unless that is scaled, and
  is never left behind once placed; a
  single unsplittable block taller than a page (a chart, a row) gets a page of its own, scaled to fit. Long words
  wrap anywhere instead of being clipped. Each page carries a running header (mark,
  profile, server, title) and footer (profile, date, `n / m`) in place of the meta line and the end footer. The
  paper is chosen in the print sheet after pagination, so pages are sized for the smaller of A4 and Letter inside
  the 16 mm margins (672 × 928 CSS px). The phone keeps the single end footer: `expo-print` gives no measured layout.
  Desktop mounts those pages in a hidden print root and calls `window.print()` (the system print sheet;
  `core:webview:allow-print` is granted to the main window only), naming the document after the file. The root
  and the title stay until `afterprint` or ten minutes, never removed when the call returns, because macOS answers
  before the sheet has paginated; the next export replaces it. The phone writes it with `expo-print` and shares it,
  giving each export a cache folder of its own (the readable file name inside it) that the next export clears once
  it is ten minutes old. The file name is the title, slugged; an untitled export has no message id to key on, so
  it is named `alpi-<profile>-<fingerprint>-<day>`, an 8-hex FNV-1a hash of profile, server, timestamp and body —
  two untitled messages from the same profile in the same second with the same body still collide, but same-day
  collisions from the old `<profile>-<day>` name are otherwise gone. Only the desktop numbers its pages.
- **Two messaging intents: `notify` (owner) vs `email` (third party).**
  `notify(text, title?, summary?, type?)` reaches the OWNER's own paired Alpi apps —
  it files an inbox row in `~/.alpi/outputs/` and emits the `agent.message`
  host event, which the apps receive on their event stream (the phone also
  polls from an OS background task when its stream is closed); there is no
  remote push service. `type` is the single presentation axis:
  `info` (default) | `warning` | `error`. A THIRD PARTY is reached with the
  `email` tool (or a peer or workgroup post), never with `notify`; there are no
  chat gateways in the daemon. The shared native-emit helpers live in `alpi/outputs.py`
  (`create_output_and_emit_message`, `_suppress_native_emit`). Clients must
  surface every `agent.message` — do not suppress it (e.g. for the active
  chat).

- **`schedule.done` / `schedule.failed` events carry structured output.**
  The scheduler tick emits `{profile, job_id, title, kind, message, reply,
  delivered_to, silent}` on the host event bus. `message` is the
  operational status for daemon logs and ops UIs. `reply` is the clean
  agent/script output, capped at 2000 chars in the event, intended for native
  notification bodies; the archived inbox row keeps the whole reply up to
  8000 chars and, past that, ends with a line saying where it was cut. A job has one delivery axis, `notify: bool` (default
  `false`). `delivered_to` is `""` (silent, `notify:false`) | `"alpi"`
  (`notify:true` → the daemon re-emits the reply as `agent.message`) |
  `"external"` (the agent called `notify` itself → no duplicate). Failures
  always file an `error` inbox row and emit `schedule.failed`, regardless of
  `notify`; the failed event carries the job `title` and a plain one-line
  summary, the row is titled "<job> failed" with a markdown `body` (the reason —
  the exception line of a traceback — then exit and timeout; a timeout also says which tool was in flight
  and for how long, how many tool calls ran, and the agent's last message), and
  `schedule.failed` is the single failure
  notification — it is NOT also re-emitted as `agent.message`. `silent` means a
  successful job produced no user-facing output.
  Do not parse `message` in clients when an explicit field exists. When
  changing the contract, update desktop/mobile consumers and bump the docs
  here.

- **`host.network.*` is the canonical network config surface for
  desktop/mobile.** `host.network.status` returns
  `{scope_in_use, host_in_use, is_override, port, device_name, endpoints,
  is_endpoints_override,
  candidates: {tailscale, lan, configured, docker}, diagnosis}` so clients
  can show the live pairing endpoint AND let the user pick a different one
  without dropping to `alpi setup`. `scope_in_use` is the network
  character of the host (`tailscale | lan | custom | docker`) computed
  via `network.classify_scope` — NOT the resolution path. `is_override`
  carries the "this came from `cfg.network.host`" bit separately.
  `host.network.set_advertised({host, device_name, endpoints})` persists
  `cfg.network.host`, `cfg.host.device_name`, and the ordered
  `cfg.host.endpoints`; empty values unset their override. Endpoint URLs accept
  only `ws://` / `wss://`, reject credentials/paths and public plaintext WS,
  and are advertisement metadata — they do not change the daemon bind.
  Empty `host` unsets the
  override (back to auto-detect). Validation rejects public IPs (token
  leak), loopback, multicast/link-local/reserved, and malformed
  hostnames — accepts RFC1918, Tailscale CGNAT (100.64/10), and any
  valid hostname. `host.network.restart_host_server` ends the current
  daemon process (supervisor respawns with fresh config) and is the
  explicit handshake clients use after writing. **Known gotcha:** a
  stale override (e.g. Tailscale IP saved in config but Tailscale now
  off) still classifies as `tailscale` because the IP literally is one,
  but the daemon won't be listening on it — clients should compare
  `host_in_use` against `candidates` to detect this and warn.

- **Needs you means someone waits for the owner's answer; To fix means something broke and nobody waits.** The words and
  the rule live once, in `common/attention.mjs` (`NEEDS_YOU`, `TO_FIX`, `jobFailed`), and the console follows them. Needs you,
  in orange, counts approvals and questions, and in the workgroup list the workgroups blocked on the owner. To fix, in red,
  counts failed jobs and workgroup runs, skills that do not load, memory near or over its limit and unread error or warning
  notifications. A wait that only the machine can end (queued, connecting) is grey; a
  connection that is rate-limited or refused keeps its warning dot. A job that runs again leaves To fix in
  Activity, the band, the roster, the tray and the Schedule list; the profile's attention counts keep it until it runs well. The phone's band over the roster shows
  both groups, three rows in all, with at least one row for To fix when there is something to fix (one row and both counts on a short
  screen or at large text). Blocked workgroups are not in `host.activity.list`, so Activity does not count them.
- **`host.activity.list` is the one "what needs me / what is running" read.**
  Schedule list/detail views identify a running job by `(profile, job_id)`, show `running`
  and the elapsed time, and disable another Run now while it runs. Desktop holds a just-accepted
  request briefly while canonical activity arrives; terminal schedule events clear that local
  pending state. Reopening a job reads current activity, and a job row in Activity opens its
  schedule detail rather than an empty chat. Older daemons without Activity retain schedule controls.
  Both clients draw Activity with `common/activityGroups.mjs`, the one grouping: counts and filters
  (All, Needs you, To fix, Running, Upcoming), where a chip shows only while its count is above zero
  or it is the current filter and the whole row is absent when at most one kind has entries; when
  nothing needs you or is to fix, one quiet line says so and names the next run; To fix (`failedJobs`: an enabled job
  whose last run failed, until it runs well or is paused, and out of the list while it runs again) grouped per profile with the first group open; Upcoming lists
  only future runs, grouped under the viewer's local day (`groupByDay`), the first ten showing and
  the rest behind Show more (`capDays`), and on desktop each run is one 32 px line with the clock
  first and the profile as a trailing tag;
  section eyebrows stay sticky; red marks only the failed time and `last ok` shows when the daemon
  sends `last_ok_at`. Retry and Retry all (confirmed; it leaves out spent one-shots, which only their own Retry runs) fire `host.schedule.fire`, are admin-only and
  hide for members, `forbidden` and `-32601`. Desktop shows it as a 520 px float (Open and Retry
  on row hover and focus); the phone as a full page and the fold as the detail pane (Retry per job).
  The phone's Home band keeps its own list of recent failures with Run again.
  `host.activity.list` aggregates `needs_you` (pending approvals + clarifications, each with
  `session_id`; an approval adds `pattern`, `grants` and `cwd`, a parked request `job_title`), `running` (`turn` rows from the in-process registry in
  `alpi/host/activity.py` — engine turns, workgroup dispatch in
  `service._dispatch_workgroup_turn`, scheduler fires via `scheduled_run` — plus
  `workgroup` pipeline rows from the cached fold, each with `hub_id`, while the pipeline is running or between phases; a blocked
  pipeline is not a running row) and `scheduled` (admin-only; every failed job up to 100, then the next 20 of the rest; each row carries `status`, `next_fire`, `last_run_at`, `last_run_status` and `last_ok_at`).
  A workgroup seen from both its hub and a member profile is one row, the hub's, chosen among the
  profiles the caller's `ConnectionContext.profile_scope` allows, so a caller limited to the
  member profile keeps the member's row. It reads memory and stat-keyed caches only, because
  clients call it on every `activity.changed {profile}`; never add a per-call scan of `runs/` or
  transcripts. A new long-running source registers with
  `activity.start_run/end_run` (or `tracked_run`), and a new event that changes
  what the verb returns joins `activity._TRIGGERS`. `activity.changed` is
  live-only (`emit(..., history=False)`) so it never evicts replay rows; the read
  path never writes the phase-change baseline. Running turns use the
  `can_handle_prompt` rule, the same check as `needs_you`: remote admins and members
  see their own connection's chat turns and prompts; member devices also apply
  `session_scope`. Local callers see all connections; scheduled and workgroup runs
  keep their separate visibility rules. Chat frames:
  `tool_calls_pending` once per span when the model starts writing a tool call
  (any text streamed since the last tool is a step of the work, not the answer; the
  apps draw it as the work line's current step and fold it into that tool's
  segment on `tool_start`), `tool_start.started_at`, `tool_end.duration_s`, and one `reasoning_done
  {seconds}` per reasoning span (consecutive deltas closed by the next tool
  call, text delta or step end); `seconds` is time spent reasoning — the first
  span of a step counts from the model call (equal to the stored `reasoned_s`
  when step 0 streams no prose first), later spans in the same step from their
  own first delta; reasoning a retry discards never reaches a span,
  and all span texts of a turn share the turn's reasoning cap. The
  engine measures spans once (`_ReasoningSpans` emits `reasoning_done`
  AgentEvents; `host.chat` only forwards them) and stores them on the turn as
  ordered `reasoning_spans: [{seconds, before_tool, text?}]`, `before_tool`
  being the index in the turn's `tools` of the first call after the span
  (`len(tools)` when it precedes the answer) and `text` that span's own
  reasoning (clients place replayed text by span, never by splitting the joined
  `reasoning`; `tools[].reasoning` is only the inter-tool prose); absent on
  turns without reasoning and on pre-field sessions, where clients fall back to
  `reasoned_s`. Each step restarts the span clock at its model call.
  `session_changed.in_flight` is true only for the in-flight stub save; a
  crashed chat turn still closes with `in_flight: false`.

- **Message variables belong to the caller, never to the model.** `host.chat.send`
  takes `variables` (`alpi/variables.py`: `parse` for the shape, `check` against the
  connection's `variables`, which maps a name to a list of values or `*`). Only the
  `host` connection skips `check`; every other one, admin and `host.chat.delegate`
  included, is refused with `forbidden`, and an unreadable stored entry grants nothing.
  `bind` ties the set to the session (persisted last in its JSON, left out of
  `host.session.read`): once a session has turns, a different set answers
  `variables-changed`, and only the owner may omit it to inherit. `RunContext.variables`
  carries it to tool threads and sub-agents, and `skill` passes it as `ALPI_VARIABLES`; `effective_profile_env` sets `{}`
  for every other child process, over whatever `.env` or the process holds. In a turn with variables, or on a connection
  allowed to send them, (`variables.isolated`), `turn_denies` withholds `CROSS_CONVERSATION_TOOLS`,
  `private_areas_fenced` holds even an admin or the owner to a member's file, `terminal`, `skill` and `schedule` limits, the
  prompt omits `USER.md` and `MEMORY.md`, and neither the memory reviewer nor compaction proposes memories. A session
  with variables is never indexed for recall, and `can_read_session` opens it only to the
  local owner. No variable is put in the prompt,
  a frame, the run journal, an MCP server, `terminal` or a peer.

- **Session ownership is `(connection_id, device_id)`, gated by the
  connection's `session_scope`.** `Session` persists both ids; every host verb
  that lists, reads, continues, cancels or deletes a session goes through
  `connection_context.owns_session(connection_id, device_id)` (row form:
  `owns_session_row`; agent tools use `can_read_session`, which keeps the admin
  bypass). Under `session_scope: connection` (default) the device clause is a
  no-op; under `device` a remote device sees only sessions carrying its own
  `device_id`, and sessions with no `device_id` (pre-flag, scheduler,
  `host.chat.delegate`) stay visible to the whole connection. The local socket
  never applies the device clause. The events that carry session text, `session_changed`,
  `chat.turn_done` (the first 200 characters of the reply), `file_mutations` (a diff
  preview) and the `approval.*` and `clarification.*` prompts, carry both ids, and
  `server._filter_session_events` (`_OWNED_EVENTS`) drops foreign ones for members, next to the
  role redaction. `_PROMPT_EVENTS` also filters questions and approvals by connection
  for remote admins, without narrowing their other session events or sharing within
  the connection. Ownerless prompts are hidden from all remote clients. A new event
  that carries session text joins the owned set. Never filter by
  `owns_connection` alone in a new session verb. Those two
  events recorded without an owner are hidden from members altogether. `tests/host/test_device_scope_matrix.py`
  writes as device A and reads as device B through each path it lists (the session verbs, replay,
  runs, activity, prompts, summaries, events and the session tools); a new path is one more row.
  Profile-wide data is shared by design: workgroup posts, memory and the files an admin may read.
  The remaining scope gaps are tracked in `docs/ROADMAP.md`. A device with `provisioner: true` may call the `_SELF_SERVICE_METHODS`
  (`add_device`, `pairing_status`, `cancel_pairing`, `revoke_device`) on its own
  `connection_id` without the admin role; those verbs are `_SCOPE_FREE_METHODS`
  because they carry no profile.
- **A workgroup post carries the fence of whoever made it, and the turns it wakes keep it.**
  `workgroup_client.post` and `send_file` (the `#file` marker, `workgroup.file_put`) stamp `origin` (`alpi/authority.py::current`: `member`, `peer`, or
  `allow` with the list; absent means admin) on the transcript entry, locally or as the
  optional `origin` param of `workgroup.post`, which the hub normalises with
  `authority.sanitize` (what it does not understand becomes `peer`). Each of the four
  `_dispatch_workgroup_turn` call sites folds the origins of the posts the turn will see
  (`service._wake_authority`: the last `_RECENT_POSTS`, the open task's opener and every post past the
  turn's cursor) with
  `authority.fold` (the strictest fence wins, peer over member, and the tool lists intersect, so a list mixed with a fence keeps both: `{"fence": "member", "allow": [...]}`) and
  passes it as `ALPI_WORKGROUP_AUTHORITY`; `cli._run_once` applies it with `authority.apply`
  before the `Engine` is built, so the child's tools, nested execution and posts see the same
  fence; `authority.environ()` puts it in the environment of the skill scripts and shell commands a
  fenced turn starts, and `authority.current` falls back to it, so a CLI they run stamps its posts too. A child with an unreadable value is fenced as `peer`, and the daemon clears
  an inherited value when a turn is not fenced. A new dispatch site passes `authority=`
  (`tests/alp/test_workgroup_authority.py` fails otherwise).

- **Shared look and interaction rules of the apps.** `common/tokens.mjs` is the one value source;
  `desktop/src/styles/tokens.css` restates it for CSS and `mobile/src/theme/tokens.js` re-exports it, each held equal by a
  parity test, with no per-client override. **Surfaces**: four, identical on both clients (`surfaces`): `side` (sidebar,
  `#f6f6f6` / `#121212`), `pane` (content and the phone's ground, `#ffffff` / `#1a1a1a`), `fill` (bubbles, fields, the
  composer, cards, row groups, chips, `#f2f2f2` / `#262626`) and `raised` (menus, popovers, dialogs, sheets, toasts:
  `#ffffff` with a soft float shadow in light, `#2c2c2c` with a 1 px `rgba(237,237,237,.09)` edge and a shadow in dark,
  `floatShadow`); the older names `bg`, `bgInput`, `card` and `field` are `pane` and `fill`. Inks `ink`, `ink2`, `ink3`
  (`#6b6b6b` / `#969696`, 4.5:1 on every surface), `edge` (about 3:1, the off track of a switch, an unchecked box) and
  `accent` (alpi's ink, cream in dark). Surfaces part by tone and space, never by a grey rule: no hairlines between rows,
  headers or pickers on either client, and none anywhere on the phone; the chat header and the composer fade into the stream
  with a gradient. On the phone the chat header has no bar: Back sits in a 44 pt disc and the other actions in one 44 pt capsule
  (Sessions and More; a workgroup's tasks button and More), both on the composer's `fill`; the agent's mark leads at
  `MARK_SIZES.list` (40), `spaceMicro.tight` over its name in a 32 pt pill at the read size, with the flag and the
  read-aloud wave inside it, and a tap on the mark or the name opens the details (a workgroup's hub, members, status and
  budget live there, not in a meta line); the read-aloud wave and the flag stay outside that button. An active profile thread without a banner
  floats these controls over the list. After a 64 pt drag into history the mark fades and the name rises between the controls,
  with a dot while working. Within 12 pt of the end the mark returns. The list keeps its bounds throughout the 180 ms transition.
  In both chat lists the centered 44 pt Jump to latest arrow appears one visible viewport away and hides below half a viewport.
  Portrait drafts use the full row above the controls from three narrow lines until one fits again.
  While the keyboard is
  up, in landscape and above a 1.35 text scale (the system's times the app's; `useCompactHeader`) the header condenses into
  one 44 pt row level with the discs, the mark at `MARK_SIZES.header` inside the pill, which takes the span between Back and
  the measured capsule, and grows back when none holds; header transitions are instant under reduce motion, and a landed
  handoff re-measures the mark so the back flight leaves from where it now rests. A profile that is not ready keeps its meta
  line under the pill in both forms. Two panes keep the row header. **Type**: six sizes (`typeLadder`, `--text-*`): meta 12 (times, counts, hints: the floor, nothing smaller
  ships), small 14 (descriptions, previews, section labels, chips), ui 15 (rows, buttons, menus, fields, settings labels),
  read 16 (messages and the composer), title 20 (screen, dialog and sheet titles, names in headers), display 28 (first run,
  empty states, the phone's large titles); the old names in `fontSizes` alias onto these six. Geist 400/500/600 for every
  word; Geist Mono only for machine text (code, paths, commands, model ids, tool ids) at 0.92 of its role and never under
  12 (`monoScale`; desktop `--text-mono*` and `.mono` at `max(var(--text-meta), 0.92em)`, mobile `theme/code.js`; the phone's
  Small text size clamps every scaled size at 12 too); Bricolage 800 in `nameTone` only where a name stands
  alone (tile, header, hero). Section labels (`eyebrow`) are 14 px sans 500 in `ink3`, sentence case, no tracking.
  **Space** is one 4-pt grid, 4·8·12·16·24·32·48 (`spaceScale`, `--sp-*`; the `space.s*` names alias onto it), with the
  1, 2 and 3 px micro nudges. **Heights** 32 compact (dense rows, chips, in-row buttons), 40 every desktop control, 48
  every phone control (`controlHeight`, `--ctl-*`); phone targets are at least 44 pt (`touchTarget`). **Icons** 16 / 20 / 24
  (`iconSizes`) at a rendered stroke of 1.5. **Corners** say what a thing does (`radii`, `--r-*`): `xs` 6 (checkbox, key
  cap, inline code, tooltip), `control` 12 (what you type in, list rows, menu items, the selection fill), `surface` 20
  (cards, row groups, bubbles, menus, popovers, toasts, approvals, tiles), `sheet` 28 (dialogs, sheets, the palette, the
  composer) and `pill` (everything you press: buttons, icon buttons, chips, selects, segments, switches); `chip` and the
  older names are retired and both `paperDirection` scanners flag them and any literal corner; a surface that meets its
  container's edge is square there (panes, the sidebar, headers, banners, the bottom of a phone sheet). **States**: one
  neutral ladder per mode (`stateFills`): hover ink 4 % / 5 %, selected 8 % / 9 %, pressed 12 % / 13 %; hover is colour
  only, fading in over `fast` (120 ms, enter curve) and out over `exit` (130 ms, exit curve) (`stateMotion`,
  `--state-in` / `--state-out`), the pressed fill is instant and reduced motion drops the transition; every pressable
  also sinks the same way (`motionTokens.press`): to 0.98 in 100 ms while held and back on the pop spring when released,
  on desktop through one installer (`lib/press.js` marks the innermost button, link, menu item, option, tab, other
  pressable role, label of a checkbox or radio, or `data-pressable` area under the pointer, or under Space and Enter, with
  `data-press`, and animates its `scale` property with the Web Animations API from the press tokens on the element, so no
  control's own transform or transitions are touched; a checkbox or radio drawn inside a row or label sinks the whole row;
  `data-no-press` opts a region out; anchored menus measure their trigger at rest with `restingRect`) and on the phone
  through the shared `components/Pressable` that every screen imports instead of React Native's (it sinks only a real
  control, one with `onPress` that is not hidden from accessibility, after a 60 ms press delay so a scroll start does not
  sink the row under the finger; `sink={false}` opts out); a pinned tile also settles its mark onto its base
  (0.98 × 0.96, never wider than at rest; on the phone a selection haptic confirms the tap), and under reduced motion nothing scales; there is one selection look,
  the neutral fill at `control` (never an outline, stripe, accent or ink chip on a row), and a highlighted menu or palette
  item takes the fill without a ring; disabled is `alpha.disabled` 0.45 everywhere. **Work line** (desktop `features/ToolSteps.jsx` and mobile `features/chat/ProcessBlock.jsx`, words in `common/workLine.mjs`): a turn's reasoning and tool calls are one closed line above the answer, the clients' counterpart of the console's steps row: the profile's mark at `MARK_SIZES.row` (24, working while the turn runs, idle once done), then `Working` with the newest step in plain words (`stepPhrase`: Reading deploy.log, Running npm test, Thinking) and a clock, or `Worked for 34s · 6 steps · 1 failed` (the wall span of the tools plus any thinking before the first or after the last; steps count tools and thoughts); it stays Working until the turn closes, between rounds too (Writing while text streams before the next step), the clock restarts with each new turn, and the step is announced to screen readers; it opens into every step in order, indented under the mark with no rule, each step keeping its own open state (on the phone a step still opens its sheet); 32 px high on desktop, 36 pt with a 44 pt target on the phone. **Streaming text** settles in on both clients over 150 ms
  from transparent to full ink: desktop fades each new run of text (`features/StreamingMarkdown.jsx`), the phone each newly
  started block, list item included, while the turn is pending (`components/StreamFade.jsx` through `RichText live`;
  React Native cannot fade a run inside a paragraph without laying it out again each frame), appending inside a block at
  full ink (a block the markdown re-reads as another kind mid-stream keeps its ink); no layout shift, settled and history messages never fade, and reduce motion shows text at once. **Pull to refresh** on the phone goes
  through one component, `components/PullRefresh.jsx` (a test fails any bare `RefreshControl`): on iOS it keeps the system
  `RefreshControl` as the trigger and VoiceOver action with a transparent wheel and draws Twin in the theme's ink at
  `MARK_SIZES.header` in the 60 pt gap above the content, revealed by the pull, stretching to 112 % on the pop spring when
  the pull triggers with a selection haptic (every surface, the workgroups list included), `working` while refreshing and `done` for 600 ms once the data
  lands, the list held open for that beat; Twin hangs from a zero-height box at the top of the scroll view, so it never
  adds to the content's bounds (a direct child above 0 would shift every list up by the gap); Android keeps the platform spinner in ink; reduce motion shows the still
  working pose. **Unsaved drafts**: desktop Settings never drops a dirty field (`lib/settingsDirty.js`): App's `setView`, `setSettingsTarget` and the connection switch refuse to leave Settings while a field is dirty and say "Save or discard your settings changes first", so ⌘,, the menu's Settings… (which also closes Settings), the tray, Back to chat, ⌘1–9 and every other route behave alike; on the phone every form asks before back drops what was typed (`useDirtyBack`, whose `.leave()` exits after a save). An open workgroup that leaves the roster falls back to the workgroups list with a notice, like a removed profile falls back to the landing. **Settings map**: a profile's settings have the same five sections on both clients, in the order and with the labels of `common/settingsMap.mjs`: Overview (paused, providers, models and reasoning, budget, workspace, appearance, identity, usage), Abilities (skills, memories, tools, schedule, MCP servers, email, voice), Safety (sandbox, its network, what runs without asking), Peers (key, port, peers, workgroups, concurrency) and Machine (update and restart, home, storage, delete; on desktop also the theme and the addresses devices use). A smaller label (`Group` on desktop) names a block inside a section. Desktop search also finds the older names (ALP, MCP, Brain, Service) through `keywords`, and its Skills, Memories, Tools and Schedule rows open the profile window for the profile being edited, for whoever may open it. On the phone the five tabs fit in 390 pt at the default text size; a narrower screen or larger text scrolls them. On and off is one switch: `primitives/Switch` (40 by 24) on desktop, `Toggle` on the phone; it moves at once and returns if the daemon refuses. **Settings rows** (desktop, `primitives/SettingsLayout`): a sentence-case label on the left and a 340 px control column on the right whose content ends on one edge: a wrapper that is the control's only child is right-justified, and the ghost button that really ends the row (or each line; popovers and confirms beside it do not count) is marked `data-trailing` by `Field` and lends its padding to the gutter (12 px at sm, 16 at md) so its label meets the edge chips reach; a top-aligned row keeps its content left; a row with two lines is `stacked` (`FieldLine` per line, right-aligned, the label on the first line), and a note about the row is its helper under the label. **Surface motion** rides three springs defined once in `motionTokens.springs` (`common/tokens.mjs`): surface and exit are critically damped (no overshoot), pop (ζ 0.85) passes its rest by under 1 % so small things land softly instead of wobbling, and `common/springs.mjs` derives their settle times (`SPRING_MS`), their CSS `linear()` samples and their Reanimated stiffness and damping at mass 1. On desktop (`design-system.css`, `--spring-surface`, `--spring-exit`, `--spring-pop` with `--dur-surface`, `--dur-spring-exit`, `--dur-pop` behind `@supports (animation-timing-function: linear(0, 1))`, falling back to the enter and exit curves on WebKit without `linear()`; `springTokens.test.js` keeps `tokens.css` equal to the shared presets): a dialog rises 14 px and settles from 0.94 on the surface spring (the veil only fades), a menu, popover or dropdown drifts 4 px out of its anchor and unfolds from 0.90 on the surface spring from the anchor corner, its rows (the `menuitem` and `option` roles) following 18 ms apart up to 90 ms (`.anim-menu`, `--menu-dy`, `transform-origin` from the placement), a toast rises 8 px; every exit runs on the exit spring at half the entrance travel (a dialog and a toast sink 4 px, a menu only settles to 0.98), and a leaving menu is `inert` and out of the overlay stack so focus returns at once (`useExit` keeps it mounted for one exit spring, `EXIT_FALLBACK_MS`, and drops it at once under reduced motion); hover states keep the enter and exit curves, and the press releases on the pop spring. Every raised surface (menus, popovers, dialogs, the palette, toasts, sheets) lifts off the page as it moves; the latest-message pill is a button and keeps its own rise: desktop recomposes `--shadow-float` per element from its parts (`--float-edge`, `--float-y`, `--float-blur`, `--float-tint` in `tokens.css`, which rebuild the token exactly at rest, the dark edge above the drop) with the registered `--lift` (`@property`, 0 to 1) on `.anim-pop`, `.anim-dialog`, `.anim-menu`, their exits and `.lift` (the closing modal and toasts); `--lift` runs in its own keyframes beside each rise and fade (`ds-lift-in` from 0 to 1, `ds-lift-out` down by half way, before the fade; the modal's own `liftOut`), so the rise and fade stay on the compositor and only the shadow animates on the main thread; the offset grows from 2 px to rest while the tint, the blur and the dark edge never move; no float declares an animation of its own (a stylesheet test fails any rule on a float's class that does), so the search bar and the settings popovers unfold through `.anim-menu` from their corner like any menu (the auto-positioned ones from the corner their placement picked, through `lib/menuMotion.js` as Dropdown and Popover do), and only the usage tooltip keeps the plain fade (lifting too). The phone does the same through `lib/lift.js` (`liftShadow` moves a `shadow.*` preset's offset from 2 pt to rest under its full tint and its Android elevation in the same share; `liftWithFade` rises with a fade on the way in and lies down by half of it on the way out): sheets and the phone action sheet follow their own position and drag; dialogs, the text prompt, the action popover and the lifted row menu follow their fade, and the toast lifts its card with its rise and fade on the UI thread (Reanimated); the confirm dialog and the text prompt follow the app's reduce-motion setting like the sheets, a leaving prompt puts the keyboard away and takes no submit, and reduce motion shows the full float at once. On the phone, sheets and the action sheet (`useSheetGesture`), the confirm dialog and the text prompt (rising from 0.94), `usePresence` (the latest button, panes, expansions) and the toast (Reanimated `withSpring`) enter on the surface spring and leave on the exit spring; a long-pressed roster row lifts in place (`RowContextSheet` through `components/LiftedMenu`, from the window box `InboxRow` measures with its press sink undone): a copy of the row raised on the float shadow at 1.02 over the list dimmed toward the page tone, and its menu (`menu` and `menuitem` roles, Delete last behind a gap) unfolding from 0.90 under the row, or above it in the lower third, from the matching corner, rows 18 ms apart up to 90 ms, with a selection haptic; a tap outside, a swipe, back, the escape gesture or a rotation sets it down, reduce motion shows the menu with no lift, scale or cascade, and a row that could not be measured opens the action sheet instead; a released sheet drag hands the finger's velocity to the spring (the sheet is drawn no higher than its rest, so an upward flick never lifts it), and each surface unmounts when its exit spring settles rather than on a timer, a late completion never unmounting one that was reopened; the Reanimated exit preset carries an `energyThreshold` taken from the shared settle point (`springEnergyAtSettle`) so it finishes at `SPRING_MS.exit` instead of a long tail (entrances keep their full smooth tail), which keeps the next sheet's handoff (`SHEET_EXIT_MS` plus a buffer) after the last one has gone; the same applies to every window that opens over the app: the launcher panels (palette, Activity, shortcuts, connections) rise in under a fading scrim, and the browse windows (notifications, skills, memory, tools, schedule), the sessions manager and the image preview do too, each kept mounted by `useExit` for its exit; the settings detail popovers of a device or a peer and the port, pipeline limit, network address and pairing name popovers enter the same way but are removed by their owner without an exit, and only the usage tooltip keeps the plain fade (it lifts like every float). **State motion**: a control that changes state in place morphs instead of cutting. Icons morph between the shipped glyphs through `common/iconMorphs.mjs` (per pair: leave and enter scale, rotation, the strokes drawn in by dash offset with their precomputed length, the spring; any other pair cross-scales at 0.8), played by desktop `primitives/MorphIcon` (CSS keyframes, `--dur-morph` 240 ms on the surface spring) and mobile `components/MorphIcon` (Reanimated `withSpring` on react-native-svg layers); both render exactly the shipped glyph at rest. Desktop uses it for copy → check (messages, tool steps, the browse id), the sidebar pin, read aloud (volume → the spinning arc → stop) and the footer theme button; the phone for the theme button and the id copy in detail headers. Send ↔ Stop folds the arrow into the square on the pop spring on both, desktop easing its fill from the accent to ink. **Selection glide** (desktop `primitives/GlideFill`): one selected fill per group (the sidebar rows, the profile window's tabs, the settings sections) measured from the selected item's layout box (offsets, so a dialog still scaling in or a row still moving never skews it) and moved on the surface spring with a short stretch; the group's own selected background is cleared through `[data-glide-group] [data-glide-on]`, hover stays per row and the first placement never travels. The phone's `Segmented` slides one raised thumb on the surface spring, stretching while it travels, and a drag moves it with the finger; until measured each cell paints its own. **Profile switch** (desktop): `ChatHeader` rolls the old mark and name out upward while the new ones rise in, and `ChatPane` fades its conversation up from 60 % (`useFadeOnChange`), so quick switching never flashes an empty pane. **Reflow**: desktop `useFlip` plays every `[data-flip]` row from its old place to its new one (sidebar rows, workgroups page rows and group heads) and fades a new row in, measuring layout boxes (offsets, which ignore a move still in flight) when the row order changes and refreshing that baseline one frame after any other render, and never while that list is being scrolled; the phone roster is an `Animated.FlatList` of flattened section headers, rows and footers whose items move on the surface spring (`itemLayoutAnimation`, dropped while the list is dragged), new rows fade in and removed ones fade out, and `NeedsYouBand` grows from zero height and collapses. **Handoff** (phone, one pane): a chat opens with a native fade instead of the slide; the tapped roster row measures its mark (`features/handoff`), the chat header's `HandoffSlot` measures its own, and `HandoffLayer` flies one 40 pt mark to the 28 pt slot above the stack, driven by the screen's own transition progress (`useTransitionProgress`), so the back swipe carries it home and a cancelled swipe returns it, while a screen pushed over the chat simply drops the flight; both copies hide during the flight and a lift that finds no header within 700 ms is dropped. The fold keeps its cut. **Value swap**: a value that changes in place crosses instead of cutting (desktop `primitives/Swap` and `RollingCount`, mobile `components/Swap`): the old value drifts 3 px away and fades while the new one settles from 3 px on the other side and 0.98, on the surface spring, both in one grid cell so the row does not jump mid-change; a count rolls up when it grows and down when it shrinks. Desktop uses it for the connection pill's status line, the profile window's tab counts, a tool step's state and the work line's lead (Working → Worked), and eases every status dot's colour; the phone for the connection header's dot and word and every count badge, and renders the bare value at rest. Under reduce motion every swap, jump and slide happens at once, without animation. **Composer mic**: speech becomes text on the device, while it is spoken; no audio reaches the daemon and the mic needs none (see **Speech engine**). Both composers show it beside Send wherever the engine exists: desktop when the WebView has `getUserMedia` and `AudioWorklet`, the phone when its native module loaded (`supported`; 32-bit Android has no engine, so no mic). A tap plans the models: if any is missing the pill reads "Downloading speech model · n%", with ✕ to cancel. Then it listens (desktop `features/dictation/useDictation.js`: an `AudioWorklet` posts blocks at the device's rate, sent as 16-bit PCM to `dictation_push`, one call at a time so order holds and a slow one only makes the next bigger; the phone's `modules/alpi-speech` captures natively, so no audio crosses the JS bridge) for five minutes at most. The pill has Cancel (✕) in place of +, a level wave with silence drawn as dots, Stop (■) in place of the model and the mic, and Send held off. As soon as there are words they take the field's place after whatever was typed (`DictationText`), the unsettled tail in ink-3, following the last line, and the wave shrinks to a small meter (beside the text on desktop, under it on the phone); screen readers hear the states, not every partial. Stop, the cap, the phone app going to the background or, on iOS, an audio interruption finish the dictation: the bars stay at 45 % under a band sweeping left to right, the spinner takes Stop's slot, Send is not drawn, and after 5 s one quiet line reads "Still transcribing · m:ss of audio"; under reduced motion nothing sweeps and the wave gives way to the clock. The final text lands editable and never sent; on desktop the new words sit under the selected fill for 1.3 s or until the field is edited, and the caret goes after them. Cancel, another profile or a disabled composer discards everything. No speech, a refused microphone, a failed download (worded in `common/plainError.mjs`) or a failed engine says so in a toast. macOS Dictation and the phone keyboard's own mic keep working. Desktop's `NSMicrophoneUsageDescription` names the mic; the phone's app.json gives expo-audio (permission and audio mode) and expo-camera the same string so neither strips the iOS usage text. **Focus**: a pressable shows a 2 px
  ring of ink at 60 % offset 2 only on keyboard focus (`focusRing`; desktop `:focus-visible`, hidden while the last input was a
  press: `lib/inputModality.js` marks the root `data-modality="pointer"` on a press and `keyboard` on a navigation key or
  shortcut, so a menu or picker that focuses its trigger by script after a mouse pick shows no ring; fields keep theirs; the phone through
  `components/focusRing.js` on hardware-keyboard focus, so touch never draws it), at 3:1 or more on side, pane and fill; a
  field shows focus as a 1.5 px inset `ink3` line (`fieldFocus`, `--field-focus`) and an invalid one a 1.5 px `dangerText`
  line, keeping its fill; the composer shows no ring (the caret is its focus). **Controls** follow `common/button.mjs` and
  `common/well.mjs`: buttons are pills (desktop sm 32 / md 40 / hero 48, phone 44 / 48), labels medium, the primary fills
  with `accent` and steps 86 / 78 % toward the pane on hover and press, secondary and ghost take the state fills, and a
  loading button keeps its label beside the spinner; icon buttons are round (32 / 40 on desktop, 44 on the phone); fields
  are 40 / 48 tall on the `fill` at `control`; selects are pills on the fill; the segmented control is a pill track with
  the chosen cell `raised` and semibold, edged in dark with a 1 px `line2` ring (`--shadow-cell`) where raised and fill
  sit too close; a well that sits on another fill recesses: inside a desktop float (`--well-float`, the pane in dark like the
  phone's `recess()`), inside an inline request card (its fields and secondary choices, `--well-nested`), code in your
  bubble, and a phone `Pill` on a card all take the pane; chips are 32 px pills at 14 px with the chosen filter in ink. A desktop `Field` carries an
  optional helper or error line linked by `aria-describedby`.
  **Shell (desktop)**: the sidebar is 272 px of `side`: the connection switcher alone on top (its "Connection" label for
  screen readers only), with no icon buttons beside it and no general new-session button (a session starts from a
  profile's row menu or ⌘N); pinned profiles as tiles (`MARK_SIZES.tile` 48 px mark with the name under it in
  Bricolage and `nameTone`, a needs or failed pip, selection by the fill, three to a row on the 12 px nav gutter the rows and
  the switcher use, evenly spaced and wrapping in rows of three, a long name truncated with the full name in its label;
  never following the pointer), the default profile the first tile; then 40 px
  rows with 24 px marks and 15 px names under 14 px sentence-case section labels; the footer holds Settings, notifications,
  Activity, Search (it opens the palette, ⌘K in its tooltip), the theme button and the version, all 32 px round icon
  buttons, the bell showing a plain 8 px danger dot and Activity an orange one. App shortcuts answer ⌘ alone on macOS and Ctrl alone on
  Windows and Linux, where labels read `Ctrl+K` or `Ctrl+Shift+N` (`lib/platform.js`); send on Enter and zoom answer
  either key everywhere. The chat header is
  56 px under the 38 px titlebar band (`--titlebar-h`), level with the connection switcher, its items centred on one line
  from the pane's 32 px edge (`--pane-pad-x`): the mark at 28, the name in Bricolage at 20 (an `h1` outside the menu button,
  which it names through `aria-labelledby`) and a chevron; the pill opens the profile menu holding Model, the full model id,
  Context and Cost today (a workgroup's holds hub, members, status and budget); there is no meta line under the name. A
  passive 8 px dot beside the name (warning, danger at 100 %, spoken by its label) shows when the context or the daily
  budget reaches 80 %, and for a workgroup while its pipeline needs the user or failed; the phone header carries the same
  dot beside the chip, and its popover speaks the full model id. The settings pages (profile, workgroup) wear the same
  56 px bar: the mark, the name, a 20 px sentence-case "Settings" in `ink3`, the chevron opening their details, and the
  page's actions ending in Back to chat. The two list pages, Workgroups and Connections, wear the bar with no chevron and no
  details (the audit log keeps its one-line note behind the chevron): the bar runs the whole pane on `--pane-pad-x` like
  every page, and the search and the table sit in one centred column the width of the table (`--stream-max` + 200 px; the
  settings forms keep the left edge beside their rail). The workgroups list counts the whole set on its filter
  (`common/workgroupList.mjs`: All, Working with needs-you and failed in it, Queued, Paused), a zero segment
  disabled unless it is on; in All the rows fall under Needs you, To fix, Working, Queued, Idle and Paused with their counts, a
  status keeps its whole label (an ellipsis and a title past the column) while the note gives way first, and an idle row
  shows only its note. Connections names each column once (Last seen, Sessions, 14-day spend), its rows are 60 px, the
  toolbar reads paired and connected (N of M while a search narrows it) and the table ends in a total row of sessions and
  14-day spend when nothing is searched; each paired connection reads its access first (`common/connectionAccess.mjs`): "All profiles" for an admin or an
  empty scope, otherwise up to three profiles in scope as their 16 px mark and their name in its `nameTone`, then +N with
  the rest in the tooltip and every name in the accessible label, and a name the roster no longer has struck in ink 3
  with no mark; the role and the devices follow in ink 3. The phone's connection list and the Profiles row of its
  connection detail draw the same access line, and on the fold the list's and the detail's column is centred. The stream is
  a 760 px column (`--stream-max`) with 24 px between turns; your message sits in a `fill` bubble at `surface`, an answer is
  plain 16 px prose; a turn's time sits on its outer edge (the bubble's right edge for yours, the text's left edge for an
  answer) with its actions inside it, so actions hidden at rest never move it. The composer is one pill on the `fill` at `sheet`, at least 56 px: a leading + (attach; its tooltip
  says a message that starts with @ asks a peer, and the peer popover opens only there), the 16 px input, the model picker (under the models it holds the reasoning effort as a slider: the level's name above,
  one stop per level of `reasoning_efforts`, the track filled in the profile's accent, Use default to clear it, applied on
  release; the trigger names only the model, truncated with an ellipsis, since the open menu already shows the effort; the hovered or keyboard-focused row (`data-modality` from `lib/inputModality.js`, so the focus a pointer-opened menu takes opens nothing) opens a card beside the menu, level with the row and named by the row's `aria-describedby`: provider, model, context, input and price in dense `HeaderDetail` rows with the values in medium weight, from `common/modelCatalog.mjs` via `common/modelFacts.mjs`, each only where the catalog has it; a ChatGPT plan model's price reads "on your plan", and a routing suffix (`:nitro`, `:floor`, `:online`, `:exacto`) keeps its base model's facts without a price, since the base rate does not apply; focus leaving the list closes it; the phone's model sheet puts the same context, input and price on each row's second line; each row shows the model's own name as the chat header does (`modelLabel`, so `deepseek/deepseek-v4.1-flash` reads `deepseek-v4.1-flash`), keeping the longer id only where two rows of a group would read the same; a ChatGPT plan group carries Manage usage at the right of its heading (drawn over the list, outside the listbox, so the listbox holds options only); the menu fits its longest model between `--pop-md` and `--pop-xl` and its rows never wrap (a long name ends in an ellipsis); settings' Reasoning, Fast reasoning and Deep reasoning rows use the same
  `EffortSlider`, flush in the row) and a round send whose tooltip names ⌘↵; there is no hint row, and a composer error or
  paused reason shows on its status line. **Composer light** (`common/composerLight.mjs`; desktop `primitives/ComposerLight.jsx`, phone `features/chat/ComposerLight.jsx`): the composer carries the profile's light while it acts, a 1.5 px edge on the pill's rim with a 3 px wash outside it and no blurred shadow. Its tone is the profile's glow tone: the accent deepened until it holds 3:1 against the pill's `fill` (`toneAgainst`, which also clears the pane) in light and its lift in dark (`common/lift.mjs`: +0.10 of OKLab lightness capped at 0.86, 82 % of the chroma, the hue turned by `HUE_TURN`; an accent off the palette takes the turn of its nearest one), the warning orange for a waiting question (its text tone in light), and ink-2 for the default profile, which has no accent. `composerLightMode` reads the header mark and the dictation: a running turn sends an arc 22 % of the rim long round a dim track once per `--dur-loop`, listening breathes the edge between `pulseLow` and 1, a waiting question or approval holds it steady and warm, as the header mark reads `needs` on each client (before dictation, and dictation before a running turn); idle, done, failed, paused and offline draw nothing, and so does a disabled composer, a profile with no model (that is its setup, not a question), a workgroup chat and a daemon that does not answer. It fades in over `enter` and out over `exit` (an opacity transition on desktop, so a light that comes straight back does not flicker); under reduce motion, or with the window or app in the background, the still form shows (a full ring, no travel and no breathing) and nothing fades. The phone draws the ring as a `react-native-svg` stroke whose dash offset runs on `react-native-reanimated` as a fraction of a lap, so a pill that grows a line keeps its place, sized from the pill's layout (native `pathLength` is not supported), and its loop time, `COMPOSER_LIGHT.lapMs`, is held equal to desktop's `--dur-loop` by a test. **Shell (phone)**: the home screen and the fold's sidebar open on one 52 pt bar
  (`features/inbox/ConnHeader.jsx`): the connection's name is the title (20 pt, 16 in the sidebar), an 8 pt status dot follows it
  with the state in words when it is not online, and a chevron; all three are one 44 pt button that opens the connection sheet,
  whose rows show the host (it is in the button's label too), with search on the phone or hide-sidebar on the fold at the right
  and no eyebrow, icon or rule. The roster leads with the default profile and pinned profiles
  as 48 px tiles with names under them (three equal columns, as on desktop), then 64 px rows with 40 px marks, a 15 px name and a 14 px preview; a
  workgroup's preview is its status line from `common/workgroupList.mjs` ("Working · build · @pixel", "Queued · #2", "Needs you"
  in the warning ink, "Failed" in the danger ink), an idle one's its pipeline note, else its last post or briefing; a
  workgroup the pipeline calls idle but the activity feed sees working counts as Working, named by the feed's phase and its
  owner (`withActivity` in `lib/roster.js`). With more than five workgroups and no search, the Workgroups section of the roster (phone and
  fold sidebar) lists every workgroup that needs the user, works or is queued (by queue position), fills up to five rows with the
  most recent of the rest and ends in an All workgroups row with the full count; with five or fewer, or a search, it lists them all
  in roster order. All workgroups opens `/workgroups`, a page the fold's detail pane holds like Activity: search, the four desktop filters as a
  `Segmented` with the whole set's count on each (a zero segment disabled unless on), and in All the rows under Needs you, To fix, Working,
  Queued, Idle and Paused with their counts, two-line rows even on the fold. On the phone, a ready profile's chat details
  (`features/chat/ProfileDetails.jsx`) show the full model name below Model and the provider on its own row. Both wrap.
  Context, Cost today and a workgroup's Budget put the amounts, flexible bar and percentage below the label.
  The popover stays within the safe area up to 360 pt wide and scrolls vertically when needed. A tap outside, Back
  or the accessibility escape gesture closes it. Missing values have no row and a profile without values has no popover. Two panes keep the meters inline
  in the header. The profile menu's subtitle carries model, context and cost. The composer is the 56 px pill with + (attach, mention, model and effort, the effort sheet being the same slider as the desktop model picker with the level's caption under it; the menu floats in a modal layer and a tap
  outside closes it) and a round send; two panes
  (the Fold) keep the 24 px sidebar rows. Settings rows on both clients are a 15 px label over a 14 px sans description
  with the control on the right, at least 56 px tall; phone groups are one `fill` card at `surface`. **Floating**: menus,
  popovers and toasts sit on `raised` at `surface` with an 8 px inset, 40 px rows, 20 px icons and 15 px items, groups
  parted by 8 px of space; one menu primitive serves every desktop menu (Dropdown, header menu, context menu: check slot,
  danger variant, roles `menu`, `menuitemradio`, `menuitemcheckbox`); dialogs, the palette and phone sheets are `sheet`
  with 20 px titles over a tracing-paper veil (`veils`, desktop `--veil`, the phone's `veil()`: the pane's own tone at
  72 % in both modes, so what sits behind washes toward the page with no blur, while the image previews keep their dark
  backdrop), sheets square at the bottom edge; on the phone the screen behind a sheet steps back (`components/StepBack`:
  the app's root scales to 0.93 from its top edge, 14 pt down with the sheet radius, over the side tone), driven by the
  sheet's own spring and drag through `useSheetGesture` and its measured height, the deepest open sheet winning, its
  corners rounded only while it is stepped back, and a sheet whose owner leaves while open springs the screen forward
  on the exit spring; not on the fold or tablet, where a sheet is a centred dialog under the same wash, and not under
  reduce motion; a light phone sheet casts its float shadow upward (`shadows.light.sheet`) so its top edge parts from the
  wash, and sheets clip their content on an inner view so no shadow is clipped;
  the palette has a 56 px search at 16 px and 48 px rows; the tooltip is an ink fill at `xs`, 12 px medium, no tracking. Count
  badges are sans 600 (`common/countBadge.mjs`). One confirm dialog
  (optional typed field) replaces every destructive native alert on the phone. **Toasts** follow one spec in
  `common/toastSpec.mjs` on both clients (desktop `primitives/Notification.jsx` through `notify`, the phone's
  `components/Toast.jsx` through `toast`): a call passes a title (what happened, in sentence case; a toast about a profile
  leads with its name), an optional hint (the reason or the next step), a kind, an optional subject profile or workgroup,
  at most one action, persistent and an id that pins it in place; `toastFailed(title, error)` turns an error into a plain
  hint through `plainError` (no code prefix, no `Error:`), `textToast` splits a daemon-written sentence, and a test that
  scans every call site of both clients (`desktop/src/lib/toastCallSites.test.js`) fails any call that uses the old
  `message`, `variant` or `onRetry`, glues a prefix to a raw error or shows a bare error as the title. Wording that both
  clients raise lives in `common/` (`scheduleToast.mjs` with `jobActionFailed`, `chatgptToast.mjs`, `undoBatch.mjs`). A card leads
  with the subject's mark in done, failed or needs (resolved from the roster, a workgroup in its hub's accent) or an 8 px
  status dot, then a one-line title and an optional one-line hint ending in an ellipsis, the whole text in the label and
  the tooltip; it is at least 48 high, 64 with a hint (growing with the text size on the phone), 380 px wide on desktop
  and the full width up to 560 pt above the footer on the phone, with 44 pt targets there. A toast lasts 2.8 s for a line,
  4 s with a hint and 6 s with an action or for any error (never shorter); an error with an action stays until dismissed
  and carries a close; a repeat within 2 s counts up (×2) instead of stacking; screen readers hear each toast once. Toasts
  pile: up to three, errors and persistent toasts in front, then the newest, the cap evicting transient toasts first and
  never a pinned one; the two behind peek 10 px above the front, 5 % narrower each and cut to its height
  (`pileLayout`). Desktop fans the pile on hover and keyboard focus (each toast takes focus), shows the full text of the
  toast under the pointer or the keyboard and holds every timer while fanned; the phone fans it on a tap, opens a fanned
  toast's whole text on a second tap, settles on the next tap or after 6 s untouched, dismisses a card on a horizontal
  swipe past 80 pt or a flick, offers Dismiss to screen readers, and lets Android's back button dismiss the front one
  (inside an open sheet or dialog back closes that instead). Desktop
  fans on focus only when it came from the keyboard (a pointer click never holds the pile open) and settles when focus
  leaves; it announces through two hidden live regions, assertive for an error and polite otherwise (the text node is
  replaced each time, so the same words after the repeat window are heard again), and the phone through
  `announceForAccessibility`, each only for a new toast or a pinned one whose words changed. The phone draws the pile
  above the app and its sheets: on iOS in a `FullWindowOverlay`, remounted after each sheet or dialog presents so it
  stays on top; on Android, where every RN `Modal` is its own window,
  inline under a box-none layer, or inside the topmost presented Modal through the `ToastHost` each Modal renders
  (`components/ToastHost.jsx`), never in a Modal of its own, so touches outside the cards always reach the app or the
  sheet; a card that moves between windows keeps its place and its remaining time and does not rise again (a fanned
  pile settles), and a pile that appears over a raised keyboard sits above it. A scheduled job that fails raises the same toast on both clients
  (`common/scheduleToast.mjs`, live events only; desktop skips the native banner only for a live failure while its window
  is focused, so a failure replayed after a reconnect still raises one), and a run you watch from the schedule says
  `<job> finished` with View when it ends (desktop: a run fired from the schedule window; the phone: any run that ends
  while the job is open). A copy
  confirms in place on desktop (the button label flips for about 1.5 s) and with a toast on the phone. **Banners**: every status banner (`Banner`) and alert banner (`AlertBanner`) on both clients is one flat,
  square tint of its kind's hue mixed into the pane (warning, danger and success 10 % light / 14 % dark, `--banner-tint`;
  info a neutral ink at 5 % / 6 %, `--banner-tint-quiet`; on the phone `components/bannerTones.js`) with no rule, ring,
  radius or shadow and 14 px text: warning and danger lead with the alert glyph in their text colour, info with the `ink3`
  dot and success with its text-colour dot, the message is `ink2` and the action is plain text in the kind's text colour
  (44 pt on the phone), every text at 4.5:1 or more. A paused composer dims only the input and keeps its reason readable;
  the paused banner holds the one Resume; an offline reason stays visible, and the connection banner (with Manage on the
  phone) owns the outage, so the Connection sheet never opens by itself. Statuses collapse to active, paused, attention and
  failed (`lib/statusVocab.js`); a row's state word (needs you, failed, working) takes the trailing slot in its kind's text
  colour; muted roster rows keep `ink3` with a micro-label (`paused`, needs provider) instead of fading. The four profile panels (Memories, Skills, Tools, Schedules) share one list row on both clients (desktop `BrowseRow` in
  `primitives/BrowseModal.jsx`, phone `components/PanelRow.jsx`): a 15 px medium title with an ellipsis, a 14 px `ink3` second
  line clamped to two lines (for a tool, the first sentence of its description), one 12 px tabular meta at the right (a
  job's next run, a skill's size such as `4.2 KB`, a memory file's share such as `64%`, or nothing) that a state word
  replaces (inactive, paused, failed, denied, over, full; failed, invalid, lint, missing, over and full in the danger text
  colour), and Memories' 3 px meter as a third line; padding 8 × 12 (12 × 16 in a phone tile), neutral hover and selected
  fills, no dots, pills or fading (an off item keeps an `ink2` title), group labels in sentence case, and the selected row
  lifts the second line and the meta to `ink2`, because `ink3` on the selected fill is under 4.5:1. A phone job row has no
  last-result line. On desktop a panel or Notifications with nothing to list and no search typed (`BrowseBody`'s `empty`) shows
  one empty state centred in the window instead of the search, the list and the reader; panel headers and their content
  share one 20 px edge (`--panel-pad-x`). On the phone a section label over a card of rows starts on the rows' text, 32 pt in
  (`GROUPED_LABEL_EDGE`), and on the 16 pt gutter over a bare list (`SectionHeader bare`). Every detail opens on one header (`BrowseDetailHead`, phone `components/DetailHead.jsx`): a 20 px
  semibold title with the state as a 14 px `ink3` word, the id or path (`research/hotel-intake`, `web_fetch`,
  `MEMORY.md`, the job id) in mono with a copy button, and the actions at the right (a job's Run now, Pause and Delete on
  desktop; Edit on a memory file), then one facts table (`FactTable`; 84 px labels on desktop, 72 on the phone, 14 px
  sentence-case `ink3` labels, 14 px `ink2` values, mono only for ids): a skill's About, Requires, Tools, Platforms,
  Keywords (plain text) and Version (version, origin and date); a tool's About and Category above its parameters; a memory
  file's About, Usage, Entries and Updated; a job's About, When (the cron in mono), Next, Last run, Runs, Timeout and
  Notify. The size, first-sentence and meta rules live in `common/panelRow.mjs`. `EmptyState` takes
  an `action`; a chat approval card has one primary action, Allow once, and keeps the standing answers behind Stop asking; usage bars under 1 % are hidden and one chevron marks every
  disclosure; the count badge follows `common/countBadge.mjs`. Theme (System, Light, Dark) and text size (four steps) are
  `Segmented` controls in the phone's Settings; on desktop the theme is a control in the default profile's settings, the
  sidebar footer's theme button and the palette's Switch theme. In two panes (a tablet or an unfolded phone) the mobile
  sidebar footer is the desktop one: Settings, notifications, Activity, the profile filter (it leaves the connection
  header) and the theme button cycling Light, Dark and System, as 40 pt icons with 44 pt targets, then the version; the
  one-pane phone footer stays Settings, Notifications and Activity with labels. Panels and sheets are dialogs with a label. A loading
  state draws the silhouette of what is loading in the `line` ink, with real titles and labels kept as text and no slab
  for a composite widget (the usage widget loads as its four tiles and fourteen day bars): flat bones with no gradient or
  shimmer share one breathing animation (opacity 0.55 to 1 over 1.6 s, 90 ms stagger per row; static under reduced
  motion), appear after 150 ms, stay at least 400 ms once shown (the whole-list and reader skeletons keep only the 150 ms
  delay), and give way to the content with a 120 ms fade when bones were shown.

## Non-obvious things to know

- `rich.markup.escape()` any user-controlled substring before passing to `Text.from_markup()`. Several past crashes from `[exit 0]`-style tokens in tool output.
- Tool results are capped per-tool by `alpi/tools/_budget.py` (default 100,000 chars; override via `tools.<name>.max_result_chars`). A result over the cap keeps its first four fifths and its last fifth around one elision line, because a command's error is usually the last thing it prints.
- `last_ctx_tokens` (current prompt size) ≠ cumulative `input_tokens`. Header shows the former.
- `call_from_thread` + Python built-in methods (e.g. `dict.pop`) crashes Textual; always wrap in a regular function.
- `cfg` must be loaded BEFORE `super().__init__()` on `AlpiApp`. The theme is then registered immediately after, in `__init__` rather than `on_mount`, because child widgets read `self.app.theme_variables` during their own mount (which fires first). `self.get_css_variables()` is called explicitly to rebuild the var dict synchronously — setting `self.theme` alone schedules the refresh for the next event-loop tick.
- Schedule subprocess uses `alpi chat --once --emit-events --no-save` — same event stream, no resumable session file.
- `ALPI_HOME` env var routes daemons + tests to a specific profile root.
- `ALPI_SKIP_UPDATE_CHECK=1` short-circuits the background PyPI version check (`alpi/updater.py`); the autouse fixture in `tests/conftest.py` sets it so the unit suite never reaches PyPI. `ALPI_UPDATE_INDEX` overrides the JSON URL the updater hits when you need a staging or local mirror.
