# alpi roadmap

Updated 2026-12-28. Current versions live in the changelogs. The Queue runs top to bottom; the creator
approves the next tasks from Proposed.

This is the task pool. [ARCHITECTURE.md](ARCHITECTURE.md) owns current state and
contracts; [CHANGELOG.md](../CHANGELOG.md), [desktop/CHANGELOG.md](../desktop/CHANGELOG.md)
and [mobile/CHANGELOG.md](../mobile/CHANGELOG.md) record what each version shipped;
[AGENTS.md](../AGENTS.md) defines the workflow that consumes this file.

## How this file works

Every task is one entry that one commit can finish, with fixed fields
(decisions only need their question):

- **ID** — stable, never reused. Keep an existing ID when ARCHITECTURE, a
  changelog, a test or a sibling repository cites it.
- **type** — `bug`, `feature`, `chore`, `ui` (a visual change drawn as a board in
  [design/](../design/)), `verify` (evidence from a real device or environment),
  `deploy` (build, install or roll out outside the repository) or `decision`.
- **product** — `alpi`, `desktop`, `mobile`, `common` or `design`, one or more. A
  task ships as one commit whatever it releases; a `common/` change releases both clients.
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

- **Protect work already entrusted to alpi.** A lost turn, a conversation the apps cannot reopen or a profile
  they cannot use takes priority over a feature. Reproduce the failure before adding a task.
- **Model support.** Measure cost and tool-use quality on the same workload. Keep estimates separate from
  measured results and local request tests separate from live provider checks.
- **Keep the scope small.** Revisit a discarded item only on the evidence named there. A timing change needs
  a measurement on a real workload. Changes to a screen can carry its minor polish.
- **Chat platforms stay out of the core.** The decision of v0.10 stands. Code that talks to a profile from a chat
  service is a host-plane client with a member token ([INTEGRATIONS.md](INTEGRATIONS.md)), outside this repository.
- **The clients keep their own versions.** Desktop and mobile release only when their shipped code changes. Any
  new state needs an optional host field, console parity and compatibility tests before clients consume it.
- **Release evidence is separate.** Local suites prove implementation; a deployed-daemon check and a device check
  belong in Needs creator.

## Queue

- **HOST.MENTION-TURN** — A direct `@peer` message cannot overwrite a concurrent turn
  `bug · alpi · agent · high`
  note: [host/chat.py](../alpi/host/chat.py) branches to `_send_mention` before claiming the session.
  With a fake peer, hold the first request, finish a second on the same session, then release the first.
  Both send `done`, but only the first turn survives. The active mention also reads as `in_flight: false`.
  accept: use a barrier in a fake peer stream. A competing mention or ordinary turn gets one `busy` error
  without executing, and a mention respects an existing chat or deletion claim. Reads see the active turn.
  On completion, failure or cancellation the claim is released. Retrying preserves every accepted turn once,
  with the original connection and device ownership. Independent sessions can still run concurrently.

- **HOST.MENTION-SAVE** — Report a failed local save after a peer has replied
  `bug · alpi · agent · high`
  note: `_send_mention` catches a save exception and sends the usual `reply` and `done`. A local write
  failure is invisible even though the peer already handled the request.
  accept: make `Session.save` raise after a stub peer responds. Keep the peer answer available, surface the
  failed save through an existing client-visible channel and leave the previous transcript intact. Avoid
  leaking paths or retrying the peer. Cover a new chat, a resumed chat and the successful save path.

- **HOST.PROFILE-NAME** — A profile created with a dot works throughout the host API
  `bug · alpi · agent · high`
  note: `host.profile.create` accepts `ops.eu`. Session listing, chat, daily usage and connection scope
  validation use narrower patterns than [home.py](../alpi/home.py) and reject it with `-32602`.
  accept: create `ops.eu` through the host, read its detail, run a stubbed turn, list and reopen its session,
  and read daily usage. A member scoped to it retains exactly that profile after reload. Cover `default`,
  the ordinary `ops-eu` case and invalid names. Keep session, peer and workgroup ID rules unchanged.

- **SESSION.CHAT-KIND** — Chats starting with an attachment or a JSON array remain in history
  `bug · alpi · agent · high`
  note: saving a turn with only an attachment gives it kind `empty` and starting with `[1,2,3]` gives it
  `system`. Both app pickers filter on `chat`. The console also skips bracketed text on `-c`.
  note: desktop's [command palette](../desktop/src/features/CommandPalette.jsx) also requires a
  nonempty `first_user`. Check that an attachment-only summary passes both filters without changing
  the stored user text or exposing a local path.
  accept: save each example after an older chat. Listing, latest chat, a sliced read and `alpi -c` agree
  on the new chat, including a warm index and a large transcript. Recognize actual internal turns separately
  from punctuation. Keep empty records, job threads and workgroup dispatches out of chat and preserve scope.

