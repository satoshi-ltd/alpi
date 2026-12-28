# Model recommendations

alpi works with any model that speaks the OpenAI tool-calling protocol
via LiteLLM, but **not every model is a good agent**. The important
question is not "what scores highest on a benchmark?" but "what model
keeps choosing the right tool after 20 turns, with memory, skills,
shell commands, browser calls, and user-specific state in context?"

Use this page as a practical selector. Prices, context windows, and
provider wrappers move quickly; re-check them every 2-3 months.

Last updated: **2026-10-07** (Anthropic and OpenAI ids, windows and prices checked that day against the providers' model and pricing pages).

## What matters for alpi

For skill-heavy profiles, model quality mostly shows up in routing:

- noticing that a skill exists before reaching for generic tools,
- calling `skill(action="view", name=...)` with the right name,
- preserving tool schemas across long chains,
- passing the right parameters to `terminal`, `db`, `memory`, and
  `session_search`,
- recovering when a tool result says a skill is inactive or invalid.

A cheap model can be excellent for status checks and short commands
while still being a bad primary model for a profile with many skills.

## External usage signal

Public provider dashboards can be useful when they show model use in
tool-heavy agent workloads rather than chat-only benchmarks. Treat
that data as a weak signal, not a ranking: defaults, price, rate
limits, regional availability, and provider wrappers all bias usage.

OpenRouter's public leaderboard for the week ending 2026-09-28 put
DeepSeek V4.1 Flash first by tokens processed (about 20.8T), ahead of a
stealth model, with GLM 5.3 Flash third, DeepSeek V4 Flash 0731 sixth
and the new MiMo V2.6 Flash seventh. It ranks adoption, not quality, it
counts only traffic the caller did not mark private, and a single
large application can move a row several places.

## Two hazards, often confused

A **floating id** redirects. `~vendor/model-latest` resolves to whatever the
vendor ships next, so the agent changes underneath a running fleet with no
config change and no notice. On OpenRouter every alias carries the `~` prefix,
which makes them easy to refuse; `alias_target` in the models API confirms it.

A **preview or experimental id** carries a different risk: its endpoint can be
withdrawn, and that is a hard failure rather than a silent swap. Some carry a dated
snapshot in `canonical_slug`; others, like `deepseek/deepseek-v3.2-exp`, repeat
the id instead, which tells you the id is not visibly pinned but not what it
will resolve to tomorrow. The substring `exp` or `preview` alone does not tell
you which case you are in: `alias_target` is the reliable test for redirection,
a dated `canonical_slug` is evidence of pinning, and its absence is only the
absence of that evidence.

Prefer dated snapshots. Accept an experimental route only where losing it is
survivable, as with the vision route below.

## The advertised context is not your input budget

A slug's headline window is the ceiling of its best endpoint. Most of the
models here are also served by 256K endpoints, so the window you actually get
depends on routing. Narrowing the provider list reduces that spread, though a
single provider can publish several endpoints of its own, so it buys less
variance rather than a guaranteed window.

Separately, alpi does not offer the whole window as input. The per-model input
limit in `alpi/providers/openrouter_models.yaml` reserves a reply margin —
capped at 32,768 tokens, at the provider's own maximum output, and at a
quarter of the window, whichever is smallest — and `ctx_window` uses that
number to decide when to compact. Expect the usable figure to sit below the
advertised one on both counts.

## Pick by workload

The tables below use **OpenRouter routes** as the primary ID — a
single OPENROUTER_API_KEY covers every entry, and several picks
(MiMo, DeepSeek, MiniMax, Nemotron) only ship via
OpenRouter. For Anthropic and OpenAI you can also use **native
routes** if you have those provider keys; the convention is shown
under the tables.

### Skill router / long tool chains

Use these when the profile has many skills, persistent memory,
stateful tools, or real side effects. This is the default category for
daily interactive alpi use.

| Model | OpenRouter ID | Why |
|---|---|---|
| **DeepSeek V4.1 Flash** | `deepseek/deepseek-v4.1-flash` | **The alpi team's recommended default.** Low cache-read price, which suits an agent whose system prompt is large and stable. Text and image input, up to 1M context. First by weekly tokens among tool-capable models on OpenRouter (read 2026-10-21); released 2026-09-10 and not yet scored on the agentic index. |
| **DeepSeek V4.1 Flash 1017** | `deepseek/deepseek-v4.1-flash-1017` | The 2026-10-17 build of V4.1 Flash. Text and image input, 1M context, $0.15 / $0.60 per MTok (V4.1 Flash is $0.05 / $0.48). Third by weekly tokens among tool-capable models (read 2026-10-21); not evaluated against V4.1 Flash. |
| **GLM 5.3 Flash** | `z-ai/glm-5.3-flash` | Highest published agentic index of the cheap tier (Artificial Analysis, via OpenRouter, read 2026-09-11); up to 1.25M context, image and video input. Reasoning is mandatory and defaults to `max`; `low` and `high` are also accepted, so set `model_reasoning.effort` deliberately. |
| **DeepSeek V4 Flash 0731** | `deepseek/deepseek-v4-flash-0731` | Text only, up to 1.25M context, served by a large number of providers. Eleventh by weekly tokens among tool-capable models on OpenRouter (read 2026-10-21). |
| **Claude Sonnet 5.5** | `anthropic/claude-sonnet-5.5` | Premium daily driver; strongest tool discipline and coding judgement at this tier. $2 / $10 per MTok, 1M context. |
| **MiMo V2.6 Pro** | `xiaomi/mimo-v2.6-pro` | Pro tier of MiMo V2.6. Text, image, video and audio input, 1M context, $0.43 / $0.87 per MTok. |
| **MiniMax M3.1 Flash** | `minimax/minimax-m3.1-flash` | MiniMax's cheap tier. Text, image and video input, 1M context, $0.15 / $0.60 per MTok. |
| **Hy4 Flash** | `tencent/hy4-flash` | Tencent's cost-efficient Hy4 variant. Text and image input, 1M context, $0.07 / $0.28 per MTok. Second by weekly tokens among tool-capable models on OpenRouter (read 2026-12-03). |
| **Kimi K3.1 Pro** | `moonshotai/kimi-k3.1-pro` | Moonshot's open-weight flagship. Text, image and video input, 770K context on OpenRouter, $0.25 / $8.10 per MTok. Eighth by weekly tokens among tool-capable models (read 2026-12-03). |

If you can only choose one model for a skill-heavy profile, start with
DeepSeek V4.1 Flash, the alpi team's recommendation. Move to Sonnet 5.5
when budget allows and tool discipline matters more than price.
`deepseek/deepseek-v4-pro-0813` is the pro tier (2026-08 build); the alpi
team recommends the flash tier for cost and quality.

### Cheap service turns

Use these for high-volume service turns, heartbeats, summaries, simple
lookups, and low-risk commands. They are not the first choice for
creating or debugging skills.

| Model | OpenRouter ID | Why |
|---|---|---|
| **DeepSeek V4.1 Flash** | `deepseek/deepseek-v4.1-flash` | Recommended default for service turns too; cheap cache read when the prompt is large and barely changes between turns. |
| **DeepSeek V4 Flash 0731** | `deepseek/deepseek-v4-flash-0731` | Cheapest model with a real agentic score; 1.25M context and broad provider support. |
| **MiMo V2.6 Flash** | `xiaomi/mimo-v2.6-flash` | Budget sibling to MiMo V2.6 Pro; 1M context, text, image, video and audio input, $0.14 / $0.28 per MTok; useful for A/B testing cheap service profiles. |
| **Claude Haiku 5.5** | `anthropic/claude-haiku-5.5` | Cheap and fast with reasoning support and a 1M context. $0.10 / $0.50 per MTok. |
| **GPT-6 Luna** | `openai/gpt-6-luna` | Cheapest OpenAI tier ($0.10 / $0.50 per MTok, cached input $0.01, 1.05M context); fine for mechanical, high-volume turns, not for skill work. |

### Vision for `read_image`

Use `deepseek/deepseek-v4-flash-vision-exp` as the profile's **Vision
model** when its main model is text-only. This OpenRouter route accepts text
and images with a 1M context window, but it is explicitly experimental: keep
the main model as the fallback rather than making the vision route the whole
agent. The setting applies to `read_image` and opt-in browser screenshot
analysis. Images attached directly to chat remain part of the main model's
turn.

### High-stakes engineering

Use these when a wrong tool call is expensive: refactors, code review,
long debugging sessions, schema changes, release work.

| Model | OpenRouter ID | Why |
|---|---|---|
| **Claude Fable 5.2** | `anthropic/claude-fable-5.2` | Ceiling: Anthropic's most capable widely released model, for long-running agents. $8 / $40 per MTok, cached input $0.20, 1M context. |
| **Claude Opus 5.5** | `anthropic/claude-opus-5.5` | Flagship for complex agentic coding; supersedes Opus 5 at a lower price ($4 / $20 per MTok), 1M context. Thinking cannot be turned off; its default effort is `medium`. |
| **Claude Sonnet 5.5** | `anthropic/claude-sonnet-5.5` | Best daily premium balance for coding-heavy profiles. |
| **GPT-6.3 Astra** | `openai/gpt-6.3-astra` | OpenAI flagship ($8 / $40 per MTok, cached input $0.40, 1.05M context), reads audio as well as text, images and PDFs. |
| **GPT-6.2 Sol** | `openai/gpt-6.2-sol` | OpenAI's recommended balance of intelligence and cost ($2 / $10 per MTok, cached input $0.10, 1.05M context), strong at coding. |
| **Nemotron 3 Super** | `nvidia/nemotron-3-super-120b-a12b` | Open-weight engineering option; 256K context. |

OpenAI's 1.05M is the whole window, input plus output. On the native
OpenAI route alpi budgets the conversation against the input share LiteLLM
reports (about 922K); through OpenRouter it uses OpenRouter's limit (about
1.017M). Either way it compacts before the limit.

