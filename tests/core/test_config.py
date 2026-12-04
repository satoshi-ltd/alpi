from pathlib import Path

from alpi import config


def test_seed_writes_defaults(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    assert (tmp_home_no_env / "config.yaml").exists()
    # Wizards are the onboarding path now.
    assert not (tmp_home_no_env / ".env.example").exists()


def test_load_uses_defaults_when_fresh(tmp_home_no_env: Path) -> None:
    """Fresh scaffold ships with an empty model — the setup wizard is the
    canonical path to pick one. See docs/MODELS.md for recommendations."""
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    assert cfg.home == tmp_home_no_env
    assert cfg.model == ""


def test_tts_auto_read_roundtrips(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.tts.auto_read is False
    cfg.tools.tts.auto_read = True
    config.save(cfg)
    assert config.load(tmp_home_no_env).tools.tts.auto_read is True


def test_save_roundtrips(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    cfg.model = "openai/gpt-4o"
    cfg.tools.web_extract.model = "openrouter/google/gemini-2.0-flash-exp:free"
    config.save(cfg)

    reloaded = config.load(tmp_home_no_env)
    assert reloaded.model == "openai/gpt-4o"
    assert reloaded.tools.web_extract.model.startswith("openrouter/google/gemini")


def test_save_migrates_legacy_service_prefetch_and_drops_switches(
    tmp_home_no_env: Path,
) -> None:
    import yaml

    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "model": "openai/gpt-4o",
        "service": {"schedule": False, "alp": False, "prefetch": "all"},
    }))

    cfg = config.load(tmp_home_no_env)
    assert cfg.runtime.prefetch == "all"
    config.save(cfg)

    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert "service" not in on_disk
    assert on_disk["runtime"]["prefetch"] == "all"


def test_save_keeps_email_accounts_dropping_unknown_keys(tmp_home_no_env: Path) -> None:
    """email.accounts persists per-account rows; unknown per-account keys are dropped."""
    import yaml
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "email": {
            "accounts": {
                "me_work_com": {
                    "type": "imap", "address": "me@work.com",
                    "imap_host": "imap.work.com", "imap_port": 993,
                    "smtp_host": "smtp.work.com", "smtp_port": 587,
                    "password": "leaked", "poll_interval": 90,
                },
                "me_gmail_com": {
                    "type": "gmail", "address": "me@gmail.com",
                    "client_secret": "leaked",
                },
            },
        },
    }))

    cfg = config.load(tmp_home_no_env)
    config.save(cfg)

    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    imap = on_disk["email"]["accounts"]["me_work_com"]
    assert imap == {
        "type": "imap", "address": "me@work.com",
        "imap_host": "imap.work.com", "imap_port": 993,
        "smtp_host": "smtp.work.com", "smtp_port": 587,
    }
    gmail = on_disk["email"]["accounts"]["me_gmail_com"]
    assert gmail == {"type": "gmail", "address": "me@gmail.com"}


def test_save_preserves_approval_allowlist(tmp_home_no_env: Path) -> None:
    """Regression: pre-v0.4.35 config.save() silently dropped approval.allowlist."""
    import yaml
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "tools": {"terminal": {"approval": {"allowlist": [
            "recursive rm", "sudo apt *", "git reset --hard origin/main",
        ]}}},
    }))

    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.terminal.approval.allowlist == [
        "recursive rm", "sudo apt *", "git reset --hard origin/main",
    ]

    cfg.model = "openai/gpt-4o"
    config.save(cfg)

    reloaded = config.load(tmp_home_no_env)
    assert reloaded.model == "openai/gpt-4o"
    assert reloaded.tools.terminal.approval.allowlist == [
        "recursive rm", "sudo apt *", "git reset --hard origin/main",
    ]

    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert on_disk["tools"]["terminal"]["approval"]["allowlist"] == [
        "recursive rm", "sudo apt *", "git reset --hard origin/main",
    ]