- **HOST.MENTION-EDIT** — Editing a message into a direct mention respects the local edit boundary
  `bug · alpi · agent · normal`
  note: both clients send `rewrite_from_turn` on edits. With three saved turns and an edit at index 1,
  `@peer` leaves four turns on disk. A regular edit keeps the first turn and its replacement.
  accept: a stubbed peer is called once. Reopening the local session shows the retained prefix and one
  replacement. Cover index zero, a nonzero index, an edit of an existing mention and a plain append.
  Leave the peer's independent history alone and keep the original file if the edit cannot be saved.

- **HARN.WORKSPACE-HINT** — A profile without a workspace gets usable setup instructions
  `bug · alpi · agent · normal`
  note: `_env_block` suggests `/workspace <path>`, which the [TUI](../alpi/tui/commands.py) does not register.
  The prompt also describes unrestricted absolute paths even when the profile limits reads or writes.
  accept: render the prompt with and without a workspace, with each folder limit and with both. Point to
  `alpi setup` → Workspace when unset. Describe the actual base and file-tool limits without promising
  unrestricted access or implying those limits contain the shell. Keep the stable prefix tests green.

- **HARN.CACHE-MARKER** — Extend Claude caching to the conversation prefix
  `feature · alpi · agent · normal`
  note: [prompt_cache.py](../alpi/prompt_cache.py) requests an explicit marker only at `messages[0]`.
  The potential saving on long Claude turns is an estimate. A marker alone does not establish a cache hit.
  accept: inspect fake outbound requests after provider conversion for Anthropic, Bedrock and supported
  Claude gateways on a multi-step tool turn. Mark the stable
  system prompt and the last eligible message, including a tool result. Keep the prior prefix byte-identical
  across append-only steps, stay within four markers and leave stored messages unchanged. Cover the normal
  loop and the final wrap-up. Unsupported routes, direct OpenAI and Gemini, and the ChatGPT plan keep their
  existing payloads. Add an opt-in live test for HARN.CACHE-VERIFY.

## In progress

At most one agent task.

## Needs creator

### Verification

- **HARN.CACHE-VERIFY** — Measure conversation reuse on Claude
  `verify · alpi · creator · normal`
  depends: HARN.CACHE-MARKER
  accept: on a credentialed Claude route, run the opt-in `pytest --llm` case on a fixed tool sequence long
  enough to cache. Record input, cache writes, cache reads and total input cost per step against the
  system-only baseline on the same model. Confirm cache reads exceed the system prefix from the second
  step onward. Report missing usage as inconclusive and keep the result separate from the local test.

- **MOB.CLIENT-VERIFY** — Streaming, reconnection and the app lock behave on a phone
  `verify · mobile · creator · normal`
  note: dropped frames seen here reopen MOB.PERF-STREAM (discarded on 2026-12-16 for lack of a measurement).
  note: also judge the chat header folding with the keyboard (mobile v0.10.32): only the header box animates, its
  contents and the thread snap, and the hero remounts on each flip. A visible jump becomes a task.
  accept: on an iOS and an Android build: a long answer streams without dropped frames in the header and composer;
  with the daemon stopped the banner stays put and returns to online when it is back; a turn interrupted by a
  network drop comes back whole; a notification action asks for the lock, and the app locks after five minutes
  away; with a live background stream an approval notifies at once. Test OS suspension
  separately. On the next wake or foreground refresh, pending requests appear once and answered ones stay
  dismissed. On return the inbox, the notifications list and the open chat are current.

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

- **MOB.SDK-58-VERIFY** — The SDK 58 build behaves on iOS and Android
  `verify · mobile · creator · normal`
  depends: MOB.SDK-58
  accept: an EAS build of each platform installs over the SDK 55 build, keeps the pairing, and the chat, its marks'
  motion, notifications, the camera pairing and the fold layout behave as before.

## Proposed

- **HOST.CHAT-SAVE** — Report a failed final save on an ordinary chat turn
  `bug · alpi · agent · high`
  note: the regular engine path in [host/chat.py](../alpi/host/chat.py) catches a final save error
  and sends `reply` and `done` as usual. This path is separate from HOST.MENTION-SAVE.
  accept: make the final save fail after a stubbed model reply, both with and without a saved
  in-flight turn. Preserve the answer and surface a clear warning without leaking paths or retrying
  tool calls. Verify a successful final save after a failed early save raises no false warning.

