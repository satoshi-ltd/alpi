# Configuration answer pack

## Answer directly

- Name the exact config key and profile config path.
- Say whether daemon/service restart is needed.
- Secrets go in profile `.env`, not `config.yaml` or skill files.
- Each profile has its own config and `.env`.
- A setting saved from `alpi setup` or an app rewrites `config.yaml`. It keeps top-level sections alpi does not model (a skill's `requires_config` section), unmodelled sections under `tools` (`research`, `web_search`, `budget`, `db`), `tools.<name>.max_result_chars` and the PGP keys under `email`. It does not keep an unknown key inside a modelled section (`runtime`, `tiers`, `tools.terminal`, an email account) or the retired `service` section.
- Every writer of `config.yaml` holds the profile's `.config.lock` (set_field/unset_field, `config.save`, the approval allowlist, appearance, PGP and MCP setup, `alpi workgroup limit`); the one-key writers read inside it, so concurrent changes of different keys both land. `config.save` writes the config it was given, so a stale one still overwrites.
- `host.config.set_field` (apps, `alpi setup`) stores each typed key with its type: `"14"` becomes the integer 14, `"90.5"` a number (never negative), `true`/`false` booleans, JSON text a list; a value that does not parse is refused with `invalid-params` and nothing is written. Keys with no fixed type (the `mcp` block) still store text, so a quoted number there or in a hand-edited YAML is possible. `email` keys are refused by set_field/unset_field; accounts change only through `host.email.add`/`remove`.

## Locations

- Default profile: `~/.alpi/config.yaml`
- Named profile: `~/.alpi/profiles/<name>/config.yaml`
- Static secrets: matching profile `.env`
- Initial YAML has an empty model, Ollama list, MCP server map and email account map. The default profile seeds `alp.max_active_workgroups: 5`. A named profile inherits the threshold and seeds `tui.shape` and `tui.accent`.

## Core fields

| Field | Meaning |
|---|---|
| `model` | Primary LiteLLM model string. |
| `tiers` | Optional `fast` / `deep` `{model, effort}` slots for dynamic routing; unconfigured tiers resolve to `model`. |
| `workspace` | Default project root for file and terminal tools. Set it in `alpi setup` → Workspace. The TUI has no `/workspace` command. |
| `budget.daily_usd` | Positive daily USD threshold on recorded spend. Unset or zero means unlimited. In-flight calls can overshoot. Tokens are measured only. |
| `providers` | Provider-specific saved endpoints/choices. |
| `providers.openrouter.ignore` | OpenRouter provider slugs (lowercase, e.g. `together`) excluded from routing for every `openrouter/…` model of the profile — main model and tiers. An exclusion, not a pin: OpenRouter still picks freely among the rest, so `:nitro` sorting keeps working. Sent as `extra_body.provider.ignore`; re-read from disk each turn. |
| `tools` | Sandbox, vision, TTS/STT, approvals, denylist, char budget. |
| `runtime` | Provider watchdog/retry settings and daemon asset prefetch mode. |
| `schedule` | Scheduler settings. |
| `alp` | ALP peer/workgroup settings. |
| `network` | Shared accessible address. |
| `host` | Control-plane port, device label, public-bind opt-in. |
| `tui` | TUI cosmetics; `tui.accent` colours a profile and `tui.shape` is the shape that marks it, one of twelve names: round, squircle, drop, dome, pill, clover, cloud, bean, pebble, arch, heart, bell (`round` when unset or unknown). The console and the apps name the pair by colour and shape ("blue bell"; the default profile is "twin (brand mark)"). A new profile is seeded with the least worn of the twelve colours in its own shape, and once all are worn in another shape, so it already has an unworn pair before anyone chooses. The apps' pickers show the pick among the connection's other profiles and name the one it is easy to mix up with; they never block it. The console draws the mark (flat half-block art with two eyes filled in the theme's paper ink; on a light theme a pale accent's body is drawn a step deeper so the white eyes reach 3:1, while the stored `tui.accent` never changes) beside the name in `alpi profile show` and the `alpi setup` header, and a one-cell shape glyph on the active entry of profile and TUI lists, only on a truecolor UTF-8 terminal (a plain diamond elsewhere). Set both with `/shape [shape] [colour]` in the TUI, `alpi setup → Appearance` or the appearance row in the apps; each takes the twelve shape names only (an old origami id such as `shield` is refused) and saves `tui.shape`. An old config that still stores `tui.fold` is read as its shape (diamond round, shield bell, house arch, heart heart, plane drop, rocket pill, star clover, box squircle, bulb bean, tree pebble, crown dome, feather cloud; anything else round) and left on disk as it is; saving the shape writes `tui.shape` and drops `tui.fold`, keeping every other key. The default profile is always Twin, alpi's brand mark, in the brand ink and cannot be restyled: `/shape`, setup and `host.config.set_field` refuse with "the default profile always wears the alpi brand mark in the brand ink". |
| `memory` | Reviewer cadence. |
| `model_reasoning.effort` | `"" \| low \| medium \| high \| xhigh \| max` reasoning hint passed alongside `cfg.model`. `host.profile.detail.reasoning_efforts` lists the accepted levels, which the apps' pickers show. `xhigh`/`max` exist only on some models: OpenRouter adapts the level itself; for a direct provider alpi steps it down (`max`→`xhigh`→`high`) to what LiteLLM declares for the model. Default model only; mid-chat overrides and tool sub-models ignore it. On a named Ollama endpoint it applies only when Ollama reports the `thinking` capability for the model. On a direct Gemini model (`gemini/...`, 2.5 and later) it sets the thinking level. |
| `public_bio` | One-line public tag-line broadcast to every workgroup this profile joins (source of truth for `Member.bio`), and the introduction the desktop and phone show under "Start a new thread". The default profile's system prompt lists every other profile on the machine with its bio and whether it is paused, so it can say who handles what. `alpi setup` keeps it to 200 characters; keep it short enough to read in three lines. Empty = no publication. |
| `paused` | Reported by `host.profile.summaries`. Apps disable chat and the scheduler holds due jobs and follow-ups. A running job can finish. Direct host chat does not enforce the pause. |
| `tools.browser.allow_local` | Let the `browser` tool navigate **loopback** only (`127.0.0.1`, `::1`, `localhost`). RFC1918 / CGNAT / Tailscale stay blocked; the exemption is loopback-only (`_guards._is_loopback`). |
| `tools.max_steps_per_turn` | Per-turn model-iteration ceiling (default 100) — a runaway-loop backstop, **not** the cost guard (`budget.daily_usd` is). Hitting it triggers one bounded finalization call: normal chats return a tools-off best-effort reply, while detached workgroup turns may call only `workgroup_post`. The configured value is literal for every provider and budget. |
| `tools.web_search.max_per_turn` | Per-turn `web_search` ceiling (default 25) — a runaway-loop backstop, not search discipline (the "cap at 3 per question" rule lives in the tool description). Searches are serialized and spaced ~1.5s apart regardless: overlapping calls are what tips a shared IP into a rate limit that lasts ~17 minutes. |
| `tools.web_search.backends` | Ordered `ddgs` text engines `web_search` asks one at a time, stopping at the first answer (default `duckduckgo, yahoo, brave` — provisional, from the one measurement available on a residential IP, not a claim the other `ddgs` engines are broken; engine behaviour depends on the host's IP, so a host may list others). Unknown names are dropped before they reach `ddgs`, which would otherwise widen them to `auto`; an empty or unusable list is the default. A search stops after 25 s: each engine runs in its own thread and is abandoned at the deadline, because `ddgs` joins its workers on exit. At most two engine requests are in flight: an engine whose abandoned request is still running is not asked again. An engine that times out, is rate-limited or errors cools down for 15 min, in memory only (a new process starts clean); an empty answer never does. When all are cooling, only the one due back first is asked. All-empty is reported as no results (`ok`), anything else without results as a failure; both name each engine's outcome, which is also logged at INFO. |
| `tools.db.max_mb` | Per-skill size quota of the `db` tool's SQLite file, in MiB (default 100, `0` = no quota, an invalid value keeps the default); next call. Enforced by SQLite: writes that would grow the file past it fail, reads/`DELETE`/`VACUUM` still work. Only the `db` tool is gated; skill scripts opening the file directly are not. |
| `tools.research.max_usd` | USD one `research` call may spend, a `tasks` batch included (default 1.0, `0` = no cap, an invalid value keeps the default); takes effect on the next call. The sub-agent stops investigating at 75% of it and keeps the rest for the final report; if that is gone too, or today's spend reaches 90% of `budget.daily_usd` (the rest stays for your own answer), it returns what it gathered plus a truncation note, and a call that cannot start returns an error. Spend is charged after each model call, the research model's and its tools' (`web_extract`), so calls already running finish (overshoot at most one per running worker); a model that reports no cost is bounded only by the depth step ceilings. |
| `tools.max_parallel_tool_calls` | Maximum concurrent calls in an all-parallel-safe batch (default 4). Mixed or exclusive batches stay serial. |
| `tools.call_timeout_s` | Seconds one tool call may run (default 600, `0` off), shortened to the turn's soft time budget; past it the call returns a transient failure and the turn continues, the call's side effects may still land. Tools with their own bound (`terminal`, `ask_user`, `peer`, `research`, `delegate`) and `workgroup_post` are exempt. |
| `tools.execution.backend` | Terminal shell world: `local` (default) or `docker`. Docker preserves absolute workspace/profile paths through bind mounts; a fenced turn (member device, peer without `tools.allow`) mounts only the workspace, runs as the daemon's user without new privileges (rootful Docker assumed) and is refused a `cwd` outside the workspace; background jobs are refused because the containers are ephemeral. Dedicated workers remain host-side. |
| `tools.execution.docker_image` | Container image for the Docker execution world (default `python:3.12-slim`). |
| `tools.read_image.model` | Optional model route used by `read_image` and browser screenshot analysis. Empty means the profile model. It does not reroute chat attachments; those stay in the main turn. Configure it under `alpi setup → Routing models` or the Vision model row in the apps. |
| `tools.attachments.max_text_tokens` | Per-attachment extracted-text cap (text files, digital-PDF text, scanned-PDF OCR), in tokens; engine converts to chars at ~4/token. **Default `0` = auto**: half the active model's context window (`litellm.get_model_info`), falling back to 100k when the model is unmapped. A positive value is a fixed override (bound cost, or force more text on a mis-sized model). Per-file byte caps (2 MiB text, 20 MiB PDF/image) only gate acceptance. Not the scan page cap (`SCAN_MAX_PAGES`). |
| `runtime.{first_byte_timeout_s,stream_idle_timeout_s,stream_max_duration_s}` | Provider watchdogs in seconds (`0` disables one): first output, silence between meaningful deltas, and absolute duration of one request. `stream_max_duration_s` (default 600) also bounds the calls that do not stream (`research`, `delegate`, compaction summaries, `web_extract`, `read_image`, knowledge maintenance); the other two are stream-only. A request that reaches the duration deadline fails and is not retried. |
| `runtime.{max_retries,retry_backoff_s}` | Retries of one model call after a transient failure (connection reset, 5xx, rate limit, stall), default 2 with a 1.5 s exponential jittered backoff; streamed and non-streamed calls alike. A fired duration deadline and a permanent error (auth, bad request) are never retried. |
| `runtime.max_output_tokens` | `max_tokens` sent on the streamed calls of a turn; `0` (default) leaves the provider's own limit. |
| `runtime.max_reply_chars` | alpi's own cap on one model call's text (default 80,000, `0` off); past it the reply ends with `[reply cut: it reached the output limit]`. |
| `retention.{runs_days,sessions_days}` | Non-negative YAML integer days before the daily per-profile sweep; default `0` keeps forever. Invalid values, including booleans, fractions and quoted numbers, disable the window. Never deletes `logs/runs.jsonl`, active runs, busy sessions, or sessions of an existing `(wg_id=…)` workgroup. Session age and open runs are rechecked under the file lock shared with writers; an unverifiable run inventory stops session deletion and reports an error. Unknown workgroup identity is kept. Session cost is archived first. `alpi setup → Cleanup` remains manual with its own thresholds. |
| `alp.link_idle_timeout_s` | Silence watchdog for `link.ask` (default 60s; `0` disables). Start/progress frames reset it, so it is not a total turn limit. Takes effect on the next peer call. |
| `alp.link_max_duration_s` | Optional absolute `link.ask` duration cap (default `0` = disabled). Takes effect on the next peer call. |
| `alp.max_active_workgroups` | How many workgroups may be active at once (open task or running pipeline; `service._active_workgroup_ids`). Enforced only at pipeline admission, so it is a threshold and not a hard cap: deliberation launches and hub `#task` posts always open and merely count against it, and a workgroup that re-enters the active set another way (resume after a pause, a rewind, a `#task` re-opening a pipeline that closed `#done BLOCKED`) is never re-checked, so the active count can exceed the number. `pipeline_queue.limit_origin(home)` resolves the hub's explicit key → the default profile's key (daemon-wide, seeded at `5` by `seed_config_for`) → built-in unlimited; `0` = unlimited. `DEFAULT_CONFIG` carries no value for this key, so `config.save()` never materialises an override. Editable via `alpi workgroup limit N` (`--inherit` removes a hub override), `host.config.set_field` (integer ≥ 0, negatives rejected) and any profile's desktop settings; `host.profile.detail` exposes `max_active_workgroups`, `max_active_workgroups_origin` and `queued_pipelines`. |
| `alp.working_after_s` | Delay before a long member turn automatically posts `#working` when the agent has not posted yet (default 30s; `0` disables). |

Removed `service.{schedule,alp,workgroups,host}` keys are ignored because these
daemon capabilities always start. Startup logs and `alpi doctor` warn while the
keys remain. Legacy `service.prefetch` migrates to `runtime.prefetch` on save.

## Model examples

```yaml
model: openrouter/deepseek/deepseek-v4-flash-0731
```

```yaml
model: chatgpt-plan/gpt-6.2-sol   # the owner's ChatGPT plan, after `alpi chatgpt login`
```

```yaml
model: local/qwen3.6
providers:
  ollama:
    - name: local
      url: http://localhost:11434
```

## Change paths

- `alpi setup` (recommended): model, email, appearance (the profile's shape and colour; `/shape` in the TUI does the same), MCPs, sandbox, voice, peers, workgroups, connections, network, budget, cleanup (including completed run journals older than 30 days or beyond 200 MiB per profile, and expired workgroup tombstones), and daemon lifecycle.
- `/model` inside the TUI.
- Direct `config.yaml` edit for advanced/cosmetic fields.
- Desktop/mobile settings through `host.*` where available.

## Takes effect when

| Setting | Takes effect |
|---|---|
| `model` | Next turn/session depending on caller. |
| `workspace` | Next tool call after reload. |
| `budget` | Next turn. |
| `tools.terminal.docker_scoped` | Next turn. Default `false`; a YAML boolean true (strings and numbers do not count). In the Docker runtime it lets this profile run `terminal`, unsandboxed, in the scoped workgroup phases it owns (non-owners and background commands stay refused, a process left running with `&` is killed when its command returns, but one that detaches into its own session with `setsid` survives and can write after the gate; member-device turns keep their own rule). No effect outside Docker, nor while `tools.terminal.sandbox` is on or `terminal` is in `tools.deny`. The gate audits only the project's source files, and that shell can reach the alpi home and every profile's `.env`, so it belongs only in a container with one trust scope; `alpi doctor` and `alpi audit` warn while it is on. |
| `tools.terminal.sandbox` | Next terminal call (member turns and peers without `tools.allow` run only in Linux bubblewrap or the Docker execution backend, and are refused in the Docker runtime and on macOS). |
| `tools.deny` | Next turn (re-read from disk per turn, same as `budget`). |
| `skills.disabled` | Next turn for running a skill (re-read on each run); the prompt's skills index on the next app turn or the console's next `/new`. |
| `tools.write_paths` | Next file write (read on every write); the skill-authoring deny, next turn. |
| `tools.read_paths` | Next file read (read on every read); the skill-authoring deny, next turn. |
| `tools.call_timeout_s` | Next turn (re-read from disk per turn). |
| `providers.openrouter.ignore` | Next turn (re-read from disk per turn, same as `tools.deny`). |
| `tools.max_steps_per_turn` | Next turn. |
| `tui.*` | Next session (`tui.auto_resume`: next launch). |
| Email creds (`.env` `EMAIL__<ID>__PASSWORD` / shared `GMAIL_CLIENT_*`, `secrets/gmail_tokens/<id>.json`) | Next `email` tool call (read at call time, no restart). |
| Scheduler config/jobs | Scheduler reload or daemon restart depending on path. |
| `network.host`, `host.tcp_port`, `alp.tcp_port` | Daemon restart (listeners bind at boot). |
| `host.device_name` | Next pairing/status (read fresh per call, no restart). |
| `host.endpoints` | Next pairing code (read fresh per call, no restart). |

## TTS / voice

Config keys: `tools.tts.voice` (Edge TTS id), `tools.tts.rate`, `tools.tts.pitch` (prosody, config-only defaults), `tools.tts.auto_read` (bool; set via `host.voice.set_auto_read`).

The `tts` tool sends text to the online Edge TTS service and returns a cached MP3 path — the daemon never plays audio. Desktop/mobile play on demand from a per-message button, and when `tools.tts.auto_read` is on they auto-play each agent reply (synthesizing via `host.voice.preview`); your own messages are never read. Workgroups carry an analogous hub-local `auto_read` flag in the workgroup meta (`host.workgroup.update`), not replicated to members. To send synthesized audio to a third party, attach the cached MP3 to an `email` send.

## STT

`tools.stt.language` (default `""`, detect) sets the language of the `stt` tool and `alpi transcribe FILE`, which run a local engine covering 73 languages (en, es, fr, de, it, pt, ru, zh, ja and most of Europe and Asia), but NOT Catalan, Basque or Galician: say so when asked for one of those. One language per file. The first use of a language downloads about 38 MB to `~/.alpi/cache/speech/`. There is no model size to choose; `tools.stt.model` is ignored. The apps' composer mic transcribes on the phone or computer itself while the user speaks: no audio reaches the daemon and this setting does not affect it.

## `.env`

Profile `.env` holds provider keys and static secrets. Skills declare needs with `requires_env`; runtime credentials belong in a skill's `secrets/` directory.

The daemon supervises many profiles in one process and does not mutate global `os.environ`. Profile-scoped lookups go through `effective_profile_env(home)`: process env overlaid with the profile's `.env`. The `email` tool reads creds via this lookup at call time, so credential edits take effect on the next call with no restart.

Email is multi-account: a profile holds N accounts (any mix of IMAP and Gmail), declared under `email.accounts` in `config.yaml` (non-secret shape only; id = slug of the address; changing an IMAP account's servers or ports needs its password again). Per-account secrets in `.env`: IMAP `EMAIL__<ID>__PASSWORD`; Gmail OAuth client `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` shared across all Gmail accounts, per-account token at `secrets/gmail_tokens/<id>.json`. Manage via `alpi setup → Email` or the apps' Email section; `alpi email probe <id>` / `alpi email remove <id>` operate by id. The `email` tool's `account` param selects by address or id.

## Memory knobs

`memory.review_interval` defaults to `0` (off). `N > 0` enables the daemon-thread reviewer every N user turns (append-only via `memory(action="add")`).

These are constants, not config knobs: memory char limits, low-confidence expiry, dedup threshold, and compaction ratios. The one compaction setting is `compaction.prune_after_tokens` (default 120000, `0` off): past that many estimated prompt tokens, tool outputs behind at least the last eight messages are trimmed to head and tail without a model call, only when the pass frees ≥ 20,000 tokens; checked before every model call, so older turns of a long chat are trimmed too. Whole non-negative integer; `config.yaml` or `host.config.set_field`. Prune passes are counted apart from compactions in the memory audit and ops digest.

## Terminal environment

`tools.terminal.env` (map of NAME: plain string) adds variables to every `terminal` command, foreground or background, local, sandboxed or Docker; takes effect on the next command. `PATH` is prepended to the existing PATH (inside the image for Docker), never replaces it. Values are literal (no `$VAR` expansion, no `.env` keys: secrets belong in a skill's declared env). Refused and skipped (logged once, kept in the file): `ALPI_*`, `LD_*`, `DYLD_*`, `DOCKER_*`, `HOME`, `USER`, `LOGNAME`, `SHELL`, `PWD`, `TMPDIR`, `WORKSPACE`, `IFS`, `BASH_ENV`, `ENV`, `PROMPT_COMMAND`, a PATH with empty or relative entries, non-identifier names, non-strings (quote numbers), multi-line or >4,096-char values; at most 64 entries. Member turns do not get it; a skill's declared env wins over a same-named entry; sandbox/Docker launchers are resolved with the daemon's PATH. Edit `config.yaml` (not `host.config.set_field`). Typical use: a JDK/Maven in the volume (`JAVA_HOME`, `PATH: /data/toolchains/jdk/bin`). It does not change the sandbox or approvals, and `env`/`printenv` stay refused as environment dumps. Skill scripts do not read it.

## Terminal approval allowlist

`tools.terminal.approval.allowlist` skips prompts for approved command globs or severity-category descriptions, in that profile only.

```yaml
tools:
  terminal:
    approval:
      allowlist:
        - recursive rm
        - sudo apt *
        - git reset --hard origin/main
```

Dangerous classifications are always blocked. Globs do not apply to compound commands with pipes, `&&`, `;`, backticks, or command substitution. The owner answers a caution prompt with Allow once, Deny, or "Stop asking for any <kind> in <profile>": Until alpi restarts (held in the daemon's memory for that profile; in the TUI, until that console quits) or From now on (saves the kind here). A command the classifier cannot read offers neither, and a scheduled job's request offers only From now on. To take one back: the profile's settings in the apps (Safety, Runs without asking, Ask again; admins only, hidden while the list is empty), or `alpi -p <name> approvals list` and `alpi -p <name> approvals remove "<entry>"`, which cover both the file and the daemon's memory and are refused in an agent's shell. Editing the list by hand does not clear what the daemon holds in memory. From now on saves the pattern only when `config.yaml` parses as a mapping and `tools.terminal.approval.allowlist` is a list (or absent); otherwise the file is left as it is and the command is refused with "the pattern was not saved" — fix the file, then approve again.

## Tool denylist

`tools.deny` is a per-profile list of tool names hidden from the LLM's schema and refused by the executor as defence in depth. One tool is switched off or on with `alpi tools set <name> off|on` (`alpi tools list` shows the states) or `host.tools.set_denied` from an admin app: it edits only that exact entry, applies next turn, and refuses to switch on a tool a pattern or policy entry still denies, naming it. Used to tighten profiles exposed to less-trusted input (e.g. a librarian profile reachable via `link.ask`). The system prompt follows the list: denying `alpi_knowledge` drops the self-knowledge rule, denying `skill` drops the skills index, the Memory, Recall, Web access, Deep research and Skills guidance is each left out when no tool it names remains, the "Working on code" guidance needs both `edit_file` and `terminal`, the rule to run commands with `terminal` needs `terminal`, the guidance on asking with `ask_user` needs `ask_user`, and the opening sentence names only the tool families the profile has. A `tool:action` entry (`knowledge:ingest`, `knowledge:*`) denies one action: it leaves the schema's `action` enum, a call to it is refused naming the allowed actions, and a tool with no action left is dropped. A search-only knowledge profile denies `knowledge:ingest`, `knowledge:maintain`, `knowledge:lint` and `knowledge:index`. Denying `write_file` also denies `pdf`, and denying `write_file` or `terminal` denies the `skill` actions that write skill files (`create`, `edit`, `patch`, `add_file`, `remove_file`, `delete`, `reset_state`, `set_meta`): the profile runs the skills its operator installed and cannot author one to get around the deny.

```yaml
tools:
  deny:
    - write_file
    - edit_file
    - terminal
    - email
    - schedule
    - delegate
```

Use the canonical registered name. `knowledge` is the user's workspace Markdown wiki;
`alpi_knowledge` is packaged docs about alpi itself. Unknown names are no-ops
(typos are harmless). A bare string (`deny: terminal`) collapses to `[]`, not a
per-char iteration.

## Write folders

`tools.write_paths` lists the only folders this profile's file tools may write in, for every caller (admin and CLI included). Relative entries root at the profile home (`out` = `<home>/out`), `~` expands, absolute entries stay as they are; symlinks are resolved before the check. A write elsewhere is refused with `cannot write <path>: this profile writes only inside <absolute folders> (tools.write_paths in config.yaml)`: write the file inside one of those folders, using the absolute path the refusal gives (a relative tool path roots at the workspace, not the home; documents for people go in `out/`). Covered: `write_file`, `edit_file`, `delete_file`, `workgroup_file` saves, `email` attachment saves, browser traces and downloads, and `knowledge` (`ingest`/`maintain` refuse to apply on a base outside the folders, before any model call; `index` still builds the search index but does not repair that base's `index.md`/`log.md`). A non-empty list also denies the `skill` authoring actions, like a `write_file` deny. Not covered: `terminal`, MCP servers, installed skill scripts; deny `terminal` too when the profile must stay inside the folders. Omitted or empty list = no limit; null and blank strings refuse writes; a non-blank string is one folder; any other shape, an entry that cannot be resolved, or a `config.yaml` that does not load refuses every write until fixed.

```yaml
tools:
  deny: [terminal]
  write_paths: [out]
```

## Read folders

`tools.read_paths` lists the only folders this profile's file tools may read from, for every caller, with the same entry rules, invalid-value behaviour and `skill` authoring deny as `tools.write_paths`. A read elsewhere is refused with `cannot read <path>: this profile reads only inside <absolute folders> (tools.read_paths in config.yaml)`: use what is inside those folders, or say the file is out of this profile's reach. Covered: `read_file`, `search`, `attach_file`, `pdf`, `read_image`, `stt`, `email` attachments, browser uploads, `workgroup_file`, `edit_file` and every `knowledge` action (the default base must be inside the folders too). Files attached to the turn are always readable. The two lists are independent: list `out` in both when the profile attaches what it writes, and set both, because `read_paths` alone does not stop overwriting a file outside. Not covered: `terminal`, MCP servers, installed skill scripts, what a `peer` or workgroup member without the limit answers, and past sessions (`session_search`, `session_read`, `recall_sessions`); deny those tools when that matters. Omitted or empty list = no limit.

## Relay (read-only front door to one peer)

`relay.peer` makes a profile a pure conduit to one pinned peer. The engine then offers only the `peer` and `decline` tools and hard-gates every turn: it must consult that exact peer via `link.ask` before answering; a wrong peer id is rejected pre-execute, an empty reply doesn't count, and a turn that ends (or hits the step/time limit) with no valid reply fails closed with a fixed message instead of answering from the model's own knowledge. The peer's reply is surfaced verbatim; only relay mode does that, in any other profile a `peer` call is a lookup whose reply returns to the model. `decline(reason)` is the one other exit: for a request the relay must not forward (a change, an action) the reason, in the user's language, becomes the answer and the peer is never consulted; an empty reason does not count. Just pin the peer in `peers.yaml` with `link.ask` — no separate `tools.deny` needed.

```yaml
relay:
  peer: wiki
```

This locks down the relay side only. It does NOT make the target immutable — an inbound `link.ask` runs a full turn on the target with the target's own tools. Keep the source unwritable via the target profile's own tool denies, or per peer with `tools.allow` on the relay's record in the target's `peers.yaml`: the only tools that relay may use there (names, `*` patterns or `tool:action` such as `knowledge:search`; enforced at schema and execution, including sub-agents; only ever narrows the profile's own denies), and restrict which paired devices can address it with a member connection's `profile_scope`. The `default` host socket serves sibling profiles, and admin/local access ignore scoping.

## Network (shared accessible address)

`network.host` (default `""`) is the shared bind/ALP address. Empty = auto-detect a reachable private address. A private IP literal also produces the automatic direct `ws://` client route. A hostname remains usable for ALP but requires an explicit certificate-validated `wss://` entry in `host.endpoints` for desktop/mobile; it never produces plaintext client access. A public IP additionally needs `host.allow_public_bind: true`; that gate applies to both planes, so without it neither binds TCP.

## Common questions

- Workspace? -> `workspace`.
- Wrong model? -> active profile + `model`.
- Listener config edit ignored? -> restart the daemon.
- Docker host port edit ignored? -> `ALPI_HOST_TCP_PORT` overrides `host.tcp_port`; change the environment value and matching 1:1 port mapping, then recreate the container. Several Alpi containers on one host use distinct effective ports.
- Different work/personal models? -> use separate profiles.
- One address, two ports? -> `network.host` is the shared accessible address (empty = auto-detect a private address); `host.tcp_port` is device pairing, `alp.tcp_port` is the ALP peer listener. The `default` profile auto-exposes ALP TCP when a reachable address exists; named profiles are Unix-only unless they set their own unique `alp.tcp_port`. Unix sockets always work locally.
- WS or WSS route? -> `ws://` requires a private IP literal. Any hostname requires certificate-validated `wss://`; an unsafe automatic WS fallback is not advertised.
- Private and public routes? -> the private WS route is derived from the current address and `host.tcp_port`. `host.endpoints` normally stores the optional public WSS route; when it has no explicit WS entry, resolution appends the safe private route. Removing public WSS does not disable private access.
- Docker WSS custom port? -> set `ALPI_HOST_TCP_PORT` once. The supplied compose files use it for the daemon listener, direct private mapping and Caddy upstream; the WSS URL still omits the port because it uses 443. The WSS overlay removes direct host mappings.
- Advertise vs bind? -> `network.host` is the *advertised* address clients and peers dial; the *bind* is derived from it, not used verbatim. A private IP binds itself; a hostname or an opted-in public IP binds `0.0.0.0`; a public IP without `host.allow_public_bind` refuses to bind (Unix-only); docker always binds `0.0.0.0`. `host.allow_public_bind` gates the public case for both planes (the address is shared).
- WebSocket limits? -> daemon-wide `ALPI_HOST_WS_MAX_CONNECTIONS`, `ALPI_HOST_WS_MAX_CONNECTIONS_PER_DEVICE`, `ALPI_HOST_WS_MAX_RPCS_PER_DEVICE`, `ALPI_HOST_WS_MAX_PREAUTH` (16), `ALPI_HOST_WS_MAX_PREAUTH_PER_SOURCE` (8), `ALPI_HOST_WS_AUTH_TIMEOUT`, `ALPI_HOST_WS_AUTH_RECHECK`, `ALPI_HOST_WS_CLOSE_TIMEOUT`, and `ALPI_HOST_WS_REVOCATION_RETRY` override the safe defaults and require restart. `host.token_ttl_days` (absent = no expiry) expires a device token after that many days without use, judged on read against `last_seen` (a provisioning device on a member connection is exempt until revoked); expired devices stop authenticating and lose their live sockets until they pair again. `ALPI_HOST_WS_AUTH_FAILURES_PER_MINUTE` (default 10) caps authentication failures: unknown tokens and bad pairing codes count against the source address (over budget its new sockets close with 1013 before any token is read), while a failure that names a device (revoked, expired or disabled connection) counts against that device alone, so one revoked device retrying cannot lock out the others behind a shared address. `X-Forwarded-For` is trusted only from proxies listed in `ALPI_HOST_WS_TRUSTED_PROXIES` (IPs or CIDRs, empty by default); the client is the rightmost hop not in the list. The WSS overlay pins Caddy to `172.30.250.10` and lists it. An HTTP proxy or load balancer left out of the list makes all its clients share one limit (one client's failures refuse the others); `service.log` then says `host websocket: <address> sends X-Forwarded-For but ALPI_HOST_WS_TRUSTED_PROXIES does not list it` and `unlisted_proxy_refusals` counts it. If that address is the operator's own proxy, the fix is to list its address or subnet and restart the daemon; never list an address that is not their proxy, because any client can send the header. There is no global handshake-per-minute budget; the global concurrent-socket cap and the pre-auth caps are checked before anything is read, and an anonymous socket occupies a slot until the auth timeout, when its silence counts as a failure of its source. A socket over the per-device limit first pings that device's other sockets and evicts those silent for 2 s (half-open after a network change), so `too-many-connections` only reaches a device whose sockets all answer.

## MCP servers

`mcp.servers`: map `<name> -> {command, args, env}`. Each is a **local stdio subprocess** the daemon spawns; alpi has NO native HTTP/SSE MCP transport. `env` values of the form `env:VAR` resolve from the profile `.env` at spawn and become the subprocess environment — the secret stays in `.env`, never in `config.yaml` or in `args`. Add via `alpi setup -> MCPs`, `alpi mcp add NAME --command … --args … --env KEY=VALUE` or the apps (`host.mcp.add`). All three run the OSV malware lookup on an `npx`/`npm` package (`pkg`, `pkg@version`, `--package=pkg`; other runners such as `uvx` or `bunx` are not looked up) and refuse a known-malicious one (the error carries the advisory; if OSV cannot be reached the server is added and `host.mcp.add` returns `warnings`, which the apps show as "added without the malware check"). `alpi mcp add` and the apps never write a literal env value to `config.yaml`: it goes to the profile `.env` as `MCP_<SERVER>__<KEY>_<digest>` and the config keeps that `env:` reference; removing or replacing the server removes the `.env` line. A hand-edited `config.yaml` is not checked. A change to `mcp.servers` or to a referenced `.env` value takes effect on the daemon's next turn (the MCP subprocesses of the profile re-spawn); a TUI that is already open keeps its servers until it is restarted.

- **stdio + env secret** (server reads creds from env): `command: npx`, `args: [-y, <pkg>]`, `env: {BITBUCKET_URL: env:BITBUCKET_URL, BITBUCKET_PASSWORD: env:BITBUCKET_PASSWORD, ...}`.
- **remote HTTP + header secret**: alpi is stdio-only, so bridge with `mcp-remote`. `env:VAR` only reaches the subprocess env, NOT `args`, so a header secret cannot be referenced in `--header` directly. Use mcp-remote's own `${VAR}` header expansion: `args: [-y, mcp-remote@latest, <url>, --transport, http-only, --header, 'x-mcp-secret: ${MCP_SECRET}']` + `env: {MCP_SECRET: env:MCP_SECRET}`. Do NOT hardcode the secret in the header and do NOT wrap in `sh -c` — mcp-remote expands `${VAR}` itself.

## Related topics

- Install/update path: `install`
- Model selection: `models`
- Daemon lifecycle: `operations`
- Host-plane pairing: `deployments`
