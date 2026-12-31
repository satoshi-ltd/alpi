# AGENTS.md

Rules for any AI agent (Claude Code, Cursor, Codex, Aider, …) working on
this repository. Hard constraints, not suggestions.

> Behavioural rules the maintainer applies to every project (commit
> hygiene, test discipline, comment style, no AI-attribution lines) live
> in his personal agent config. They apply here too. If your harness
> doesn't load that file, the short version is: **no commits / pushes /
> tags without explicit permission in the current turn; every functional
> change ships with a test; default to no comments — when needed, one-line
> and aimed at the next LLM, not at humans.**

## Project

- **Name:** Alpi. Package `alpi`, binary `alpi`, home directory `~/.alpi`.
  Source-available (BSL 1.1), solo-maintained.
- **Positioning:** a personal agent with its own design: its own harness,
  its own host plane and its own peer protocol (ALP). It is scoped tight for
  one owner and their fleet. The bar for every feature is "the smallest
  design that captures the value".

## Documents

Each document answers one question. Put information in the one that owns it
and nowhere else, and update it in the same change as the code.

| File | Question | Never contains |
| --- | --- | --- |
| `README.md` | What is alpi, and how do I install and run it? (humans) | Status, history, tasks |
| `QUICKSTART.md` | What do I do on day one to get a working alpi? (humans) | Status, history, tasks |
| `AGENTS.md` | Which rules apply when working here? | Status, tasks, contracts, history |
| `docs/ROADMAP.md` | What is left to do? The task pool; its header defines fields and lanes | Shipped work |
| `docs/ARCHITECTURE.md` | How does alpi work today? Layout, systems and the contracts clients and consumers rely on | Dates, statuses, test counts, investigation logs |
| `docs/*.md` (CONFIG, PROFILES, WORKGROUPS, …) | How does one area work, in depth? | Tasks, history |
| `CHANGELOG.md`, `desktop/CHANGELOG.md`, `mobile/CHANGELOG.md` | What did each version ship? | Implementation detail, test counts, review narrative, how a bug was found, customers or infrastructure |

- Start from `README.md`, `docs/ROADMAP.md` and the `docs/ARCHITECTURE.md`
  section the task touches.
- `docs/ARCHITECTURE.md` is present tense and edited in place: when behaviour
  changes, rewrite the section that owns it. History lives in git and the
  changelogs.
- Changelog entries: `## vX.Y.Z — YYYY-MM-DD — short title`, then at most three
  bullets of about 25 words, each saying what changes for someone using or
  running the product. Name a `host.*` verb, a config key or a file only when
  the reader has to act on it. Breaking changes come first and are never cut to
  fit. Client entries add a last bullet, `Needs alpi ≥ X.Y.Z`.
- Each `CHANGELOG.md` holds the current minor. A minor bump moves the previous
  one, unedited, to the top of the `CHANGELOG-archive.md` beside it.
- `alpi/knowledge/references/` is what the alpi agent itself reads to know
  alpi: hand-tuned AI-facing documentation, not a copy of `docs/`. Any change
  to `docs/`, a contract or a user-visible behaviour updates the matching
  reference in the same change, written for an agent (`scripts/sync_knowledge.py`
  only validates the file set).
- `design/` is the design kit, not a document (rules below). `reports/` holds
  the creator's internal decision reports in Spanish; it is excluded from git,
  never committed and never a task list.

## Workflow

Use one serial queue across coding agents. The creator's `next-task` and
`adversarial-reviewer` in `~/.claude/` use this workflow. Agents without those
files follow the same steps here, using an independent read-only subagent for
review. The roadmap is the only task store.

Project wiring for those tools:

- **Task pool:** `docs/ROADMAP.md`. Only `owner: agent` tasks in Queue are
  worked on; only the creator approves a task into Queue.
- **Products:** a task names the products it releases (`alpi`, `desktop`,
  `mobile`; `common/` releases both clients, `speech/` all three, `design/` none). A task
  ships as one commit whatever it releases; each product in it gets its own
  bump and changelog entry, and `design/` and `common/` ride in the same commit.
- **Version:** `python3 scripts/bump.py <alpi|desktop|mobile> [patch|minor|major]`
  (patch by default) updates every version location, including the lock files
  and the mobile build counters; then write the changelog entry. Every commit
  to `main` that changes a product bumps it; docs-only, design-only and
  build-tooling commits that leave the shipped artefact unchanged do not.
  `python3 scripts/check_release.py` proves manifests, locks and changelog
  headings agree.
