# Skills answer pack

## Answer directly

- Skills are user-owned directories under `~/.alpi/skills/<category>/<name>/`. No bundled namespace.
- Use the `skill` tool for skill file changes; generic file tools bypass validation.
- Static env vars go in profile `.env`; runtime credentials go in `<skill>/secrets/`.
- Skill `scripts/run.py` runs with `cwd` = the skill dir: use `$ALPI_WORKSPACE` for workspace/project files and `$ALPI_SKILL_DIR` for bundled files — a bare relative path roots at the skill dir, not the workspace. It gets no stdin, like a script job and a pipeline gate: a prompt reads end-of-file at once. With `tools.terminal.sandbox` on, the script runs inside the terminal's sandbox: no writes to `schedule/`, `config.yaml` or `.env`, network only if the sandbox allows it, and on macOS with the default `~/.alpi` home no reads of any `secrets/` but the skill's own (reached under `skills/` with no link on the way).
- `ALPI_VARIABLES` (JSON object, `{}` when none) holds the variables the app sent with the message: read it with `json.loads(os.environ["ALPI_VARIABLES"])`. The model cannot see or set it and `.env` cannot replace it. A skill that limits access by it must treat a missing name as the least access, accept a value or a list, and never take the level from its arguments. Test with `alpi chat --once "…" --var level=client`.
- `alpi_knowledge` is not a skill; it is a native tool for alpi docs.

## Shape

`SKILL.md` required. Optional flat subdirs: `scripts/`, `references/`, `assets/`, `secrets/`, `state/`. No other structure, no nesting, no hidden files. All skills user-owned.

## Frontmatter

The header is YAML. Only `name` and `description` are required; `category` may be left out of the header (the skill is listed under its folder, and `create` still needs it to pick that folder). A skill written for the open `SKILL.md` format loads unchanged: unknown keys (`license`, `metadata`, `allowed-tools`) are ignored and nested keys are never read as alpi fields. Only a line starting in the first column sets a field. Lists may be inline (`[a, b]`) or one item per line. `set_meta` refuses a header whose values span several lines; change such a file with `read_file` and `edit_file`.

```yaml
---
name: whoop-integration
description: Fetch daily health metrics from the Whoop API via OAuth
category: personal
version: 0.1.0
origin: agent
requires_env: [WHOOP_CLIENT_ID, WHOOP_CLIENT_SECRET]
requires_bins: [ffmpeg]
requires_config: [home_assistant.url]
platforms: [macos, linux]
tools: [terminal]
keywords: [whoop, workout]
pinned: false
created_at: 2026-04-20
---
```

- `description`: headline for semantic discovery.
- `keywords`: whole-token boost; avoid generic words.
- `origin`: `agent` or `user`; user-origin mutations need `confirm_user_skill=true`.
- `tools`: metadata only, not enforced at runtime; used for documentation / curator / inventory.
- `pinned`: `true` blocks `skill(delete)` and `alpi curator apply` archive (unpin via `set_meta` to remove).
- Turning a skill off is not frontmatter: the owner lists it in `skills.disabled` in `config.yaml` (`alpi skills set <name> off`, or an app). An off skill leaves the index, your `skill(action="list")` shows it as `[off: turned off by the owner …]`, and running it (also as a script job) is refused; do not turn it back on or work around it.
- `requires_env`, `requires_bins`, `platforms`: always checked; hide inactive skills from prompt/hints and reject execution.
- `requires_config`: opt-in gate — checked only when the caller passes the raw profile config; `skills_index_block` and `skill(run|test|invoke)` do so, programmatic callers that omit `cfg_raw` skip it.

## Script conventions

- Resolve `secrets/` and `state/` from the script itself, never from `$HOME` or an absolute `~/.alpi/...` path, so the skill finds its data from any profile: `here = Path(__file__).parent.parent; here / "secrets" / "token"; here / "state" / "history.jsonl"`.
- Prefer the Python stdlib (`urllib.request`, `http.server`, `json`, `threading`, `socketserver`). A third-party library needs a `## Setup` section in `SKILL.md` with the install command.
- `state/` conventions (not enforced): `.jsonl` for append-only logs, `.json` for snapshots, `.db` for SQLite; describe what lives there under a `## State` section so the agent sees it without reading the scripts.
- Filenames match `[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}`; every subdirectory is flat.
- `scripts/run.py` only for deterministic local code. A skill that depends on agent tools or MCP methods (`memory`, `schedule`, `email`, `bitbucket__…`) stays prose-only: `skill_run(name, args)` (the same as `skill(action="run")`, which still runs) returns its `SKILL.md` and the agent calls the real tools. Tools and MCP methods are not importable Python APIs.
- A run whose script rejects its arguments (exit status 2) returns the skill's own `SKILL.md` body after the error: read it and send the documented call, do not guess again.
- A scripted skill with `output_schema:` in its frontmatter treats that schema as the contract for stdout; `skill(action="test")` checks it and `invoke` requires it.
- `run`, `test` and `invoke` take only `name` and `args`. A call to a scripted skill that carries another action's keys (`subdir`, `tools`, …) and no `args`, when its SKILL.md documents a call with `args` and none without, runs nothing and answers with that documented call: resend exactly that shape.

## Secrets and state

| Store | Purpose |
|---|---|
| Profile `.env` | Static env vars named in `requires_env`. |
| `<skill>/secrets/` | OAuth tokens, cookies, sessions, credentials. |
| `<skill>/state/` | Non-secret cache, JSONL, SQLite, sync cursors. |

