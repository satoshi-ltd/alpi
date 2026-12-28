# Install answer pack

## Answer directly

- Desktop on macOS/Linux: choose **Install and start alpi** in the welcome. Desktop installs uv and Python 3.12 when needed, installs alpi-agent and starts the daemon; pick a model in Settings. Requires curl and internet access, no terminal setup. Existing installs are reused; this does not register a login service.
- Default install: `uv tool install alpi-agent`.
- First run: `alpi setup` (auto-installs + starts the daemon), then `alpi`.
- Update: `uv tool upgrade alpi-agent`, then restart the daemon if running.
- Uninstalling the binary does not delete `~/.alpi`.
- Platforms: Linux + macOS; Windows via WSL2 only.

## Recommended — `uv tool install`

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # only if uv missing
uv tool install alpi-agent
alpi setup
alpi
```

Pin a version with `uv tool install alpi-agent==0.3.0`.

## Alternative — `pipx install`

```bash
pipx install alpi-agent
alpi setup
```

Recommend `uv tool` by default; offer `pipx` only when the user already uses pipx or can't use uv.

## Update

```bash
uv tool upgrade alpi-agent   # or: alpi update (checks PyPI, upgrades on confirm)
alpi update --check          # check only, no install
alpi daemon restart
alpi --version
```

`alpi update` only upgrades a `uv tool` or `pipx` install. In Docker it prints "Set the image tag to X.Y.Z in docker-compose.yml, then docker compose up -d"; from a source checkout, "Run git pull and restart the daemon." `host.version` reports `installer` and `self_update` so the apps hide their update button for those. A failed package-manager probe is not cached as a source install; it is retried after two minutes.

Pin older: `uv tool install alpi-agent==0.2.99 --force`.

## Uninstall

```bash
uv tool uninstall alpi-agent   # or: pipx uninstall alpi-agent
rm -rf ~/.alpi                 # only for a full wipe of profile data
```

Removes the binary, not `~/.alpi`.

## Development install

```bash
uv sync --extra dev                # include pytest and development tools
uv run alpi
uv tool install -e . --reinstall   # editable into tool env, matches end-user daemon
```

For Linux sandbox checks, use `pytest --integration tests/tools/test_sandbox.py tests/core/test_guards.py` on a Linux test host with bubblewrap.

Tests: `python3 scripts/validate.py` runs the release check and every suite a change touches;
`pytest -q`, `pytest --integration -q` and `pytest --llm` run the Python suites directly.

## Troubleshooting

- `alpi: command not found`: uv/pipx bin dir not on `PATH`.
- Provider auth fails: rerun `alpi setup` or inspect the profile `.env`/config.
- Tools fail in a project: check the configured workspace.
- `browser` absent from `alpi doctor` on Linux: install Chromium's system
  libraries with the command `alpi doctor` prints, `uvx --from playwright==<installed
  version> playwright install-deps chromium-headless-shell` (`uv tool install` exposes no `playwright` binary).
- First `browser` call downloads the Chromium headless shell (~340 MB, once).
  The full Chromium build is never fetched.
- Daemon features unresponsive: `alpi doctor` and `alpi daemon status`.

## Not supported

No `curl | bash` installers, Homebrew, Docker, platform installers (.pkg/.msi), or global editable/source-copy installs. Use uv/pipx or the dev workflow.
