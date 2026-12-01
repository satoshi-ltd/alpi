export const MAX_STREAMED_CHARS = 2 * 1024 * 1024;
export const MAX_TOOL_FIELD_CHARS = 64 * 1024;
export const MAX_TURN_TOOLS = 2000;

function capped(current, more) {
  const next = (current ?? '') + (typeof more === 'string' ? more : '');
  return next.length > MAX_STREAMED_CHARS ? next.slice(0, MAX_STREAMED_CHARS) : next;
}

function clip(value, limit = MAX_TOOL_FIELD_CHARS) {
  return typeof value === 'string' && value.length > limit ? value.slice(0, limit) : value;
}

function clipArgs(args) {
  if (args == null || typeof args === 'string') return clip(args);
  try {
    return JSON.stringify(args).length > MAX_TOOL_FIELD_CHARS ? { truncated: true } : args;
  } catch {
    return { truncated: true };
  }
}

export function followedTurn(stub, sessionId) {
  return {
    req: `follow:${sessionId}`,
    at: stub?.at,
    user: stub?.user ?? '',
    attachments: stub?.attachments,
    assistant: '',
    reasoning: '',
    tools: [],
    pending: true,
  };
}

export function applyTurnFrame(turn, frame, ts) {
  const event = frame?.event;
  if (!turn || !event) return turn;
  if (event === 'session_start') {
    return { ...turn, sessionId: frame.session_id ?? turn.sessionId ?? null, runId: frame.run_id ?? turn.runId ?? null };
  }
  if (event === 'assistant_delta') {
    return { ...turn, assistant: capped(turn.assistant, frame.text), reasoningOpen: false };
  }
  if (event === 'reasoning_delta') {
    return { ...turn, reasoning: capped(turn.reasoning, frame.text), reasoningOpen: true };
  }
  if (event === 'tool_start') {
    const tools = [...(turn.tools ?? [])];
    const existing = tools.findIndex((t) => t.tool_id === frame.tool_id);
    const segment = [turn.reasoning, turn.note, turn.assistant].map((s) => (s ?? '').trim()).filter(Boolean).join('\n\n');
    const next = {
      tool_id: frame.tool_id ?? frame.name,
      name: frame.name,
      args: clipArgs(frame.args ?? frame.preview),
      ok: null,
      at: Number.isFinite(frame.started_at) ? frame.started_at : Number.isFinite(ts) ? ts : Date.now() / 1000,
    };
    if (segment) next.reasoning = clip(segment, MAX_STREAMED_CHARS);
    if (existing >= 0) tools[existing] = { ...tools[existing], ...next };
    else if (tools.length < MAX_TURN_TOOLS) tools.push(next);
    return { ...turn, tools, reasoning: '', assistant: '', note: '', reasoningOpen: false };
  }
  if (event === 'tool_calls_pending') {
    const said = (turn.assistant ?? '').trim();
    if (!said) return turn;
    return { ...turn, assistant: '', note: clip([turn.note, said].filter(Boolean).join('\n\n'), MAX_STREAMED_CHARS) };
  }
  if (event === 'tool_state') {
    return {
      ...turn,
      tools: (turn.tools ?? []).map((t) => (t.tool_id === frame.tool_id ? { ...t, ok: frame.ok ?? t.ok, text: clip(frame.text) } : t)),
    };
  }
  if (event === 'tool_end') {
    const endTs = Number.isFinite(ts) ? ts : Date.now() / 1000;
    return {
      ...turn,
      tools: (turn.tools ?? []).map((t) => (t.tool_id === frame.tool_id
        ? {
            ...t,
            ok: frame.ok ?? true,
            output: clip(frame.output),
            duration_s: Number.isFinite(frame.duration_s) ? frame.duration_s : Math.max(0, endTs - (t.at ?? endTs)),
          }
        : t)),
    };
  }
  if (event === 'reasoning_done') {
    const seconds = Number.isFinite(Number(frame.seconds)) && Number(frame.seconds) > 0 ? Number(frame.seconds) : 0;
    return {
      ...turn,
      reasoned_s: (turn.reasoned_s ?? 0) + seconds,
      reasoning_spans: [
        ...(turn.reasoning_spans ?? []).slice(-(MAX_TURN_TOOLS - 1)),
        { seconds, before_tool: (turn.tools ?? []).length },
      ],
      reasoningOpen: false,
    };
  }
  if (event === 'error') {
    return { ...turn, error: typeof frame.text === 'string' && frame.text ? clip(frame.text) : 'The turn failed' };
  }
  if (event === 'reply') {
    const streamed = turn.assistant ?? '';
    if (typeof frame.text !== 'string') return { ...turn, assistant: streamed };
    const clipped = frame.text.endsWith('…') && streamed.trim().length > frame.text.length && streamed.trim().startsWith(frame.text.slice(0, -1));
    return { ...turn, assistant: clipped ? streamed : clip(frame.text, MAX_STREAMED_CHARS) };
  }
  return turn;
}
