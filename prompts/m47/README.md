# harnessOS Milestone 47 — Prompt Chain (the reliable webhook)

**webhook deliveries retry with backoff, and deliveries that exhaust retries land in a journaled dead-letter queue — never silently lost.**

## Feature list → dependency order

| Prompt | Feature | Depends on |
|---|---|---|
| M47-0 | retry with backoff | WebhookRegistry.notify retries transient failures (connection errors, 5xx) with exponential backoff, bounded. |
| M47-1 | the dead letter | exhausted deliveries land in a dead-letter list persisted with the registry, queryable. |
| M47-2 | tests and close-out | a flaky fixture (fails twice, accepts third) proves recovery; a dead fixture proves the dead-letter; release **v2026.10.5.8** tagged. |
