# M3-5 — The router: multi-base incorporation

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m3/README.md`. Multiple bases now
exist; agents should incorporate several models for their own use. This prompt
adds composition by **routing**: a registered, gated dispatch table that sends
each input to the right base.

## Scope
1. **SPEC v3 addition**:
   - `router` artifact content: `{"rules": [{"if_x_max": float, "model_name":
     str}...], "default": str}` — first matching rule wins (`x <= if_x_max`),
     else default.
   - New intent: `model.route {router_name, x}` — admitted iff
     `allow_routers` contains `router_name`.
   - **Router integrity at publish**: `Registry.register` for a `router`
     validates that every referenced `model_name` exists **and** is
     `verified` at publish time; otherwise raises `ValueError` (a router
     cannot route to a quarantined model — publish-time check; runtime re-
     checks gate status so a later-revoked model fails closed).
   - Effector: resolve router → first matching rule → run inference through
     that model (verified only) → receipt `{kind: "model_route", router_name,
     routed_to, x, y}`. No rule matches and no default → error receipt.
2. `model_access` injection is not needed for routing (the router was
   published over verified models), but `model.infer` receipts and route
   receipts must both name the serving model — attribution is mandatory.

## Contract
The router is an artifact like any other: content-addressed, lineage-linked,
gated at publish, fail-closed at runtime. Routing is a syscall — admitted
before executed.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) two bases trained on disjoint ranges (A: x∈[0,1] → y=2x+1;
B: x∈[10,11] → y=−x+5), both verified; a router sends x=0.5 to A and x=10.5
to B — receipts name the serving model and predictions are accurate;
(2) publishing a router that references a quarantined model raises `ValueError`;
(3) routing with `allow_routers` missing the router name is denied by the
monitor; (4) default rule fires for out-of-range inputs.

## Guardrails
No ensembling/merging/distillation yet — routing is the composition mechanism
for M3; merging is future work. Update `PROGRESS.md`.
