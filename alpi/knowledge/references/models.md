# Models answer pack

alpi works with any model speaking the OpenAI tool-calling protocol via LiteLLM, but not every model is a good agent. What matters is tool-calling discipline across long sessions, not chat benchmark scores.

## Answer directly

- Tool-heavy profile -> strong tool-calling/router model (see Good primary routers).
- Cheap background work -> cheaper service model, only if the task is low-risk.
- Local/private -> capable local model; warn that weak local tool calling breaks multi-step workflows.
- Fallback models: stored in config, but do not promise automatic runtime escalation unless the installed version explicitly implements it.

## What matters

For skill-heavy profiles, quality shows up in routing:

- noticing a skill exists before reaching for generic tools,
- calling `skill(action="view", name=...)` with the right name,
- preserving tool schemas across long chains,
- passing correct params to `terminal`, `db`, `memory`, `session_search`,
- recovering when a tool result says a skill is inactive or invalid.

A cheap model can be excellent for status checks yet a bad primary for a many-skill profile.

**Two different hazards, often confused.** A *floating id* redirects: `~vendor/model-latest` resolves to whatever the vendor ships next, so the agent changes underneath a running fleet with no config change and no notice. On OpenRouter every alias carries the `~` prefix, which makes them easy to refuse. A *preview or experimental id* carries a different risk: its endpoint can be withdrawn, and withdrawal is a hard failure rather than a silent swap. Some carry a dated snapshot in `canonical_slug` and some, like `deepseek/deepseek-v3.2-exp`, repeat the id instead, which tells you the id is not visibly pinned but not what it will resolve to tomorrow. Neither hazard is diagnosed by the substring alone: `alias_target` is the reliable test for redirection, a dated `canonical_slug` is evidence of pinning, and the absence of one is only the absence of that evidence. Prefer a dated snapshot; accept an experimental one only where losing it is survivable.

**The advertised context is not your input budget.** A slug's headline window is the ceiling of its best endpoint, and most of these models are also served by 256K endpoints, so the window you actually get depends on routing. Separately, alpi does not offer the whole window as input: `alpi/providers/openrouter_models.yaml` holds a per-model input limit that reserves a reply margin, and `ctx_window` uses that number. Expect the usable figure to be below the advertised one on both counts.

The tables below use **OpenRouter routes** as the primary ID. Native routes also work for Anthropic, OpenAI, Gemini and Groq if you have those provider keys — see the Native routes section at the bottom.

## Good primary routers

For profiles with many skills, persistent memory, database state, shell commands, or important side effects. Availability and provider names move; check the catalog if exact availability matters.

