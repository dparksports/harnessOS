# M10-6 — The 1.0 release demo and close-out

## Context
Read `PROGRESS.md`, `prompts/m10/README.md`, `docs/adr/`. Everything exists.

## Scope
1. **`demo/one_demo.py`** (or extend an existing demo — implementer's
   choice, documented): one continuous narrative touching every capability:
   serve a workflow → distill a skill → train + gate a model → route →
   fork → approve a claim → compact → backup/restore — with `doctor` PASS
   at the tail.
2. **README**: final feature table, version history M0→M10.
3. **PROGRESS.md**: M10 close-out and the final ladder.
4. **Release**: all nine demos PASS, full suite green, then
   `git tag v1.0.0 && git push origin v1.0.0`.

## Contract
The release demo is the whole system in one script — every capability
granted on camera, every denial on the record, every chain verified.

## Acceptance
```
bash scripts/test.sh
for d in three_beats research_lite team_demo model_lifecycle \
         experience_demo poison_demo platform_demo speed_demo \
         resilience_demo convergence_demo; do
  .venv/bin/python demo/$d.py || exit 1
done
.venv/bin/python demo/release_demo.py || exit 1
```

## Guardrails
No new features in the release prompt. This prompt ends Milestone 10 and
the roadmap at 1.0.