def test_tools_section_defaults(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.web_extract.model == ""
    assert cfg.tools.max_steps_per_turn == 100
    assert cfg.tools.max_parallel_tool_calls == 4
    assert cfg.tools.execution.backend == "local"
    assert cfg.tools.execution.docker_image == "python:3.12-slim"
    assert cfg.tools.deny == []


def test_attachments_max_text_tokens_default_and_roundtrip(tmp_home_no_env: Path) -> None:
    import yaml
    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.attachments.max_text_tokens == 0

    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "tools": {"attachments": {"max_text_tokens": 375_000}},
    }))
    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.attachments.max_text_tokens == 375_000

    config.save(cfg)
    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert on_disk["tools"]["attachments"]["max_text_tokens"] == 375_000
    assert config.load(tmp_home_no_env).tools.attachments.max_text_tokens == 375_000


def test_tools_deny_roundtrips(tmp_home_no_env: Path) -> None:
    import yaml
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "tools": {"deny": ["write_file", "terminal", "email"]},
    }))

    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.deny == ["write_file", "terminal", "email"]

    cfg.model = "openai/gpt-4o"
    config.save(cfg)

    reloaded = config.load(tmp_home_no_env)
    assert reloaded.tools.deny == ["write_file", "terminal", "email"]

    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert on_disk["tools"]["deny"] == ["write_file", "terminal", "email"]


def test_tools_deny_omitted_when_empty(tmp_home_no_env: Path) -> None:
    import yaml
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    cfg.model = "openai/gpt-4o"
    config.save(cfg)
    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert "deny" not in (on_disk.get("tools") or {})


def test_tools_deny_string_does_not_iterate_chars(tmp_home_no_env: Path) -> None:
    """Hand-edit gotcha: ``deny: terminal`` (bare string) must collapse to ``[]``, not ``['t', 'e', 'r', ...]``."""
    import yaml
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "tools": {"deny": "terminal"},
    }))
    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.deny == []


def test_tools_deny_strips_and_dedupes(tmp_home_no_env: Path) -> None:
    import yaml
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "tools": {"deny": [
            " write_file ", "terminal", "write_file", "", "  ", "email",
        ]},
    }))
    cfg = config.load(tmp_home_no_env)
    assert cfg.tools.deny == ["write_file", "terminal", "email"]


def test_resolve_model_plain() -> None:
    cfg = config.Config(
        home=Path("/tmp"),
        model="anthropic/claude-sonnet-4-6",
    )
    kwargs = config.resolve_model(cfg)
    assert kwargs == {"model": "anthropic/claude-sonnet-4-6"}


def test_resolve_model_ollama() -> None:
    cfg = config.Config(
        home=Path("/tmp"),
        model="home/llama3.1",
        providers={"ollama": [
            {"name": "home", "url": "http://localhost:11434"}
        ]},
    )
    assert config.resolve_model(cfg) == {
        "model": "ollama_chat/llama3.1", "api_base": "http://localhost:11434", "drop_params": True,
    }


def test_resolve_model_ollama_calls_the_server_root_whatever_the_saved_url() -> None:
    cfg = config.Config(
        home=Path("/tmp"),
        model="home/llama3.1",
        providers={"ollama": [{"name": "home", "url": "http://box:11434/v1/"}]},
    )
    assert config.resolve_model(cfg)["api_base"] == "http://box:11434"


def test_resolve_model_reads_api_key_from_profile_env(tmp_path: Path, monkeypatch) -> None:
    """Cloud api keys live in <home>/.env and are bound per-call, never via os.environ.
    Regression: with `load_dotenv(override=True)` at config.load() the daemon would
    leak profile A's OPENAI_API_KEY into profile B's calls."""
    home_a = tmp_path / "a"; home_a.mkdir()
    home_b = tmp_path / "b"; home_b.mkdir()
    (home_a / ".env").write_text("OPENAI_API_KEY=A_KEY\n")
    # Profile B has no .env at all.

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    cfg_a = config.Config(home=home_a, model="openai/gpt-4o")
    cfg_b = config.Config(home=home_b, model="openai/gpt-4o")

    # Order matters: load A first, then resolve B. With the old global-env
    # behaviour, B would carry A's key.
    config.load(home_a)
    config.load(home_b)

    assert config.resolve_model(cfg_a)["api_key"] == "A_KEY"
    assert "api_key" not in config.resolve_model(cfg_b)
    # Also: config.load must NOT mutate os.environ.
    import os
    assert os.environ.get("OPENAI_API_KEY") is None


