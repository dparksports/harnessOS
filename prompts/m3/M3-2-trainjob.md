# M3-2 — TrainJob: journaled, checkpointed, kill -9 resumable training

## Context
Read `PROGRESS.md`, `SPEC.md`, `prompts/m3/README.md`. The design rule: **a
training job is a first-class process** — journaled like any run, checkpointed
like hibernation, preemptible, resumable. This prompt is the heart of the
subsystem.

## Scope
1. **SPEC v3 addition** — new record types (run journals):
   `train.started {job_id, spec, dataset_id, epochs, lr}`,
   `train.epoch {job_id, epoch, loss}`, `train.checkpoint {job_id, epoch,
   artifact_id}`, `train.finished {job_id, epochs, final_loss, model_name?}`.
   New intent: `train.start {spec, dataset_name, model_name, epochs, lr,
   checkpoint_every}` — admitted iff capabilities include `allow_train: true`,
   `allow_datasets` contains `dataset_name`, and the spec passes
   `check_budget` against `max_train_params` (pure checks in the monitor).
2. **`src/trainer.py`** — `ToyTrainer`: seeded gradient descent for linear
   regression (`y = w·x + b`, w/b start at 0, lr from spec) over dataset rows
   in deterministic order; `train(rows, spec, epochs, lr, on_checkpoint)`
   where `on_checkpoint(epoch, weights)` is called every `checkpoint_every`
   epochs and at the end. Pure Python; weights are plain floats.
3. **Train runs**: `RunSpec` gains `job_kind: "agent" | "train"` with train
   fields; `RunManager._execute` dispatches. A train run's loop (not an agent
   loop) journals `train.*` into its own run journal, writes checkpoints as
   artifacts, and on completion **publishes the model to the registry**
   (`created_by` = the train run's id) before `run.finished`.
4. **Resume**: on restart, the train run replays its journal — if
   `train.checkpoint` records exist, it loads the latest checkpoint artifact
   and continues from the next epoch; if `train.finished` exists it is already
   done. **A resumed run's final model artifact must be byte-identical to an
   uninterrupted one** (seeded, checkpointed state = weights + epoch).
5. **Effector**: admitted `train.start` submits the train spec to the
   attached `run_manager` (like `spawn_run`) and returns
   `{kind: "train_start", run_id}`; the train run is a governed, budgeted,
   scheduled process like any other.

## Contract
The monitor's train checks stay pure (spec arithmetic + list membership).
`train.start` follows the same discipline as every effect: admission journaled
before submission.

## Acceptance
```
bash scripts/test.sh   # green, including:
```
New tests: (1) uninterrupted training on a y=2x+1 dataset (20 epochs) produces
a model artifact whose weights predict within 0.05 max error; (2) **kill -9
mid-training (child process, three-beats pattern) → resume → final model
artifact byte-identical to the uninterrupted run's**; (3) `train.start` without
`allow_train` denied; (4) over-budget spec denied by the monitor before any
training run exists; (5) train run's outcome surfaces in `sched.completed`.

## Guardrails
No new dependencies. Checkpoints carry the full resumable state (weights +
epoch), never a lambda or a closure. Update `PROGRESS.md`.
