# Integrations answer pack

## Answer directly

To let external code (a Node/Java service, CI step, script) talk to a
profile or workgroup, the code becomes a **host-plane client** of a
specific daemon — the same role the apps play. It dials the daemon over a
WebSocket on a private network (Tailscale/LAN) or through a
certificate-validated WSS reverse proxy and authenticates with a
device credential under a **connection**, calling the same `host.*` JSON-RPC methods. There is no
public HTTP API and no cloud middleman. Use ALP only when you need a
first-class peer identity. A host client can send a mention as the local
profile. The client itself has no ALP identity.

## Routes

| | Host-plane connection | ALP peer |
|---|---|---|
| Use when | app/integration needs the host API | first-class peer identity |
| Transport | WebSocket + JSON-RPC; private `ws://` or public `wss://` | Noise_XK over TCP, signed Ed25519 envelopes |
| Auth | bearer device token, profile-scoped | keypair pinned in `peers.yaml`, capability `allow` list |
| Cost | a WebSocket + JSON | embed an ALP client (handshake + signing) |
| Port | 49200 (`host.tcp_port`) | 7423 (ALP TCP) |

Use plaintext `ws://` only with a private IP literal over Tailscale/LAN. Public
access requires a hostname, a valid certificate and `wss://`; keep the
daemon's plaintext listener private behind the reverse proxy.

## Host-plane client recipe

1. **Listener (machine B).** Config keys: `host.tcp_port` (default 49200),
   `host.allow_public_bind` (default false — public IPs refused),
   `network.host` (advertised address; empty = auto-detect Tailscale then
   LAN). Find the endpoint via `alpi setup` → Connections header
   (e.g. `tailscale · 100.64.50.234:49200`).
2. **Connection (machine B).** `alpi setup` → Connections → New connection. Choose
   **member** (not admin) and restrict `profile_scope` to the profile(s)
   it may reach. The QR / `alpi://device?…` link contains a one-time grant,
   not the permanent token.
3. **Exchange (machine A).** Open `ws://<private-ip>:<port>` or
   `wss://your.domain.com` and send `host.connections.exchange_pairing` as the
   first unauthenticated message with `pairing_token`, `client`, `name` and
   `app_version` (stored as at most 128 and 64 characters, control characters
   removed; `register_device` applies the same limits). Store the returned device token before probing or doing any
   other fallible setup; the grant expires after ten minutes and the first
   successful exchange consumes it atomically.
4. **Use.** Reconnect and put the device token in `params.auth_token` on every
   request. A member token scoped to one profile is blocked from every
   `_ADMIN_METHODS` method and gets scope-filtered responses/events. One
   WebSocket message = one JSON object.
5. **Revoke.** `alpi setup` → Connections → select the device, or `host.connections.revoke_device`
   (**admin-only** — a member token cannot revoke).

## host.chat.send (streaming; no non-streaming variant exists)

Request `params`: `auth_token`, `profile`, `text` (or `attachments`),
`request_id` (required, non-empty), optional `session_id`, `model` (admin
connections only; a member's override is answered with an `error` frame,
`code: forbidden`, and the turn does not start), `attachments`. The top-level JSON-RPC `id` is echoed on every frame —
demux on it. Use a fresh UUID for both IDs. Separate authenticated connections may reuse a number. Sockets sharing credentials must avoid simultaneous reuse. For file input, stage with
`host.attachments.stage` and pass the returned metadata as
`params.attachments`.

Frames are `{ "id", "event", ... }`:

| `event` | Fields | Notes |
|---|---|---|
| `preparing` | — | loading the session |
| `session_start` | `session_id`, `model_used`, `run_id` | accepted engine turn, keep the session ID |
| `assistant_delta` | `text` | preview only, use `reply` for the final text |
| `reasoning_delta` | `text` | reasoning fragment |
| `reasoning_done` | `seconds` | closes one reasoning span |
| `tool_calls_pending` | — | the model started a tool call: the text streamed since the last tool is a step, not the answer |
| `tool_start`/`tool_state`/`tool_end` | `tool_id`, `name`, `started_at` / `duration_s`, … | agent ran a tool |
| `auto_compact` | `text`, `tokens_before`, `tokens_after` | context compacted, or old tool output trimmed |
| `heartbeat` | — | every 2s while preparing and 5s during the engine turn |
| `reply` | `text`, `session_id`, `attachments?` | final answer |
| `done` | `session_id` | **terminal** |

A JSON-RPC `error` (`-32000 auth-failed`, `-32001 forbidden`) rejects the
request. An `error` frame before acceptance can end the stream without `done`.
A mid-turn error can be followed by `reply` and `done`. Treat `interrupted` as a
stopped turn. On connection errors preserve the request ID and the last
known session ID. Even `done` only confirms the end of the stream. Check
`host.session.read { profile, id }` for a stored turn.
A direct `@peer` mention can start with `tool_start` and return a session ID
in `reply` and `done`. On stopping a new mention, take the ID from `session_start` before `interrupted`. A failed interrupted save returns no ID. It has no engine replay stream. Overlapping sends to that
session get `busy`. A mention with `rewrite_from_turn` replaces local turns from that index.
The peer still has its own history. The delegated CLI prints the warning on stderr in plain mode. Keep any reply followed by `save_failed`, including during replay. After a socket loss the daemon continues the peer call. Send `host.chat.cancel` with its `request_id` to stop waiting. The daemon checks the actual profile, connection and device scope. Check the session before retrying.