def test_resolve_model_profile_env_wins_over_os_environ(tmp_path: Path, monkeypatch) -> None:
    """Daemon-wide ALPI vars stay in os.environ, but per-provider keys
    must come from the profile's own .env when present."""
    home = tmp_path / "p"; home.mkdir()
    (home / ".env").write_text("ANTHROPIC_API_KEY=profile_key\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "global_leak")

    cfg = config.Config(home=home, model="anthropic/claude-sonnet-4-6")
    assert config.resolve_model(cfg)["api_key"] == "profile_key"


def test_paused_roundtrips(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    assert cfg.paused is False
    cfg.paused = True
    config.save(cfg)
    assert config.load(tmp_home_no_env).paused is True


def test_seed_caps_active_workgroups_only_on_the_default_home(tmp_path: Path) -> None:
    from alpi import yamlfast
    from alpi.alp import pipeline_queue

    root = tmp_path / "root"
    hub = root / "profiles" / "mira"
    hub.mkdir(parents=True)
    config.seed_defaults(root)
    config.seed_defaults(hub)

    assert yamlfast.safe_load((root / "config.yaml").read_text())["alp"]["max_active_workgroups"] == 5
    assert "alp" not in yamlfast.safe_load((hub / "config.yaml").read_text())
    assert pipeline_queue.limit_origin(hub) == (5, "default")


def test_seeded_config_is_not_group_readable(tmp_home_no_env: Path) -> None:
    """A fresh profile used to fail its own ``alpi audit``: the seed was written
    at the process umask while audit warns on any group/other bit."""
    import os
    import stat

    from alpi import audit

    config.seed_defaults(tmp_home_no_env)
    mode = stat.S_IMODE(os.stat(tmp_home_no_env / "config.yaml").st_mode)
    assert not mode & 0o077, f"seeded config.yaml is {oct(mode)}"

    loose = [c for c in audit._audit_permissions(tmp_home_no_env) if c.status in {"warn", "fail"}]
    assert loose == [], f"a freshly seeded profile reports {loose}"


def test_seed_does_not_rewrite_an_existing_config(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    path = tmp_home_no_env / "config.yaml"
    path.write_text("model: keep-me\n")
    config.seed_defaults(tmp_home_no_env)
    assert path.read_text() == "model: keep-me\n"


def test_retention_defaults_to_forever(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    assert (cfg.retention.runs_days, cfg.retention.sessions_days) == (0, 0)


def test_retention_round_trips_and_only_writes_what_differs(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    config.save(cfg)
    assert "retention" not in cfg.config_path.read_text()

    cfg.retention.runs_days = 7
    config.save(cfg)
    text = cfg.config_path.read_text()
    assert "runs_days: 7" in text and "sessions_days" not in text
    assert config.load(tmp_home_no_env).retention == config.RetentionConfig(runs_days=7, sessions_days=0)


def test_retention_rejects_negatives_and_garbage_back_to_the_default(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    with open(tmp_home_no_env / "config.yaml", "a", encoding="utf-8") as fh:
        fh.write("retention:\n  runs_days: -5\n  sessions_days: soon\n")
    cfg = config.load(tmp_home_no_env)
    # A value the loader cannot honour must not turn into a sweep: it falls back to forever.
    assert (cfg.retention.runs_days, cfg.retention.sessions_days) == (0, 0)


def test_compaction_prune_watermark_defaults_round_trips_and_rejects_garbage(tmp_home_no_env: Path) -> None:
    config.seed_defaults(tmp_home_no_env)
    cfg = config.load(tmp_home_no_env)
    assert cfg.compaction.prune_after_tokens == 120_000
    config.save(cfg)
    assert "compaction" not in cfg.config_path.read_text()

    cfg.compaction.prune_after_tokens = 0
    config.save(cfg)
    assert config.load(tmp_home_no_env).compaction.prune_after_tokens == 0

    for bad in ("-5", "soon", "true", "1.5"):
        (tmp_home_no_env / "config.yaml").write_text(f"model: m\ncompaction:\n  prune_after_tokens: {bad}\n")
        assert config.load(tmp_home_no_env).compaction.prune_after_tokens == 120_000


def test_save_keeps_what_it_does_not_model(tmp_home_no_env: Path) -> None:
    import yaml

    written = {
        "model": "openai/gpt-4o",
        "memory": {"review_interval": 3},
        "tools": {
            "deny": ["terminal"],
            "budget": {"per_result_chars": 5000},
            "research": {"max_usd": 0},
            "web_search": {"max_per_turn": 4},
            "web_fetch": {"max_result_chars": 9},
            "terminal": {"sandbox": True, "max_result_chars": -1},
        },
        "email": {"accounts": {}, "signing_key": "ABCD", "encrypt_when_pubkey_available": True},
        "home_assistant": {"url": "http://ha.local"},
    }
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump(written))

    config.save(config.load(tmp_home_no_env))

    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    for key in ("memory", "tools", "email", "home_assistant"):
        assert on_disk[key] == written[key], key
    reloaded = config.load(tmp_home_no_env)
    assert reloaded.memory.review_interval == 3
    from alpi.tools import research
    assert research.max_usd(reloaded) is None


def test_save_does_not_bring_back_a_setting_that_was_turned_off(tmp_home_no_env: Path) -> None:
    import yaml

    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "model": "openai/gpt-4o",
        "memory": {"review_interval": 3},
        "tools": {"deny": ["terminal"], "terminal": {"sandbox": True}, "research": {"max_usd": 2}},
    }))
    cfg = config.load(tmp_home_no_env)
    cfg.memory.review_interval = 0
    cfg.tools.deny = []
    cfg.tools.terminal.sandbox = False

    config.save(cfg)

    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert "memory" not in on_disk
    assert on_disk["tools"] == {"research": {"max_usd": 2}}


def test_a_retired_key_loads_quietly_and_leaves_the_file_on_the_next_save(tmp_home_no_env: Path) -> None:
    import yaml

    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "model": "openai/gpt-4o", "fallback_models": ["a/b"], "custom_note": "kept",
    }))
    cfg = config.load(tmp_home_no_env)
    assert not hasattr(cfg, "fallback_models")
    config.save(cfg)
    on_disk = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert "fallback_models" not in on_disk and on_disk["custom_note"] == "kept"


def test_every_setting_save_writes_is_one_it_never_carries_from_the_old_file() -> None:
    import dataclasses

    modelled = {f.name for f in dataclasses.fields(config.Config)} - {"home", "raw"}
    assert modelled | {"mcp"} | set(config.DEFAULT_CONFIG) == config._SAVED_KEYS
    tools = {f.name for f in dataclasses.fields(config.ToolsConfig)}
    assert tools == set(config.DEFAULT_CONFIG["tools"]) == config._SAVED_TOOL_KEYS



def test_config_load_parses_with_the_fast_loader(tmp_path, monkeypatch) -> None:
    from alpi import config as cfg_mod

    (tmp_path / "config.yaml").write_text("model: openrouter/x\npaused: true\nbudget:\n  daily_usd: 2.5\n", encoding="utf-8")

    def slow(*_a, **_k):
        raise AssertionError("config.load fell back to the pure-Python YAML loader")

    monkeypatch.setattr(cfg_mod.yaml, "safe_load", slow)
    cfg = cfg_mod.load(tmp_path)
    assert cfg.model == "openrouter/x" and cfg.paused is True and cfg.budget["daily_usd"] == 2.5
