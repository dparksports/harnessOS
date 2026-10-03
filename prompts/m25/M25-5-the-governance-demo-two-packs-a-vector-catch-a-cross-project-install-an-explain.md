# M25-5 — the-governance-demo-two-packs-a-vector-catch-a-cross-project-install-an-explain

## Context
Read `PROGRESS.md`, `prompts/m25/README.md`, `demo/`.

## Scope
Implement the M25-5 feature described in `prompts/m25/README.md`: a demo
where (1) a strict pack is published with passing vectors and governs a
run (a rule-fired denial is on the record), (2) a broken pack fails its
own vectors and is refused at birth, (3) the strict pack travels the
export→install bridge to a second project, and (4) explain_decision
answers why for a denial, rule by rule.

## Contract
All prior demos stay green. SPEC additions are additive. Envelope stays v1.

## Acceptance
```
bash scripts/test.sh
```

## Guardrails
Update `PROGRESS.md`.