Never put secret values in `SKILL.md`, scripts, references, assets, or the skill root. `secrets/` mode `0700`; credential files `0600`. You cannot read `secrets/` back: `skill` refuses `view`, `patch`, `edit` and `set_meta` on a file there (or a skill file linked to it or to another protected file) and will not show or run a `SKILL.md` or `scripts/run.py` linked that way; `read_file` refuses the path and `terminal` treats a command naming it as dangerous, an archived skill's `secrets/` included; to change a secret, write it whole with `add_file`. To check a credential, run the skill's script that uses it, and never make a script print a secret: its output reaches you and the session.

## Generated files (where a skill writes its artifacts)

| Destination | Use for | Lifecycle |
|---|---|---|
| tmp dir | Pipeline intermediates never delivered or re-referenced | The skill deletes them itself; nothing purges tmp automatically |
| `<home>/out/` | Chat-delivered artifacts (generated images, documents) — print `{"out": "<abs path>"}` so the file attaches to the reply | Downloadable for ~30 days (`GENERATED_KEEP_DAYS`), then offered by cleanup; excluded from backups and from newly bootstrapped Alpi `.gitignore` files (existing/custom profiles should ignore `out/` themselves) |
| workspace path | Project deliverables that belong to ongoing work | The workspace's own lifecycle (git/sync/backup) |

Never deliver from shared tmp: sessions retain absolute paths, but tmp has no retention guarantee and the producing skill owns cleanup — `out/` is the delivery surface with retention. A document printed from tmp or from elsewhere in the home is not attached at all (images still are).

## Tool actions

- Inspect: `list`, `view(name, [file])`, `validate(name)`.
- Mutate: `create`, `edit`, `patch`, `set_meta`, `add_file`, `remove_file`, `delete`, `reset_state`.
- Execute: `run`, `test`, `invoke`.
- A profile whose `tools.deny` has `write_file` or `terminal`, or that sets `tools.write_paths` or `tools.read_paths`, gets no mutation: it runs the skills its operator installed and never authors one to get around the limit.
- Member devices get `list`/`view`/`validate`/`run`/`invoke`: they can call existing skills (scripts run outside the member's fence with the profile's environment) but never `test` or any mutation, nested calls included. ALP peers without `tools.allow` get only `list`/`view`/`validate`; prose skills work through `view`.

Notes:

- User-origin skills need `confirm_user_skill=true` for mutation.
- `delete` archives to `skills/.archive/...`; pinned skills refuse delete until unpinned.
- Bulk cleanup is CLI-only: `alpi curator review` flags stale/cold skills, `alpi curator apply` archives non-pinned ones after preview + confirm (idempotent; pinned untouched).
- `reset_state` wipes only `<skill>/state/`.
- `view(file=...)` returns `absolute_path`; use it to run scripts.
- Every action but `list` takes the skill's `name`. A call on an existing skill without it fails with the names it can take, the ones the skills index shows: the profile's only skill, or its skills with the most recent first. For `run`, `view`, `validate`, `test` and `invoke`, resend the same call with `name` added, never unchanged; a mutation is only shown the names, so pick the skill deliberately.

## Validation and eligibility

- Invalid skills are hidden from the prompt.
- Inactive skills show `[inactive: missing …]` in `list` and reject `run`/`test`/`invoke`.
- `validate` checks frontmatter plus runtime mistakes (Python syntax/import issues, common OAuth/port problems).

## Per-skill DB

Use the `db` tool for structured SQLite state (path `<skill>/state/db.sqlite`). An ALP peer turn without `tools.allow` does not get it (it is withheld and refused), so a skill that must work for them keeps its state in scripts that open the database themselves:

```python
db(action="exec", skill="whoop-tracker",
   sql="CREATE TABLE IF NOT EXISTS workouts (id INTEGER PRIMARY KEY, date TEXT)")
db(action="query", skill="whoop-tracker",
   sql="SELECT * FROM workouts ORDER BY date DESC LIMIT 7")
```

`exec` without `params` runs several `;`-separated statements in one transaction (all or none; the error names the failing statement); with `params` it takes exactly one. A script with its own `BEGIN`/`COMMIT`/`ROLLBACK`/`SAVEPOINT`/`RELEASE` is refused by the SQLite authorizer, not by matching text. `RETURNING` rows (or a `SELECT` sent as `exec`) come back under `returned:`, drained in batches and capped at 10 000 shown. Attaching or writing another database file (`ATTACH '<file>'`, `VACUUM INTO '<file>'`) is refused on every action, including targets computed at run time or bound as a parameter (the authorizer allows only the anonymous `""` target), so a skill reaches only its own database; plain `VACUUM` (whose scratch database is anonymous) still works.

Size quota per skill database: `tools.db.max_mb` in the profile's `config.yaml` (default 100 MiB, `0` = none, read on every call). SQLite enforces it (`PRAGMA max_page_count`), so a write that would grow the file past it (or a temporary table past the same size) fails whole while reads, `DELETE` and `VACUUM` still work; assigning `PRAGMA max_page_count` / `page_size` through the tool is refused. A write larger than the room left: split it. At the quota: delete rows the skill no longer needs (freed pages are reused), `VACUUM` to shrink, or ask the owner to raise the setting. A skill's own scripts open the file directly and are not limited by it.

## Anti-patterns

- Generic keywords (`run`, `fetch`, `do`, `data`).
- Secret values in skill files.
- Nested subdirs under `scripts/`, `references/`, `assets/`.
- Third-party deps without a setup note.
- Duplicate skills instead of patching an existing one.

## Related topics

- Secrets and sandboxing: `security`
- Profile isolation: `profiles`
- Model choice for skill routing: `models`
- Architecture paths: `architecture`
