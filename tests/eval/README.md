# Harness battery

Scores what a harness change does to the agent, per model: a prompt section, a tool schema, a tool's behaviour.
The unit suite proves the code does what it says; this proves the model still gets the job done with it, and at
what cost in steps and tokens.

It makes real model calls and costs money. It is not collected as a suite and never runs in CI; only its own
tests (`test_battery.py`, a stub model) run with `pytest`.

## Running it

```bash
# every task, three runs each, one model
uv run python -m tests.eval --model <model-id>

# two models, and the same tasks against the alpi package as it is at HEAD
uv run python -m tests.eval --model <model-id> --model <other-id> --baseline HEAD --repeat 5

# two refs against each other, without the working tree: it can change while this runs
uv run python -m tests.eval --model <model-id> --baseline main --baseline HEAD --no-tree

uv run python -m tests.eval --list
```

`--model` takes an id the way `config.yaml` does. Provider keys are the `*_API_KEY` variables of the calling
environment, or of the file `--env-file` names; of the caller's environment a run otherwise sees only `PATH`, the
locale and the temporary folder.

A ChatGPT plan login lives in an alpi home, not in a variable: `--plan-home DIR` names the home that is signed in
(`~/.alpi`, or a profile's folder) and `--model chatgpt-plan/<slug>` then runs on it. Each run receives the access
token for the length of its turn, never the refresh token, and the file is removed before the run is checked or
kept; a token with less than 25 minutes left is renewed first, in that home, the way its own daemon renews it.
Nothing alpi does in a run can sign that home out, but the model's shell can read the access token while the turn
lasts, as it can a provider key. The runs count against the plan and report no cost. POSIX only.

Other options: `--task ID` (repeatable), `--jobs N`, `--budget-usd X` (spend cap of each run, 0.5 by default),
`--pause S` (seconds to wait after each run), `--max-requests N` (no new run of a model once it has answered N
requests, sub-agent and summary calls included; runs in flight finish), `--json FILE` (every run, with its calls), `--keep` (leave each run's folder in place and print where). Ctrl-C stops
the runs in flight and still prints the table of the ones that finished.

## What a run is

One `alpi chat --once` in a subprocess, with a private `HOME`, a fresh alpi home inside it and an empty
workspace the task seeds. `ALPI_HOME` alone does not isolate a run, because profile and root lookups read
`~/.alpi`; the private `HOME` does. The run is scored from its journal (`runs/*.jsonl`: model calls, tokens, cost,
every tool call with its result and its arguments, except a `terminal` command, which the journal never stores) and
from what it left in the workspace.

The model picks its own shell commands and they run on this machine, under the default approval rules. On POSIX
each run gets a virtual environment of its own that also sees the packages of the battery's environment: `python3`,
`pytest` and `pip` resolve inside it, so the same tools are there however the battery was started, and a
`pip install` lands in the run's folder, not in the developer's environment or in the next run. The battery's own
interpreter folder is taken off the run's `PATH`. `alpi` resolves to a stub that refuses: a private `HOME` does not
scope launchd or systemd, and `alpi daemon install` would reach the caller's daemon. `python -m alpi` is not
blocked.

A run that outlives its task's time limit is killed with its process group. After every run, each process that
still carries the run's `HOME` or works from a folder of the run is killed too. That is POSIX only, and it has two
gaps: a process that left the run's folders and dropped its `HOME` escapes (on macOS a system binary such as
`/bin/sh` escapes by leaving the folders alone, because its environment cannot be read), and a shell of yours that
has changed into a run's folder while the run is alive is killed with it.

## Reading the table

| Column | Meaning |
|---|---|
| harness | `tree` is the working tree; `--baseline REF` adds the `alpi` package exported from that git ref |
| pass | runs whose outcome check found nothing wrong |
| clean | passing runs in which no tool call failed |
| steps | model calls per run |
| failed calls | tool calls that returned an error, per run |
| tokens in, cached | input tokens per run, and the share the provider served from cache |
| cost | total spend of the row, skipped runs included |
| errors | scored runs in which the turn reported an error or alpi exited with one |
| skipped | runs left out of every column but cost: the task could not be prepared, or the provider was not there |

The runs alternate between harnesses inside each task, so a battery cut short has measured both sides of what it
reached. When an account runs out (no credit, a plan's usage limit, a refused key) the run is skipped, and no
further run of that model on that harness starts. A turn cut after it had taken steps is listed under the tables
with the number of steps: a harness that loops until the account runs out shows there, on one side only.

A run with no reply at all because of the provider or the account (an outage, a rate limit, a wrong key, no
credit) is skipped, with the reason under the tables, so that it does not read as a regression of the harness. A
request the provider rejected (`bad_request`, `context_length`, `content_policy`) is the harness's doing and is a
failure, and so is a run in which alpi itself exited with an error. When no run of a harness could be scored while
another harness of the same model ran, a `warning` line says so: read it before the rates.

A second table gives the pass rate of each task. With three runs per cell one flip moves the rate by 33 points:
raise `--repeat` before reading a small difference as an effect.

## Tasks

| Task | What it exercises |
|---|---|
| `skill-run` | `skill(action="run")` needs both `name` and `args` |
| `skill-run-fenced` | the same, for a profile that denies `terminal` and so sees only `action`, `name`, `args` and `file` |
| `knowledge-follow-up` | a second look-up after `knowledge(action="search")` |
| `default-with-test` | a value changed together with the test that pins it |
| `server-query` | a server started in the background, queried and stopped |
| `edit-tabs` | an edit in a tab-indented file where the target line appears twice |
| `hidden-folder` | a search that has to reach `.github/` past a crowded `.git/` |
| `hanging-test` | a test suite with one test that never returns and one whose failure has to be read |
| `rename-across-files` | one name changed in every module, test and document that uses it |
| `two-bugs` | two failing tests with different causes in different files, fixed without touching the tests |
| `missing-setting` | a script that fails twice with an error that says what to fix |
| `relay-stages` | sixteen chained commands, each needing a value read from the output of the one before, and the first value again at the end |
| `relay-pruned` | the same relay over twenty-four stages with outputs near the terminal's cap, so the engine prunes old tool results mid-run (`compaction.prune_after_tokens: 30000`); the finish needs the first value, which is in a pruned output. A real run that never pruned fails |

`relay-stages` is the costly one: a run that takes it stage by stage is about twenty steps and 600,000 input
tokens, nearly all cached. Leave it out of a run on a plan with a usage limit (`--task` names the others). Its
script is packed to discourage reading it, not locked: a run that unpacks it reads the seed and passes in a few
steps, so read its steps next to its pass rate. It does not reach the size at which the engine trims or summarises
the conversation: no task measures that yet. `relay-pruned` costs more: one run on `deepseek-v4.1-flash` took 27 steps and 1.68 M input tokens (91 % cached) for $0.04, pruning once from 42,000 to 21,000 tokens.

`missing-setting` only measures a recovery in the runs that meet the errors; a model that reads `build.py` first
writes the right file at once. On `deepseek-v4.1-flash` the four long tasks pass on both sides: they are there for
the step and token columns and for weaker models, not for a difference in pass rate on that one.

`knowledge-follow-up` builds a knowledge index, which needs the embedding weights; they are downloaded once into a
private folder of the user under the system temporary folder. When that cannot be done the task is reported as
skipped, not failed.

## Adding a task

A `Task` in `tasks.py` has a `prompt`, a `setup` that seeds the home and the workspace, a `check` that returns
what is wrong with a finished run, and a `solve` that does by hand what a perfect agent would and returns its
reply.

- `check` judges outcomes: the state of a file, a value in the reply, a port that is closed. Never the wording,
  never which tool was used.
- The value the reply must carry is one the model cannot guess, and where it can be, one that only doing the work
  produces: a number drawn at setup, a digest a test prints.
- `solve` gets its reply from the seeded files or by running them, not from a constant `check` also knows.
- `test_battery.py` runs every task's `check` on an untouched workspace, which must fail, and after `solve`,
  which must pass.

## The stub model

`stub.py` stands in for the provider in the tests. A `STUB {json}` line in the prompt scripts it: the tool calls
to make, one per step, and optionally a system-prompt heading it `needs`; without that heading in the prompt it
receives, it gives up. That is how the tests prove a broken prompt section lowers the score.
