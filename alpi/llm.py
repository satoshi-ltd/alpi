"""Thin wrapper over litellm."""

from __future__ import annotations

import contextvars
import queue
import random
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

from alpi._redact import scrub_surrogates

# RT.1 provider stale-call hardening — defaults, overridable via cfg.runtime.
DEFAULT_FIRST_BYTE_TIMEOUT_S = 300.0
DEFAULT_STREAM_IDLE_TIMEOUT_S = 120.0
DEFAULT_STREAM_MAX_DURATION_S = 600.0
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BACKOFF_S = 1.5

# litellm exception class names that mean "the request produced nothing usable — retry".
_TRANSIENT_EXC_NAMES = frozenset({
    "Timeout", "APITimeoutError", "APIConnectionError", "APIError",
    "RateLimitError", "ServiceUnavailableError", "InternalServerError",
})


class ProviderStalled(RuntimeError):
    pass


class ProviderStreamDeadline(RuntimeError):
    pass


class TurnBudgetExceeded(RuntimeError):
    pass


@dataclass
class Completion:
    content: str
    tool_calls: list[dict[str, Any]]
    input_tokens: int
    output_tokens: int
    cost_usd: float
    raw: Any
    cached_tokens: int | None = None
    # Reporting-only pair: writes are a subset of uncached input and the discount is provider USD — neither ever enters a hit-rate denominator.
    cache_write_tokens: int | None = None
    cache_discount: float | None = None
    cost_source: str = ""
    generation_id: str | None = None
    provider: str | None = None
    finish_reason: str | None = None


def _cached_tokens(usage: Any) -> int | None:
    """``None`` = the provider reported nothing, which is NOT a miss."""
    if not usage:
        return None
    details = getattr(usage, "prompt_tokens_details", None)
    raw = getattr(details, "cached_tokens", None) if details is not None else None
    if raw is None:
        # Its default is 0, so only a positive value proves the provider reported.
        private = getattr(usage, "_cache_read_input_tokens", None)
        raw = private if isinstance(private, int) and private > 0 else None
    if raw is None:
        return None
    try:
        hit = int(raw)
    except (TypeError, ValueError):
        return None
    try:
        prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    except (TypeError, ValueError):
        # An unparseable denominator makes the report unusable — unreported, not a fabricated miss.
        return None
    return max(0, min(hit, max(0, prompt)))


def _cache_write_tokens(usage: Any) -> int | None:
    """Same tri-state contract as ``_cached_tokens``. PTD is pydantic extra=allow: absent extras raise on bare attr access, so every read below needs the 3-arg getattr."""
    if not usage:
        return None
    details = getattr(usage, "prompt_tokens_details", None)
    raw = None
    if details is not None:
        raw = getattr(details, "cache_write_tokens", None)
        if raw is None:
            raw = getattr(details, "cache_creation_tokens", None)
    if raw is None:
        # LiteLLM defaults the private alias to 0; only a positive value proves the provider reported.
        private = getattr(usage, "_cache_creation_input_tokens", None)
        raw = private if isinstance(private, int) and private > 0 else None
    if raw is None:
        return None
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return None


def _cache_discount(usage: Any) -> float | None:
    """OpenRouter has shipped this both nested in PTD and at the usage top level; LiteLLM's extra=allow preserves either. May be negative (cache-write premium)."""
    if not usage:
        return None
    details = getattr(usage, "prompt_tokens_details", None)
    raw = getattr(details, "cache_discount", None) if details is not None else None
    if raw is None:
        raw = getattr(usage, "cache_discount", None)
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _silence_litellm() -> None:
    import logging
    import os
    import warnings
    os.environ.setdefault("LITELLM_LOG", "ERROR")
    warnings.filterwarnings("ignore", module="litellm")

    # FD-level redirect while litellm initializes (its "Provider List" banner
    # escapes Python-level sys.stdout/stderr redirection).
    save_out, save_err = os.dup(1), os.dup(2)
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    try:
        import litellm
        litellm.suppress_debug_info = True
        litellm.set_verbose = False
        # LiteLLM ships with ``telemetry = True`` by default, which phones
        # home to their backend. alpi's principle is no telemetry — flip
        # it off at import time so no request to our own providers ever
        # carries a side-effect call.
        litellm.telemetry = False
        try:
            from alpi.providers import native
            native.register(litellm)
        except Exception:  # noqa: BLE001
            pass
        # Warm the provider cache once so future calls don't emit banners.
        try:
            litellm.get_llm_provider("openrouter/dummy")
        except Exception:
            pass
    finally:
        os.dup2(save_out, 1)
        os.dup2(save_err, 2)
        for fd in (save_out, save_err, devnull):
            os.close(fd)

    for name in (
        "litellm", "LiteLLM", "litellm.utils", "litellm.main",
        "litellm.cost_calculator", "httpx", "openai",
    ):
        logging.getLogger(name).setLevel(logging.CRITICAL)


