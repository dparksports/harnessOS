# ADR-0010: the hypervisor plane — isolation as a first-class primitive

- **Status:** accepted (M51 follow-up; amends ADR-0009's open item 1 —
  process isolation — and lifts the interim observations-only scoping:
  effects are back on the roadmap, fenced, at M57.)
- **Context:** ADR-0009 chose hosted-first with process isolation as the
  largest open item. The trust question for an agent effect is "what can
  it reach?" — and on any hosted OS the honest answer without an
  isolation boundary is "the process's ambient authority." The one
  substrate that answers reachability by construction is the hypervisor:
  a partition cannot reach what it was not assigned. The development rig
  is Windows 11 Home 26H2: hypervisor present (VBS), Hyper-V host role
  unavailable (Pro-only), WSL2 installable, Windows Hypervisor Platform
  (WHVP) exposed via the Virtual Machine Platform optional feature.
- **Decision:** the governance plane speaks **hypervisor primitives**, not
  POSIX. One VMM seam (the third use of the model-seam pattern) fronts
  WHVP on Windows and KVM on Linux; every harnessOS abstraction maps to a
  hypervisor primitive, so isolation, crash recovery, and capability
  enforcement stop being conventions and become physical facts:

  | harnessOS | hypervisor primitive |
  |---|---|
  | run | partition (or container inside the node VM) |
  | capability grant | **device assignment** — no virtio-net unless `allow_domains`; no blk device outside the workspace; grant = attach, revoke = detach |
  | workspace / `run.fork` | differencing (CoW) disk — copy-on-write journals and copy-on-write disks are the same trick |
  | kill -9 + resume | **checkpoint / restore** — the hypervisor gives crash-consistent snapshots; fencing makes re-execution sound on top |
  | egress ACL | NIC/vSwitch-level policy — the compiled `allow_domains` ACL enforced where packets actually leave the partition |
  | mode ladder | resource control — brownout = shed vCPUs/pause; recovery = resume |
  | physical effects (block/kill/power) | host-mediated **fenced RPC** over hvsock/vsock: the guest proposes, the supervisor checks fence + approval, executes once, receipts |

- **Guest ladder (no legacy inside):**
  1. **G1 node VM** — minimal Linux, harnessOS as PID 1 (no systemd, no
     login stack, no package manager), virtio-only devices, the pinned
     portable CPython (from the account's reproducible builds) as the
     runtime. The journal is the root of truth; everything else is
     derived and rebuildable.
  2. **G2 micro-VM** — a unikernel guest on WHVP/KVM booting straight
     into SPEC v3 (intents/capabilities/receipts/journal as the only
     interface, hvsock control plane, virtio devices). This is the
     deferred Rust TCB rewrite, now with a reason and a target: the SPEC
     is proven (M0–M51) and the unikernel disposes of the implementation,
     not the contract.
- **Development on the Windows 11 Home 26H2 rig:** WSL2 (the hypervisor's
  utility VM) carries the Linux guest pipeline; QEMU with WHPX
  acceleration (via Virtual Machine Platform) hosts micro-VM development;
  the Windows side keeps running the suite + demo natively (proven since
  M51) and hosts the supervisor. Deployment targets (Pro boxes with full
  Hyper-V, or Linux/KVM) swap in behind the same VMM seam.
- **Legacy-avoidance ledger:** no legacy OS in guests (PID-1 design, then
  unikernel); no legacy hardware (virtio/Gen2 only — no IDE/PIT/BIOS
  emulation); no ambient authority (reachability = device assignment);
  no POSIX coupling of the TCB (the frozen SPEC is the ABI); no system
  runtime drift (pinned portable interpreter, hashed into the
  attestation manifest); no unreleased-SDK imports (clone-clean CI rule,
  the nvsa-os lesson).
- **Delivery sequence (supersedes the interim observations-only plan):
  M52 observatory (unchanged, collectors + claims), M53 pinned node
  image, M54 WASM effector class, M55 node VM (G1: harness-as-PID-1,
  checkpoint/restore drills run against the existing chaos matrix), M56
  micro-VM spike (G2, WHVP), M57 fenced effects (block/kill/power as
  device intents behind the ask queue, host-mediated).**
- **Consequences:** isolation stops being an open item and becomes a
  milestone; the checkpoint/restore drills make kill-resume provable at
  the hardware level; the unikernel endgame inherits the whole M0–M51
  test corpus via the SPEC. Risks: WHVP surface limits on Home (mitigate:
  KVM leg in CI), micro-VM driver work (mitigate: G1 ships first, G2 is
  a spike), hypervisor timing noise on a dev rig (mitigate: logical
  clocks already dominate wall time).