- **HOST.MENTION-DISCONNECT** — Keep a peer answer when the client disconnects
  `bug · alpi · agent · high`
  note: in [host/chat.py](../alpi/host/chat.py), raising `BrokenPipeError` on `tool_end` after
  a fake peer returns its final answer exits before `log_turn` or `save`. HOST.MENTION-SAVE
  covers a different failure, when the write itself fails.
  accept: disconnect on a streamed delta and on `tool_end` in separate tests. Finish the same
  peer call once and reopen the saved answer under the original ownership. Release activity
  and any session claim. Keep a connected client's frame order and explicit cancellation intact.

- **HOST.MENTION-CANCEL** — Stop waiting for a direct peer reply
  `bug · alpi · agent · normal`
  note: while a fake peer is answering, `host.chat.cancel` returns `cancelled: false` for the
  active request ID. The mention registers activity but has no entry in the cancellation lookup.
  accept: hold a fake peer stream open and cancel from the originating client. Close the local
  stream, clear activity and release the session without claiming remote actions were undone.
  A different member, a disallowed device or profile and a finished request cannot cancel it.
  Cover ordinary chat cancellation. Test both arrival orders of socket close and cancellation,
  since [mobile](../mobile/src/lib/rpc.js) sends the RPC without waiting before it closes.
  Detaching without a cancellation must let the peer finish.

- **SECRET.REF** — The browser types a secret by name, on the site it belongs to
  `feature · alpi · agent · normal`
  promote when: a real workflow needs a sign-in that cannot use an existing browser session.
  note: `browser(action="type")` takes literal text. A secret reference would let the harness fill a field
  from a profile secret bound to the target origin, without asking the model for its value. Use
  `secret: <name>` instead of literal text for that action.
  accept: use a dummy credential and two local origins. Only the bound origin can receive the value. No tool
  argument, result, snapshot, trace or session includes it. A mismatch fails before typing and explains why.

- **MOB.SDK-58** — Move the phone from Expo SDK 55 to SDK 58
  `chore · mobile · agent · normal`
  promote when: the current SDK blocks a store submission, a required native fix or a supported build.
  note: [package.json](../mobile/package.json) and its lock own the starting versions. Upgrade one SDK at a
  time, checking the target's compatible packages at each step. The device check is MOB.SDK-58-VERIFY.
  accept: Expo 58 in both manifest and lock, `npx -y expo-doctor@latest` and `npm ci --dry-run` pass,
  both client suites pass and a clean prebuild in a disposable checkout preserves the native modules,
  permissions and config plugins for iOS and Android.

- **HARN.REASONING-FAMILIES** — Preserve provider reasoning across a tool call
  `feature · alpi · agent · low`
  promote when: a profile uses an Anthropic, Gemini or OpenAI reasoning model.
  note: [engine.py](../alpi/engine.py) explicitly replays `reasoning_content` for DeepSeek. Inspect what
  the transport actually returns and forwards on the first affected route. Anthropic thinking blocks,
  Gemini thought signatures and OpenAI reasoning items use different representations. Check whether
  conversion moves a mid-history system note into the initial instructions.
  accept: capture a sanitized provider fixture for the affected family. A fake round trip through a tool
  call preserves required provider state and the position of mid-history notes without changing unrelated
  routes. Include an opt-in `pytest --llm` case for the originating family. Verify on the live profile
  separately before claiming a quality improvement.

## Discarded — don't relitigate