| Model | OpenRouter ID | Notes |
|---|---|---|
| DeepSeek V4.1 Flash | `deepseek/deepseek-v4.1-flash` | **The alpi team's recommended default.** Low cache-read price, suits an agent whose system prompt is large and stable. Text and image input, up to 1M context. First by weekly tokens among tool-capable models on OpenRouter (read 2026-10-21); released 2026-09-10 and not yet scored on the agentic index. |
| DeepSeek V4.1 Flash 1017 | `deepseek/deepseek-v4.1-flash-1017` | The 2026-10-17 build of V4.1 Flash. Text and image input, 1M context, $0.15 / $0.60 per MTok (V4.1 Flash is $0.06 / $0.12). Third by weekly tokens among tool-capable models (read 2026-10-21); not evaluated against V4.1 Flash. |
| GLM 5.3 Flash | `z-ai/glm-5.3-flash` | Highest published agentic index of the cheap tier (Artificial Analysis, via OpenRouter, read 2026-09-11); up to 1.25M context, image and video in. Reasoning is mandatory and defaults to `max`, with `low` and `high` also accepted — set `model_reasoning.effort` deliberately. |
| DeepSeek V4 Flash 0731 | `deepseek/deepseek-v4-flash-0731` | Text only, up to 1.25M context, served by a large number of providers. Eleventh by weekly tokens among tool-capable models on OpenRouter (read 2026-10-21). |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5.5` | Premium daily driver; strongest tool discipline at this tier. $2 / $10 per MTok, 1M. |
| MiMo V2.6 Pro | `xiaomi/mimo-v2.6-pro` | Pro tier of MiMo V2.6. Text, image, video and audio in, 1M context, $0.43 / $0.87 per MTok. |
| MiniMax M3.1 Flash | `minimax/minimax-m3.1-flash` | MiniMax's cheap tier. Text, image and video in, 1M context, $0.15 / $0.60 per MTok. |
| Hy4 Flash | `tencent/hy4-flash` | Tencent's cost-efficient Hy4 variant. Text and image in, 1M context, $0.07 / $0.28 per MTok; second by weekly tokens among tool-capable models (read 2026-12-03). |
| Kimi K3.1 Pro | `moonshotai/kimi-k3.1-pro` | Moonshot's open-weight flagship. Text, image and video in, 1M context, $0.25 / $8.80 per MTok; eighth by weekly tokens (read 2026-12-03). |

Pick one for a skill-heavy profile: start with DeepSeek V4.1 Flash, the alpi team's recommendation; move to Sonnet 5.5 when budget allows and tool discipline matters more than price. `deepseek/deepseek-v4-pro-0813` is the pro tier (2026-08 build); the alpi team recommends the flash tier for cost and quality.

## Vision route

`deepseek/deepseek-v4-flash-vision-exp` is the current DeepSeek experimental
vision route on OpenRouter. Configure it as the Vision model when the main model
is text-only: it is used by `read_image` and browser screenshot analysis, not by
ordinary chat turns or inline chat attachments. Experimental aliases can move;
clear the override to fall back to the profile model.

## Cheap service turns

For scheduled-job turns, heartbeats, summaries, simple lookups, low-risk commands. Not for creating/debugging skills.

| Model | OpenRouter ID | Notes |
|---|---|---|
| DeepSeek V4.1 Flash | `deepseek/deepseek-v4.1-flash` | Recommended default for service turns too; cheap cache read when the prompt is large and mostly unchanged. |
| DeepSeek V4 Flash 0731 | `deepseek/deepseek-v4-flash-0731` | Cheapest model with a real agentic score; 1.25M context, broad provider support. |
| MiMo V2.6 Flash | `xiaomi/mimo-v2.6-flash` | Budget sibling to MiMo V2.6 Pro; 1M context, text, image, video and audio in, $0.14 / $0.28 per MTok. |
| Claude Haiku 5.5 | `anthropic/claude-haiku-5.5` | Cheap, fast, reasoning support, 1M context. $0.10 / $0.50 per MTok. |
| GPT-6 Luna | `openai/gpt-6-luna` | Cheapest OpenAI tier ($0.10 / $0.50 per MTok, cached $0.01, 1.05M); mechanical, high-volume turns only. |

## High-stakes engineering

When a wrong tool call is expensive: refactors, code review, long debugging, schema changes, release work.

| Model | OpenRouter ID | Notes |
|---|---|---|
| Claude Fable 5.2 | `anthropic/claude-fable-5.2` | Ceiling: Anthropic's most capable widely released model ($8 / $40 per MTok, cached $0.20, 1M). |
| Claude Opus 5.5 | `anthropic/claude-opus-5.5` | Flagship for agentic coding ($4 / $20 per MTok, 1M); thinking cannot be turned off, default effort `medium`. |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5.5` | Best daily premium balance for coding-heavy profiles. |
| GPT-6.2 Astra | `openai/gpt-6.2-astra` | OpenAI flagship ($8 / $40 per MTok, cached $0.40, 1.05M). |
| GPT-6.2 Sol | `openai/gpt-6.2-sol` | OpenAI's recommended balance ($2 / $10 per MTok, cached $0.10, 1.05M), strong at coding. OpenAI's 1.05M is input plus output; on the native route alpi budgets against LiteLLM's ~922K input share, through OpenRouter against ~1.017M. |
| Nemotron 3 Super | `nvidia/nemotron-3-super-120b-a12b` | Open-weight engineering option; 256K context. |

## Local/private profiles

"Best" means best inside the local model ecosystem (Ollama, llama.cpp, vLLM), not best overall. The curated catalog does not pin specific local IDs — the field moves fast and the right pick depends on VRAM. Choose from current Qwen-coder, Gemma, codestral, or Mistral families. Expect more prompt sensitivity than cloud frontier models and tighter context windows.

On an Ollama endpoint alpi asks for the context size itself on every request and budgets against the same number: the `PARAMETER num_ctx` of the model's Modelfile when it has one, otherwise the model's maximum capped at 32,768 tokens. A model whose Modelfile sets nothing therefore runs at 32K even if it supports 128K or more; to give it a larger window, create a model with `PARAMETER num_ctx <size>` (`ollama create`) and select that one. alpi's own prompt and tool list take several thousand tokens, so a model limited to 4K or 8K cannot run a profile.

