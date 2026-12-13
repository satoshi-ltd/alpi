"""MC.1 — reasoning_effort plumbing: config roundtrip, helper, resolve_model."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from alpi import config as cfg_mod
from alpi.providers.reasoning import (
    merge_into_kwargs,
    normalise_effort,
    reasoning_kwargs,
    supports_reasoning,
)


@pytest.mark.parametrize("raw, expected", [
    ("low",    "low"),
    ("MEDIUM", "medium"),
    ("High",   "high"),
    ("xhigh",  "xhigh"),
    ("MAX",    "max"),
    ("off",    ""),
    ("none",   ""),
    ("",       ""),
    (None,     ""),
    ("wibble", ""),
    (123,      ""),
])
def test_normalise_effort_canonicalises_or_drops(raw, expected) -> None:
    assert normalise_effort(raw) == expected


@pytest.mark.parametrize("model", [
    "openai/o3-mini",
    "openai/o4-mini",
    "openai/gpt-6.3-astra",       # curated catalog
    "openai/gpt-6.2-astra",       # superseded, still in the catalog
    "openai/gpt-6.2-sol",         # curated catalog
    "openai/gpt-6.1-sol",         # custom-typed (regex fallback)
    "openai/gpt-6-luna",          # curated catalog
    "openai/gpt-6-sol",           # custom-typed (regex fallback)
    "openai/gpt-5.6-sol",         # custom-typed (regex fallback)
    "openai/gpt-5",               # custom-typed (catalog miss → regex fallback)
    "openai/gpt-5-mini",          # custom-typed (regex fallback)
    "openai/gpt-10",              # custom-typed (regex fallback, two-digit major)
    "anthropic/claude-fable-5-2", # curated catalog
    "anthropic/claude-fable-5-1", # custom-typed (regex fallback)
    "anthropic/claude-opus-5-5",  # curated catalog
    "anthropic/claude-sonnet-5-5", # curated catalog
    "anthropic/claude-sonnet-5",  # custom-typed (regex fallback)
    "anthropic/claude-haiku-5-5", # curated catalog
    "anthropic/claude-haiku-4-5", # custom-typed (regex fallback)
    "anthropic/claude-opus-4",    # custom-typed (regex fallback)
    "anthropic/claude-mythos-5",  # custom-typed (regex fallback: fable|mythos branch)
    "gemini/gemini-2.5-pro",
    "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-3.8-flash",
    "gemini/gemini-4-carbon",
    "gemini/gemini-10-ultra",
    "gemini/gemini-2.5-flash-lite",
    "gemini/gemini-flash-latest",
    "gemini/gemini-pro-latest",
    "deepseek/deepseek-r1",
    "openrouter/openai/o3-mini",
    "openrouter/anthropic/claude-sonnet-5.5",
])
def test_supports_reasoning_true_for_known_models(model) -> None:
    assert supports_reasoning(model) is True


@pytest.mark.parametrize("model", [
    "",
    "openai/gpt-4o",
    "openai/gpt-4o-mini",
    "openai/gpt-4.1",
    "anthropic/claude-3.5-sonnet",
    "anthropic/claude-3-haiku",
    "gemini/gemini-1.5-pro",
    "gemini/gemini-2.0-flash",
    "gemini/gemini-2.50-pro",
    "gemini/gemini-2.5-computer-use-preview-10-2025",
    "gemini/gemini-2.5-pro-preview-tts",
    "gemini/gemini-3-pro-image-preview",
    "gemini/gemini-3.1-flash-live-preview",
    "gemini/gemini-embedding-001",
    "google/gemini-2.5-pro",
    "ollama/llama-3.3-70b",
    "groq/llama-3.1-70b",
])
def test_supports_reasoning_false_for_known_unsupported_direct(model) -> None:
    assert supports_reasoning(model) is False


def test_supports_reasoning_consults_curated_catalog() -> None:
    """The catalog (`curated_models.yaml`) is the source of truth for openai /
    anthropic. Every curated entry flagged `reasoning: true` must resolve to
    True so the wizard / settings always offer the dropdown for picked models."""
    from alpi.providers.curated import load_curated
    for provider in ("openai", "anthropic"):
        for entry in load_curated(provider):
            if entry.get("reasoning"):
                qualified = f"{provider}/{entry['id']}"
                assert supports_reasoning(qualified) is True, qualified


@pytest.mark.parametrize("model", [
    "openrouter/openai/gpt-4o",
    "openrouter/openai/gpt-4o-mini",
    "openrouter/anthropic/claude-3-haiku",
    "openrouter/some/weird-custom-route",
    "openrouter/x/y",
])
def test_openrouter_models_always_report_supported(model) -> None:
    """OpenRouter silently ignores ``reasoning`` when the upstream doesn't
    support it, so we always show the dropdown for ``openrouter/...`` models
    and let the user decide. The microcopy in the wizard explains the no-op."""
    assert supports_reasoning(model) is True


def test_reasoning_kwargs_returns_empty_when_effort_is_off() -> None:
    assert reasoning_kwargs("openai/o3-mini", "") == {}
    assert reasoning_kwargs("openai/o3-mini", "off") == {}


def test_reasoning_kwargs_returns_empty_when_model_unsupported() -> None:
    assert reasoning_kwargs("openai/gpt-4o", "high") == {}


def test_reasoning_kwargs_direct_provider_uses_top_level_param() -> None:
    assert reasoning_kwargs("openai/o3-mini", "high") == {"reasoning_effort": "high"}
    assert reasoning_kwargs("anthropic/claude-sonnet-5", "medium") == {
        "reasoning_effort": "medium",
    }


def test_reasoning_kwargs_openrouter_uses_extra_body_shape() -> None:
    assert reasoning_kwargs("openrouter/openai/o3-mini", "low") == {
        "extra_body": {"reasoning": {"effort": "low"}},
    }


def test_merge_into_kwargs_preserves_an_existing_extra_body() -> None:
    base = {"model": "openai/llama-3.3-70b", "extra_body": {"options": {"num_ctx": 32000}}}
    extra = {"extra_body": {"reasoning": {"effort": "medium"}}}
    merged = merge_into_kwargs(base, extra)
    assert merged["extra_body"]["options"] == {"num_ctx": 32000}
    assert merged["extra_body"]["reasoning"] == {"effort": "medium"}


def test_merge_into_kwargs_top_level_keys() -> None:
    base = {"model": "openai/o3-mini", "api_key": "sk-xxx"}
    extra = {"reasoning_effort": "high"}
    merged = merge_into_kwargs(base, extra)
    assert merged == {
        "model": "openai/o3-mini",
        "api_key": "sk-xxx",
        "reasoning_effort": "high",
    }


def test_config_roundtrips_reasoning_effort(tmp_home_no_env: Path) -> None:
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "high"
    cfg_mod.save(cfg)

    reloaded = cfg_mod.load(tmp_home_no_env)
    assert reloaded.model_reasoning.effort == "high"


def test_config_does_not_persist_empty_effort(tmp_home_no_env: Path) -> None:
    """An empty `effort` is the canonical 'off' state — config.save should not
    write a stale `model_reasoning:` key to disk."""
    import yaml
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = ""
    cfg_mod.save(cfg)

    raw = yaml.safe_load((tmp_home_no_env / "config.yaml").read_text())
    assert "model_reasoning" not in raw


def test_config_load_coerces_invalid_effort_to_empty(tmp_home_no_env: Path) -> None:
    import yaml
    cfg_mod.seed_defaults(tmp_home_no_env)
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "model": "openai/o3-mini",
        "model_reasoning": {"effort": "wibble"},
    }))
    cfg = cfg_mod.load(tmp_home_no_env)
    assert cfg.model_reasoning.effort == ""


def test_config_load_normalises_off_to_empty(tmp_home_no_env: Path) -> None:
    import yaml
    cfg_mod.seed_defaults(tmp_home_no_env)
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "model": "openai/o3-mini",
        "model_reasoning": {"effort": "off"},
    }))
    cfg = cfg_mod.load(tmp_home_no_env)
    assert cfg.model_reasoning.effort == ""


def test_resolve_model_attaches_reasoning_for_default_model(tmp_home_no_env: Path) -> None:
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "high"
    kwargs = cfg_mod.resolve_model(cfg)
    assert kwargs.get("reasoning_effort") == "high"


def test_resolve_model_does_not_attach_when_effort_off(tmp_home_no_env: Path) -> None:
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = ""
    kwargs = cfg_mod.resolve_model(cfg)
    assert "reasoning_effort" not in kwargs
    assert "extra_body" not in kwargs


def test_resolve_model_does_not_attach_for_unsupported_model(
    tmp_home_no_env: Path,
) -> None:
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/gpt-4o"
    cfg.model_reasoning.effort = "high"
    kwargs = cfg_mod.resolve_model(cfg)
    assert "reasoning_effort" not in kwargs


def test_resolve_model_skips_reasoning_on_explicit_override(
    tmp_home_no_env: Path,
) -> None:
    """Passing `model=...` means the caller wants a different model — the
    profile's effort must NOT leak into a tool sub-model."""
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "high"
    kwargs = cfg_mod.resolve_model(
        cfg, model="anthropic/claude-sonnet-4-6", include_reasoning=False,
    )
    assert "reasoning_effort" not in kwargs
    assert kwargs["model"] == "anthropic/claude-sonnet-4-6"


