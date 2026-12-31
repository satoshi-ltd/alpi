# Changelog

What each alpi version changes for the people who use and run it. This file covers 0.20; earlier versions are in
[CHANGELOG-archive.md](CHANGELOG-archive.md). The apps have their own: [desktop](desktop/CHANGELOG.md) and
[mobile](mobile/CHANGELOG.md).

## v0.20.34 — 2026-12-31 — speech to text without any download

- Breaking: turning audio into text works in English, Spanish, Italian and Portuguese only. Clear `tools.stt.language` if it holds any other value than `en`, `es`, `it` or `pt`.
- The speech model ships inside alpi, so nothing is downloaded and it works offline from the first use. The package grows by about 38 MB.

## v0.20.33 — 2026-12-31 — a lighter, more accurate speech engine

- Breaking: dictation now runs on your phone or computer, so older apps lose the mic until updated to desktop 0.10.48 or mobile 0.10.44.
- Audio files become text faster and with fewer mistakes, in 73 languages. Catalan, Basque and Galician no longer work.
- `tools.stt.model` is ignored: there is one engine, downloaded on first use (about 38 MB). `tools.stt.language` still fixes the language.

## v0.20.32 — 2026-12-29 — keep stopped mentions in history

- Stopping a direct mention preserves your message and any partial answer as interrupted. You can reopen the chat and continue, even from the first message.

## v0.20.31 — 2026-12-29 — independent chat request IDs

- Two connections can use the same request ID in different chats at once. Stopping one request leaves the other running.

## v0.20.30 — 2026-12-29 — stop waiting for direct peer replies

- Stop now closes a pending direct mention. Losing the connection still lets the request finish. Stopping cannot undo actions the peer already took.

## v0.20.29 — 2026-12-29 — keep peer answers when the connection drops

- If you lose the connection after a direct mention starts, the daemon finishes the request and saves the answer for you to reopen.

## v0.20.28 — 2026-12-29 — chat warns when the last save fails

- When a chat answer cannot be saved, you still receive it with a warning. Reconnecting clients can retrieve that warning alongside the answer.

## v0.20.27 — 2026-12-28 — workspace guidance follows profile settings

- When no workspace is set, alpi points to the Workspace section in setup and explains how file permissions apply to absolute paths.

## v0.20.26 — 2026-12-28 — editing a chat message into a mention

- Editing a message into a direct mention replaces the selected turn and later messages in your chat. The peer keeps its own history.

## v0.20.25 — 2026-12-28 — find chats that start with an attachment or JSON

- History and resume now include conversations that start with a file alone or a JSON array, while skipping empty records and scheduled threads.

## v0.20.24 — 2026-12-28 — profiles with dots work across the host

- Profiles such as ops.eu now work in chat, history, usage reports and connection permissions. Existing profiles keep their names.

## v0.20.23 — 2026-12-28 — direct mentions report local save failures

- If a peer replies but the chat cannot be saved, you get the answer and a warning to check before trying again.

## v0.20.22 — 2026-12-28 — one turn at a time for direct mentions

- While a peer answers, another send in the same chat reports busy. The conversation stays intact and other chats remain available.

## v0.20.21 — 2026-12-28 — clearer answers about profiles, spending and chat

- Asked about a paused profile, alpi explains which scheduled work waits and what happens to a job already running.
- Setup guidance distinguishes the daily dollar limit from token counts and recommends profile names that work in the apps.
- Integration guidance explains how to tell a final reply from streamed progress and what to do if the connection closes early.

## v0.20.20 — 2026-12-24 — health checks no longer fill the daemon's log

- `service.log` leaves out connections that open and close without sending anything, such as a load balancer's health check, so real errors stay readable for longer.
- An error while alpi serves a client that did connect is still logged.

## v0.20.19 — 2026-12-23 — an app can tell skills who is asking, and a profile can stay inside its folders

- `host.chat.send` accepts `variables` that skills read from `ALPI_VARIABLES` and the model cannot change; allow them per connection in `alpi setup` → Connections → Variables.
- `tools.read_paths` in a profile's `config.yaml` lists the only folders its file tools and knowledge base read from; files attached to the message stay readable.
- `terminal`, MCP servers and installed skill scripts are outside this limit, as with `tools.write_paths`: deny `terminal` too when it has to hold.

## v0.20.18 — 2026-12-23 — no two new profiles look the same

- From the thirteenth profile on, a new one takes a shape its colour does not wear yet, instead of repeating the look of the first.

## v0.20.17 — 2026-12-23 — alpi knows the new settings map

- Asked where a setting is, alpi answers with the five sections desktop and phone now share: Overview, Abilities, Safety, Peers and Machine.

## v0.20.16 — 2026-12-23 — what waits for you is apart from what broke

- `alpi activity` and the console list failed jobs under To fix, apart from Needs you, until each one runs well or is paused.
- `host.activity.list` sends every failed job, up to 100, beside the next 20 runs, so failures no longer push the next runs out.
- `alpi status`, `alpi profile show` and the daily notice say to fix for skills, memory and jobs with a problem.

## v0.20.15 — 2026-12-23 — an approval covers one profile, and you can take it back