For privacy-constrained work that needs more headroom than the hardware allows: `nvidia/nemotron-3-super-120b-a12b` (256K) or `deepseek/deepseek-v4-pro-0813` (1M) — not local, but no proprietary frontier dependency.

## Native routes

When the user has ANTHROPIC_API_KEY or OPENAI_API_KEY, native routes work and usually mean lower latency.

| Provider | OpenRouter route | Native route |
|---|---|---|
| Anthropic | `anthropic/claude-fable-5.2` | `claude-fable-5-2` (hyphens, not dots) |
| Anthropic | `anthropic/claude-opus-5.5` | `claude-opus-5-5` |
| Anthropic | `anthropic/claude-sonnet-5.5` | `claude-sonnet-5-5` |
| Anthropic | `anthropic/claude-haiku-5.5` | `claude-haiku-5-5` |
| OpenAI | `openai/gpt-6.2-astra` | `gpt-6.2-astra` |
| OpenAI | `openai/gpt-6.2-sol` | `gpt-6.2-sol` |
| OpenAI | `openai/gpt-6.1-terra` | `gpt-6.1-terra` |
| OpenAI | `openai/gpt-6-luna` | `gpt-6-luna` |

With GEMINI_API_KEY the picker offers `gemini/gemini-4-carbon` (Google's strongest reasoning model), `gemini/gemini-4-neon`, `gemini/gemini-4-hydrogen` (everyday coding and agent work) and `gemini/gemini-3.5-flash-lite` (cheap, high volume), all with a 1M window; `model_reasoning.effort` sets their thinking level. With GROQ_API_KEY it offers `groq/openai/gpt-oss-120b` and `groq/openai/gpt-oss-20b`, 131K each. Read against Google's and Groq's model and deprecation pages on 2026-11-27: Gemini 2.0 Flash is shut down, Gemini 2.5 Pro and 2.5 Flash shut down on 2026-12-01 and Google then answers those ids with a different model, and the Llama, Qwen, DeepSeek and Kimi ids Groq used to serve are gone. A profile pinned to one of them needs a new model.

A profile can also run on the owner's ChatGPT plan instead of an API key: `alpi chatgpt login` (or `alpi setup -> Model -> ChatGPT plan`) opens OpenAI's Sign in with ChatGPT in the browser of the machine that runs it, and the account's models are then offered as `chatgpt-plan/<model>` everywhere. Usage counts against the plan (shared with every other app on it) and is recorded at no cost; a reached limit stops the turn and points at https://chatgpt.com/settings/usage. `alpi chatgpt status` shows the account and models, `alpi chatgpt logout` ends it. Each profile signs in separately. You cannot sign in for the user: tell them where. In the desktop app or on the phone: Profile settings -> Providers -> ChatGPT plan -> Continue with ChatGPT (the phone asks them to paste the address the browser ends on, because OpenAI answers at 127.0.0.1). The first sign-in shows "You're using your ChatGPT plan" until they dismiss it, and the model picker offers Manage usage, which opens ChatGPT's usage settings (on desktop beside the ChatGPT plan heading of the picker; the account view under Providers always has it). On a server without a browser: `alpi chatgpt login --paste`. An OpenAI API key (`openai/<model>`) is a separate provider and keeps working. On the plan alpi cannot turn prompt caching on (OpenAI refuses its cache options there), so cached tokens are usually few. Never copy one profile's `secrets/chatgpt.json` into another: the tokens rotate and the copies end each other; the other profile signs in itself.

Checked against LiteLLM's price map and OpenRouter on 2026-11-19. Superseded but still served (a profile that pins one keeps working; never change a profile's model yourself): Claude Fable 5 and 5.1, Opus 5, Opus 4.8, Sonnet 5; GPT-6 Astra (replaced by GPT-6.2 Astra), GPT-6 Sol and GPT-6.1 Sol (replaced by GPT-6.2 Sol) and GPT-5.6 Sol/Terra/Luna. Claude refuses a forced tool call whenever it thinks (always on Fable, Opus 5.5 and Sonnet 5.5; on any Claude with an effort set), and alpi never forces one then.

## Prompt caching

