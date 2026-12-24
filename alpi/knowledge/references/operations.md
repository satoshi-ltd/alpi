# Operations answer pack

## Answer directly

- First diagnostic command: `alpi doctor` (exits non-zero on any failed live check; flags stale binary).
- Security posture command: `alpi audit` (whole install, every profile);
  use `alpi audit --offline` for local-only cron checks.
- Evidence rollup: `alpi digest` / `alpi -p <profile> digest`.
- Daemon control: `alpi daemon status|restart|stop` — one daemon supervises every profile on the machine.
- Durable memory promotion is CLI-only via `alpi memory promote`.

## Diagnostics

```bash
alpi doctor
alpi audit --offline
alpi audit
alpi audit-log
alpi digest
alpi digest --since 24h
alpi digest --json
alpi -p <profile> digest --since 7d
```

- `doctor`: live checks for common setup problems. Groups: Version, Model, Workspace, Tools (unavailable tools listed with the reason), Skills, Email, Services, ALP, MCPs, Security, Storage (silent unless a store is outsized), Dependencies (installed LiteLLM vs the recorded pin, and every file of the distribution vs the installer's sha256 digests — a mismatch is a failure; an absent file record warns instead of claiming verification), Assets (prefetch mode, Chromium/embedder cache state, stale builds).
- `audit`: read-only security posture for the whole install. Offline checks:
  secret-file permissions, public/all-interface binds, terminal sandbox,
  LLM watchdog, and daily spend cap. Online check: OSV CVEs for installed
  Python packages. Exit code is non-zero only for `fail`, not warnings.
- `audit-log`: machine-wide, bounded host-RPC administrative trail attributed
  to the acting connection/device. Supports connection, device, result, limit
  and JSON filters; it contains no chat messages or credential/config values.
  Direct CLI/setup writes are not covered yet.
- `digest`: read-only evidence — tool availability, failed tool calls per tool (from the run journals: calls, failures, failure share and the most common error of each tool; only the agent's own calls, not those inside `delegate` or `research`; a call the engine never ran (an interrupt, a tool exhausted for the turn) is left out and one too large for its record is `unknown`; `--json` lists every tool under `tool_calls.by_tool`), skill telemetry, memory promotion backlog/pressure, compaction rate, run outcomes, and prompt-cache hit/discount/cost-source evidence for the selected calendar-day window. Cache rates use raw provider-reported `cached / measured input`; no provider data is unknown, not a miss.

## Daemon

`alpi schedule fire-from <id> <connection>` names the one connection that may fire a job with input (`host` is this machine's console; no connection withdraws it), and `alpi schedule fire <id> --input TEXT` (or `--input-file`) hands the job that data. `alpi schedule tz <id> <zone>` sets the IANA zone a job follows (no zone: back to this machine's). Ad-hoc schedule fires (`alpi schedule fire <id>`, setup's Fire now and `schedule(action="fire")`)
are handed to the local daemon when its host socket is present. A successful request means
accepted, not completed: follow Activity or outputs for the result. A missing socket or failed
connection before sending a request runs locally and returns the outcome, even when an orphaned
socket remains. After a request was sent, check Activity before retrying a timeout/error;
the console never repeats it locally.

```bash
alpi daemon start|status|restart|stop
```

A lost or disclosed admin device: after revoking it, treat the daemon's host user as exposed — review each profile's MCP servers, schedules and skills, and rotate the keys, email passwords and Gmail tokens in `.env`.

A daemon that is running but answers nothing: send it `SIGUSR1` (`kill -USR1 "$(cat ~/.alpi/service.pid)"`, or `docker kill -s USR1 <container>`, which PID 1 forwards) and read every thread's stack in `~/.alpi/logs/stacks.log` before restarting it. `alpi workgroup launch|remove` check first that the daemon answers within 5 s and exit naming it unresponsive. Thread names in that dump: `alpi-turn_*` run chat, peer, run-now, pipeline prepare/gate and model-backed RPC work (at least 16), `alpi-auth_*` token checks, `alpi-probe_*` email probes, `alpi-sidecar_*` the chat-replay writers; every `alpi-turn` thread busy delays new turns but never heartbeats, sign-in or cancel.

One daemon supervises every profile on the machine. `restart` after `uv tool install --reinstall` (or when `doctor` flags a stale binary) to drop old in-memory code.

## Logs

Two scopes, do not conflate:

- **Daemon-wide (root):** `~/.alpi/logs/service.log` — ONE file per installation, never duplicated under a profile. `alpi logs --source service` always reads it regardless of `-p`.
- **Per profile:** `{home}/logs/` for the active profile (`~/.alpi/logs/` for default, `~/.alpi/profiles/<name>/logs/` otherwise). `alpi -p <name> logs ...` reads under that profile (`-p` belongs to the root `alpi` command, not to `logs`).

Rotated text caps at **1 MB** (`.log.1` = previous gen); `compaction.jsonl` does not rotate (read with `jq`).

| File | Scope | Content |
|---|---|---|
| `service.log` | root | daemon supervisor + per-profile services. `alpi logs --source service` always reads the root file regardless of `-p`. A connection to the host port that closes without sending a byte (a load balancer's health check) leaves no line; an error while serving a client does (`connection handler failed`). |
| `agent.log` | per profile | one line per engine turn on every surface (TUI, schedule, workgroup, inbound ALP, sub-agents). |
| `approval.log` | per profile | terminal approval decisions (audit trail with `agent.log`). |
| `admin-audit.jsonl` | root | administrative mutations, max ~20 MB across current + 3 rotations; query with `alpi audit-log`. |
| `compaction.jsonl` | per profile | compaction/truncation records; `trigger` is `auto`, `manual`, `prune` or `summary_failed` (the summary model returned nothing). |
| `runs.jsonl` | per profile | run ledger, kept about 14 days (the newest 1,000 lines stay whatever their age; about 10,000 at most): one line per long-running turn (agent/schedule/workgroup/terminal), including raw cache counts, a bounded request-shape diagnosis, and the cost trail (`usd`, `cost_source`, served `provider`, `generation_id`); surfaced by `alpi digest`. |
| `ledger.json` | per profile | daily budget gate (live counters, UTC reset) + 30-day per-day spend history (USD, input/output/cache tokens, provider-reported cache discount, and cost-source counts; ALL spend incl. non-token costs like image generation); served by `host.usage.daily`. Every writer process holds `logs/ledger.lock` across read-modify-write, so concurrent charges add up; an unwritable charge is dropped with a log warning, never raised into the turn. |
| `prefix_shapes.json` | per profile | best-effort hash-only request-shape history for up to 20 recent conversation affinities; stores no prompt text and is safe to delete. |

`llm.log`, `agent.log` and `approval.log` hold only their own profile's lines, also in a daemon that runs several profiles. Lines written before 0.19.44 by such a daemon may sit in the log of whichever profile logged first.

Cache interpretation: `provider` cost is the endpoint's own figure; `litellm` and `table` are cache-blind list-price arithmetic; `none` means unavailable. Reconcile billing against the provider dashboard. `cache_diag` reasons such as `first_contact`, model/tools changes, compaction, resume, reset, or rewrite-from-turn explain expected cold prefixes.

```bash
alpi logs --source agent -n 100              # active profile's agent.log
alpi -p mira logs --source agent             # mira's agent.log (note: -p before subcommand)
alpi logs --source service -f                # always reads ~/.alpi/logs/service.log
alpi audit-log --connection conn_customer -n 100
jq -r '[.ts, .session_id[0:8], .trigger, .tokens_before, .tokens_after] | @tsv' \
  ~/.alpi/logs/compaction.jsonl
```

## Memory promotion

Queue: `<home>/memories/promotion_queue.jsonl`.

```bash
alpi memory promote
alpi -p <profile> memory promote
alpi memory promote --discard-all
alpi memory promote --apply-all
```

Apply routes through `memory(action="add")`, so safety scan and dedup still apply.

## Upgrade

```bash
alpi update --check
uv tool upgrade alpi-agent
alpi daemon restart
alpi --version
alpi doctor
```

`alpi daemon restart` stops the daemon and, on Linux when its systemd unit is what runs it, restarts that unit (launchd respawns it by itself; a daemon started by hand is only stopped); when systemd could not it says so and exits with status 1 (check that status in a deploy script before going on), and `alpi setup` reports the same when it restarts the daemon after a change. A restart or update asked from an app ends the daemon with exit status 75 so systemd, launchd and Docker all bring it back; `systemctl --user status alpi-daemon` shows that exit as a failure followed by a restart, which is expected.

- Use the same installer family as the original install (`uv`, `pipx`, …).
- No silent migrations: if a CHANGELOG entry calls for file moves, apply them for **every profile**.

## Backup / restore

```bash
alpi backup
alpi backup --out ~/vault/alpi.alpi-backup
alpi restore ~/vault/alpi.alpi-backup
alpi restore ~/vault/alpi.alpi-backup --force
```

- One passphrase-encrypted archive of the whole `~/.alpi/` tree: all profiles, memories, sessions, skills, state, secrets, config, `.env`, ALP identity, peers, host state.
- Excluded recursively: `cache/`, `logs/`, `.trash/`, `*.sock`, `*.pid`.
- Stop daemon before restore; run `alpi doctor` and restart afterward.
- A normal restore from a trusted encrypted archive preserves existing device credentials; re-pairing is not required solely because the host moved.
- Lost client device: revoke that device from a trusted admin/local host, then add its replacement on the same connection.
- Exposed Alpi home, `connections.yaml`, snapshot, or backup: remove public reachability, rebuild on a trusted host, revoke every restored device before reopening WSS, re-pair clients (the store holds only token hashes, so the file alone is not a usable credential; revoke anyway), and rotate provider/email/skill secrets plus the ALP identity if its private key was included. Uncertain backup custody counts as exposure.
- Historical credential copies (`devices.yaml.migrated`, `devices.yaml.bak-*`, `connections.yaml.damaged-*`) may hold cleartext device tokens; the daemon never touches them. `alpi doctor` lists them; verify the live store, then delete them by hand. Until then the host is not free of cleartext tokens.

## Common failure modes

| Symptom | Check |
|---|---|
| Wrong model | Active profile and `config.yaml` `model`. |
| Tool sees wrong files | Configured workspace. |
| Email tool fails | per-account creds in `.env` (`EMAIL__<ID>__PASSWORD`) / `secrets/gmail_tokens/<id>.json`, account config (`alpi setup → Email`), logs. |
| Scheduled job missing | Daemon/scheduler running for the right profile. |
| Jobs and workgroup turns skipped for a while | Provider pause: `alpi daemon status` shows `provider paused until … (code)`; the error output "model provider paused" names the cause (credit, key, model). It lifts on the first successful call; chat still works. |
| A capability stopped answering (ALP peer, host plane, schedules, workgroups) | `alpi daemon status` lists every daemon task that is not running; `--json` gives each task's `state`, `failures` and `last_error`. A crashed task restarts by itself after 5 s, doubling up to 5 min; after 3 failures in a row the owner gets one error output "daemon task … keeps failing" and later an info output when it has run 5 min again. The traceback is in `service.log`. |
| Env var missing in script | Skill `requires_env`, profile `.env`, skill opened. |
| ALP peer fails | Peer identity, socket/TCP reachability, the profile's daily budget, logs. |

## Related topics

- Config keys and restart behavior: `config`
- Deployment shapes: `deployments`
- Security and credentials: `security`
