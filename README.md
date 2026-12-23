# alpi

<p align="center"><img src="https://raw.githubusercontent.com/satoshi-ltd/alpi/main/site/assets/alpi-brand.svg" alt="alpi: your private agent network" width="720"></p>

**Your private agent network.**

alpi starts as the agent in your terminal, then grows with you:
profiles for work, cron, home servers, research, and workgroups with other
alpis. Each profile owns its memory, keys, model, skills, approvals,
and trust boundary. ALP links them across machines without
a registry, central account, or mandatory cloud.

Bring any model. Keep every key. Run one alpi, or a network that stays
yours.

## Why alpi exists

Useful agents become infrastructure: they hold memory, touch files, run
commands, wake up on schedules and coordinate work across machines. alpi
treats the **profile** as the unit of that infrastructure, not the chat.

- **Local-first.** Memory, sessions, skills, keys, logs and peer lists are
  files on your machine, under `~/.alpi/`.
- **Your models.** You pick the provider, model and key, or an Ollama server,
  per profile. There is no default model.
- **Security in the product.** Dangerous commands are blocked with no
  override, risky ones ask first, and web and email content is treated as
  hostile data.
- **Private coordination.** Peers are pinned by key and get only the
  capabilities you grant. No discovery service, shared account or broker.
- **Official provider access only.** alpi does not reverse-engineer
  subscription clients. A profile can run on your ChatGPT plan through
  OpenAI's own sign-in; everywhere else you use your API keys.

## What ships today

- **Terminal, desktop and mobile.** A TUI with streaming replies, slash
  commands and session resume, plus desktop and mobile apps that pair with
  your own daemon. The mobile app is on the
  [App Store](https://apps.apple.com/us/app/alpi-agent/id6771675807) and
  [Google Play](https://play.google.com/store/apps/details?id=com.satoshilimited.alpi).
- **Files and knowledge.** Attach images, PDFs and source files, or ask alpi
  to learn a document and keep it as Markdown in your workspace. Semantic
  recall over past sessions is opt-in.
- **Memory and skills.** Memory is plain Markdown the agent updates as you
  talk. Skills are reusable recipes, scanned before they are saved.
- **Models.** Any provider through LiteLLM, local models through Ollama, fast
  and deep tiers per profile, and a daily USD cap checked on every turn.
- **Sub-agents.** Read-only `research` and write-capable `delegate`.
- **Automation.** Cron and one-shot schedules, email the agent reads and sends
  on demand (IMAP or Gmail), and local MCP servers.
- **Links between agents.** Profiles talk on one machine or across several,
  and team up in [workgroups](docs/WORKGROUPS.md).
- **Operations.** One daemon per machine, health checks, a security audit,
  merged logs, encrypted backups and a Docker image (`satoshiltd/alpi`).

## Quickstart

```bash
uv tool install alpi-agent
alpi setup
alpi
alpi doctor
```

On macOS and Linux, Desktop can also install and start alpi from its welcome
screen: choose **Install and start alpi**, then configure a model in Settings.
It downloads uv and Python when needed; curl and internet access are required.

During setup, pick a model, paste its key and pin a workspace. For local-only
inference, install Ollama first and choose it under **Model / Provider**.

The browser tool downloads the Chromium headless shell (~340 MB) on
first use, cached under your platform's Playwright directory. No manual step.

Common commands:

```bash
alpi                         # interactive TUI
alpi -c                      # resume the last session
alpi -p work                 # use a named profile
alpi chat --once "status?"   # one turn, printed to stdout

alpi setup                   # model, email, MCPs, sandbox, daemon
alpi doctor                  # live health checks
alpi update                  # upgrade alpi
alpi logs                    # merged profile logs

alpi profile create work     # also: list, show, remove
alpi daemon status           # also: start, stop, restart, install
alpi schedule list           # also: fire, waiting, answer
alpi peers list              # also: key, add, ping, remove
alpi workgroup list          # also: create, join, launch, show
```

`alpi <command> --help` lists the rest.

For the first-day walkthrough, see [QUICKSTART.md](QUICKSTART.md).

## Core concepts

- **Profile.** One directory with its own identity, model, memory, skills,
  schedules and peers. The default lives at `~/.alpi/`, named ones under
  `~/.alpi/profiles/<name>/`.
- **Memory.** Three files: `USER.md` for facts about you, `MEMORY.md` for
  lasting facts about the environment, and `AGENT.md` for how alpi responds.
- **Skill.** A recipe with instructions and, if needed, scripts, references,
  assets and secrets. Every change is validated and scanned.
- **Workspace.** The default root for relative paths, not a security wall. To
  confine a profile, turn on the OS sandbox.
- **ALP.** The Alpi Link Protocol between agents: signed identities, Unix
  sockets on one machine, encrypted Noise_XK links across machines, and
  workgroups on top.
- **Host plane.** How the desktop and mobile apps talk to your daemon. It is
  separate from ALP: each device has its own credential, which you can revoke.

## Security posture

alpi assumes the model is powerful, fallible and sitting next to your
credentials. The guardrails are local and layered:

- commands are classified as safe, caution or dangerous: caution needs your
  approval or an allowlist, dangerous is always blocked;
- credential files and other sensitive paths are denied to file tools and
  shell commands;
- web tools are protected against SSRF, and fetched web and email content is
  checked for prompt injection;
- skills and MCP servers are checked for known malware before install;
- an OS sandbox is available per profile on macOS and Linux;
- `approval.log` and `agent.log` keep a record.

See [docs/SECURITY.md](docs/SECURITY.md) for the full model.

## Documentation

- [QUICKSTART.md](QUICKSTART.md) — your first day with alpi.
- [docs/INSTALL.md](docs/INSTALL.md) — install, update, uninstall, platforms.
- [docs/PROFILES.md](docs/PROFILES.md) — what a profile isolates.
- [docs/SKILLS.md](docs/SKILLS.md) — write and manage skills.
- [docs/MODELS.md](docs/MODELS.md) — which model to pick.
- [docs/CONFIG.md](docs/CONFIG.md) — every config key.
- [docs/ALP.md](docs/ALP.md) — the protocol between agents.
- [docs/WORKGROUPS.md](docs/WORKGROUPS.md) — teams of agents in practice.
- [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) — use alpi from your own code.
- [docs/DEPLOYMENTS.md](docs/DEPLOYMENTS.md) — from one laptop to a company.
- [docs/OPERATIONS.md](docs/OPERATIONS.md) — logs, upgrades, backup, recovery.
- [docs/SECURITY.md](docs/SECURITY.md) — threat model and guardrails.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — how alpi is built.
- [docs/ROADMAP.md](docs/ROADMAP.md) — open work and rejected ideas.
- [CHANGELOG.md](CHANGELOG.md) — what each version changes.

## Tests

```bash
uv run --with pytest pytest -q
uv run --with pytest pytest --integration -q
uv run --with pytest pytest --llm
```

## License

alpi is source-available from day one. The agent core is published by
[Satoshi Ltd.](https://www.satoshi-ltd.com/) under the
[Business Source Licence 1.1](LICENSE), with a scheduled conversion to
Apache 2.0 on 2030-04-23, or four years after each version's first
public release, whichever comes first.

Individuals are free. A natural person running alpi on machines they
control may use it in production for any personal, research, or
non-commercial purpose. Legal entities are free for evaluation,
internal development, and experimentation; production deployment by a
company, or offering alpi as a hosted, embedded, or managed service,
needs a Satoshi Ltd. commercial licence.

Commercial enquiries: **info@satoshi-ltd.com**.