def test_resolve_model_openrouter_uses_extra_body(tmp_home_no_env: Path) -> None:
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openrouter/openai/o3-mini"
    cfg.model_reasoning.effort = "medium"
    kwargs = cfg_mod.resolve_model(cfg)
    assert kwargs.get("extra_body") == {"reasoning": {"effort": "medium"}}
    assert "reasoning_effort" not in kwargs


def test_apply_session_model_override_clears_effort(tmp_home_no_env: Path) -> None:
    """Mid-chat override = different model, no extra knobs. Both host.chat.send
    and TUI /model funnel through apply_session_model_override; the test pins
    that the helper actually clears effort so the surfaces can't drift."""
    from alpi.providers.reasoning import apply_session_model_override
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "high"

    apply_session_model_override(cfg, "openai/o4-mini")

    assert cfg.model == "openai/o4-mini"
    assert cfg.model_reasoning.effort == ""
    kwargs = cfg_mod.resolve_model(cfg)
    assert "reasoning_effort" not in kwargs
    assert "extra_body" not in kwargs


def test_host_chat_model_override_does_not_leak_reasoning(
    tmp_home_no_env: Path,
) -> None:
    """The host.chat.send call site mutates cfg.model = override and calls
    Engine(cfg). Test that the same code path also clears effort by simulating
    the override + checking resolve_model output."""
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "high"
    cfg_mod.save(cfg)

    # Simulate the host.chat.send override path verbatim:
    cfg = cfg_mod.load(tmp_home_no_env)
    from alpi.providers.reasoning import apply_session_model_override
    apply_session_model_override(cfg, "openai/o4-mini")

    kwargs = cfg_mod.resolve_model(cfg)
    assert kwargs["model"] == "openai/o4-mini"
    assert "reasoning_effort" not in kwargs


