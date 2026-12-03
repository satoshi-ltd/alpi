export function modelLabel(model) {
  if (typeof model !== "string") return "";
  const segments = model.trim().split("/").filter(Boolean);
  return segments.length ? segments[segments.length - 1] : "";
}

export function distinctModelLabels(ids) {
  const counts = {};
  for (const id of ids) counts[modelLabel(id)] = (counts[modelLabel(id)] ?? 0) + 1;
  return Object.fromEntries(ids.map((id) => [id, counts[modelLabel(id)] === 1 ? modelLabel(id) : id.split('/').slice(1).join('/') || id]));
}

const PROVIDER_NAMES = {
  openrouter: "OpenRouter",
  anthropic: "Anthropic",
  openai: "OpenAI",
  ollama: "Ollama",
  ollama_chat: "Ollama",
  groq: "Groq",
  "chatgpt-plan": "ChatGPT plan",
  gemini: "Google",
};

export function modelProvider(model) {
  if (typeof model !== "string") return "";
  const segments = model.trim().split("/").filter(Boolean);
  if (segments.length < 2) return "";
  return PROVIDER_NAMES[segments[0].toLowerCase()] ?? segments[0];
}

export const PLAN_BUDGET_HINT = "ChatGPT plan turns are not counted.";

export function runsOnPlan(model) {
  return typeof model === "string" && model.trim().toLowerCase().startsWith("chatgpt-plan/");
}

export const CHATGPT_USAGE_URL = "https://chatgpt.com/settings/usage";

export const PROFILE_MODEL = "Profile model";