- Stopping the question for a kind of command, until alpi restarts or from now on, covers only the profile that asked. Until alpi restarts used to reach every profile.
- `alpi approvals list` shows what a profile runs without asking, and `alpi approvals remove` makes alpi ask again.
- `alpi activity` and the console name the scheduled job that waits for your answer and say until when.

## v0.20.14 — 2026-12-18 — the documents say what alpi does today

- The agent is told correctly when its memory is read: on every message in the apps, at session start in the console.
- The agent's references and the architecture and security documents match what ships: a workgroup's hub can read its posts, and third parties are reached with `email`.

## v0.20.13 — 2026-12-16 — an MCP server added from an app or `alpi mcp add` is checked

- Adding an MCP server from the apps or with `alpi mcp add` now checks for known malware, as `alpi setup` already did.
- Secrets typed for an MCP server are stored in the profile's `.env`, not in `config.yaml`. Servers already configured are not touched.
- Changing a secret an MCP server uses no longer needs a daemon restart.

## v0.20.12 — 2026-12-16 — a peer no longer carries a budget nothing enforced

- Peers no longer have a `budget` field, which was never enforced. What limits a peer is the profile's daily budget, `allow`, `tools.allow` and `rate_limit`.
- An existing `peers.yaml` still loads and drops the field on its next save.

## v0.20.11 — 2026-12-13 — GPT-6.3 Astra

- GPT-6.3 Astra replaces GPT-6.2 Astra in the curated OpenAI list, at the same price and window. Profiles pinned to GPT-6.2 Astra keep working.
- Model windows and prices are refreshed. A few OpenRouter models now have a smaller window (Kimi K3.1 Pro: 770K), so profiles on them compact sooner.

## v0.20.10 — 2026-12-09 — a connection can end on a date

- A connection can end after 1, 7, 30 or 90 days, or never. Set it in `alpi setup → Connections`, for existing connections too.
- Past its end its devices stop working, but nothing is deleted: a new end brings them back without pairing, unless a device's own token expired meanwhile.

## v0.20.9 — 2026-12-09 — a web front end keeps adding people after a quiet spell

- `host.token_ttl_days` no longer expires the device a web front end adds its users through on a member connection. One that had lapsed works again after the upgrade.
- That device stays valid until it is revoked or its connection is disabled, so give provisioning only to the server that needs it.

## v0.20.8 — 2026-12-08 — no skill switch the daemon would refuse

- Apps no longer offer Disable for skills that cannot be turned off: those at the top of `skills/` or in an `@` or `_` folder.

## v0.20.7 — 2026-12-08 — turn a skill off without deleting it

- `alpi skills set <name> off|on` turns a skill off or back on and keeps its files. `alpi skills list` and `/skills` show which are off.
- The agent does not see or run a skill that is off, not even from a scheduled job, and cannot turn it back on.

## v0.20.6 — 2026-12-08 — turn a tool off without editing config.yaml

- `alpi tools set <name> off|on` turns a tool off or back on. `alpi tools list` and `/tools` show which are off or denied by a pattern.
- Risky changes ask first. A tool denied by a pattern such as `web_*` comes back only by editing that entry.

## v0.20.5 — 2026-12-08 — a setting from an app is not lost to another writer

- A setting changed from an app is no longer lost when another process writes the same `config.yaml`. `alpi setup` and `alpi model` still save the whole config they loaded.

## v0.20.4 — 2026-12-08 — a new console session starts from the current config

- `/new`, `/clear` and resuming a session pick up the current config, skills and memory, instead of those from when the console was opened.

## v0.20.3 — 2026-12-08 — a job is told to ask only when it can

- A scheduled run on a profile that denies `ask_user` says what is missing and ends, instead of failing on a tool it does not have.

## v0.20.2 — 2026-12-08 — the tool list says what cannot run here

- Apps can show which tools cannot run on this machine and why, such as a missing email account or browser library. Member devices see only whether each one runs.

## v0.20.1 — 2026-12-08 — a scoped device sees only its own profiles' tools

- A device limited to some profiles can no longer read the tool list or the denied tools of the others.

## v0.20.0 — 2026-12-08 — an agent that wastes fewer calls

**Breaking, check before upgrading:**

- The `workflow` tool is removed; one reply can already carry several calls, and `skill_run` covers the rest.
- Shell commands run under bash: one that relied on `sh`'s `echo` expanding `\n` needs `printf`.
- Shell commands that name a credential file, such as `~/.kube/config` or `~/.docker/config.json`, are refused.
- With `tools.terminal.sandbox` on, shell commands, skill scripts and script jobs cannot write `config.yaml`, `.env` or `schedule/`, or reach the daemon.
- Under that sandbox, skill scripts and script jobs also lose the network unless allowed, cannot read `~/.ssh` or `~/.aws`, and are refused in Docker.
- `alpi chat --once` exits 1 when the turn ends only in an error (not with `--emit-events`).
- Replies on one app socket may arrive out of order: match them by id.

**New:**

- Tools waste fewer calls: background commands can be waited on, listed and stopped, reads run side by side, and a call that keeps failing is refused.
- The prompt carries only the tools and skills a profile can use, and long conversations are summarised without losing the request in progress.
- Web pages, files and summaries cannot pose as alpi's own instructions, and more credential files and tokens are protected.
- A slow request or a stalled phone no longer holds up the rest, and apps that fall behind catch up.
- Jobs can follow their own time zone, and `alpi digest` shows failing tools.
