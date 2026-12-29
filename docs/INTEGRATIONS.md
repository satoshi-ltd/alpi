# Integrations

How to talk to a profile or a workgroup from your own code — a Node
service, a Java backend, a CI step, anything that can open a WebSocket.

Audience: a developer wiring an external project to an alpi daemon
running on another machine. For the human chat surfaces see the apps;
for agent-to-agent links see [ALP.md](ALP.md).

## The model

There is no public HTTP API and there is no cloud middleman. Your code
becomes a **host-plane client** of a specific daemon — the same role the
mobile app plays. It dials the daemon over a WebSocket — on a private network,
or through a TLS front-end (a self-hosted reverse proxy, or a managed TLS edge
such as a cloud load balancer / CDN) — authenticates with one device credential
under a **connection**, and
calls the same `host.*` JSON-RPC methods the apps use.

```
┌──────────────────────┐                  ┌───────────────────────────┐
│ machine A            │                  │ machine B                 │
│                      │   ws:// + token  │                           │
│  your node/java app  │───Tailscale/LAN─▶│  alpi daemon              │
│  (host-plane client) │   host.chat.send │    ├─ profile "abby"      │
│                      │◀──frames─────────│    └─ workgroup "ci-ops" │
└──────────────────────┘                  └───────────────────────────┘
```

### Which route

| | Host-plane connection (this doc) | ALP peer ([ALP.md](ALP.md)) |
|---|---|---|
| Use when | an app or service acts through a local profile | a service needs its own peer identity |
| Transport | JSON-RPC over private `ws://` or certificate-validated `wss://` | Noise_XK over TCP, signed envelopes |
| Auth | bearer device token, profile-scoped | Ed25519 keypair pinned in `peers.yaml` |
| Integration cost | a WebSocket + JSON — minutes | embed an ALP client (handshake + signing) |
| Identity for mentions and workgroup posts | the local member profile | the peer itself |

For "a script on the private net wants to ask a profile", the device-token
route is the right one. The rest of this doc covers it.

Use `ws://` only with a Tailscale/private IP literal over a trusted network;
hostname routes require `wss://`. For Internet access, put a TLS front-end on
`wss://` — a self-hosted reverse proxy, or a managed TLS edge (a cloud load
balancer / CDN terminating TLS) — and keep the daemon's plaintext listener
private. Desktop and mobile validate the served certificate and reject invalid TLS.

## Step 1 — turn on the listener (machine B)

The daemon always serves a local Unix socket; the remote WebSocket
listener is what your code dials. Relevant `~/.alpi/config.yaml` keys:

```yaml
network:
  host: ""                 # advertised address; empty = auto-detect Tailscale, then LAN

host:
  tcp_port: 49200          # default
  allow_public_bind: false # keep false — public IPs are rejected unless this is true
  device_name: ""          # pairing label; defaults to the hostname
  endpoints:
    - url: wss://your.domain.com
      label: Secure Internet
    - url: ws://100.64.10.2:49200
      label: Direct
```