_silence_litellm()


def litellm_ready():
    import litellm
    return litellm


DEBUG = bool(__import__("os").environ.get("ALPI_DEBUG"))


def _with_openrouter_extras(kwargs: dict[str, Any], model: str) -> dict[str, Any]:
    if not str(model).startswith("openrouter/"):
        return kwargs
    from alpi import __version__
    from alpi.providers.reasoning import merge_into_kwargs
    # App attribution headers — without them OpenRouter's dashboard credits the traffic to litellm.
    headers = dict(kwargs.get("extra_headers") or {})
    headers.setdefault("HTTP-Referer", "https://alpi-agent.com")
    headers.setdefault("X-Title", f"alpi/{__version__}")
    out = merge_into_kwargs(kwargs, {"extra_body": {"usage": {"include": True}}})
    out["extra_headers"] = headers
    return out


def _with_openai_cache_key(kwargs: dict[str, Any], model: str) -> dict[str, Any]:
    # Direct OpenAI only: the same key through a conversation routes its requests to the cache that holds its prefix. Unmeasured on this route; the ChatGPT plan route measured it.
    # Not with a custom endpoint: an OpenAI-compatible server may refuse a field it does not know.
    if not str(model).startswith("openai/") or kwargs.get("api_base") or kwargs.get("base_url"):
        return kwargs
    from alpi.providers.chatgpt_responses import conversation_cache_key
    from alpi.providers.reasoning import merge_into_kwargs

    key = conversation_cache_key(kwargs.get("messages") or [])
    return merge_into_kwargs(kwargs, {"extra_body": {"prompt_cache_key": key}}) if key else kwargs


_DROPS_EMPTY_TOOL_TEXT = ("anthropic/", "gemini/")


def _without_empty_tool_turn_text(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {**m, "content": None}
        if isinstance(m, dict) and m.get("role") == "assistant" and m.get("tool_calls")
        and isinstance(m.get("content"), str) and not m["content"].strip()
        else m
        for m in messages
    ]


def _is_openai_direct(kwargs: dict[str, Any]) -> bool:
    from alpi.prompt_cache import _is_openai_endpoint, _provider_of
    return _provider_of(str(kwargs.get("model") or "")) == "openai" and _is_openai_endpoint(kwargs.get("api_base"))


def _takes_effort(model: str) -> bool:
    import litellm
    provider, _, name = model.partition("/")
    try:
        return "reasoning_effort" in (litellm.get_supported_openai_params(model=name, custom_llm_provider=provider) or [])
    except Exception:  # noqa: BLE001
        return True


def _sendable(value: Any) -> Any:
    # A lone surrogate cannot be encoded and fails the request, whatever brought it: a file name in an error, a folder in the system prompt, an MCP description.
    if isinstance(value, str):
        if value.isascii():
            return value
        cleaned = scrub_surrogates(value)
        return value if cleaned == value else cleaned
    if isinstance(value, list):
        cleaned = [_sendable(item) for item in value]
        return value if all(a is b for a, b in zip(cleaned, value)) else cleaned
    if isinstance(value, dict):
        cleaned = {key: _sendable(item) for key, item in value.items()}
        return value if all(cleaned[key] is value[key] for key in value) else cleaned
    return value


def _provider_bound(kwargs: dict[str, Any]) -> dict[str, Any]:
    from alpi.providers.ollama import call_kwargs
    model = str(kwargs.get("model") or "")
    if model.startswith(_PLAN_PREFIX):
        return kwargs
    out = call_kwargs(kwargs)
    if model.startswith("gemini/") and out.get("reasoning_effort") and not _takes_effort(model):
        out = {k: v for k, v in out.items() if k != "reasoning_effort"}
    if model.startswith(_DROPS_EMPTY_TOOL_TEXT):
        # LiteLLM turns an empty assistant text into a placeholder sentence on Anthropic and an empty part on Gemini.
        out = {**out, "messages": _without_empty_tool_turn_text(out.get("messages") or [])}
    if _is_openai_direct(out):
        # LiteLLM moves a reasoning call with tools to /v1/responses, which stores the response unless told not to.
        out = {"store": False, **out}
    return out