### Local / sovereign profiles

"Best" here means best inside the local model ecosystem (Ollama,
llama.cpp, vLLM), not best overall. The curated catalog does not pin
specific local IDs because the field moves fast and the right pick
depends on your VRAM budget. Choose from current Qwen-coder, Gemma,
codestral, or Mistral families. Expect more prompt sensitivity than
cloud frontier models and tighter context windows.

On an Ollama endpoint alpi asks for the context size itself on every request
and budgets against the same number: the `PARAMETER num_ctx` of the model's
Modelfile when it has one, otherwise the model's maximum capped at 32,768
tokens. A model whose Modelfile sets nothing therefore runs at 32K even if it
supports 128K or more; to give it a larger window, create a model with
`PARAMETER num_ctx <size>` (`ollama create`) and select that one. alpi's own
prompt and tool list take several thousand tokens, so a model limited to 4K or
8K cannot run a profile.

For privacy-constrained work that needs more headroom than your
hardware allows, consider an open-weight cloud model like
`nvidia/nemotron-3-super-120b-a12b` (256K) or
`deepseek/deepseek-v4-pro-0813` (1M) — not local, but no proprietary
frontier dependency.

### Native routes

If you have ANTHROPIC_API_KEY or OPENAI_API_KEY, you can use native
routes instead of the OpenRouter aliases. Native usually means lower
latency and one less layer to break.

