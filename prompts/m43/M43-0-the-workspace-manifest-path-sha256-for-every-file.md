# M43-0-the-workspace-manifest-path-sha256-for-every-file

## Context
Read `PROGRESS.md`, `prompts/m43/README.md`.

## Scope
Implement the M43-0 feature described in `prompts/m43/README.md`: `ws.py` — `workspace_manifest(runs_dir, run_id)` walks the run's workspace and returns {path: sha256}, pure and total.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
