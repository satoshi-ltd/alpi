"""delegate — spawn a write-capable sub-agent for bounded work."""

from __future__ import annotations

import contextvars
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from alpi import clock
from alpi import config as cfg_mod
from alpi import llm
from alpi.home import get_home
from alpi.tools import _args as tool_args
from alpi.tools import _policy as _tool_policy
from alpi.tools._budget import apply as _budget_apply
from alpi.tools.base import Tool, ToolResult, failure_payload
from alpi.tools.research import _failed, _visited_line
from alpi.tools import _state as tool_state_mod

MAX_PARALLEL_TASKS = 3


TOOLSET_PRESETS: dict[str, set[str]] = {
    "file": {"read_file", "write_file", "edit_file", "search"},
    "terminal": {"terminal"},
    "web": {"web_search", "web_fetch", "web_extract"},
}

BLOCKED_FOR_DELEGATE: frozenset[str] = frozenset({
    "delegate",
    "memory",
    "schedule",
    "notify",
    "skill",
    "session_search",
    "session_read",
    "email",
    "todo",
})

MAX_STEPS = 30
MAX_STEPS_CAP = 100


def _clamp_steps(raw: int) -> int:
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return MAX_STEPS
    if n <= 0:
        return MAX_STEPS
    return min(n, MAX_STEPS_CAP)


def _system_prompt(workspace: Path | None) -> str:
    ws_block = (
        f"\nWorkspace root: {workspace}\n"
        "Relative paths resolve under this root. Absolute paths go where the goal says.\n"
        if workspace else ""
    )
    return (
        "You are a sub-agent spawned by the main agent to complete a specific goal.\n"
        f"{ws_block}"
        "\nConstraints:\n"
        "- Stay focused on the goal; do not wander off-topic.\n"
        "- Only use the tools in your list. Do not invent tool names.\n"
        "- Write only to paths the goal or context explicitly mentions. Never\n"
        "  touch sensitive system paths (~/.ssh, /etc, credentials, etc.).\n"
        "- Do not assume container-style roots like /workspace/... unless the\n"
        "  goal explicitly gives that path.\n"
        "- Return a concise final summary — the parent only sees your last\n"
        "  reply, not your tool trace.\n"
    )


def _turn_denies(cfg: Any) -> frozenset[str]:
    # The sub-agent runs inside the calling turn: phase write denies and the peer tool policy apply to it too.
    return _tool_policy.profile_denies(cfg)


def _resolve_tools(toolsets: list[str] | None) -> tuple[set[str], list[str]]:
    if not toolsets:
        toolsets = ["file", "web"]
    names: set[str] = set()
    unknown: list[str] = []
    for ts in toolsets:
        preset = TOOLSET_PRESETS.get(ts)
        if preset is None:
            unknown.append(ts)
            continue
        names.update(preset)
    names -= BLOCKED_FOR_DELEGATE
    return names, unknown


