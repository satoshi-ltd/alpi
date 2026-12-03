from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("refresh_models", ROOT / "scripts" / "refresh_models.py")
rm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rm)


def test_common_catalog_matches_the_provider_yamls() -> None:
    entries = rm.catalog_entries(rm.load_yaml(rm.OUT), rm.load_yaml(rm.META_OUT), rm.load_yaml(rm.NATIVE_OUT))
    assert rm.CATALOG_OUT.read_text(encoding="utf-8") == rm.render_catalog(entries), "run: python3 scripts/refresh_models.py --catalog"


def test_meta_keeps_input_modes_and_prices_per_million_and_drops_unknowns() -> None:
    meta = rm.build_meta([
        {"id": "z/a", "context_length": 131072, "architecture": {"input_modalities": ["image", "text", "file", "audio"]}, "pricing": {"prompt": "0.0000003", "completion": "0.0000012"}},
        {"id": "z/router", "architecture": {"input_modalities": ["text"]}, "pricing": {"prompt": "-1", "completion": "-1"}},
        {"id": "z/bare"},
    ])
    assert meta == {"z/a": {"ctx": 131072, "input": ["text", "image", "PDF", "audio"], "price": [0.3, 1.2]}, "z/router": {"input": ["text"]}}


def test_native_facts_from_litellm_flags_and_costs() -> None:
    facts = rm.native_facts({"max_input_tokens": 922000, "supports_vision": True, "supports_pdf_input": True, "input_cost_per_token": 8e-06, "output_cost_per_token": 4e-05})
    assert facts == {"ctx": 922000, "input": ["text", "image", "PDF"], "price": [8.0, 40.0]}


def test_catalog_keys_follow_the_app_ids() -> None:
    entries = rm.catalog_entries(
        {"deepseek/x": 1000},
        {"deepseek/x": {"input": ["text"]}},
        {"gpt-y": {"litellm_provider": "openai", "max_input_tokens": 5}, "gemini/gemini-4-carbon": {"litellm_provider": "gemini", "max_input_tokens": 9}, "groq/openai/gpt-oss-20b": {"litellm_provider": "groq"}, "bare": {}},
    )
    assert set(entries) == {"openrouter/deepseek/x", "openai/gpt-y", "gemini/gemini-4-carbon", "groq/openai/gpt-oss-20b"}
    assert entries["openrouter/deepseek/x"] == {"ctx": 1000, "input": ["text"]}


def test_the_card_shows_the_model_window_not_alpis_usable_input_limit() -> None:
    entries = rm.catalog_entries({"aion/x": 98304}, {"aion/x": {"ctx": 131072, "input": ["text"]}}, {})
    assert entries["openrouter/aion/x"]["ctx"] == 131072


def test_an_empty_catalog_is_still_valid_javascript() -> None:
    assert rm.render_catalog({}).endswith("export const MODEL_CATALOG = {\n};\n")


def test_the_meta_file_stays_out_of_the_wheel() -> None:
    assert rm.META_OUT.parent == ROOT / "scripts"
    assert not (ROOT / "alpi" / "providers" / "openrouter_meta.yaml").exists()
