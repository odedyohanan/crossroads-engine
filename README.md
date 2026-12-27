# Crossroads

Write down a life story that ended in a failure, and Crossroads works backwards to where it started: which decision was the
costliest mistake, or whether it was bad luck.

The LLM never states a probability. It plans the research and writes a program; the program, run in a sandbox, produces the
numbers. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design and what it borrows from the literature.

It is a command line program that runs on your computer and uses Claude as its model. There is no website or hosted service:
you clone this repository and run it. Current status is in [PROGRESS.md](PROGRESS.md).

**To see a result without running anything, open [demo/](demo/README.md).**

## What you need

- **Claude.** Install [Claude Code](https://code.claude.com/docs/en/setup) and log in by running `claude` once. `story` and
  `lookback` call that `claude` command, and research runs as
  [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk) sessions. The calls count against your Claude plan's usage
  limits. To pay per token with an API key instead, see "Other model providers".
- **[uv](https://docs.astral.sh/uv/)** and Python 3.11 or newer.
- **macOS or Linux.** Generated code runs in a sandbox: `sandbox-exec` on macOS, which is built in, or `bwrap` (the
  `bubblewrap` package) on Linux. It has been run on an Apple Silicon Mac only; Linux is untested. Windows is not supported.

## Setup

```bash
git clone <this repository's URL> crossroads-engine
```

```bash
cd crossroads-engine
```

```bash
uv sync --all-extras
```

## Run it by asking Claude

Start `claude` in the repository folder, put your story in a text file under `stories/`, and ask, for example:

> Run Crossroads on stories/mine.txt. Ask me whatever is missing, and let me check the timeline before the long part.

Claude Code reads [AGENTS.md](AGENTS.md), which says how to do that. Your story is then read by that Claude session as well as
by the program.

## Run it from the command line

Write your life story in a text file, in any language. The first command sorts it into decisions, circumstances, numbers and
what counts as the failure, and asks for what is missing:

```bash
uv run crossroads story stories/mine.txt --out stories/mine
```

Check `stories/mine/timeline.md`. Then research its topics, build a model of that life and trace the failure back to the
decisions that led to it. The answer is in `stories/mine/lookback.md`:

```bash
uv run crossroads lookback stories/mine
```

If you correct the story later, read it into a new folder and add `--evidence stories/mine` to keep the research.

Did you keep figures at that time, such as books, a training diary or bank balances? Put them in a CSV file with one row for each
date (`2015-03-31`, `2015-03` or `2015`) and one column for each figure, and add it. Simulated lives must then follow your
figures too, and the page shows what that changed:

```bash
uv run crossroads lookback stories/mine --records my-figures.csv
```

Only the names of the columns, the period and the usual size of the figures go to the model provider. The figures stay here.

It also writes `stories/mine/lifemap.html`, a page that works offline. It names your costliest mistake, or says that there was
none, and plays your life back from the failure to that point. Then you can choose differently, watch 60 possible lives, and
answer what the model does not know; everything is weighed again.

Long calculations run quietly on a Mac's efficiency cores, about eight times slower than at full speed. If you are in a
hurry and do not mind the fans, add `--fast`.

## Cost, time and limits

- **Time:** `story` takes a minute or so. `lookback` takes many minutes; measured runs took up to about half an hour.
- **Usage:** a `lookback` run has cost about $3 at API list prices, mostly research (measured with Claude Opus 5.6 and
  Sonnet 5.6, see [docs/EVALUATION.md](docs/EVALUATION.md)). On a Claude plan it uses up part of your limit instead.
- **Token caps:** a run stops spending at `--tokens` (200,000 for `story`, 2,500,000 for `lookback`).
  `lookback --max-tasks` (10) limits the research questions.
- **What leaves your computer:** your story and answers go to Anthropic, or the provider you choose. Research searches the
  web with general questions; one that repeats your own figures is dropped, but read "What would be looked up" in
  `timeline.md` before you run `lookback`. Git ignores `stories/`.
- **What the answer is worth:** most numbers in a model are estimates or assumptions, so treat it as a way to think about
  your story, not as a finding about you. It is not advice. Known weaknesses are in [docs/EVALUATION.md](docs/EVALUATION.md).

## Models

| Work | Default | Change with |
|---|---|---|
| Writing and reviewing the model | Claude Opus 5.6 | `--model` |
| Reading the story, first repairs of a broken model | Claude Sonnet 5.6 | `--model` |
| Research agents (Agent SDK sessions, low effort) | Claude Sonnet 5.6 | `--agent-model` |

`--model` sets one model for both of the first two rows.

## Other model providers

`story` and `lookback` take `--provider`. The default is `claude-cli`.

| `--provider` | Needs |
|---|---|
| `claude-cli` | a logged-in `claude` command |
| `anthropic` | `ant auth login`, or `ANTHROPIC_API_KEY` |
| `openai` | `--model`, and `OPENAI_BASE_URL` / `OPENAI_API_KEY` for any compatible server |
| `bridge` | `--bridge-dir`; prompts and answers are exchanged as files, so any agent or person can be the model |

Only `claude-cli` has been used in real runs; `anthropic` and `openai` have never made a real call.

## Who does the research

The engine asks Claude to write research questions for your story and gives each one to its own agent. `--researcher`
picks the kind of agent:

| `--researcher` | What it is | Search |
|---|---|---|
| `agent-sdk` | One [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk) session per question | Claude's web search |
| `loop` | A small built-in loop that works with any provider | Wikipedia and academic papers, plus the web if `BRAVE_API_KEY` is set |

The default, `auto`, uses `agent-sdk` with `--provider claude-cli` and `loop` otherwise. `--agent-model` changes the model of each session. Both kinds of agent face the same evidence checks.

## Test

```bash
uv run pytest -n 6
```

Tests use invented numbers and a scripted model. Runs on such data are labelled synthetic in the report.

## Licence

[MIT](LICENSE).