- **Validation:** `python3 scripts/validate.py` runs the release check, then
  every suite the working tree touches against `HEAD` (`--base REF` for another
  base, `--all` for everything, `--dry-run` for the plan), stopping at the first
  failure. Report it separately from the GitHub pipeline results.
- **CI:** `gh run list --commit <sha>`: `publish` (alpi: PyPI, then
  `publish-docker` and `publish-site`), `clients` (both JS suites on every push
  that touches a client), `publish-desktop` (the desktop release). Mobile has
  no pipeline; EAS builds are the creator's. A red pipeline on `main` is the
  next task.

Rules of the loop:

- Invoking `/next-task` or `/loop /next-task` is the creator's explicit request
  to commit and push each finished task once review and validation pass.
  Outside the loop, commit only when asked in the current turn. When the
  creator says not to commit, prepare and validate, leave the change staged
  and report.
- Adversarial review before every commit; a second pass on the deltas when the
  fixes were substantive.
- Interruptions: triage before continuing and say where each item went. A bug
  the creator reports goes to the top of Queue; a requested feature goes to
  Queue; ideas, including your own, go to Proposed; questions get answered.
- Anything needing an EAS build, a physical device, the fleet, credentials or
  a product choice becomes a `Needs creator` task.
- Stop and report when Queue is empty or everything is blocked on the creator.

### One iteration

1. Check the branch, working tree, upstream and latest main CI. For a pending
   task commit, resume at its SHA and check current authorization before any
   push. If interrupted before commit, compare the staged and working roadmap
   with HEAD and the approved scope. Recover any task removed for the pending
   release into In progress before selecting work. Never mix unrelated changes.
   Resume the task in In progress or move the first approved, unblocked agent
   task there from Queue, preserving its ID.
2. Reproduce the problem, add the failing test, implement the smallest fix and
   update the owning docs, knowledge and any affected design boards. Run the
   focused tests. Bump each affected product and write its changelog as above.
   On resume, check the diff first so each product gets just one bump.
3. Give a separate reviewer the task, acceptance criteria, change summary and
   the checklist below. Have it inspect the actual diff and new files, trace
   the failure paths and return ranked findings with evidence and locations.
   The reviewer never edits, commits, pushes or touches live state.
4. Fix confirmed defects with regression tests and resolve uncertain findings
   with evidence. Send substantive fixes back for another pass. Remove only the
   completed entry from the release diff, then validate the exact candidate.
   If review or validation is blocked, retain the task in In progress. Recheck
   any subsequent changes before committing.
5. Under the authorization rules above, inspect the staged diff and make one
   commit for this task. Run its relevant integration tests on that commit.
   Push only on success. Watch direct runs by commit SHA. Match downstream
   runs to their parent release and check the revision actually built, since
   a `workflow_run` can show a newer main SHA. A missing result is unverified.
   On interruption, avoid a second bump, duplicate commit or blind push.
6. Report the task ID, product versions, review findings, local results, commit,
   push and CI separately. In a loop, take the next task only after the current
   result is known. A failed main workflow takes precedence over the next item.

### Review checklist

On top of the reviewer's generic checklist, and against every rule in the
"Contracts clients and consumers rely on" section of `docs/ARCHITECTURE.md`
(clients talk to the daemon over `host.*` only, never `~/.alpi` from Rust or a
spawned `alpi`; `notify` for the owner vs `email` for third parties;
clients surface every `agent.message`; `schedule.*` fields instead of parsing
`message`; `host.network.*`, `host.activity.list` and session ownership):

- **Ownership:** every `host.*` verb that lists, reads or acts on sessions,
  prompts, runs or schedules filters by connection, device (`session_scope`)
  and profile scope, and the local socket's owner semantics hold. Members
  never see another connection's data.
- **Console parity:** a new host verb with app UI ships its CLI or TUI
  equivalent.
- **Older daemons:** clients hide a feature when a verb answers
  `-32601 method-not-found` (or `forbidden` for a scoped device) and ignore
  unknown frame kinds; a new stream field is optional on the client.
- **Event consumers:** anything that builds a reply from `AgentEvent`s filters
  on `final=True`; a new event kind is ignored by the scheduler, gateways, ALP
  and `--once` unless they need it.
- **Redaction and caps:** anything persisted (sessions, run journals, replay
  sidecars, outputs) is redacted and capped; no secret reaches a log.