_OR_PRICING: "dict[str, tuple[float, float]] | None" = None
_OR_PRICING_RETRY_AT: float = 0.0


# Best-effort: fetched at most once per process (cached in _OR_PRICING). A 2s
# timeout caps the worst case; a failed fetch backs off for 5 min so per-turn
# free-model classification can't hammer a down /models on every turn.
def _openrouter_pricing() -> "dict[str, tuple[float, float]]":
    global _OR_PRICING, _OR_PRICING_RETRY_AT
    if _OR_PRICING is not None:
        return _OR_PRICING
    import time as _time
    if _time.time() < _OR_PRICING_RETRY_AT:
        return {}
    import json as _json
    import os as _os
    import urllib.request as _u
    out: dict[str, tuple[float, float]] = {}
    try:
        key = _os.environ.get("OPENROUTER_API_KEY", "")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        req = _u.Request("https://openrouter.ai/api/v1/models", headers=headers)
        with _u.urlopen(req, timeout=2) as resp:
            data = _json.load(resp)
        for m in data.get("data", []):
            p = m.get("pricing") or {}
            try:
                out[m["id"]] = (float(p.get("prompt", 0)), float(p.get("completion", 0)))
            except (TypeError, ValueError, KeyError):
                continue
        _OR_PRICING = out
        return out
    except Exception:  # noqa: BLE001
        _OR_PRICING_RETRY_AT = _time.time() + 300.0
        return {}


# litellm prices the models in its catalog (most providers, incl. the OpenRouter
# models it already knows) — that path works in streaming and is why older
# OpenRouter models reported cost. Brand-new OpenRouter models aren't mapped yet,
# so fall back to OpenRouter's own published per-token pricing.
def _usage_cost(resp) -> float | None:
    u = getattr(resp, "usage", None)
    if u is None:
        return None
    c = getattr(u, "cost", None)
    if c is None and hasattr(u, "model_dump"):
        try:
            c = (u.model_dump() or {}).get("cost")
        except Exception:  # noqa: BLE001
            return None
    try:
        return float(c) if c is not None else None
    except (TypeError, ValueError):
        return None


_PLAN_PREFIX = "chatgpt-plan/"


def _compute_cost_detail(resp, model: str) -> tuple[float, str]:
    """Source tags feed the billing reconciliation: only "provider" is the endpoint's own figure; "litellm" and "table" are cache-blind list-price arithmetic. The value and the label must come from the SAME field — usage.cost is the provider evidence and wins; _hidden_params.response_cost alone is litellm's own stamp for any mapped model."""
    if str(model).startswith(_PLAN_PREFIX):
        return 0.0, "plan"
    c = _usage_cost(resp)
    if c is not None:
        # Only OpenRouter is asked for usage cost on the wire; LiteLLM stamps its own list-price figure on every other streamed response.
        return c, "provider" if str(model).startswith("openrouter/") else "litellm"
    hp = getattr(resp, "_hidden_params", None) or {}
    rc = hp.get("response_cost")
    if rc is not None:
        try:
            return float(rc), "litellm"
        except (TypeError, ValueError):
            pass
    import litellm
    try:
        c = litellm.completion_cost(completion_response=resp)
        if c is not None:
            return float(c or 0.0), "litellm"
    except Exception:  # noqa: BLE001
        pass
    if str(model).startswith("openrouter/"):
        prices = _openrouter_pricing()
        slug = model.split("/", 1)[1]
        price = prices.get(slug)
        source = "table"
        if price is None and slug.endswith(":nitro"):
            # The catalog publishes no :nitro tariff, so this is the base rate of the cheapest endpoint — measured 1.45x-6.5x below the real charge.
            price = prices.get(slug.removesuffix(":nitro"))
            source = "table-base"
        u = getattr(resp, "usage", None)
        if price and u is not None:
            pin = getattr(u, "prompt_tokens", 0) or 0
            pout = getattr(u, "completion_tokens", 0) or 0
            return pin * price[0] + pout * price[1], source
    return 0.0, "none"


def _compute_cost(resp, model: str) -> float:
    return _compute_cost_detail(resp, model)[0]


def is_free_model(model: str) -> bool:
    m = str(model or "")
    if m.startswith("openrouter/"):
        price = _openrouter_pricing().get(m.split("/", 1)[1])
        return price is not None and price[0] == 0.0 and price[1] == 0.0
    return False


