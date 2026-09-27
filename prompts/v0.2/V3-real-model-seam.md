# V3 — The real model seam and the turn budget

## Context
Read `PROGRESS.md`, `SPEC.md` (v2), and `prompts/v0.2/README.md`. The model
seam exists (`src/model.py`); this prompt puts a real, network-backed model
behind it — with zero live HTTP in the test suite.

## Scope
1. **`OpenAICompatModel`** in `src/model.py`, using `requests`:
   - Config via env: `HARNESSOS_MODEL_BASE_URL` (any OpenAI-compatible
     endpoint, e.g. `https://api.openai.com/v1`), `HARNESSOS_MODEL_API_KEY`,
     `HARNESSOS_MODEL_NAME`.
   - `turn(index, context)`: builds messages — system prompt states the
     protocol ("respond ONLY with a JSON object:
     `{"kind":"intent","intent":{...}}` or `{"kind":"final","answer":"..."}`"),
     user message is the context block from `src/context.py`.
   - Calls `POST {base_url}/chat/completions`, 30s timeout.
2. **`ResponseParser`**: strip optional code fences, `json.loads`, validate
   against the intent schema (reuse monitor's validation logic); on invalid
   output → one repair retry (a follow-up call appending the validation error
   to the messages); still invalid → `{"kind": "final", "answer": "model
   produced invalid output"}`.
3. **Turn budget**: `run_agent` gains `max_turns` (default 20). Exceeding it
   appends `run.finished` with answer `turn budget exhausted`. **API keys are
   never journaled** — context payloads carry config names, not values.
4. **`run.py`**: `--model canned|real` (default `canned`); `real` without the
   three env vars exits with a clear message. No behavior change for canned.

## Contract
`CannedModel` stays deterministic and byte-identical. **No test performs a
live network call to a non-localhost address.** `requests` is the only new
import; exactly one repair retry, no other retry logic.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests, all against a local `http.server` fixture on fixed port 8901 that
speaks the OpenAI completions shape: (1) a full run with `OpenAICompatModel`
against the fixture completes with a valid, chain-verified journal;
(2) the repair path — fixture returns invalid JSON once, then a valid intent —
run still completes; (3) a model that always proposes intents runs out at
`max_turns` and finishes with the budget-exhausted answer; (4) missing env
vars → `run.py --model real` exits non-zero with the usage message.

## Guardrails
Secrets never enter the journal or logs. The fixture server is test-only code.
Update `PROGRESS.md`.