def test_tui_model_panel_session_switch_does_not_leak_reasoning(
    tmp_home_no_env: Path,
) -> None:
    """TUI /model is session-only: it mutates cfg.model in memory without
    persisting. The override helper must scrub effort the same way it does
    for host.chat.send. The on-disk config is untouched."""
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.model = "openai/o3-mini"
    cfg.model_reasoning.effort = "medium"
    cfg_mod.save(cfg)

    # In-memory swap (what TUI /model does)
    from alpi.providers.reasoning import apply_session_model_override
    apply_session_model_override(cfg, "anthropic/claude-sonnet-4-6")
    assert cfg.model_reasoning.effort == ""

    # Original on-disk config preserved
    persisted = cfg_mod.load(tmp_home_no_env)
    assert persisted.model == "openai/o3-mini"
    assert persisted.model_reasoning.effort == "medium"


_OLLAMA = {"ollama": [{"name": "macbook-pro", "url": "http://localhost:11434"}]}


def _ollama_thinking(monkeypatch, models) -> None:
    ollama_mod = importlib.import_module("alpi.providers.ollama")

    monkeypatch.setattr(ollama_mod, "supports_thinking", lambda url, model: model in models)


def test_supports_reasoning_asks_the_named_ollama_endpoint(monkeypatch) -> None:
    _ollama_thinking(monkeypatch, {"gpt-oss:20b"})

    assert supports_reasoning("macbook-pro/gpt-oss:20b", _OLLAMA) is True
    assert supports_reasoning("macbook-pro/llama3:8b", _OLLAMA) is False
    assert supports_reasoning("macbook-pro/gpt-oss:20b") is False
    assert supports_reasoning("other/gpt-oss:20b", _OLLAMA) is False