def _is_transient_single(exc: Exception) -> bool:
    if isinstance(exc, (ProviderStalled, ProviderStreamDeadline)):
        return True
    if hasattr(exc, "retryable") and type(exc).__name__ in ("PlanError", "NotSignedIn"):
        # A plan limit answers 429 and a refused sign-in 401: neither improves by asking again.
        return bool(exc.retryable)
    name = type(exc).__name__
    code = getattr(exc, "status_code", None)
    # A 4xx (bad request / auth / not-found) is permanent; 429 is the rate-limit exception.
    if name == "APIError" and isinstance(code, int) and 400 <= code < 500 and code != 429:
        return False
    if name in _TRANSIENT_EXC_NAMES:
        return True
    return isinstance(code, int) and (code == 429 or code >= 500)


def is_transient(exc: Exception) -> bool:
    """Wrapper errors (litellm MidStreamFallbackError etc.) hide the real Timeout in the cause chain."""
    seen: set[int] = set()
    cur: Exception | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if _is_transient_single(cur):
            return True
        cur = getattr(cur, "original_exception", None) or cur.__cause__
    return False


def _is_transient(exc: Exception) -> bool:
    return is_transient(exc)


def _retryable(exc: Exception) -> bool:
    # A fired deadline already spent the whole allowance; is_transient still reports it as transient to turn-level recovery.
    return not isinstance(exc, ProviderStreamDeadline) and _is_transient(exc)


def _runtime(rt: Any) -> Any:
    if rt is not None:
        return rt
    try:
        from alpi import config
        from alpi.home import get_home
        return config.load(get_home()).runtime
    except Exception:  # noqa: BLE001
        return None


def _backoff_sleep(base: float, attempt: int) -> None:
    time.sleep(base * (2 ** (attempt - 1)) * random.uniform(0.8, 1.2))


def _completion_silenced(kwargs: dict[str, Any]):
    # FD-level silence only while litellm resolves the provider (the banner escapes sys.stdout).
    import os
    import litellm
    save_out, save_err = os.dup(1), os.dup(2)
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    try:
        return litellm.completion(**kwargs)
    finally:
        os.dup2(save_out, 1)
        os.dup2(save_err, 2)
        for fd in (save_out, save_err, devnull):
            os.close(fd)


def _chunk_has_activity(chunk: Any) -> bool:
    choices = getattr(chunk, "choices", None) or []
    if not choices:
        return False
    choice = choices[0]
    if getattr(choice, "finish_reason", None):
        return True
    delta = getattr(choice, "delta", None)
    if delta is None:
        return False
    if (
        getattr(delta, "content", None)
        or getattr(delta, "reasoning_content", None)
        or getattr(delta, "reasoning", None)
    ):
        return True
    for tool_call in getattr(delta, "tool_calls", None) or []:
        function = getattr(tool_call, "function", None)
        if (
            getattr(tool_call, "id", None)
            or (function is not None and getattr(function, "name", None))
            or (function is not None and getattr(function, "arguments", None))
        ):
            return True
    return False


