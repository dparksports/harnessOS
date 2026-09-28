# M9-1 — Memory index full coverage

## Context
Read `PROGRESS.md`, `docs/AUDIT.md` item #9, `prompts/m9/README.md`.

## Scope
1. **`src/memory.py::_record_doc`** — index every state-bearing record type:
   `claim.observed` (source + status), `claim.verdict` (verdict),
   `run.spawned` (child), `train.finished` (model name + loss),
   `workflow` completions (manifest + outcome), `registry.published`
   (kind + name), `grant.granted/revoked` (run + key), `run.forked`,
   `run.replayed`, `quota.exceeded`.
2. **`cli.py search`** gains nothing new — but the demo assertion set grows:
   recall must surface a model-training event and a workflow event from a
   mixed namespace.

## Contract
The index remains derived state with a byte-identical rebuild guarantee.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: a journal containing one record of each new type → search finds
each by its distinguishing tokens; rebuild is byte-identical; existing
recall tests unchanged.

## Guardrails
Index text stays one-line summaries. Update `PROGRESS.md` + `docs/AUDIT.md`.