def test_reasoning_kwargs_for_an_ollama_thinking_model(monkeypatch) -> None:
    _ollama_thinking(monkeypatch, {"gpt-oss:20b"})

    assert reasoning_kwargs("macbook-pro/gpt-oss:20b", "low", _OLLAMA) == {"reasoning_effort": "low"}
    assert reasoning_kwargs("macbook-pro/llama3:8b", "low", _OLLAMA) == {}


def test_resolve_model_attaches_effort_for_an_ollama_default_model(
    tmp_home_no_env: Path, monkeypatch,
) -> None:
    _ollama_thinking(monkeypatch, {"gpt-oss:20b"})
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.providers["ollama"] = _OLLAMA["ollama"]
    cfg.model = "macbook-pro/gpt-oss:20b"
    cfg.model_reasoning.effort = "high"

    assert cfg_mod.resolve_model(cfg) == {
        "model": "ollama_chat/gpt-oss:20b",
        "api_base": "http://localhost:11434",
        "drop_params": True,
        "reasoning_effort": "high",
    }
    cfg.model = "macbook-pro/llama3:8b"
    assert "reasoning_effort" not in cfg_mod.resolve_model(cfg)
    assert "reasoning_effort" not in cfg_mod.resolve_model(cfg, model="macbook-pro/gpt-oss:20b", include_reasoning=False)


def test_resolve_model_attaches_tier_effort_for_an_ollama_model(
    tmp_home_no_env: Path, monkeypatch,
) -> None:
    _ollama_thinking(monkeypatch, {"gpt-oss:20b"})
    cfg_mod.seed_defaults(tmp_home_no_env)
    cfg = cfg_mod.load(tmp_home_no_env)
    cfg.providers["ollama"] = _OLLAMA["ollama"]
    cfg.tiers.fast.model = "macbook-pro/gpt-oss:20b"
    cfg.tiers.fast.effort = "low"

    assert cfg_mod.resolve_model(cfg, tier="fast")["reasoning_effort"] == "low"


def test_openrouter_receives_xhigh_and_max_as_written() -> None:
    assert reasoning_kwargs("openrouter/deepseek/deepseek-v4.1-flash-1017", "max") == {
        "extra_body": {"reasoning": {"effort": "max"}},
    }
    assert reasoning_kwargs("openrouter/google/gemini-3.5-flash", "xhigh") == {
        "extra_body": {"reasoning": {"effort": "xhigh"}},
    }


