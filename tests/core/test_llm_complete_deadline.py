from __future__ import annotations

import threading
import time
from types import SimpleNamespace as NS

import litellm
import pytest

import alpi.llm as llm


def _rt(**over):
    base = dict(stream_max_duration_s=5, max_retries=2, retry_backoff_s=0.0)
    base.update(over)
    return NS(**base)


def _response(text: str = "ok"):
    return NS(
        choices=[NS(message=NS(content=text, tool_calls=None), finish_reason="stop")],
        usage=None,
    )


class Timeout(Exception):
    pass


class ServiceUnavailableError(Exception):
    status_code = 503


class AuthenticationError(Exception):
    status_code = 401


@pytest.fixture
def provider(monkeypatch):
    state = {"calls": [], "script": [], "slept": []}

    def completion(**kwargs):
        state["calls"].append(kwargs)
        step = state["script"].pop(0) if state["script"] else _response()
        if isinstance(step, Exception):
            raise step
        if callable(step):
            return step()
        return step

    monkeypatch.setattr(litellm, "completion", completion)
    monkeypatch.setattr(llm, "_compute_cost_detail", lambda *a, **k: (0.0, "none"))
    monkeypatch.setattr(llm, "_backoff_sleep", lambda base, attempt: state["slept"].append(attempt))
    return state


def _complete(**kw):
    return llm.complete(model="x/y", messages=[{"role": "user", "content": "q"}], **kw)


def test_a_hanging_call_raises_at_the_deadline_and_is_not_retried(provider) -> None:
    release = threading.Event()

    def hang():
        release.wait(5)
        return _response()

    provider["script"] = [hang, hang, hang]
    started = time.monotonic()
    try:
        with pytest.raises(llm.ProviderStreamDeadline, match="exceeded"):
            _complete(rt=_rt(stream_max_duration_s=0.05))
    finally:
        release.set()
    assert time.monotonic() - started < 2
    assert len(provider["calls"]) == 1 and provider["slept"] == []
    assert provider["calls"][0]["timeout"] == 0.05


def test_a_library_timeout_that_used_the_whole_deadline_is_not_retried(provider, monkeypatch) -> None:
    attempts = []

    def library_timeout(call, max_duration):
        attempts.append(max_duration)
        time.sleep(max_duration)
        raise Timeout("request timed out")

    monkeypatch.setattr(llm, "_bounded", library_timeout)
    with pytest.raises(Timeout):
        _complete(rt=_rt(stream_max_duration_s=0.02))
    assert attempts == [0.02] and provider["slept"] == []


def test_a_library_timeout_before_the_deadline_is_retried(provider) -> None:
    provider["script"] = [Timeout("connect timed out"), _response("recovered")]
    assert _complete(rt=_rt()).content == "recovered"
    assert len(provider["calls"]) == 2


def test_a_transient_error_then_a_success_makes_exactly_one_retry(provider) -> None:
    provider["script"] = [ServiceUnavailableError("overloaded"), _response("recovered")]
    assert _complete(rt=_rt()).content == "recovered"
    assert len(provider["calls"]) == 2 and provider["slept"] == [1]


def test_transient_errors_stop_at_max_retries(provider) -> None:
    provider["script"] = [ServiceUnavailableError("overloaded") for _ in range(5)]
    with pytest.raises(ServiceUnavailableError):
        _complete(rt=_rt(max_retries=2))
    assert len(provider["calls"]) == 3 and provider["slept"] == [1, 2]


def test_a_non_transient_error_is_not_retried(provider) -> None:
    provider["script"] = [AuthenticationError("bad key"), _response()]
    with pytest.raises(AuthenticationError):
        _complete(rt=_rt())
    assert len(provider["calls"]) == 1 and provider["slept"] == []


def test_zero_keeps_the_deadline_off_and_a_caller_timeout_wins(provider) -> None:
    _complete(rt=_rt(stream_max_duration_s=0))
    _complete(rt=_rt(stream_max_duration_s=30), timeout=7)
    assert "timeout" not in provider["calls"][0]
    assert provider["calls"][1]["timeout"] == 7


def test_without_rt_the_profile_runtime_config_applies(provider, tmp_home) -> None:
    (tmp_home / "config.yaml").write_text("runtime:\n  stream_max_duration_s: 42\n  max_retries: 0\n")
    provider["script"] = [ServiceUnavailableError("overloaded"), _response()]
    with pytest.raises(ServiceUnavailableError):
        _complete()
    assert len(provider["calls"]) == 1 and provider["calls"][0]["timeout"] == 42


def test_the_call_runs_in_the_callers_context(provider, tmp_path) -> None:
    from alpi import home

    seen = []
    provider["script"] = [lambda: seen.append(home.get_home()) or _response()]
    token = home.set_active_home(tmp_path)
    try:
        _complete(rt=_rt())
    finally:
        home.reset_active_home(token)
    assert seen == [tmp_path]