| Decision | Reason |
|---|---|
| A gate that asks the owner before an outward action (DECIDE.3) | Cut on 2026-12-24 by the creator: no fleet profile with jobs has an email account, and the outward MCP calls are the jobs' own work, about 1,200 writes a day on one profile, too many to approve by hand. `tools.deny` blocks a tool or one action. Reopen, `email` first, when a profile with jobs gets an email account. |
| Remote MCP servers over HTTP without Node (MCP.REMOTE) | Cut on 2026-12-24 by the creator: the fleet reaches its remote server through `mcp-remote` with 2 connection failures in 23,300 calls, so a client of our own gains little. Pin the bridge's version instead of `@latest`. Reopen for a service that needs an OAuth sign-in or a machine without Node. |
| Work for deployments that do not exist (WG.REPEAT, WG.ORIGIN-WIRE, POL.2, OUT.OWN, DECIDE.WG, MEM.PROMOTE-APPS, SCHED.TZ-APPS) | Cut on 2026-12-16: nobody asked, the `promote when` of each never came true, and a scheduled job or the console already covers the need. Reopen with a real request. |
| ALP for two owners (ALP.PAIR-LINK, ALP.ONE-PORT, SEC.ALP-CONFINE) | Cut on 2026-12-16: no two owners use ALP, so this is pairing polish and hardening for peers that do not exist. Reopen, confinement first, when a second owner is about to pair. |
| A calendar connector of its own (CONN.CALENDAR) | Cut on 2026-12-16: a remote calendar MCP server gives the read access with no code of ours. |
| Daemon caches and the memory reading (DAEMON.PAYLOAD-BYTES, DAEMON.HUB-CACHE, ALPI.PERF-MEMORY-VERIFY) | Cut on 2026-12-16: the reading of 2026-12-07 put the gap to 838 MB in native memory; these caches hold 10 to 40 MB. |
| Streaming re-renders on the phone (MOB.PERF-STREAM) | Cut on 2026-12-16: a large rewrite with no dropped frame seen on a device. MOB.CLIENT-VERIFY reopens it with a measurement. |
| A workgroup post's `[Errno 22]` (WG.POST-EINVAL) | Cut on 2026-12-16: 4 posts in 30 days and no traceback. Since 0.20 the daemon logs it; reopen with one. |
| Closed or runbook items (DEPLOY.V020-FLEET, SEC.REPO-GOVERNANCE, OPS-RETENTION) | Closed on 2026-12-16: the fleet daemon ran 0.20.8 for a day with fewer failing tools than 0.19; push protection already acts from the organization; retention values are the creator's runbook, not a product task. |
| Faults with no realistic exposure for this deployment (WRAP.NONCE, AUDIT.MARKUP, PROMPT.PEER-SCOPE, SKILL.DESC-TRIM, DESIGN.IDENTITY-OVER, SK.2) | Cut on 2026-12-07 by the creator: a look-alike marker never tried on a live model, a device name only a member could make hostile, a peer prompt no daemon serves, two cosmetic slips and an import nobody asked for. |
| The ChatGPT plan half of the first battery run (EVAL.FIRST-RUN) and the measure of the "Working on code" section (PROMPT.CODE) | Closed on 2026-12-06 with data. `server-query` passes on the branch with both models (DeepSeek flash 9/9, `chatgpt-plan/gpt-6-luna` 3/3; `luna` replaced `sol` at the creator's request to spare the plan). On DeepSeek flash, eight coding tasks, 24 runs a variant: all pass; clean runs 19 with the section, 17 without, 18 with the verify guidance added for the `unknown` family. The section stays; the verify guidance is not added. Raw tables in `reports/battery-*-2026-12-06.json`. |
| Replaying tool results between the messages of a chat (CONT.3) | Cut on 2026-12-06: measuring it needs battery tasks of several messages, which the battery does not have; the fleet's profiles are mostly one-turn jobs, and every replayed result is paid for again in each request. |
| Loading MCP tool schemas only when needed (from the harness analysis, E4) | Cut on 2026-12-06: no battery task uses MCP, so nothing could show a gain, and the per-tool warning that made those schemas heavy is already gone. |
| A spending cap per scheduled job (from the harness analysis, E6) | Cut on 2026-12-06: the daily budget of each profile already caps spending, and no job was seen overrunning it. |
| `knowledge ingest` reads only the first 12,000 characters of a source (from the harness analysis) | Cut on 2026-12-06: the cut is not silent, the tool result reports it (`source_budget.truncated`), and the fleet ingests through its own skills. |
| The driver-restart browser test that lost a cookie once (TEST.BROWSER-DRIVER-COOKIE) | Closed on 2026-12-06: it failed once on 2026-12-06 and passed in every full run after (seven local validations, a full `--integration` run and the Linux CI run). The test now checks the saved cookie before the driver is killed, so a recurrence says whether saving or restoring failed. |
| A battery task that reaches the summary of a conversation (EVAL.SUMMARY) | Cut on 2026-12-06: the summary starts at 75 % of the model's window and nothing lowers it; the fleet's model has a window of about a million tokens, so one run that gets there costs dollars. `relay-pruned` covers the prune path; the summary keeps its unit tests. |
| The agent's shell writing the background-job folder under the sandbox (SEC.BG-META-SHELL), and redacting "the workgroup transcript" (a clause of SEC.REDACT-2) | Cut on 2026-12-06 by the creator: no deployed daemon runs the OS sandbox, so sandbox-only hardening gets no more time; the transcript clause came from an older task that never said what to redact. |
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