- **Desktop:** Tauri commands that touch the daemon run off the main thread
  (`off_main()` / `spawn_blocking`); the Rust bridge forwards new fields.
- **Mobile:** nothing needs a device to prove it; native config (app.json,
  config plugins) survives `expo prebuild`; touch targets, reduce motion and
  large text sizes hold.
- **Design:** every board the change affects is regenerated and matches what
  ships, in light and dark.
- **Knowledge:** every `docs/` or behaviour change has its matching
  `alpi/knowledge/references/` update, so the agent does not answer from stale
  knowledge.

## Code style

- **All source text in English.** No Spanish anywhere in `alpi/` — code,
  docstrings, prompts, tool descriptions, CLI help, error messages,
  commit messages. Only runtime user-facing output (which follows the
  user's language) is exempt. Examples in tool descriptions bias the
  LLM's reply language; English keeps it neutral.
- **Plain JavaScript only — no TypeScript.** Frontend is always `.js` /
  `.jsx`. Do not propose adding TS "later" or scaffold projects with TS
  templates.
- **Minimize dependencies.** Every runtime or build dep needs explicit
  justification. Defaults: CSS Modules over Tailwind, hand-rolled over UI
  kits, vanilla over opinionated state libraries. Solo-maintained — every
  dep is maintenance tax forever.
- **No AI-maker attribution in the repo.** No "powered by Claude",
  "Co-Authored-By: Claude", or analogous Anthropic / OpenAI / Google /
  Mistral credits in commit messages, PR descriptions, code comments,
  marketing copy, README, or user-visible UI. Functional API identifiers
  (model strings like `anthropic/claude-sonnet-5`, env var names like
  `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY`, provider
  class names, LiteLLM routing prefixes) are exempt — they're protocol
  contracts, not branding. The line: if removing the mention would break
  auth, routing, or interop, it stays; if it's brag/credit/decorative,
  it goes.

- **`design/` is the visual reference, generated.** `python3 design/build.py`
  rewrites `design/*.html` and the canvas artboards under `design/canvas/` from
  the repo's tokens, components and screens; never edit the HTML by hand. **Any
  change to what desktop or mobile shows or how it behaves regenerates `design/`
  in the same change**: a UI change is not done while `design/` still shows the old
  look. `tests/test_design_kit.py` and `design/drift.py` fail until you do. The
  design-kit contract, board format and lifecycle live in `design/AGENTS.md`.
  - **Views in sync.** The views (System and every interface tab) show what ships; Proposals shows what is proposed.
    Shipping a proposal is one change: the code, the views regenerated so they show the new design, the board deleted,
    its `ui` line deleted, and the changelog and the spec updated. A board left standing after its change shipped, or
    a view that still draws the old look, fails the adversarial review before the commit.

- **App icons are generated.** `python3 scripts/gen_icons.py` rewrites every icon under `desktop/src-tauri/icons/` and
  `mobile/assets/` (and the site's `alpi-black.svg` / `alpi-white.svg`, `favicon.ico` and `apple-touch-icon.png`) from Twin in `common/agentMarks.mjs`, one flat ink;
  never edit those PNGs, ICNS, ICO or SVGs by hand, and `tests/test_icons.py` fails when they drift. `common/agentMarks.mjs`
  and `common/workgroupMark.mjs` are generated too, by `python3 design/build.py`.
- **Console parity is mandatory.** The console (`alpi setup`, the TUI,
  the CLI) is the core product; desktop/mobile are siblings, not the
  primary surface. Any new host verb that gets UI in the apps ships its
  console equivalent (slash command, CLI command, or setup section) in
  the same change — features must never be reachable only through the
  apps.

## Releases & versioning

Three products ship from this repo, each with its own version and cadence.
`scripts/bump.py` owns every version location; never edit them by hand.

| Product | Tag | Version lives in | Ships through |
| --- | --- | --- | --- |
| alpi | `vX.Y.Z` | `pyproject.toml`, `alpi/__init__.py` | [publish.yml](.github/workflows/publish.yml): PyPI and GitHub release |
| desktop | `desktop-vX.Y.Z` | `desktop/package.json`, `tauri.conf.json`, `Cargo.toml` and `Cargo.lock` in `desktop/src-tauri/` | [publish-desktop.yml](.github/workflows/publish-desktop.yml): GitHub release only |
| mobile | `mobile-vX.Y.Z` | `mobile/package.json`, `mobile/package-lock.json` (twice), `mobile/app.json` | EAS, by the creator |

- **Desktop:** the release aborts if its versions disagree. The updater reads
  `releases/download/desktop-latest/latest.json`; the workflow re-points the
  rolling `desktop-latest` tag on every release so that URL stays stable.
- **Mobile:** both build counters must advance, `ios.buildNumber` and
  `android.versionCode`, or the store rejects the upload. A dependency change
  regenerates the lock with `npm install`, and `npm ci --dry-run` must pass.
- **Clients need a daemon recent enough** to serve every `host.*` verb the UI
  calls; the changelog entry pins that alpi version.

**Shared client source.** `common/` is a source directory, not a package: no
`package.json` and no version, so a change there releases both clients. Both
import it by relative path; Metro reaches it through the explicit `watchFolders`
in `mobile/metro.config.js`, Vite needs nothing. Nothing above it declares a
module type, so **logic is `.mjs`** (bare Node reparses `.js` there only by
accident) and **shared components are `.jsx`** (JSX cannot live in `.mjs`).

**Speech engine.** `speech/` is one Rust crate used by all three products, so a change there releases all three. After any
change run `python3 scripts/build_speech.py` (macOS with Xcode, the Android NDK, cargo-zigbuild and zig) and commit the
binaries with it; `tests/core/test_speech.py` fails otherwise. `speech/vendor/` is third-party code: never edit it. The model files in
`alpi/speech/models/` and `mobile/modules/alpi-speech/ios/models/` stay byte-identical. Speech never downloads anything.

**Client tests.** A change to `common/`, `desktop/` or `mobile/` runs both JS
suites, locally via the hook and in `clients.yml` on every PR and push to main.
That workflow owns client testing: `publish.yml` filters on `alpi/**` and
`publish-desktop.yml` builds with no test gate.

**Token parity.** Neither client reads the other's source.
`desktop/src/styles/tokens.css` stays a separate file, because React Native
cannot import CSS custom properties, so each side has a parity test against
`common/tokens.mjs`. The four palette values that deliberately differ are
declared in the mobile test independently of the override table that implements
them, so the table cannot vouch for itself.

## Testing

`python3 scripts/validate.py` is the one command before claiming done. The
suites it composes:

```bash
pytest -q                # fast suite (unit + filesystem)
pytest --integration -q  # adds tests that open sockets / use sandbox-exec
pytest --llm             # adds tests that make real LLM calls
```

`uv run python -m tests.eval --model <id> --baseline HEAD` is the harness battery
([tests/eval/README.md](tests/eval/README.md)): it runs a task set against real models in temporary homes and prints
success, steps and cost per model for the working tree and for the baseline. It costs money and never runs in CI.

CI (`.github/workflows/pull-request.yml`) runs `unit` and `integration` jobs
on every PR and on manual dispatch — not on push. The push-to-main gate is
`publish.yml`, and it only fires for `alpi/**`, `tests/**`, `pyproject.toml`,
`uv.lock` and `CHANGELOG.md`. Backstop only, not a substitute for running the
suite locally before declaring done.

`prune-actions.yml` runs weekly and on manual dispatch (`dry_run` only lists):
`scripts/prune_actions.py --apply` deletes the runs beyond the newest 10 per
workflow that are also older than 7 days, and the artifacts older than 7 days.
Without `--apply` the script only lists. CI caches are left to GitHub's eviction.

A repo-versioned `pre-commit` hook (`.githooks/pre-commit`) runs only
the suites touched by the staged diff — alpi (pytest), desktop
(`pnpm test` + `cargo test`), mobile (`npm test`). Enable once per
clone:

```bash
git config core.hooksPath .githooks
```

Override with `git commit --no-verify` only when you know what you're
doing (half-merge in progress, etc.).

## Live environment boundaries

- The creator's deployed daemons are theirs: never deploy, update, restart or
  edit their state unless asked in the turn; read-only RPCs are fine. Their
  config repositories take manual commits only, and a mounted copy of a remote
  daemon's data is stale and read-only, never evidence of live state.
- `~/.alpi` on this machine is the creator's live daemon. Tests use isolated
  temporary homes and never point at a real daemon. A hand-run script sets both
  `HOME` and `ALPI_HOME` to a temporary directory: `ALPI_HOME` alone still lets
  code that resolves `~` reach the live home.
- EAS builds, installs and device checks are the creator's. A running
  `pnpm tauri dev` is the creator's too; never restart it.
- Keep implemented, released and verified apart in reports: a green suite is
  not a device check and a pushed commit is not a deployed daemon.