By default the listener binds to the machine's Tailscale address if one
is detected, otherwise the LAN address. A public IP is refused unless you
explicitly set `host.allow_public_bind: true` (don't, for an integration).

Configure routes in `alpi setup` → **Connections** → **Network**. Their order
is preserved and the first route is the default encoded in a pairing code.
For the supplied Docker/Caddy topology, follow
[`docker/README.md`](../docker/README.md#secure-internet-access-wss); for a
managed edge, point it at the daemon's private listener instead. Either way the
front-end must be reachable and its certificate valid before a client can dial
the advertised route.

## Step 2 — create a scoped connection

Run `alpi setup` → **Connections** → **New connection** on machine B:

1. Label it (e.g. `ci-bot`).
2. Choose **member** (not admin) — admin can manage profiles
   and devices; an integration never needs that.
3. Restrict it to the profile(s) it may reach (e.g. `abby`). Blank means
   all profiles — avoid that for an integration.

You get a QR code and an
`alpi://device?url=…&name=…&pairing_token=…` link. The pairing grant expires
after ten minutes and can be exchanged once. A normal Desktop/Mobile client
does that automatically. A headless integration sends
`host.connections.exchange_pairing` as its first unauthenticated WebSocket
message with `pairing_token`, `client`, `name` and `app_version` (alpi keeps at most 128 and 64
characters of them, without control characters), and stores
the device token it returns — the grant is consumed by that one exchange, so
a token you fail to persist cannot be requested again. Every later request
carries it as `params.auth_token`. Add another
device from the connection detail when another client should share the same
sessions and accounting; each exchange returns a separate token so either
device can be revoked without affecting the other.

A `member` token restricted to `abby` can only reach `abby`, is blocked
from every admin method, and gets profile-scoped filtering on responses
and events.

**Revoke** at any time from `alpi setup` → **Connections** → select the
connection → select the device. Admin integrations can use
`host.connections.revoke_device(connection_id, device_id)`. A `member`
credential cannot manage connections.

## Step 3 — the wire protocol

One WebSocket message is one JSON object. Every request carries
`auth_token` in `params`. There are two ids and they should match:
the top-level JSON-RPC `id` (the daemon echoes it on every frame, so you
can demux) and `params.request_id` (the turn identity used by cancel and
backfill). Use a fresh non-empty string per turn, such as a UUID. Separate
authenticated connections can reuse the same number. Clients sharing one
connection must use distinct IDs for simultaneous turns, even on separate
WebSockets. Cancellation looks up the ID in that connection.

`host.chat.send` is a **streaming** method — it answers with a sequence
of frames, not one reply. There is no non-streaming chat method.

Request:

```json
{ "id": "deploy-status-42", "method": "host.chat.send",
  "params": { "auth_token": "<TOKEN>", "profile": "abby",
              "text": "status of the deploy?", "request_id": "deploy-status-42",
              "session_id": "<optional, to continue a conversation>" } }
```

For file input, stage the file first with `host.attachments.stage`. It
returns `{ok, attachment: {path, name, mime, size}}` — put that single
`attachment` object into a list and pass it as `params.attachments`.

Frames (each is `{ "id": 1, "event": "...", ... }`):

| `event` | Fields | Meaning |
|---|---|---|
| `preparing` | — | the daemon is loading the session |
| `session_start` | `session_id`, `model_used`, `run_id` | engine turn accepted, capture the session ID to resume |
| `reasoning_delta` | `text` | extended-reasoning fragment |
| `assistant_delta` | `text` | live preview, which may include narration before a tool |
| `tool_calls_pending` | — | the preceding preview belongs to a tool step |
| `interrupted` | — | the turn was stopped |
| `tool_start` / `tool_state` / `tool_end` | `tool_id`, `name`, … | the agent ran a tool |
| `auto_compact` | `text`, `tokens_before`, `tokens_after` | context was compacted, or old tool output trimmed |
| `heartbeat` | — | keep-alive; every 2s while the session loads, 5s once the turn runs. Ignore it, but do use it to tell a slow turn from a dead socket |
| `reply` | `text`, `session_id`, `attachments?` | the final answer text |
| `done` | `session_id` | **terminal** — stream ends here |

Errors come in two shapes. A JSON-RPC error
(`{ "id":1, "error": { "code", "message" } }`) means the request never
started — `-32000 auth-failed`, `-32001 forbidden` for an out-of-scope
profile. A frame with `event: "error"` carrying `text` means the turn itself
failed; if it failed **during** the stream a `done` still follows, but a
request rejected before the turn began (missing text or `request_id`, unknown
session, or a turn already running on that session — the latter carries
`code: "busy"`) ends with the error frame and no `done`. Treat either as
terminal for error reporting. On a final save failure, keep the `reply` that precedes the
`save_failed` error. The same warning is available in regular turn replay.
A clean socket close before `done` still leaves
the result unconfirmed. Recover the turn before sending the same request again.

A direct `@peer` message takes a shorter path. It can start with `tool_start`
and normally returns the session ID at `reply` and `done`. It has no per-turn replay
stream. A competing send to the same session gets `busy` while the peer answers. An edit with
`rewrite_from_turn` replaces the local suffix only. The peer keeps its own history. If you need confirmation
that a mention was saved, check `host.session.read` after `done`. A failed
local save sends an `error` with `code: "save_failed"` after `reply` and before `done`.
Keep the answer. After dispatch, a lost socket leaves the peer call running. Reopen the
conversation to check for the saved turn before retrying. The peer may already have acted.
To stop waiting, use `host.chat.cancel` with the original `request_id` on a separate connection
using the same credentials. A successful cancellation interrupts the pending stream. It cannot
undo remote actions. The saved turn keeps the message and any partial answer with
`interrupted: true`. For a new chat, keep the `session_id` from `session_start` just before
`interrupted`. If the interrupted turn cannot be saved, `save_failed` and `done` carry no ID.
Once the peer has finished, cancellation returns `cancelled: false`.

The recovery steps below describe regular engine turns.

To continue a conversation, pass the `session_id` you got back as
`params.session_id` on the next `host.chat.send`.

### Variables for skills

A message can carry values that the profile's skills read and the model neither
fills in nor can change: who is asking, which level they may see, a hotel, a
language. Your server decides them; nobody has to write them in the text.

```json
{ "id": "refunds-17", "method": "host.chat.send",
  "params": { "auth_token": "<TOKEN>", "profile": "abby", "request_id": "refunds-17",
              "text": "how do refunds work?",
              "variables": { "level": "client", "domains": ["payments", "bookings"] } } }
```

- **Names and values.** Up to 16 names (lowercase letters, digits and `_`, 32
  characters), each a line of text of up to 256 characters or a list of up to 64,
  16,000 characters in all. An empty list is refused.
  They are saved with the conversation: a value that looks like a credential is refused.
- **The connection holds the permission.** By default a connection may send none.
  Set them in `alpi setup` → **Connections** → the connection → **Variables**, as
  `level=public,client; domains=*`, or with `variables` on `host.connections.create`
  and `update` (`{"level": ["public", "client"], "domains": "*"}`); an allowed value cannot contain
  `,` or `;`. `*` accepts any value. Anything else ends in an `error` frame with
  `code: "forbidden"`, so an app that is only for hotels cannot ask for `internal`.
  Use a **member** connection: an admin one can change its own permission.
- **One conversation, one set.** Send the same variables with every message of a
  session. A different set, or none, is refused with `code: "variables-changed"`,
  because what was already said stays in the conversation: open a new one. A
  conversation that began without variables cannot gain them.
- **Nothing crosses conversations.** On a connection with this permission the agent has
  no `memory`, no search over past sessions and no `db`, its prompt leaves out
  `USER.md` and `MEMORY.md`, file tools, `terminal`, `skill` and
  `schedule` are held to a member's limits, for an admin and the owner too, and the chat
  leaves nothing for the memory. Conversations with variables stay out of the other
  connections' history search, also after the permission is removed. What the agent
  writes to the workspace is shared, as always.

The skill reads them from `ALPI_VARIABLES` (see [SKILLS.md](SKILLS.md)). They limit
only what that skill does: a profile that must not show more also needs the other
ways to the same data closed, with `tools.deny` (`terminal`, `knowledge`, MCP servers)
and `tools.read_paths` ([CONFIG.md](CONFIG.md)). Send them from a server you control:
whoever holds the token of a connection chooses among the values it allows. An
`@mention` does not pass them to the other agent.

To try a skill from the console: `alpi chat --once "…" --var level=client --var
domains=payments --var domains=bookings` (a repeated name makes a list). As the owner
you may send any; add `--connection-id` to be held to what that connection allows. A skill whose steps use `terminal`
meets the member limits there as well: on macOS it does not run.

### Local delegated chat

A sovereign local operator can create a chat owned by an existing paired
connection without bypassing the daemon's streaming lifecycle:

```sh
alpi -p reviewer chat --once "audit the payments service" --connection-id conn_owner
```

The CLI calls the local-only `host.chat.delegate`, which validates the active
connection and its profile scope, then executes through `host.chat.send`.
Consequently the paired clients see the session as `in_flight` and can replay
tool activity through `host.chat.events_since`. The method is rejected over
WebSocket even for remote admins; it is an operator facility, not an integration
API. The command exits 0 only when the daemon's stream ended with its `done`
frame and the turn produced a reply; a turn whose only outcome was an error
prints `[error] …` and exits 1. It also exits 1 with the daemon's reason when the request is refused (a busy
or unknown session), and with `the daemon closed the connection before the turn
finished` when the daemon stops or the connection drops first; in that last case
the turn may have run.

## Step 4 — talk to a profile (Node)

The example uses a private address. For a TLS proxy, set `endpoint.url`
to its `wss://` URL and keep certificate validation enabled.

```js
import WebSocket from 'ws'; // npm i ws
import { randomUUID } from 'node:crypto';

const nextId = () => randomUUID();

export function chat(endpoint, { profile, text, sessionId, onDelta }) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(endpoint.url);
    const id = nextId();
    let reply = null;
    let session = sessionId || null;
    const fail = error => reject(Object.assign(error, { sessionId: session, requestId: id }));

    ws.on('open', () => ws.send(JSON.stringify({
      id,
      method: 'host.chat.send',
      params: {
        auth_token: endpoint.token,
        profile,
        text,
        request_id: id,
        ...(sessionId ? { session_id: sessionId } : {}),
      },
    })));

    ws.on('message', (raw) => {
      let f;
      try { f = JSON.parse(raw.toString()); } catch { return; }
      if (f.id !== id) return;
      if (f.error) { ws.close(); return fail(new Error(`${f.error.code} ${f.error.message}`)); }
      switch (f.event) {
        case 'session_start': session = f.session_id; break;
        case 'assistant_delta': onDelta?.(f.text); break;
        case 'reply':
          session = f.session_id ?? session;
          reply = { text: f.text, sessionId: session, attachments: f.attachments ?? [] };
          break;
        case 'interrupted': ws.close(); return fail(new Error('turn interrupted'));
        case 'error':
          if (f.code === 'save_failed' && reply) {
            reply.warning = f.text;
            break;
          }
          ws.close();
          return fail(new Error(f.text || 'stream error'));
        case 'done':
          ws.close();
          return reply ? resolve(reply) : fail(new Error('missing reply'));
      }
    });

    ws.on('error', fail);
    ws.on('close', () => fail(new Error('socket closed before done')));
  });
}

const endpoint = { url: 'ws://100.64.50.234:49200', token: process.env.ALPI_TOKEN };

const first = await chat(endpoint, { profile: 'abby', text: 'Did the nightly deploy pass?' });
console.log(first.text);
if (first.warning) throw new Error(first.warning);

// continue the same conversation
const next = await chat(endpoint, {
  profile: 'abby', sessionId: first.sessionId, text: 'And the migration step?',
});
console.log(next.text);
if (next.warning) console.warn(next.warning);
```

### Surviving a dropped connection

An engine turn can continue after a socket drops. The example attaches
`requestId` and the last known `sessionId` to connection errors. Without
a session ID, check recent sessions before resending. Even a received
`done` only confirms that the stream ended. If persistence matters, check
the saved turn with `host.session.read` using `{ profile, id: sessionId }`.

For `host.chat.events_since` send `{ profile, session_id, after_seq }`.
Start at zero. Check each record's `request_id` against the original request
before consuming its `frame` and advancing to `next_seq`. Drain full pages
even when `in_flight` is false. Poll while work continues. The next engine
turn replaces the replay file and resets the sequence. On a mismatch, a
gap or a missing reply, check the saved session before deciding to retry.

From alpi 0.19.57, `host.chat.follow` streams a **running** turn. Pass
`{ profile, session_id }`. An idle session returns only
`follow_end { in_flight: false }`. Use `host.chat.events_since` for the
latest completed turn or `host.session.read` for saved history.

On a running turn, check the `request_id` in `follow_start` against the
request you want to recover. Stop on a mismatch. The daemon
replays recorded frames, then streams new ones until `done`. Each replayable
frame has `seq` and `ts`. Ignore heartbeats. If the stream ends with
`follow_end` before `done`, check the session for a completed or newer turn.
After a drop pass both `after_seq` and `turn_request_id`. The daemon ignores
the cursor unless the request ID matches. Fall back to `host.chat.events_since`
on `-32601`.

## Step 5 — talk to a workgroup (Node)

This example reuses `WebSocket`, `nextId` and `endpoint` from step 4.

A workgroup is a shared, encrypted transcript anchored at a hub. Your
token acts **as a local member profile**: the daemon holds that profile's
keys and does the crypto for you. A `member` token can list, read, post,
and read task state; creating or administering a workgroup is admin-only.

```js
// one-shot unary RPC (no request_id needed for non-chat methods)
function call(endpoint, method, params) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(endpoint.url);
    const id = nextId();
    ws.on('open', () => ws.send(JSON.stringify({
      id, method, params: { auth_token: endpoint.token, ...params },
    })));
    ws.on('message', (raw) => {
      let b; try { b = JSON.parse(raw.toString()); } catch { return; }
      if (b.id !== id) return;
      ws.close();
      if (b.error) return reject(new Error(`${b.error.code} ${b.error.message}`));
      resolve(b.result);
    });
    ws.on('error', reject);
    ws.on('close', () => reject(new Error('socket closed before response')));
  });
}

// what workgroups is this profile in?
const { workgroups } = await call(endpoint, 'host.workgroups.list', { profile: 'abby' });

// post a message
await call(endpoint, 'host.workgroup.post', {
  profile: 'abby', wg_id: 'ci-ops', text: 'CI: build 412 green ✅',
});

// read new posts incrementally
let after = 0;
const { posts, next_seq } = await call(endpoint, 'host.workgroup.transcript', {
  profile: 'abby', wg_id: 'ci-ops', after_seq: after,
});
after = next_seq;
for (const p of posts) console.log(`#${p.seq} ${p.from}: ${p.body}`);

// fold task state (active / closed / blocked)
const tasks = await call(endpoint, 'host.workgroup.tasks', { profile: 'abby', wg_id: 'ci-ops' });
```

Member-callable workgroup methods. All but the first require `profile` and
are rejected out of scope; `host.workgroups.list` instead takes it optionally
and filters the rows it returns to what your connection may see:

| Method | Params | Returns |
|---|---|---|
| `host.workgroups.list` | `profile?`, `include_pipeline_status?` | `{ workgroups: [{ id, profile, name, members, is_hub, hub_id, pipeline_status?, queued_pipeline?, queue_position?, pipeline_note?, … }] }` |
| `host.workgroup.post` | `profile`, `wg_id`, `text` | `{ ok, seq }` |
| `host.workgroup.transcript` | `profile`, `wg_id`, `after_seq?`, `limit?`, `tail?` | `{ posts: [{ seq, at, from, body, cost }], next_seq, limit }` |
| `host.workgroup.tasks` | `profile`, `wg_id` | `{ active, closed, blocked, pipeline_run }`; `active` = `{ slug, title, opened_seq, assignees }` |

`pipeline_note` (with `include_pipeline_status`) is one display string for a row whose current run has finished phases: `intake, content done`, plus `· shoot next` when a queued pipeline or the next phase of the run waits; a note longer than 24 characters shows the count of finished phases instead (`3 done · edit next`). The row omits it when nothing finished; the desktop list and `alpi workgroup list` print it as the row's caption.

`host.workgroup.create` / `update` / `add_member` / `kick` / `remove` /
`action` are **admin-only** — out of reach for a member token.

## Security

- **Scope to one profile.** A `member` token restricted to a single
  profile cannot touch any other profile or any admin method.
- **Use an encrypted route.** Dial a private IP over Tailscale/trusted LAN, or
  use certificate-validated `wss://` through a reverse proxy for Internet
  access. Leave `host.allow_public_bind: false` and keep the daemon's plaintext
  listener private. The token is a bearer secret; treat it like a password and
  keep it out of source control.
- **Revoke on rotation.** Each integration gets its own token so you can
  revoke one without disturbing the others.
- **Inbound text drives an agent with tools.** Every message you send is
  run by the target profile with its full tool set — treat the profile as
  reachable by whatever can reach your integration, and scope its tools
  accordingly (`tools.deny`, sandbox; see [CONFIG.md](CONFIG.md) and
  [SECURITY.md](SECURITY.md)). Don't point an integration at a profile
  with destructive tools unless the caller is as trusted as you are.

## Stability

The bundled apps use the same [host API](ARCHITECTURE.md). Test against
the daemon versions you support. Ignore unknown frame kinds, tolerate
missing optional fields and hide an unsupported action on `-32601`. A
scoped device can also receive `forbidden` for an unavailable action.
Check method names and payloads when upgrading.

## See also

- [ALP.md](ALP.md) — the peer route (Ed25519, Noise, workgroups as a peer).
- [SECURITY.md](SECURITY.md) — threat model and the approval gate.
- [CONFIG.md](CONFIG.md) — every config key, including listener and tools.
- [DEPLOYMENTS.md](DEPLOYMENTS.md) — laptop / home-server / multi-device shapes.