def _iter_with_watchdog(
    stream_iter, first_byte_timeout: float, idle_timeout: float,
    max_duration: float = 0, absolute_deadline: float | None = None,
):
    # Empty transport keepalives do not prove that the provider is making progress.
    q: queue.Queue = queue.Queue(maxsize=1)
    cancelled = threading.Event()

    def _put(item) -> bool:
        while not cancelled.is_set():
            try:
                q.put(item, timeout=0.05)
                return True
            except queue.Full:
                continue
        return False

    def _pump():
        try:
            for chunk in stream_iter:
                if not _put(("chunk", chunk)):
                    _close_stream(stream_iter)
                    return
            _put(("done", None))
        except Exception as exc:  # noqa: BLE001
            _close_stream(stream_iter)
            _put(("error", exc))

    threading.Thread(target=_pump, daemon=True).start()
    first = True
    deadline: float | None = None
    duration_deadline = time.monotonic() + max_duration if max_duration > 0 else None
    if absolute_deadline is None:
        stream_deadline = duration_deadline
    elif duration_deadline is None:
        stream_deadline = absolute_deadline
    else:
        stream_deadline = min(absolute_deadline, duration_deadline)
    try:
        while True:
            timeout = first_byte_timeout if first else idle_timeout
            try:
                if timeout and timeout > 0:
                    if deadline is None:
                        deadline = time.monotonic() + timeout
                    next_deadline = (
                        min(deadline, stream_deadline)
                        if stream_deadline is not None else deadline
                    )
                    kind, payload = q.get(timeout=max(0.0, next_deadline - time.monotonic()))
                elif stream_deadline is not None:
                    kind, payload = q.get(timeout=max(0.0, stream_deadline - time.monotonic()))
                else:
                    kind, payload = q.get()
            except queue.Empty:
                now = time.monotonic()
                if absolute_deadline is not None and now >= absolute_deadline:
                    raise TurnBudgetExceeded(
                        "turn budget deadline exceeded"
                    ) from None
                if duration_deadline is not None and now >= duration_deadline:
                    raise ProviderStreamDeadline(
                        f"provider stream exceeded {max_duration:.0f}s"
                    ) from None
                raise ProviderStalled(
                    f"provider sent no {'first token' if first else 'further output'} "
                    f"within {timeout:.0f}s"
                ) from None
            now = time.monotonic()
            if absolute_deadline is not None and now >= absolute_deadline:
                raise TurnBudgetExceeded(
                    "turn budget deadline exceeded"
                ) from None
            if duration_deadline is not None and now >= duration_deadline:
                raise ProviderStreamDeadline(
                    f"provider stream exceeded {max_duration:.0f}s"
                ) from None
            if kind == "done":
                return
            if kind == "error":
                raise payload
            if _chunk_has_activity(payload):
                first = False
                deadline = None
            elif deadline is not None and time.monotonic() >= deadline:
                raise ProviderStalled(
                    f"provider sent no {'first token' if first else 'further output'} "
                    f"within {timeout:.0f}s"
                ) from None
            yield payload
    finally:
        cancelled.set()


def _normalize_chunk(chunk, tool_calls_accum: dict, whole_calls: bool = False) -> dict | None:
    if not getattr(chunk, "choices", None):
        return None
    choice = chunk.choices[0]
    delta = getattr(choice, "delta", None)
    text_delta = ""
    reasoning_delta = ""
    tc_deltas = []
    if delta is not None:
        text_delta = getattr(delta, "content", "") or ""
        reasoning_delta = (
            getattr(delta, "reasoning_content", None)
            or getattr(delta, "reasoning", None)
            or ""
        )
        raw_tcs = getattr(delta, "tool_calls", None) or []
        for tc in raw_tcs:
            # Ollama streams each call whole, one per chunk, and LiteLLM numbers them from 0 inside every chunk.
            idx = len(tool_calls_accum) if whole_calls else getattr(tc, "index", 0) or 0
            entry = tool_calls_accum.setdefault(idx, {"id": "", "name": "", "arguments": ""})
            if getattr(tc, "id", None):
                entry["id"] = tc.id
            fn = getattr(tc, "function", None)
            if fn is not None:
                if getattr(fn, "name", None):
                    entry["name"] += fn.name
                if getattr(fn, "arguments", None):
                    entry["arguments"] += fn.arguments
            if whole_calls and not entry["id"]:
                entry["id"] = f"call_{uuid.uuid4().hex[:24]}"
            tc_deltas.append(entry)
    return {
        "text_delta": text_delta,
        "reasoning_delta": reasoning_delta,
        "tool_calls_delta": tc_deltas,
        "finish_reason": getattr(choice, "finish_reason", None),
    }


def _identity(resp) -> tuple[str | None, str | None]:
    gen_id = getattr(resp, "id", None) if resp is not None else None
    provider = getattr(resp, "provider", None) if resp is not None else None
    return (str(gen_id) if gen_id else None, str(provider) if provider else None)


def _final_chunk(
    last_chunk, tool_calls_accum: dict, model: str, provider: str | None = None,
    finish_reason: str | None = None,
) -> dict:
    usage = getattr(last_chunk, "usage", None) if last_chunk else None
    cost, cost_source = _compute_cost_detail(last_chunk, model)
    gen_id, chunk_provider = _identity(last_chunk)
    final_tool_calls = [
        {"id": v["id"], "name": v["name"], "arguments": v["arguments"]}
        for _, v in sorted(tool_calls_accum.items())
    ]
    return {
        "final": True,
        "tool_calls": final_tool_calls,
        "input_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
        "output_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
        "cost_usd": float(cost),
        "cached_tokens": _cached_tokens(usage),
        "cache_write_tokens": _cache_write_tokens(usage),
        "cache_discount": _cache_discount(usage),
        "cost_source": cost_source,
        "generation_id": gen_id,
        "provider": provider or chunk_provider,
        "finish_reason": finish_reason,
    }