| Provider | OpenRouter route | Native route |
|---|---|---|
| Anthropic | `anthropic/claude-fable-5.2` | `claude-fable-5-2` (hyphens, not dots) |
| Anthropic | `anthropic/claude-opus-5.5` | `claude-opus-5-5` |
| Anthropic | `anthropic/claude-sonnet-5.5` | `claude-sonnet-5-5` |
| Anthropic | `anthropic/claude-haiku-5.5` | `claude-haiku-5-5` |
| OpenAI | `openai/gpt-6.3-astra` | `gpt-6.3-astra` |
| OpenAI | `openai/gpt-6.2-sol` | `gpt-6.2-sol` |
| OpenAI | `openai/gpt-6.1-terra` | `gpt-6.1-terra` |
| OpenAI | `openai/gpt-6-luna` | `gpt-6-luna` |

With GEMINI_API_KEY the pickers offer `gemini/gemini-4-carbon` (Google's
strongest reasoning model), `gemini/gemini-4-neon`, `gemini/gemini-4-hydrogen`
(everyday coding and agent work) and `gemini/gemini-3.5-flash-lite` (cheap,
high volume), all with a 1M window; `model_reasoning.effort` sets their
thinking level. With GROQ_API_KEY they offer
`groq/openai/gpt-oss-120b` and `groq/openai/gpt-oss-20b`, 131K each. Read
against Google's and Groq's model and deprecation pages on 2026-11-27: Gemini
2.0 Flash is shut down, Gemini 2.5 Pro and 2.5 Flash shut down on 2026-12-01
and Google then answers those ids with a different model, and the Llama, Qwen,
DeepSeek and Kimi ids Groq used to serve are gone. A profile pinned to one of
them needs a new model.

