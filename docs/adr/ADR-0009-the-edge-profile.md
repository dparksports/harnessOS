# ADR-0009: the edge profile — hosted first, native where physics demands

- **Status:** accepted (M51)
- **Context:** harnessOS targets edge nodes (gateways, hubs, vehicle
  computers) where agents face flash durability, power loss, partitions,
  physical actuators, and no trusted clock. Two strategic questions had to
  be answered before implementation: ride a hosting OS or go native, and
  how to avoid inheriting sixty years of OS legacy while learning from it.
- **Decision:**
  1. **Hosted now.** The protocol (SPEC v3 edge profile) runs as userland
     on Linux-class edge SoCs. The host supplies drivers, network stack,
     crypto, and update infrastructure; harnessOS supplies the governed
     syscall interface. Edge hardening lands as host-level enforcement
     mapped FROM the protocol: egress ACL compiled from `allow_domains`
     (proxy/firewall), per-effect jails or WASM for process isolation
     (open), secure-element key binding for journal genesis (open).
  2. **Native later, and only where physics demands it** — hard real-time
     actuator classes, energy floors, certification. Native does not mean
     "a new Linux": it means a capability-native kernel where the four-
     record decision record IS the syscall interface, the journal IS the
     filesystem (single-level store, compaction as GC), and there is no
     POSIX, no signals, no fork, no ambient authority, no global clock —
     only intents, capabilities, receipts, and ledger seq.
  3. **Learn from past OSes by taking their invariants, not their
     interfaces** — capability discipline (Multics/KeyKOS/seL4),
     single-level store (Multics/ITS), per-process namespaces (Plan 9),
     let-it-crash supervision (Erlang), compile-time specialization
     (exokernels/unikernels), minimal-kernel-API (L4's lesson from Mach).
     The legacy to refuse: ambient authority, setuid, wall-clock trust,
     POSIX compatibility as a requirement, and the migration debt that
     froze every predecessor's mistakes in place.
- **Consequences:**
  - The M51 protocol work (fencing, window durability, attenuation,
    ladder, devices, egress, self-update) is identical under both
    strategies — that is why it was built protocol-first. A native port
    re-implements the TCB (~1.4 k LOC) against the same SPEC.
  - Deferred: process isolation on the host (the review's #1 finding) is
    required before multi-tenant edge deployment; streaming ledger verify;
    retention default-on; signed updates bound to attestation.
  - The determinism rules (logical clock, fixed ids) carry over unchanged
    — seq is time at the edge; wall time is advisory (Lamport, not NTP).
- **Evidence at acceptance:** M51 — 29 new tests + demo green on win32
  (first host-different run ever); model check zero violations (depths
  1–3); byte-granularity power-cut trials zero violations; OS tax
  measured (fsync 2100–3100 µs/append vs window 28–50 µs, decide 0.7 µs);
  three kernel finds fixed (fd leak on failed open, win32 `O_BINARY`
  translation, torn-codepoint repair).
