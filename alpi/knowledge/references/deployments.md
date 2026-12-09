# Deployments answer pack

## Answer directly

Deployment shape follows trust boundary + availability needs. Profiles separate identities; the daemon runs where scheduled work or the host plane must keep running while the TUI is closed.

## Shapes

| Shape | Use when | Notes |
|---|---|---|
| Laptop only | Interactive personal use. | Run `alpi`; daemon optional. |
| Laptop + daemon | Schedules/host plane on same machine. | `alpi daemon start`. |
| Home server | Always-on scheduler/host plane. | Pair desktop/mobile over host-plane WebSocket. |
| One machine, many profiles | Different identities under one trust owner. | One daemon supervises all profiles; not a tenant boundary. |
| Multi-device personal | Laptop + trusted server/peer. | ALP for alpi-to-alpi links. |
| Small team/family | Multiple identities, explicit trust. | Separate profiles + ALP peers. |
| Docker home server | Packaged always-on daemon on a Linux host. | See Docker shape below. |

## Commands

```bash
alpi daemon start
alpi daemon status
alpi daemon restart
```

## Docker shape

- Image `satoshiltd/alpi`; PID 1 is a minimal init that forwards signals and reaps orphans, the daemon is its only child, forked before the CLI and its dependencies load. On a version before 0.19.14 a container daemon that logs `host server listening` and then answers nothing was forked while a background thread was still loading a module: update; setting `ALPI_SKIP_UPDATE_CHECK=1` and recreating the container is only a partial mitigation (a dependency can still start a thread before the fork). UI via `docker exec -it <name> alpi` (no web terminal).
- Volume mounts at `/data`; `HOME=/data` makes `/data/.alpi` the profile root, surviving restarts.
- Container binds `0.0.0.0`; set `ALPI_NETWORK_HOST` to the address clients dial (LAN/Tailscale IP for direct WS, or a hostname with an explicit certificate-validated `wss://` entry in `host.endpoints`). It can't see the host's interfaces, so this knob carries the advertised address.
- Ports: `49200` = host plane for paired desktop/mobile (`host.*`, TCP/WS); `7423` = ALP peer traffic (`link.*`, `workgroup.*`, Noise_XK), only for cross-machine peers.
- Image installs Chromium's system libraries at build time, derived from its own playwright rather than a hand-written list (playwright is held below 1.65, whose driver the base image cannot run), and the release pipeline launches the real headless shell in the built image before pushing. The browser build itself is not baked in: `runtime.prefetch` defaults to `off` under Docker, so the first `browser` call downloads the headless shell (~340 MB) into the `/data` volume — set `runtime.prefetch: auto` to move that cost to daemon boot instead of a user's turn. `alpi doctor` → Assets reports what is cached, what will fetch on first use, and stale builds.

### Docker WSS recipe

- Set `.env`: `HOST_IP=<private IP>` and `ALPI_DOMAIN=your.domain.com`; optional `ALPI_HOST_TCP_PORT=<custom port>` drives both Alpi and Caddy's private upstream.
- Point public DNS at the Docker host. Permit TCP 80/443; deny public access to 49200 (or the custom host port) and 7423.
- Requires Docker Compose >= 2.24.4 because `docker-compose.wss.yml` uses `!reset` to remove the base daemon port mappings.
- Render first: `docker compose -f docker-compose.yml -f docker-compose.wss.yml config`. Alpi must have no published ports; only Caddy publishes 80/443.
- Start: `docker compose -f docker-compose.yml -f docker-compose.wss.yml up -d`.
- Configure `wss://your.domain.com` at `alpi setup -> Connections -> Network -> Public route`; then create a member connection scoped to the profiles that client needs and generate one pairing credential per device.
- One connection shared by several people: set its `session_scope` to `device` (connection detail in setup, or `host.connections.create` / `host.connections.update`) so each device sees only the sessions it created, earlier ones included, down to the latest-session preview in the profile list; only sessions from before alpi 0.15.20 stay shared, and questions and approvals reach only the device whose turn raised them. A server that enrols people itself gets one device minted from a provisioning grant (Add device -> Grant provisioning, admin only); that device may add, watch, cancel and revoke sibling devices on its own connection and nothing else.
- Temporary access (a guest, a contractor, a demo): give the connection an end (never, 1, 7, 30 or 90 days) when creating it or later in its detail (`alpi setup -> Connections`, desktop New / Edit connection, the phone's connection page, or `host.connections.update` with `expires_at`); the apps list an ended connection dimmed as ended; past it every device stops working until the end is moved, with nothing to re-pair unless `host.token_ttl_days` lapsed meanwhile. Separately, `host.token_ttl_days` cuts devices nobody uses.
- Existing clients retain their original URL. After enabling WSS, re-pair every client that stored direct `ws://` through Add device on its existing connection, verify WSS, then revoke the old device row; role/scope stay on the connection.
- Test from an external network, validate the certificate hostname, and confirm the daemon port is closed externally.
- Updates must retain both `-f` arguments for `pull` and `up -d`; using the base file alone republishes its direct ports.
- Several Alpis on one public host share one Caddy: one hostname and private upstream port per Alpi, all public WSS URLs on 443. Do not start one Caddy per instance because they would compete for 80/443.
- `!reset` affects only the named `alpi` service. Every added `alpi-2`-style service must reset/remove its own ports and get its own Caddy route.
- Give every mutually untrusted scope a separate container, VM, or OS account with its own Alpi home/volume and credentials. `member` and `profile_scope` restrict host RPC; they do not sandbox agent tools or turn profiles in one daemon into tenants, except `terminal`, which a member turn or an ALP peer turn without `tools.allow` runs only inside Linux bubblewrap with the alpi home hidden or in the Docker execution backend — so in the supported Docker runtime and on macOS they otherwise have no `terminal`. Neither does the OS sandbox: in the supported Docker runtime `tools.terminal.sandbox: true` refuses every `terminal` call instead of isolating one, so a container and its volume hold exactly one trust scope — every profile, `.env` and secret in it is reachable from any shell command in it. A shared Caddy may route one hostname to each isolated runtime while all internal ports remain private.

Caddy obtaining a certificate and Alpi advertising a route are separate. The
proxy never creates a connection or credential, and `host.endpoints` never
opens a listener.

## Decision rules

- **Desktop/mobile clients** talk to the daemon through `host.*`. Desktop supports a local socket plus paired remote host-plane endpoints; mobile starts from one paired endpoint. They never read profile files directly and never spawn `alpi`.
- **Schedules and the host plane** need a running daemon. If one doesn't respond, check: profile, daemon status, config, logs. Email is an on-demand tool (no listener); failures show as `email` tool errors, not daemon downtime.
- **ALP** is for trusted alpi-to-alpi communication across machines — not the local desktop host API.
- **Profiles** separate identities and capabilities inside one trust owner. Use a separate runtime boundary when customers do not trust each other.

## What not to promise

- No hosted control plane required.
- No automatic enterprise fleet manager shipped.
- No global trust across profiles; trust is profile/identity scoped.

## Related topics

- profiles — identity + isolation
- alp — wire protocol, capabilities, peers
- operations — daemon unit (launchd/systemd), KeepAlive/Restart, log paths
