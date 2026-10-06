# harnessOS Milestone 55 — Prompt Chain (the dead-letter replay)

**dead-lettered webhook deliveries are replayable — one call re-delivers every dead letter against the CURRENT subscribers and clears the ones that succeed.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M55-0 | replay | WebhookRegistry.replay_dead_letters() — re-notify, clear successes, keep failures. |
| M55-1 | tests and close-out | dead server -> healthy server -> replay delivers; release **v2026.10.5.16** tagged. |
