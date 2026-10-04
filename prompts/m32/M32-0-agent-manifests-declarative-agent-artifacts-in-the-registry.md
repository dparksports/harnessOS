# M32-0 — agent-manifests-declarative-agent-artifacts-in-the-registry

## Context
Read `PROGRESS.md`, `src/registry.py`, `src/scheduler.py`,
`prompts/m32/README.md`.

## Scope
Implement the M32-0 feature described in `prompts/m32/README.md`: a new
`agent` artifact kind — name, version, goal template, capability
declaration, model binding (canned steps or provider), and optional
max_tokens — validated at registration; running an agent artifact
resolves into a normal governed RunSpec.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