@pytest.mark.parametrize("declared, asked, sent", [
    ({"max", "xhigh"}, "max", "max"),
    ({"xhigh"}, "max", "xhigh"),
    (set(), "max", "high"),
    (set(), "xhigh", "high"),
    ({"max"}, "xhigh", "high"),
    (set(), "medium", "medium"),
])
def test_direct_provider_steps_down_to_a_declared_level(monkeypatch, declared, asked, sent) -> None:
    seen = []

    def declares(model, level):
        seen.append(model)
        return level in declared

    monkeypatch.setattr("alpi.providers.reasoning._declares_level", declares)
    assert reasoning_kwargs("openai/gpt-6-sol", asked) == {"reasoning_effort": sent}
    assert all(m == "openai/gpt-6-sol" for m in seen)


def test_chatgpt_plan_levels_are_looked_up_as_openai(monkeypatch) -> None:
    seen = []
    monkeypatch.setattr("alpi.providers.reasoning._declares_level", lambda model, level: seen.append(model) or True)
    assert reasoning_kwargs("chatgpt-plan/gpt-6-sol", "max") == {"reasoning_effort": "max"}
    assert seen == ["openai/gpt-6-sol"]


@pytest.mark.parametrize("model, asked, sent", [
    ("anthropic/claude-opus-5-5", "max", "max"),
    ("anthropic/claude-sonnet-5-5", "xhigh", "xhigh"),
    ("openai/gpt-5.5", "max", "xhigh"),
    ("gemini/gemini-3.5-flash", "max", "high"),
    ("gemini/gemini-3.5-flash", "xhigh", "high"),
])
def test_direct_levels_follow_litellms_model_map(model, asked, sent) -> None:
    assert reasoning_kwargs(model, asked) == {"reasoning_effort": sent}


def test_an_unknown_direct_model_never_receives_max(monkeypatch) -> None:
    import litellm

    def missing(**kwargs):
        raise Exception("model not mapped")

    monkeypatch.setattr(litellm, "get_model_info", missing)
    assert reasoning_kwargs("anthropic/claude-opus-9", "max") == {"reasoning_effort": "high"}


def test_config_roundtrips_xhigh_and_max(tmp_home_no_env: Path) -> None:
    import yaml
    cfg_mod.seed_defaults(tmp_home_no_env)
    (tmp_home_no_env / "config.yaml").write_text(yaml.safe_dump({
        "model": "openrouter/deepseek/deepseek-v4.1-flash-1017",
        "model_reasoning": {"effort": "max"},
        "tiers": {"deep": {"model": "openrouter/x/y", "effort": "xhigh"}, "fast": {"model": "openrouter/x/z", "effort": "MAX"}},
    }))
    cfg = cfg_mod.load(tmp_home_no_env)
    assert cfg.model_reasoning.effort == "max"
    assert cfg.tiers.deep.effort == "xhigh"
    assert cfg.tiers.fast.effort == "max"
    cfg_mod.save(cfg)
    reloaded = cfg_mod.load(tmp_home_no_env)
    assert (reloaded.model_reasoning.effort, reloaded.tiers.deep.effort, reloaded.tiers.fast.effort) == ("max", "xhigh", "max")
    assert cfg_mod.resolve_model(reloaded)["extra_body"]["reasoning"] == {"effort": "max"}


@pytest.mark.parametrize("name", ["ollama", "openai"])
def test_a_named_ollama_endpoint_is_capped_at_high_without_a_litellm_lookup(monkeypatch, name) -> None:
    import litellm

    lookups = []
    monkeypatch.setattr(litellm, "get_model_info", lambda **kwargs: lookups.append(kwargs) or {"supports_max_reasoning_effort": True})
    monkeypatch.setattr(importlib.import_module("alpi.providers.ollama"), "supports_thinking", lambda url, model: True)
    providers = {"ollama": [{"name": name, "url": "http://10.1.1.1:11434"}]}
    assert reasoning_kwargs(f"{name}/gpt-6-sol", "max", providers) == {"reasoning_effort": "high"}
    assert reasoning_kwargs(f"{name}/gpt-6-sol", "medium", providers) == {"reasoning_effort": "medium"}
    assert lookups == []
