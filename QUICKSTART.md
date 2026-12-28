# Quickstart

About 10 minutes to a working alpi: a model, a workspace, a first
conversation and a green `alpi doctor`. Email, profiles and links to other
alpis are optional and come after.

<!-- alpi-demo -->

## 1. Install

```bash
uv tool install alpi-agent
alpi --version
```

The package is `alpi-agent`; the command is `alpi`. It needs Python
3.11–3.13. The browser tool downloads Chromium (~340 MB) the first time it
runs. Other ways to install and update: [INSTALL.md](docs/INSTALL.md).

## 2. Pick a model

A new profile has no default model. Open the setup wizard:

```bash
alpi setup
```

Pick **Model / Provider**, choose a provider, paste its API key and pick a
model. If you want one sensible choice, take **Claude Sonnet 5.5**
(`anthropic/claude-sonnet-5-5` with an Anthropic key,
`openrouter/anthropic/claude-sonnet-5.5` through OpenRouter). To stay fully
local, install [Ollama](https://ollama.com/) first and pick **Ollama**. More
options in [docs/MODELS.md](docs/MODELS.md).

## 3. Pin a workspace

In the same wizard, pick **Workspace** and point it at the directory you want
alpi to work in, usually your project. Without one, alpi uses the directory
you launch it from and warns you.

The workspace is where relative paths start, not a security wall. To confine a
profile, turn on the sandbox: [docs/SECURITY.md](docs/SECURITY.md).

## 4. Send your first message

```bash
alpi
```

Type `hello` and press Enter. Useful commands inside the TUI:

- `/help` — every slash command.
- `/memory` — what alpi remembers about you.
- `/skills` — installed skills.
- `/status` — turns, tokens and cost of this session.
- `/new` — start a fresh session.

You can also ask alpi about itself, such as *"how do I configure the TUI
theme?"*. It answers from its packaged docs.

Leave with `/exit` or press Ctrl+C twice within two seconds while idle. A single Ctrl+C stops the current turn.

## 5. Resume where you left off

```bash
alpi -c
```

To resume the last session every time, set `tui.auto_resume: true` in
`~/.alpi/config.yaml`.

## 6. Let your agent work over email (optional)

In `alpi setup`, pick **Emails** and add an IMAP account or connect Gmail.
Then ask alpi to triage your inbox or draft a reply.

Email is a tool the agent uses when you or a scheduled job ask for it. Nobody
can talk to alpi by email, and nothing is answered automatically. You reach
alpi from the terminal and from the desktop and mobile apps.

## 7. Add a second profile (optional)

A profile is fully separate: its own keys, memory, skills, email accounts and
sessions. To keep work apart from personal:

```bash
alpi profile create work
alpi -p work setup
```

See [docs/PROFILES.md](docs/PROFILES.md).

## 8. Link to other alpis (optional)

Profiles, on one machine or several, can talk over the
[Alpi Link Protocol](docs/ALP.md). Check that the daemon is running, get your
public key and exchange it with the other side:

```bash
alpi daemon status
alpi peers key
alpi peers add <id> <pubkey>
```

You can also do it from `alpi setup`, under **Peers**. See
[docs/DEPLOYMENTS.md](docs/DEPLOYMENTS.md) for typical setups.

## 9. Check everything is healthy

```bash
alpi doctor
```

It checks the model, email accounts, MCP servers, the daemon and your peers.
All green means you are done.

## Next steps

- [docs/SKILLS.md](docs/SKILLS.md) — teach alpi reusable recipes.
- [docs/OPERATIONS.md](docs/OPERATIONS.md) — logs, upgrades and backups.
- [docs/SECURITY.md](docs/SECURITY.md) — approvals, sandbox and guardrails.
- [docs/DEPLOYMENTS.md](docs/DEPLOYMENTS.md) — from one laptop to a company.