With a ChatGPT sign-in (`alpi chatgpt login`, see [CONFIG.md](CONFIG.md#chatgpt-plan)) the pickers also offer
the models of that ChatGPT plan as `chatgpt-plan/<model>`; they run against the plan's limits instead of an API
key, and alpi records them at no cost.

Claude refuses a forced tool call whenever it is thinking: always on Fable,
Opus 5.5 and Sonnet 5.5, and on any current Claude model with an effort set. alpi
never forces one then (a workgroup turn's final handoff asks for
`workgroup_post` without forcing it, and posts a continuation itself if the
model does not call it).

#### Superseded, still served

These still answer, so a profile that pins one keeps working, but the
curated pickers no longer offer them: Claude Fable 5 and 5.1, Opus 5, Opus
4.8 and Sonnet 5 (replaced by Fable 5.2, Opus 5.5 and Sonnet 5.5); GPT-6
Astra and GPT-6.2 Astra (replaced by GPT-6.3 Astra at GPT-6.2's price), GPT-6 Sol and GPT-6.1 Sol
(replaced by GPT-6.2 Sol at the same price) and the GPT-5.6 Sol, Terra and
Luna lineup (replaced by the GPT-6 family).
alpi never changes a profile's configured model; switch it yourself with
`alpi setup` or the apps.

## Prompt caching

Prompt caching is transparent and best-effort. Every supported provider and
model still runs when caching is unavailable: alpi asks LiteLLM for an explicit
cache marker only when that model reports support, and otherwise sends the
normal request. A direct OpenAI model at OpenAI's own endpoint and a direct
Gemini model get no marker, because both cache a stable prefix by themselves:
on OpenAI the marker would switch that off, and on Gemini it would create a
separately billed cache object before every call. OpenRouter routes
additionally receive a hashed, stable conversation `session_id` to improve
routing affinity; raw profile, session, peer, schedule, and workgroup
identifiers are never sent.

Telemetry varies by provider and model. A reported zero is a measured cache
miss; missing cache fields are `no provider cache data`, not a fabricated zero.
OpenRouter, native Anthropic, DeepSeek, and other LiteLLM routes therefore share
the same execution path but may expose different cache counts, discounts, or
cost precision. This affects observability, never whether the response is
accepted.

The cacheable prefix is the stable system prompt. Fresh clock/workgroup/skill/
relay context rides the user turn so normal conversation growth stays
append-only. First contact, switching model, changing tools or system content,
compaction, resume, reset, and edit-and-resend can legitimately produce a cold
or rewritten prefix. Inspect `/status` for the current session and `alpi digest`
for a calendar-day aggregate; use the provider dashboard as billing authority.

## Not recommended as the primary skill router

These can still be useful as workers, but they should not be the main
model for a profile that depends on skills:

- **Nano-class models**: too likely to miss the skill index, skip
  `skill(action="view")`, or fill tool parameters loosely. Use only for
  low-risk, mechanical turns.
- **Free-tier models**: rate limits and provider variability can break
  tool loops mid-turn. Good for smoke tests, not daily automation.
- **Small local models without proven tool calling**: acceptable for
  privacy-constrained short tasks, poor fit for multi-tool skill
  routing.
- **Models with wrapper instability**: avoid as the primary model even
  when benchmark numbers look strong. Agents fail at integration
  boundaries first.

## Production setups

alpi selects one primary model per profile, with optional dynamic
routing around it (see `docs/CONFIG.md` → `tiers`):

- `tiers.fast` — a cheap model for bounded side-work: compaction
  summaries, the memory reviewer, bio drafting, `research(depth=fast)`,
  and `delegate` / scheduled jobs that opt into `tier: fast`.
- `tiers.deep` — a stronger model for `research(depth=deep)`,
  `delegate(tier=deep)`, and reactive escalation: after 3 consecutive
  tool failures or an empty reply the turn escalates once (effort→high
  on the same model first, else the deep tier), never past 80% of
  `budget.daily_usd`. A reply cut at the output limit before any text
  does not escalate: it is asked for a short answer instead.

Unconfigured tiers always resolve to the main model, so none of this
changes behavior until you opt in. Profiles still split roles best:

- **Personal skill-heavy profile**: GLM 5.3 Flash, Sonnet 5.5, or
  MiMo V2.6 Pro.
- **High-volume service profile**: DeepSeek V4 Flash 0731,
  DeepSeek V4.1 Flash, MiMo V2.6 Flash, Haiku 5.5, or GPT-6 Luna, with
  fewer skills and tighter prompts.
- **Engineering profile**: Sonnet 5.5, Opus 5.5, Fable 5.2,
  GPT-6.2 Sol or GPT-6.3 Astra.
- **Local/private profile**: a current Qwen-coder, Gemma, or codestral
  family model, sized to your VRAM.

## Switching model

Three ways, any of them works:

- `alpi setup` -> Model / Provider -> pick provider, pick model.
- `/model` slash command inside the TUI.
- Edit `model:` in `~/.alpi/config.yaml` or
  `~/.alpi/profiles/<name>/config.yaml`.

The choice is per-profile. `alpi -p work` can run Sonnet 5.5 while
`alpi -p personal` runs MiMo V2.6 Flash without interference.

## Keeping the catalog current

The picker combines curated lists and generated metadata.

- `alpi/providers/openrouter_models.yaml` maps every OpenRouter id to a safe
  input limit.
- `alpi/providers/native_models.yaml` holds LiteLLM's public price-map entry
  (window, prices, vision, tool and reasoning flags) for every curated OpenAI,
  Anthropic, Google and Groq model and every newer OpenAI or Anthropic chat
  model the installed LiteLLM's bundled map lacks. alpi registers each entry LiteLLM does not know
  when it loads it, and LiteLLM runs on the map it ships
  (`LITELLM_LOCAL_MODEL_COST_MAP` defaults to true; set it to `False` to
  download the latest at each start), so a curated model newer than the
  installed LiteLLM keeps its window, cost and images, and a blocked download
  never touches startup.
- `alpi/providers/curated_models.yaml` is the hand-picked picker list
  (OpenRouter, OpenAI, Anthropic, Google, Groq), edited by hand; its OpenAI and
  Anthropic lists are mirrored in `mobile/src/lib/curatedModels.js`.
- `scripts/openrouter_meta.yaml` keeps, per OpenRouter model, its context
  window, its input modes (text, image, PDF, audio, video) and its price in and
  out per million tokens, as the same OpenRouter list gives them; only the
  generator reads it, so it stays out of the package.
- `common/modelCatalog.mjs` is generated from these files (context, input modes
  and price per model id, `openrouter/…`, `openai/…`, `anthropic/…`, `gemini/…`, `groq/…`;
  a model LiteLLM's bundled map already knows is not in `native_models.yaml` and shows no facts) and both
  apps import it: the model picker shows each model's provider, model, context,
  input and price from it, with no daemon call; a `chatgpt-plan/` model reads
  the OpenAI row and says "on your plan" instead of a price. `tests/test_model_catalog.py`
  fails when it drifts; `python3 scripts/refresh_models.py --catalog` rewrites
  it from the yaml files alone.

`python3 scripts/refresh_models.py` regenerates the first two, the meta file
and the client catalog (from
`https://openrouter.ai/api/v1/models` and LiteLLM's price map; each keeps its
old file if its fetch fails, and the native one refuses to write if a curated
model has no window or price yet) and lists the OpenAI and Anthropic chat
models the curated list does not offer, grouped by provider and without dated
snapshots, to review by hand.

To see what people actually use before editing the curated list, ask the same
endpoint for its usage order, restricted to models that accept tools:

- `https://openrouter.ai/api/v1/models?sort=top-weekly&supported_parameters=tools`
  lists tool-capable models by weekly usage.
- `category=` only takes `programming`, `roleplay`, `marketing`,
  `marketing/seo`, `technology`, `science`, `translation`, `legal`, `finance`,
  `health`, `trivia` and `academia`. There is no agents or tools category, and
  the categories barely change the top of the list, so leave it out.
- `https://openrouter.ai/rankings` is the same data as a web page.

Usage shows what to evaluate, not which model calls tools best.

Anthropic, OpenAI, Google and Groq move to their newest models in the curated
list; older ids stay out of the pickers. The ordering parameters are not part of
OpenRouter's documented API, so check the result looks like a usage ranking.
