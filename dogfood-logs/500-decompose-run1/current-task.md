# Task

Correct the Claude model prices the tool uses to work out what a run cost, and
make the error for a missing recording useful to the person who sees it.

The price table in `src/acceptance/providers.py` must match Anthropic's
published prices for Claude Sonnet 5.5 and Claude Haiku 5.5, including their
cache read and cache write prices, and say in a comment the date the prices
were checked.

When `ModelClient.complete` in `src/acceptance/llm.py` finds no recording in
replay mode, the error must name the model of the stage that made the call,
which may differ from the run's default model. When the error reaches a user of
the command line, it must say briefly to re-run with `--mode record`.

## Constraints

- The request key of every model call stays the same.

## Context

The table prices Sonnet 5.5 cache reads at $0.20 per million tokens. The Haiku
5.5 cache prices were worked out from the usual multipliers rather than read
from the price page. Today the missing-recording error names the client's
default model and gives long advice about re-recording prompt tests.

## Scope exclusions

- Prices for models other than Sonnet 5.5, Haiku 5.5 and Opus 5.5.
- Higher prices for Haiku 5.5 prompts over 100,000 tokens.
