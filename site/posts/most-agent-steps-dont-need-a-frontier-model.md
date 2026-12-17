---
title: Most of your agent's steps don't need a frontier model
date: 2026-12-17
description: Most agent steps — classify, extract, route, format — run fine on small open-weight models. How to pick per step, and why self-hosting rarely pays.
tags: [models, architecture, operations]
---

# Most of your agent's steps don't need a frontier model

Ask a team which model its agent runs on and you get one answer. Singular. Usually the largest one available, usually chosen once at the start of the project and never revisited. That is not an architecture decision — it is an inherited default, and it compounds into three bills at once: money, latency, and data you sent somewhere it did not have to go.

It is also a decision made at the wrong altitude. "Which model does the agent use" is a question about the agent. The question that moves your cost curve and your risk surface is per step: this specific job, in this run, on this data. Take a real run apart and the frontier model is doing one or two jobs. The rest are classification, extraction, and formatting — work small open-weight models have been good enough at for a while.

Two counterpoints before the advice, because both are places where the obvious answer is wrong. Building a model router is usually not worth the complexity. And running models yourself is a governance decision, not a cost saving. Both are argued below.

## Decompose one run

Take an ordinary ops task: an inbound customer email the agent must triage, answer, and log. Nine steps, one model call each.

| Step | Job | What it actually needs |
|---|---|---|
| 1 | Language detect, queue routing | A tiny classifier, or a regex |
| 2 | PII detect and redact | Deterministic code plus a 4B classifier |
| 3 | Intent classification | 4B |
| 4 | Entity extraction into JSON | 4–8B |
| 5 | Retrieval query rewrite | 4–8B |
| 6 | Tool call with strict arguments (fetch the order) | 4–8B |
| 7 | Draft the reply | Mid-size, or frontier if tone is the product |
| 8 | Escalate? (legal threat, churn risk) | Frontier — this is the judgment |
| 9 | Summarize the thread for the human queue | 8B |

Seven of nine steps are structured work with an answer you can check mechanically. One is judgment. One should not be a model call at all — it should be code. Paying frontier prices for steps one through six is not caution; it is an unpriced habit.

## Small models stopped being the weak link

The usual objection is that small models cannot call tools reliably. In 2026 the evidence has moved the other way. One field test on consumer hardware ran thirteen local models against forty deterministic tool-calling cases with eight real tool schemas; the top of the table was 4B-class, and several 12–25B models scored far worse. What separated them was multi-argument call handling, not parameter count. Treat that as one test on one setup rather than a law — but it is the same result that keeps recurring.

The most common "failure" in that test was not a capability failure. Two models emitted tool calls in a format the OpenAI-compatible server did not translate, so correct calls looked like garbage. Before you blame a small model for a broken pipeline, check its tool-call wire format against your serving stack. It is the largest single source of false negatives in local agent work.

Structured output has shifted the same way. Schema compliance is close to solved — nearly everything emits valid JSON first try. The gap is value accuracy: whether the right number landed in the right field. Check values, not JSON validity, or your tests will pass while the pipeline is wrong.

Two caveats worth writing down. Reasoning-distilled models — the ones trained to think before answering — are poor pure tool callers; they reason when you asked for a schema. And the hardware envelope is real: a 4–9B model at Q4 fits in 4–6 GB, a 20B mixture-of-experts in roughly 12–16 GB, a 27–31B dense model near 17–20 GB. That is a workstation, not a data centre.

## Two questions per step

For every step, answer two things in writing:

- **What capability does this need?** Classification, extraction, formatting, single-tool selection, multi-step reasoning, long-horizon planning. Only the last two reliably want a frontier model.
- **May this data leave the boundary?** Not "is our agent local" — per step. Raw customer records, credentials, health or payment data: run that step inside, or make redaction a step and let everything after it call a hosted model.

Most teams have folklore for the first answer and no answer at all for the second, which is how redaction ends up downstream of the call that needed it. Write the answers as a table: step, model class, data path, reviewer. That table is the architecture. The rest is configuration.

## A router is a product, not an architecture

The tempting simplification is to stop deciding per step and let a router decide per request. The literature behind the idea is genuinely impressive: RouteLLM reported cutting cost by more than 85% on MT-Bench while retaining about 95% of GPT-4 quality, and FrugalGPT reported reductions up to roughly 98% at parity by cascading models. Read only the abstracts and "just add a router" looks like the whole answer.

The independent results are less flattering. A 2026 benchmark study that ran ten published routing methods against thirty-three models found that most routers — including widely used commercial ones — failed to beat the trivial baseline of always calling the single best model. Binary and cascade-style designs in particular struggled to save cost without quietly losing accuracy.

The failure modes are operational rather than mathematical. A router trained on one traffic distribution degrades on another. Scorers that escalate whenever they are uncertain end up calling every model in the queue, so the savings evaporate on exactly the traffic you were worried about. Re-running a tool call after a failed attempt is a second purchase, not a retry. And the worst failure — a slow quality regression — never shows up on a cost report; it shows up as churn three weeks later.

Routing earns its keep in a specific shape: most of your traffic is easy, you have labeled in-domain data, and you run a quality gate in CI. If your traffic is mostly hard, routing buys you almost nothing. If you have no quality gate, it is a gamble whose odds you cannot see.

The practical default is smaller than a router: choose a model class per step, escalate by task type, and keep one fixed test set you run against every class when the choice changes. A step-class policy is a router a reviewer can read.

## The cost math is not the reason to run models yourself

Self-hosting beats frontier API pricing only at sustained volume — and it effectively never beats the budget open-weight APIs, which run on someone else's optimised infrastructure at thin margins. The dominant cost was never the GPU. It is the slice of a senior engineer's week spent operating serving, upgrades, and capacity planning, and utilisation decides whether you feel it: an idle card bills exactly like a busy one.

The serving stack matters as much as the model. In a late-2026 comparison, vLLM delivered roughly sixteen to twenty times the aggregate throughput of Ollama at thirty-two concurrent requests, where Ollama's time-to-first-token grew past a hundred seconds. Ollama is a development tool; if other people depend on the endpoint, put a real server behind it.

One more thing the routing papers rarely measure: latency. A cascade serialises model calls, so the wall-clock cost of a chain that walks up the price ladder is yours to discover in production, not theirs to report.

So run models yourself for governance, latency, and predictable volume — not for the invoice. And be precise about the benefit: open weights do not mean local. The largest open-weight flagships are data-centre workloads most teams reach through a hosted provider, which reimports the data-path question you were trying to solve. The tier you can genuinely run on a workstation is the 4–32B one — which happens to be the tier most of your steps need.

## Where the decision should live

If the model is a per-agent setting the platform enforces, the policy stays reviewable instead of decaying into folklore. Every Alpi profile declares its own model over a provider-agnostic layer — Claude, OpenAI, Gemini, Groq, Ollama, OpenRouter — so pointing extraction at a local model is a line of configuration, not a fork of your orchestration code. Each profile carries its own daily spend ceiling, enforced by the platform rather than by a developer's diligence. Capabilities fail closed: a step running on a local model cannot reach a tool it was not granted. And the steps that are not judgment become skills — deterministic scripts, versioned and reviewed — so the model is invoked where judgment is needed and nowhere else.

## The rule

For each step, write down the capability it needs and whether its data may leave. Assign a model class to each answer. Keep one fixed test set and run it whenever a class changes. Most teams that do this find one or two steps genuinely want a frontier model, and the rest were paying for one out of habit.

`uv tool install alpi-agent` — declare a model per profile, and put the decision where you can review it.