def _close_stream(stream_iter: Any) -> None:
    for owner in (getattr(stream_iter, "completion_stream", None), stream_iter):
        for target in (owner, getattr(owner, "response", None), getattr(owner, "streaming_response", None),
                       getattr(owner, "http_response", None)):
            close = getattr(target, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:  # noqa: BLE001
                    pass


def _prompt_chars(messages: list[dict[str, Any]]) -> int:
    total = 0
    for message in messages:
        content = message.get("content")
        if isinstance(content, list):
            for part in content:
                text = part.get("text") if isinstance(part, dict) else None
                total += len(text) if isinstance(text, str) else 6000
        elif content is not None:
            total += len(str(content))
        for call in message.get("tool_calls") or []:
            total += len(str((call.get("function") or {}).get("arguments") or ""))
    return total


def _stopped_final(model: str, messages: list[dict[str, Any]], streamed_chars: int, provider: str | None) -> dict:
    """The provider never sent usage for a call cut short, so tokens and cost are estimated from the prompt and the streamed text."""
    prompt_tokens = _prompt_chars(messages) // 4
    completion_tokens = max(1, streamed_chars // 4)
    cost, source = 0.0, "estimate"
    if str(model).startswith(_PLAN_PREFIX):
        source = "plan"
    elif str(model).startswith("openrouter/"):
        price = _openrouter_pricing().get(model.split("/", 1)[1].removesuffix(":nitro"))
        if price:
            cost = prompt_tokens * price[0] + completion_tokens * price[1]
    else:
        try:
            import litellm
            pin, pout = litellm.cost_per_token(model=model, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
            cost = float(pin) + float(pout)
        except Exception:  # noqa: BLE001
            cost = 0.0
    return {
        "final": True,
        "tool_calls": [],
        "input_tokens": prompt_tokens,
        "output_tokens": completion_tokens,
        "cost_usd": float(cost),
        "cached_tokens": None,
        "cache_write_tokens": None,
        "cache_discount": None,
        "cost_source": source,
        "generation_id": None,
        "provider": provider,
        "finish_reason": "stopped",
    }


def _dt(started: float) -> str:
    import time as _time
    return f"{_time.monotonic() - started:.1f}s"


def _breadcrumb(event: str, detail: str) -> float:
    """Write one correlated provider-lifecycle record without affecting the call."""
    import os
    import time as _time
    try:
        from alpi._log import get_subsystem_logger
        from alpi.home import get_home
        scope = (
            f"wg={os.environ.get('ALPI_WORKGROUP_DISPATCH') or '-'} "
            f"turn={os.environ.get('ALPI_WORKGROUP_TURN_ID') or '-'} "
            f"pid={os.getpid()}"
        )
        get_subsystem_logger(get_home(), "llm").info(
            "%s · %s · %s", event, scope, detail,
        )
    except Exception:  # noqa: BLE001
        pass
    return _time.monotonic()


def stream(
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    rt: Any = None,
    replay_visible: bool = False,
    absolute_deadline: float | None = None,
    stop_when: Any = None,
    **extra: Any,
):
    """Yield streaming chunks, with first-byte / idle watchdogs and jittered retries (RT.1)."""
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": _sendable(messages),
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    kwargs = _with_openrouter_extras(kwargs, model)
    if tools:
        kwargs["tools"] = _sendable(tools)
        kwargs["tool_choice"] = "auto"
    if api_base:
        kwargs["api_base"] = api_base
    if api_key:
        kwargs["api_key"] = api_key
    kwargs = _with_openai_cache_key(kwargs, model)
    if extra:
        from alpi.providers.reasoning import merge_into_kwargs
        kwargs = merge_into_kwargs(kwargs, extra)
    kwargs = _provider_bound(kwargs)

    first_byte = float(getattr(rt, "first_byte_timeout_s", DEFAULT_FIRST_BYTE_TIMEOUT_S))
    idle = float(getattr(rt, "stream_idle_timeout_s", DEFAULT_STREAM_IDLE_TIMEOUT_S))
    max_duration = float(getattr(rt, "stream_max_duration_s", DEFAULT_STREAM_MAX_DURATION_S))
    max_retries = int(getattr(rt, "max_retries", DEFAULT_MAX_RETRIES))
    backoff = float(getattr(rt, "retry_backoff_s", DEFAULT_RETRY_BACKOFF_S))
    if first_byte > 0:
        kwargs.setdefault("timeout", first_byte)  # litellm HTTP backstop for connect stalls
    cap = int(getattr(rt, "max_output_tokens", 0) or 0)
    if cap > 0 and "max_tokens" not in kwargs and not str(model).startswith(_PLAN_PREFIX):
        kwargs["max_tokens"] = cap

    attempt = 0
    while True:
        attempt_kwargs = kwargs
        if absolute_deadline is not None:
            remaining = absolute_deadline - time.monotonic()
            if remaining <= 0:
                raise TurnBudgetExceeded(
                    "turn budget deadline exceeded"
                )
            attempt_kwargs = dict(kwargs)
            try:
                configured_timeout = float(attempt_kwargs.get("timeout", remaining))
            except (TypeError, ValueError):
                configured_timeout = remaining
            attempt_kwargs["timeout"] = (
                min(configured_timeout, remaining)
                if configured_timeout > 0 else remaining
            )
        visible = False
        tool_calls_accum: dict[int, dict[str, str]] = {}
        last_chunk = None
        # The usage-only final chunk carries no provider, so latch it from the content chunks of THIS attempt.
        served_provider: str | None = None
        # Keep the generation id for later OpenRouter lookup; logging never fetches provider metadata.
        gen_id: str | None = None
        started = _breadcrumb("request start", f"model={model} attempt={attempt}")
        first_delta_at: float | None = None
        finish_reason: str | None = None
        streamed_chars = 0
        try:
            if str(model).startswith(_PLAN_PREFIX):
                from alpi.providers import chatgpt_responses
                stream_iter = chatgpt_responses.stream(attempt_kwargs)
            else:
                stream_iter = _completion_silenced(attempt_kwargs)
            chunks = _iter_with_watchdog(
                stream_iter, first_byte, idle, max_duration, absolute_deadline,
            )
            for chunk in chunks:
                last_chunk = chunk
                served_provider = served_provider or getattr(chunk, "provider", None)
                gen_id = gen_id or getattr(chunk, "id", None)
                norm = _normalize_chunk(chunk, tool_calls_accum, str(kwargs.get("model") or "").startswith("ollama_chat/"))
                if norm is None:
                    continue
                finish_reason = norm.get("finish_reason") or finish_reason
                if first_delta_at is None and (
                    norm.get("text_delta") or norm.get("reasoning_delta")
                    or norm.get("tool_calls_delta")
                ):
                    first_delta_at = _breadcrumb(
                        "first delta",
                        f"model={model} after={_dt(started)} gen={gen_id or '-'} provider={served_provider or '-'}",
                    )
                if norm.get("text_delta"):
                    visible = True
                streamed_chars += len(norm.get("text_delta") or "") + len(norm.get("reasoning_delta") or "")
                yield norm
                if stop_when is not None and stop_when():
                    chunks.close()
                    _breadcrumb("stream stopped", f"model={model} total={_dt(started)} gen={gen_id or '-'}")
                    yield _stopped_final(model, kwargs.get("messages") or [], streamed_chars, served_provider)
                    return
            _breadcrumb(
                "stream end",
                f"model={model} total={_dt(started)} gen={gen_id or '-'} provider={served_provider or '-'} "
                f"finish={finish_reason or '-'}",
            )
            yield _final_chunk(last_chunk, tool_calls_accum, model, served_provider, finish_reason)
            return
        except Exception as exc:  # noqa: BLE001
            marker = "repeating the same chunk = "
            if stop_when is not None and marker in str(exc):
                _breadcrumb("stream stopped", f"model={model} total={_dt(started)} litellm repetition")
                final = _stopped_final(model, kwargs.get("messages") or [], streamed_chars, served_provider)
                yield {**final, "finish_reason": "repetition",
                       "repeated_chunk": str(exc).split(marker, 1)[1].removesuffix(".")}
                return
            _breadcrumb(
                "stream error",
                f"model={model} after={_dt(started)} "
                f"first_delta={'yes' if first_delta_at else 'NO'} "
                f"visible={'yes' if visible else 'no'} "
                f"error={type(exc).__name__} "
                f"status={getattr(exc, 'status_code', None) or '-'} "
                f"gen={gen_id or '-'} provider={served_provider or '-'}",
            )
            if absolute_deadline is not None and time.monotonic() >= absolute_deadline:
                if isinstance(exc, TurnBudgetExceeded):
                    raise
                raise TurnBudgetExceeded(
                    "turn budget deadline exceeded"
                ) from exc
            # Detached workgroup turns can replay partial text because no client observes it.
            if (not visible or replay_visible) and _retryable(exc) and attempt < max_retries:
                attempt += 1
                _backoff_sleep(backoff, attempt)
                # Engine signal, yielded AFTER the backoff: a consumer that stops here (interrupt/deadline) prevents the next provider call entirely.
                yield {"retry_reset": True}
                continue
            raise


def _bounded(call: Any, max_duration: float) -> Any:
    if max_duration <= 0:
        return call()
    ctx = contextvars.copy_context()

    def _once():
        yield ctx.run(call)

    for response in _iter_with_watchdog(_once(), 0, 0, max_duration):
        return response


def complete(
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    api_base: str | None = None,
    api_key: str | None = None,
    rt: Any = None,
    **extra: Any,
) -> Completion:
    """Call the LLM and return a normalized Completion."""
    import litellm

    kwargs: dict[str, Any] = {
        "model": model,
        "messages": _sendable(messages),
    }
    kwargs = _with_openrouter_extras(kwargs, model)
    if tools:
        kwargs["tools"] = _sendable(tools)
        kwargs["tool_choice"] = "auto"
    if api_base:
        kwargs["api_base"] = api_base
    if api_key:
        kwargs["api_key"] = api_key
    kwargs = _with_openai_cache_key(kwargs, model)
    if extra:
        from alpi.providers.reasoning import merge_into_kwargs
        kwargs = merge_into_kwargs(kwargs, extra)
    kwargs = _provider_bound(kwargs)

    rt = _runtime(rt)
    max_duration = float(getattr(rt, "stream_max_duration_s", DEFAULT_STREAM_MAX_DURATION_S))
    max_retries = int(getattr(rt, "max_retries", DEFAULT_MAX_RETRIES))
    backoff = float(getattr(rt, "retry_backoff_s", DEFAULT_RETRY_BACKOFF_S))
    plan = str(model).startswith(_PLAN_PREFIX)
    if max_duration > 0 and not plan:
        kwargs.setdefault("timeout", max_duration)

    def _call() -> Any:
        if plan:
            from alpi.providers import chatgpt_responses
            return chatgpt_responses.complete(kwargs)
        # No FD redirect around this call: it would starve Textual's render pipeline of stdout for its whole duration.
        return litellm.completion(**kwargs)

    attempt = 0
    while True:
        started = time.monotonic()
        try:
            response = _bounded(_call, max_duration)
            break
        except Exception as exc:  # noqa: BLE001
            spent = max_duration > 0 and time.monotonic() - started >= max_duration
            _breadcrumb(
                "complete error",
                f"model={model} attempt={attempt} after={_dt(started)} error={type(exc).__name__} "
                f"status={getattr(exc, 'status_code', None) or '-'}",
            )
            if spent or not _retryable(exc) or attempt >= max_retries:
                raise
            attempt += 1
            _backoff_sleep(backoff, attempt)

    if plan:
        done = response
        return Completion(
            content=done["content"], tool_calls=done["tool_calls"],
            input_tokens=done["usage"].prompt_tokens, output_tokens=done["usage"].completion_tokens,
            cost_usd=0.0, raw=done, cached_tokens=_cached_tokens(done["usage"]), cost_source="plan",
            generation_id=done["id"] or None, provider="chatgpt-plan", finish_reason=done["finish_reason"],
        )

    if DEBUG:
        import sys
        print(f"[alpi.llm] finish_reason={response.choices[0].finish_reason!r}",
              file=sys.stderr)
        print(f"[alpi.llm] raw choice={response.choices[0].message}", file=sys.stderr)
    choice = response.choices[0].message
    finish_reason = getattr(response.choices[0], "finish_reason", None)
    usage = getattr(response, "usage", None)

    cost, cost_source = _compute_cost_detail(response, model)
    gen_id, provider = _identity(response)

    raw_calls = getattr(choice, "tool_calls", None) or []
    tool_calls = [
        {
            "id": tc.id,
            "name": tc.function.name,
            "arguments": tc.function.arguments,
        }
        for tc in raw_calls
    ]

    return Completion(
        content=choice.content or "",
        tool_calls=tool_calls,
        input_tokens=getattr(usage, "prompt_tokens", 0) if usage else 0,
        output_tokens=getattr(usage, "completion_tokens", 0) if usage else 0,
        cost_usd=float(cost),
        raw=response,
        cached_tokens=_cached_tokens(usage),
        cache_write_tokens=_cache_write_tokens(usage),
        cache_discount=_cache_discount(usage),
        cost_source=cost_source,
        generation_id=gen_id,
        provider=provider,
        finish_reason=finish_reason,
    )
