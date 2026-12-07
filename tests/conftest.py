"""Shared pytest fixtures and markers.

Markers
-------
- ``llm`` — test performs real LLM calls. Skipped by default. Enable with
  ``pytest --llm`` or set ``ALPI_LLM=1``.

Fixtures
--------
- ``tmp_home`` — fresh isolated ``~/.alpi/`` at a temp dir, **no** real
  ``.env`` copied. Default for every unit test.
- ``tmp_home_no_env`` — alias of ``tmp_home`` (kept so older tests keep
  passing without churn).
- ``tmp_home_with_real_env`` — copies the developer's real
  ``~/.alpi/.env`` in. Only ``--llm`` integration tests should ask for
  this; an autouse fixture below scrubs sensitive vars from
  ``os.environ`` at the start of every test, so even if a stray one
  imports something that reads a token, it sees an empty string.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest


# A git hook exports these; inherited, every git a test or alpi spawns acts on the repository being committed.
_GIT_REPO_ENV_VARS = (
    "GIT_DIR",
    "GIT_INDEX_FILE",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_PREFIX",
    "GIT_CONFIG_PARAMETERS",
    "GIT_CONFIG_COUNT",
)
for _name in list(os.environ):
    if _name in _GIT_REPO_ENV_VARS or _name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
        os.environ.pop(_name, None)


_SENSITIVE_ENV_VARS = (
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_ALLOWED_CHAT_IDS",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "DEEPSEEK_API_KEY",
    "TOGETHER_API_KEY",
    "FIREWORKS_API_KEY",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GMAIL_CLIENT_ID",
    "GMAIL_CLIENT_SECRET",
    "IMAP_ADDRESS",
    "IMAP_PASSWORD",
    "IMAP_HOST",
    "IMAP_PORT",
    "SMTP_HOST",
    "SMTP_PORT",
    "IMAP_ALLOWED_SENDERS",
    "GMAIL_ALLOWED_SENDERS",
)


# --------------------------------------------------------------------
# --llm option and automatic skipping
# --------------------------------------------------------------------

def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--integration",
        action="store_true",
        default=bool(os.environ.get("ALPI_INTEGRATION")),
        help="Run tests that need real sockets, sandboxes, or external processes.",
    )
    parser.addoption(
        "--llm",
        action="store_true",
        default=bool(os.environ.get("ALPI_LLM")),
        help="Run tests that make real LLM API calls (costs money).",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: test needs real sockets, sandboxes, or external processes",
    )
    config.addinivalue_line(
        "markers",
        "llm: test makes real LLM calls; requires --llm or ALPI_LLM=1",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if not config.getoption("--integration"):
        skip = pytest.mark.skip(reason="needs --integration flag for external dependencies")
        for item in items:
            if "integration" in item.keywords:
                item.add_marker(skip)
    if config.getoption("--llm"):
        return
    skip = pytest.mark.skip(reason="needs --llm flag to make real LLM calls")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)


# --------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------

@pytest.fixture(autouse=True, scope="session")
def _isolate_default_home(tmp_path_factory):
    from alpi import home

    original = home._ROOT
    home._ROOT = tmp_path_factory.mktemp("alpi-default-home")
    yield
    home._ROOT = original


@pytest.fixture(autouse=True, scope="session")
def _isolate_host_events_history(tmp_path_factory: pytest.TempPathFactory) -> None:
    from alpi.host import events as _host_events
    _host_events._history_path = tmp_path_factory.mktemp("host-events") / "events.jsonl"


@pytest.fixture(autouse=True)
def _scrub_sensitive_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deny secrets to every test by default. The developer's shell may
    have ``TELEGRAM_BOT_TOKEN`` / API keys exported, and ``config.load``
    paths run ``load_dotenv`` which would otherwise import the profile
    ``.env``. Tests that genuinely need real creds opt back in via
    ``tmp_home_with_real_env`` (used only by ``@pytest.mark.llm``)."""
    monkeypatch.delenv("ALPI_HOME", raising=False)
    for var in _SENSITIVE_ENV_VARS:
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def tmp_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Clean alpi home (no API keys). The default for unit tests."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def tmp_home_no_env(tmp_home: Path) -> Path:
    return tmp_home


@pytest.fixture
def tmp_home_with_real_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Real ``~/.alpi/.env`` copied in + loaded into ``os.environ``.
    Only for ``--llm`` integration tests — do NOT use elsewhere."""
    src_env = Path.home() / ".alpi" / ".env"
    if src_env.exists():
        (tmp_path / ".env").write_text(src_env.read_text())
        from dotenv import dotenv_values
        for k, v in dotenv_values(src_env).items():
            if v is not None:
                monkeypatch.setenv(k, v)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture(autouse=True)
def _disable_scheduler_autoinstall(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent tests from writing launchd plists / systemd units on the dev box."""
    monkeypatch.setenv("ALPI_SKIP_AUTO_INSTALL", "1")


@pytest.fixture(autouse=True)
def _disable_update_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the updater thread (started by most CLI commands and by serve_all) off PyPI."""
    monkeypatch.setenv("ALPI_SKIP_UPDATE_CHECK", "1")


@pytest.fixture(autouse=True)
def _forget_daemon_task_snapshot():
    yield
    from alpi import daemon_tasks
    daemon_tasks._snapshot_path = None
    daemon_tasks._states.clear()


@pytest.fixture(autouse=True)
def _clear_bind_ip_cache() -> None:
    """detect_bind_ip is lru_cached once-per-daemon; clear it so mocked detection never leaks between tests."""
    try:
        from alpi.host import network
        network.detect_bind_ip.cache_clear()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _reset_session_search_state() -> None:
    """Avoid state leaking between tests that use session_search."""
    try:
        from alpi.tools import session_search
        session_search.set_current_session_id(None)
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _activity_stays_off_between_tests():
    yield
    import sys
    activity = sys.modules.get("alpi.host.activity")
    if activity is None:
        return
    from alpi.host import events
    events.remove_listener(activity._on_event)
    activity._reset_for_tests()


@pytest.fixture(autouse=True)
def _provider_pause_isolated():
    from alpi import provider_pause
    provider_pause.reset()
    yield
    provider_pause.reset()