For regular engine turns use `host.chat.events_since` with
`{ profile, session_id, after_seq }`. Only accept records matching the
original `request_id`. Consume `events[].frame`, advance to
`next_seq`, drain full pages even when `in_flight` is false and poll while
the turn runs. The sidecar resets on the next engine turn. Read the stored
session before retrying if replay is missing or incomplete. For an active turn on alpi
0.19.57 or later, use `host.chat.follow { profile, session_id }`. Save
`follow_start.request_id` and each replayed or live frame's `seq`. If
the request ID differs, stop and check saved history. Ignore
heartbeats. To resume, send `after_seq` and `turn_request_id` together.
The cursor only applies to that request. An idle session returns just
`follow_end`. If you miss `done` or get `-32601`, check `events_since`
or read the stored session before resending.

An app passes values to skills with `variables` on `host.chat.send`
(`{"level": "client", "domains": ["payments"]}`); the skill reads them from
`ALPI_VARIABLES` and the model does not set them. The connection must allow each
name and value first: `alpi setup -> Connections -> <connection> -> Variables`
(`level=public,client; domains=*`) or `variables` on `host.connections.create` /
`update`; anything else fails with `code: "forbidden"`. Use a member connection: an admin one can change its own permission. Every
message of a conversation repeats the same set; a different one or none fails with
`code: "variables-changed"`, and the cure is a new conversation. Those connections
have no `memory`, past-session search or `db`, and no USER.md / MEMORY.md in the prompt. Variables bind only the skill that
reads them: close other ways to the data with `tools.deny` and `tools.read_paths`.
The desktop and mobile apps do not edit this permission.

Local automation that must place the chat in an existing paired connection
uses `alpi -p <profile> chat --once <text> --connection-id <id>`. The CLI calls
the Unix-socket-only `host.chat.delegate`, validates that the connection is
active and in scope, and then reuses `host.chat.send`; clients therefore see
the canonical sidecar and `in_flight` state. Never expose delegation over the
WebSocket or implement a second run-to-chat reconstruction path. The command exits 0 only when the daemon's
stream ended with its `done` frame and the turn produced a reply (a turn whose only outcome was an error prints
`[error] …` and exits 1). When the daemon refuses the request (busy or unknown session) it exits 1 with
`delegated chat failed: <the daemon's reason>`. When the daemon stops or the connection drops first it exits 1 with a
message ending in `the daemon closed the connection before the turn finished`, prints no reply, and the turn's
outcome has to be read from the session.

## Workgroup methods (member-callable, all take `profile`, scope-checked)

| Method | Params | Returns |
|---|---|---|
| `host.workgroups.list` | `profile?`, `include_pipeline_status?` | `{ workgroups: [{ id, profile, name, members, is_hub, hub_id, budget_usd, spent_usd, quorum_timeout_seconds? (hub rows only; null = default 600 s), pipeline_status?, queued_pipeline?, queue_position?, pipeline_note?, … }] }` |
| `host.workgroup.post` | `profile`, `wg_id`, `text` | `{ ok, seq }` |
| `host.workgroup.transcript` | `profile`, `wg_id`, `after_seq?`, `limit?`, `tail?` | `{ posts: [{ seq, at, from, body, cost }], next_seq, limit }` |
| `host.workgroup.tasks` | `profile`, `wg_id` | `{ active, closed, blocked, pipeline_run }`; `active` = `{slug, title, opened_seq, assignees}` |

`pipeline_note` (with `include_pipeline_status`) is one display string for a row whose current run has finished phases (`intake, content done · shoot next`; a long list of finished phases collapses to `3 done · edit next`); the row omits it when nothing finished. The desktop list and `alpi workgroup list` print it.

The token acts as a local member profile; the daemon holds that profile's
keys and does the group crypto. `create`/`update`/`add_member`/`kick`/
`remove`/`action` are **admin-only**.

## Decision rules

- Scope every integration token to one profile; one token per integration
  so revocation is isolated.
- Keep `host.allow_public_bind: false`. Use direct WS only on a private network;
  public access goes through certificate-validated WSS while the daemon port
  remains private. The token is a bearer secret — keep it out of source control.
- Inbound text drives the target profile with its full tool set — scope
  the profile's tools (`tools.deny`, sandbox) to what the integration
  needs; treat it as reachable by whatever reaches the integration.
- Test supported daemon versions. Ignore unknown frames, tolerate missing optional
  fields and hide unsupported actions on `-32601` or a scope refusal.

## What not to promise

- No public HTTP/REST API; no hosted control plane.
- No non-streaming chat method — `host.chat.send` is streaming-only.
- A member token cannot manage devices or administer workgroups.
- `host.*` is not a stable cross-version contract.

## Related topics

- alp — the peer route: identity, signatures, capabilities, workgroups
- security — threat model, approval gate, prompt-injection, sandbox
- config — listener keys, `tools.deny`, budgets
- deployments — laptop / home-server / multi-device shapes, ports
