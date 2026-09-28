# M10-3 — A real Trainer backend and the backend contract

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m10/README.md`. M3 deferred real
backends behind the Trainer seam. This prompt proves the seam with a second
backend (NumPy) and a shared contract both must pass.

## Scope
1. **`requirements.txt`**: add `numpy==1.26.4` (pinned).
2. **`src/trainer.py`**: extract `TrainerBackend` (the contract: `train(rows,
   spec, epochs, lr, init, on_epoch, on_checkpoint, checkpoint_every) ->
   {w, b, epoch, final_loss}`); `ToyTrainer` keeps the pure-Python loop;
   `NumpyReferenceTrainer` implements the same contract with vectorized
   numpy — identical numeric results within float tolerance on the same
   seed/data ordering.
3. **The backend contract test** (`test_trainer_contract.py`): parametrized
   over both backends — same convergence assertions, same checkpoint
   resumability, same determinism. Any future backend (PyTorch/MLX) is one
   parametrize entry away.
4. **`train.start` intent** gains an additive `backend` field
   (`"toy"` default, `"numpy"` supported; unknown → deny with reason).

## Contract
Both backends produce the same weights (within 1e-9) from the same data —
backend choice is an operator decision, not a correctness variable.

## Acceptance
```
bash scripts/test.sh   # green, including the contract tests over BOTH
                       # backends
```

## Guardrails
numpy stays out of the ledger protocol entirely. Update `PROGRESS.md`.