class Delegate(Tool):
    call_timeout_exempt = True
    name = "delegate"
    description = (
        "Spawn a write-capable sub-agent to complete a focused goal in an "
        "isolated context. Only the final summary returns to you — the "
        "sub-agent's tool trace never enters your context window.\n"
        "\n"
        "Use when the task would otherwise flood your context with "
        "intermediate data (multi-file refactors, pipelines that chain "
        "fetch + parse + write, skills that generate several output files, "
        "iterative debug loops with test runs). For read-only investigation, "
        "prefer `research`; for a single tool call, just call the tool.\n"
        "\n"
        "`toolsets` picks the capabilities the sub-agent gets:\n"
        "  - file     — read_file, write_file, edit_file, search\n"
        "  - terminal — shell execution\n"
        "  - web      — web_search, web_fetch, web_extract\n"
        "Default: ['file', 'web'].\n"
        "\n"
        "The sub-agent CANNOT call: delegate (no recursion), memory, "
        "skill, schedule, email, session_search, session_read.\n"
        "\n"
        "`tier` picks the sub-agent's model when the profile configures "
        "model tiers:\n"
        "  - fast — mechanical, bounded work (bulk file edits, format "
        "conversions, scripted pipelines, simple fetch+write)\n"
        "  - main — default; anything needing judgment or multi-step "
        "reasoning\n"
        "  - deep — only for genuinely hard reasoning (subtle debugging, "
        "tricky refactors)\n"
        "Unconfigured tiers silently run on the main model, so prefer "
        "`fast` whenever the goal is mechanical.\n"
        "\n"
        "IMPORTANT: the sub-agent knows nothing about your conversation. "
        "Pass every relevant fact (file paths, error messages, decisions, "
        "project structure) via `context`.\n"
        "\n"
        "For independent parallel work, pass `tasks: [{goal, context, "
        "toolsets}]` (up to 3) in ONE call and they run concurrently. "
        "Calling delegate several times in a row runs each call to "
        "completion before the next starts — sequential calls are SERIAL, "
        "never parallel. Each sub-agent is capped at `max_steps` LLM/tool "
        "rounds (default 30): size goals so reads+writes fit, or raise "
        "`max_steps` for bulk file work."
    )
    parameters = {
        "type": "object",
        "properties": {
            "goal": {
                "type": "string",
                "description": (
                    "What to accomplish. Specific and self-contained; "
                    "the sub-agent has no memory of your chat. Required "
                    "unless `tasks` is set."
                ),
            },
            "context": {
                "type": "string",
                "description": (
                    "Background: file paths, constraints, prior decisions, "
                    "relevant project structure. More specific = better results."
                ),
            },
            "toolsets": {
                "type": "array",
                "items": {"type": "string", "enum": ["file", "terminal", "web"]},
                "description": (
                    "Capabilities the sub-agent gets. Default: ['file', 'web']."
                ),
            },
            "tier": {
                "type": "string",
                "enum": ["fast", "main", "deep"],
                "default": "main",
                "description": (
                    "Model tier for the sub-agent. fast = mechanical bounded "
                    "work, main = default, deep = hard reasoning only."
                ),
            },
            "tasks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "goal": {"type": "string"},
                        "context": {"type": "string"},
                        "toolsets": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "tier": {
                            "type": "string",
                            "enum": ["fast", "main", "deep"],
                        },
                    },
                    "required": ["goal"],
                },
                "description": (
                    f"Up to {MAX_PARALLEL_TASKS} independent sub-agent "
                    "tasks to run in parallel. Mutually exclusive with "
                    "top-level goal/context/toolsets."
                ),
            },
            "max_steps": {
                "type": "integer",
                "description": (
                    f"LLM/tool-round ceiling per sub-agent (default {MAX_STEPS}, "
                    f"max {MAX_STEPS_CAP}). Raise for bulk file work where "
                    "reads+writes exceed the default."
                ),
            },
        },
    }

    def run(
        self,
        goal: str = "",
        context: str = "",
        toolsets: list[str] | None = None,
        tier: str = "main",
        tasks: list[dict] | None = None,
        max_steps: int = 0,
    ) -> ToolResult:
        steps = _clamp_steps(max_steps)
        if not tasks and not goal:
            return ToolResult(
                ok=False, output="",
                error="'goal' required when not using 'tasks'",
            )
        from alpi import parked
        waited = parked.asked_here()
        result = self._run_batch(tasks, steps) if tasks else self._run_single(goal, context, toolsets, tier, steps)
        if waited or not parked.asked_here():
            return result
        if result.ok:
            return ToolResult(ok=True, output=f"{result.output}\n\n{parked.SUBAGENT_PARKED}")
        return ToolResult(ok=False, output=result.output, error=f"{result.error}\n\n{parked.SUBAGENT_PARKED}")

    def _run_batch(self, tasks: list[dict], max_steps: int = 0) -> ToolResult:
        if len(tasks) > MAX_PARALLEL_TASKS:
            return ToolResult(
                ok=False, output="",
                error=f"max {MAX_PARALLEL_TASKS} parallel tasks; got {len(tasks)}",
            )
        for i, t in enumerate(tasks):
            if not isinstance(t, dict) or not t.get("goal"):
                return ToolResult(
                    ok=False, output="",
                    error=f"task {i} missing 'goal'",
                )

        parent_emit = tool_state_mod.get_emit()
        parent_interrupt = tool_state_mod.get_interrupt_getter()
        parent_usage = tool_state_mod.get_usage_sink()
        parent_tally = tool_state_mod.get_turn_usage_ref()
        from alpi.host.connection_context import current
        parent_connection = current()
        total = len(tasks)

        def _worker(idx: int, task: dict) -> ToolResult:
            tool_state_mod.set_interrupt_getter(parent_interrupt)
            tool_state_mod.set_usage_sink(parent_usage)
            tool_state_mod.adopt_turn_usage(parent_tally)
            label = f"[{idx + 1}/{total}]"
            tag = task.get("goal", "")[:30]

            def _prefixed(msg: str, error: bool = False,
                          _p: str = label, _tag: str = tag,
                          _outer: Any = parent_emit) -> None:
                if _outer is not None:
                    _outer(f"{_p} {_tag} · {msg}", error)

            tool_state_mod.set_emit(_prefixed)
            from alpi.host.connection_context import use
            with use(parent_connection):
                return self._run_single(
                    task["goal"],
                    task.get("context", ""),
                    task.get("toolsets"),
                    task.get("tier", "main"),
                    max_steps,
                )

        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL_TASKS, total)) as ex:
            contexts = [contextvars.copy_context() for _task in tasks]
            futures = [
                ex.submit(contexts[idx].run, _worker, idx, task)
                for idx, task in enumerate(tasks)
            ]
            results = [future.result() for future in futures]

        parts: list[str] = []
        for i, (task, r) in enumerate(zip(tasks, results)):
            body = r.output if r.ok else f"[failed: {r.error}]"
            parts.append(f"## Task {i + 1}: {task['goal']}\n\n{body}")
        output = "\n\n---\n\n".join(parts)
        if not any(r.ok for r in results):
            return ToolResult(ok=False, output=output, error=f"all {total} delegated tasks failed: {results[0].error}")
        return ToolResult(ok=True, output=output)

    def _run_single(
        self,
        goal: str,
        context: str = "",
        toolsets: list[str] | None = None,
        tier: str = "main",
        max_steps: int = 0,
    ) -> ToolResult:
        step_cap = _clamp_steps(max_steps)
        from alpi.tools import execute, schemas as all_schemas

        tier = (tier or "main").strip().lower()
        if tier not in ("fast", "main", "deep"):
            return ToolResult(
                ok=False, output="",
                error=f"unknown tier: {tier!r}. Use fast, main, or deep.",
            )
        tool_names, unknown = _resolve_tools(toolsets)
        if unknown:
            return ToolResult(
                ok=False, output="",
                error=f"unknown toolset(s): {unknown}. "
                      f"Available: {sorted(TOOLSET_PRESETS)}",
            )
        if not tool_names:
            return ToolResult(
                ok=False, output="",
                error="no tools resolved from toolsets — sub-agent needs at least one",
            )

        cfg = cfg_mod.load(get_home())
        call_kwargs = cfg_mod.resolve_model(cfg, tier=tier)
        deny_tools = _turn_denies(cfg)

        tools_schema = [
            s for s in all_schemas(deny=deny_tools)
            if s.get("function", {}).get("name") in tool_names
        ]

        user_content = goal if not context else f"{goal}\n\n# Context\n\n{context}"
        # In the user message, not the system prompt: the date changes daily and the system text is the cached prefix.
        user_content = f"{user_content}\n\n{clock.now_block()}"
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": _system_prompt(cfg.workspace_path)},
            {"role": "user", "content": user_content},
        ]

        from alpi import ledger

        iteration = 0
        final_text = ""
        notes: list[str] = []
        gathered: list[tuple[str, str]] = []
        while iteration < step_cap:
            if tool_state_mod.is_interrupted():
                return ToolResult(ok=True, output=(
                    "[delegate: interrupted by user before completing]"
                ))
            try:
                ledger.check(get_home(), cfg.budget)
            except ledger.BudgetExceeded as e:
                return ToolResult(ok=False, output="", error=str(e))
            iteration += 1
            prefix = f"step {iteration}/{step_cap}"
            tool_state_mod.emit_state(prefix)
            try:
                out = llm.complete(
                    messages=messages, tools=tools_schema, rt=cfg.runtime, **call_kwargs
                )
            except Exception as e:  # noqa: BLE001
                return _failed("delegate", "LLM call", e, notes, gathered)
            tool_state_mod.record_completion_usage(out)

            content = out.content or ""
            tool_calls = out.tool_calls or []
            if tool_calls and content.strip():
                notes.append(content.strip())

            decoded_args = [
                tool_args.prepare(tc["name"], tc.get("arguments"))
                for tc in tool_calls
            ]
            from alpi.tools import _batch as tool_batch
            kept, batch_note = tool_batch.bounded(tool_calls, decoded_args)
            cut_last = getattr(out, "finish_reason", None) == "length" and bool(kept) and kept[-1] == len(tool_calls) - 1
            tool_calls = [tool_calls[i] for i in kept]
            decoded_args = [decoded_args[i] for i in kept]
            cut_index = len(tool_calls) - 1 if cut_last else -1
            assistant_msg: dict[str, Any] = {"role": "assistant", "content": content}
            if tool_calls:
                assistant_msg["tool_calls"] = [
                    {"id": tc["id"], "type": "function",
                     "function": {"name": tc["name"],
                                  "arguments": tool_args.wire(tc.get("arguments"), call_args)}}
                    for tc, (call_args, _) in zip(tool_calls, decoded_args)
                ]
            messages.append(assistant_msg)

            if not tool_calls:
                final_text = content
                break

            outer_emit = tool_state_mod.get_emit()

            def _prefixed(label: str, error: bool = False,
                          _outer: Any = outer_emit, _p: str = prefix) -> None:
                if _outer is not None:
                    _outer(f"{_p} · {label}", error)

            tool_state_mod.set_emit(_prefixed)
            try:
                for i, tc in enumerate(tool_calls):
                    if tool_state_mod.is_interrupted():
                        return ToolResult(ok=True, output=(
                            "[delegate: interrupted by user mid-task]"
                        ))
                    name = tc["name"]
                    if name not in tool_names:
                        payload = (
                            f"ERROR: tool '{name}' is not available in this "
                            f"sub-agent's toolsets"
                        )
                    else:
                        args, args_error = decoded_args[i]
                        if args_error is None:
                            result = execute(name, args, deny=deny_tools)
                        else:
                            result = ToolResult(ok=False, output="", error=tool_args.refusal(
                                name, args_error, cut=i == cut_index,
                            ))
                        payload = result.output if result.ok else failure_payload(result)
                        payload = _budget_apply(name, payload)
                        from alpi.tools._sanitizer import sanitize_tool_payload
                        payload = sanitize_tool_payload(name, payload, is_error=not result.ok)
                        if result.ok:
                            gathered.append((_visited_line(name, args), payload))
                    messages.append({
                        "role": "tool", "tool_call_id": tc["id"],
                        "name": name, "content": payload,
                    })
            finally:
                tool_state_mod.set_emit(outer_emit)
            if batch_note:
                messages.append({"role": "user", "content": batch_note})

        if not final_text:
            try:
                ledger.check(get_home(), cfg.budget)
            except ledger.BudgetExceeded as e:
                return ToolResult(ok=False, output="", error=str(e))
            tool_state_mod.emit_state("writing summary…")
            messages.append({
                "role": "user",
                "content": (
                    f"You've used your {step_cap}-step budget. Stop working "
                    "and write your final summary now with what you accomplished. "
                    "Do not call any tools."
                ),
            })
            try:
                out = llm.complete(messages=messages, rt=cfg.runtime, **call_kwargs)
                final_text = out.content or ""
            except Exception as e:  # noqa: BLE001
                return _failed("delegate", "synthesis", e, notes, gathered)
            tool_state_mod.record_completion_usage(out)
            if not final_text:
                final_text = f"[delegate: {step_cap}-step budget exhausted, no summary]"
        return ToolResult(ok=True, output=final_text)


TOOL = Delegate