Caching is transparent and fail-safe: unsupported providers/models receive the normal request. LiteLLM adds an explicit marker only where supported and needed (Anthropic, also through OpenRouter); a direct OpenAI model at OpenAI's own endpoint gets none, because OpenAI caches the stable prefix by itself and the marker would switch that off; a direct Gemini model gets none either, because Gemini 2.5 and later cache the prefix by themselves and the marker would create a separately billed cache object; OpenRouter also receives a hashed stable conversation `session_id` (never raw profile/session/peer/workgroup/job identifiers). Provider telemetry differs: zero is a measured miss, missing fields mean unknown (`no provider cache data`), not zero. Native Anthropic, OpenRouter/DeepSeek, and other routes therefore execute the same way but may expose different counts, discount, or cost precision.

The stable system prompt is the cacheable prefix; fresh clock/workgroup/skill/relay context rides each user turn so ordinary growth is append-only. First contact, model/tools/system changes, compaction, resume, reset, or edit-and-resend can legitimately cool/rewrite the prefix. Inspect `/status` and `alpi digest`; only provider-reported cost is invoice-grade, so reconcile against the provider dashboard.

## Avoid as primary skill router

Usable as workers, not the main model for a skill-dependent profile:

- Nano-class: miss the skill index, skip `skill(action="view")`, fill params loosely. Low-risk mechanical turns only.
- Free-tier: rate limits and provider variability break tool loops mid-turn. Smoke tests, not daily automation.
- Small local models without proven tool calling: ok for privacy-constrained short tasks, poor for multi-tool routing.
- Wrapper-unstable models: avoid even with strong benchmarks; agents fail at integration boundaries first.

## Production setups

One primary model per profile; split roles across profiles (picks per tier in the tables above). Dynamic routing is opt-in via config: `tiers.fast` runs bounded side-work (compaction, memory reviewer, `research(depth=fast)`, `delegate(tier=fast)`, scheduled jobs with `tier: fast`), `tiers.deep` runs `research(depth=deep)` / `delegate(tier=deep)` plus the once-per-turn reactive escalation (3 consecutive tool failures or an empty reply; effort raised to high on the same model first when it was lower, blocked past 80% of the daily budget), and `fallback_models` is the availability chain when the active model fails before producing any output (edit it in `alpi setup → Routing models → Fallback models`, in the apps' profile settings under Fallbacks, or `host.config.set_field` with a list; see config.md). Unconfigured tiers resolve to the main model. Provider dashboards are a weak signal at best (biased by defaults/price/rate limits), and only when they reflect tool-heavy use, not chat benchmarks.

## Switching model

- `alpi setup` -> Model / Provider -> pick provider, pick model.
- `/model` slash command inside the TUI.
- Edit `model:` in `~/.alpi/config.yaml` or `~/.alpi/profiles/<name>/config.yaml`.

Per-profile: `alpi -p work` can run Sonnet 4.6 while `alpi -p personal` runs MiMo V2.6 Flash.

## Keeping the catalog current

- `python3 scripts/refresh_models.py` regenerates `alpi/providers/openrouter_models.yaml` (OpenRouter id -> safe input limit) from `https://openrouter.ai/api/v1/models` and `alpi/providers/native_models.yaml` (LiteLLM's full entry for each curated OpenAI, Anthropic, Google and Groq model and each newer OpenAI or Anthropic chat model the bundled map lacks) from LiteLLM's public price map, and lists native chat models the curated list does not offer.
- alpi registers `native_models.yaml` into LiteLLM for any model LiteLLM's own map lacks, and LiteLLM uses the map it ships (`LITELLM_LOCAL_MODEL_COST_MAP=True` by default; `False` downloads the latest at start). A model the curated list names therefore always has its window, cost and vision, online or not.
- The same refresh writes `alpi/providers/openrouter_meta.yaml` (input modes and price per million tokens per OpenRouter model) and `common/modelCatalog.mjs`, which the apps' model picker reads to show each model's provider, context, input modes and price; `--catalog` regenerates only the client file.
- `alpi/providers/curated_models.yaml` (picker list for OpenAI, Anthropic, Google, Groq and OpenRouter) is edited by hand; its OpenAI and Anthropic lists are mirrored in `mobile/src/lib/curatedModels.js`. The refresh stops when a curated OpenAI, Anthropic, Google or Groq id has no window or price in LiteLLM's map.
- Usage ranking of tool-capable models: `https://openrouter.ai/api/v1/models?sort=top-weekly&supported_parameters=tools`; `https://openrouter.ai/rankings` is the web page. `category=` has no agents or tools value and barely changes the top, so omit it. Usage shows what to evaluate, not tool-calling quality.
- The Anthropic, OpenAI, Google and Groq pickers carry only current models.

## Related topics

- Model config keys: `config`
- Skills and tool routing: `skills`
- Provider setup: `install`
