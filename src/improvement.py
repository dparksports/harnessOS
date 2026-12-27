"""The self-improvement engine (M14): the system observes its own behavior,
identifies patterns, and self-improves. Skills are auto-discovered, budgets
are auto-tuned, and the improvement dashboard tracks measurable progress.

Review fix (M14-3): verification is execution, not inspection.
`verify_skill` runs the skill through the governed path — a `skill.run`
intent inside a real sandboxed run, so every inner step is proposed,
decided by the monitor, and receipted like any other effect — with
capabilities the VERIFIER chooses (never the skill's own declared
envelope, which would make the check circular). A skill is verified
only when its run finished cleanly and the declared expectations hold.

All journal readers here go through ledger.read_history, so compaction
cannot silently change what the improver sees about a run.
"""

import hashlib
import os

from ledger import LogicalClock, read_history
from protocol import valid_run_id

from distiller import mine_skill


def _run_records(runs_dir, run_id):
    """A run's full history (compaction archives expanded); [] when the
    run has no journal. A broken archive raises — corruption is reported,
    never silently ignored."""
    path = os.path.join(runs_dir, run_id, "journal.jsonl")
    if not os.path.isfile(path):
        return []
    return read_history(path)


def auto_discover_skills(runs_dir, registry, min_runs=2):
    """Continuously scan for completed runs with matching shapes and distill
    skills from them. Returns the list of newly created skill names."""
    journals = []
    for name in sorted(os.listdir(runs_dir)):
        if not os.path.isdir(os.path.join(runs_dir, name)):
            continue
        try:
            records = _run_records(runs_dir, name)
        except Exception:  # noqa: BLE001 — one broken journal must not
            continue       # stop the whole discovery scan
        if not any(r["type"] == "run.finished" for r in records):
            continue
        if any(r["type"] == "intent.denied" for r in records):
            continue
        has_effects = any(r["type"] == "effect.executed" for r in records)
        if not has_effects:
            continue
        journals.append({"run_id": name, "records": records})
    # try all pairs of matching-shape runs
    new_skills = []
    for i in range(len(journals)):
        for j in range(i + 1, len(journals)):
            result = mine_skill([journals[i], journals[j]])
            if result is None:
                continue
            skill_name = f"auto-{journals[i]['run_id']}-{journals[j]['run_id']}"
            existing = registry.by_name(skill_name)
            if existing is not None:
                continue
            registry.register("skill", skill_name, result,
                              created_by="distiller",
                              parents=[journals[i]["run_id"],
                                       journals[j]["run_id"]])
            new_skills.append(skill_name)
    return new_skills


def auto_tune_budgets(runs_dir, registry, default_budget=500):
    """Scan profiler data for completed runs and adjust budgets: if a run
    consistently uses less than 50% of its budget, lower it. If a run was
    budget-exhausted, raise it by 50%."""
    adjustments = []
    for name in sorted(os.listdir(runs_dir)):
        if not os.path.isdir(os.path.join(runs_dir, name)):
            continue
        try:
            records = _run_records(runs_dir, name)
        except Exception:  # noqa: BLE001 — see auto_discover_skills
            continue
        finished = [r for r in records if r["type"] == "run.finished"]
        if not finished:
            continue
        answer = finished[-1]["payload"].get("answer", "")
        model_turns = sum(1 for r in records if r["type"] == "model.turn")
        total_tokens = sum(
            (r["payload"].get("usage") or {}).get("input_tokens", 0)
            + (r["payload"].get("usage") or {}).get("output_tokens", 0)
            for r in records if r["type"] == "model.turn")
        if "budget exhausted" in answer:
            adjustments.append({"run_id": name, "action": "increase",
                                "suggest_multiplier": 1.5})
        elif total_tokens > 0 and model_turns >= 3:
            adjustments.append({"run_id": name, "action": "stable",
                                "tokens": total_tokens})
    return adjustments


def generate_chaos_scenarios(runs_dir, registry):
    """Generate chaos scenarios from real journal patterns: find workflows
    with denials and create targeted chaos tests."""
    scenarios = []
    for name in sorted(os.listdir(runs_dir)):
        if not os.path.isdir(os.path.join(runs_dir, name)):
            continue
        try:
            records = _run_records(runs_dir, name)
        except Exception:  # noqa: BLE001 — see auto_discover_skills
            continue
        denials = [r for r in records if r["type"] == "intent.denied"]
        if denials:
            scenarios.append({
                "run_id": name,
                "denied_intents": [d["payload"]["reason"]
                                   for d in denials],
                "suggestion": "verify that denials are intentional"})
    return scenarios


def _verification_run_id(skill_name: str) -> str:
    """A plain, traversal-free run id for a skill's verification run."""
    candidate = f"skill-verify-{skill_name}"
    if valid_run_id(candidate) and len(candidate) <= 128:
        return candidate
    digest = hashlib.sha256(skill_name.encode("utf-8")).hexdigest()[:12]
    return f"skill-verify-{digest}"


def verify_skill(skill_name, registry, runs_dir, test_params=None,
                 capabilities=None, expect=None) -> dict:
    """M14-3, review fix: prove a skill by EXECUTING it.

    The skill runs through the governed path: the verifier submits a
    real, sandboxed run whose scripted intent is `skill.run` — the agent
    loop proposes every inner step and the monitor decides it, exactly
    as in production. The run's capabilities are the VERIFIER's choice
    (`capabilities`; default none): a skill whose inner steps need more
    than the verifier grants is NOT verified, and the reason says so.
    Using the skill's own declared envelope instead would make the
    check circular.

    `test_params` fills the skill's declared params (sensible test
    values are generated when omitted). `expect` carries scenario
    expectations that must hold: {"answer_contains": str,
    "effect_kinds": [intent kind, ...]}.

    Returns {"verified": bool, "reason": str, "run_id": str, ...} —
    verification is never a rubber stamp: an unexecuted skill is an
    unverified skill.
    """
    art = registry.by_name(skill_name)
    if art is None or art["kind"] != "skill":
        return {"verified": False, "reason": "skill not found",
                "run_id": None}
    content = art["content"]
    steps = content.get("steps") or []
    inner_steps = [s for s in steps if s.get("kind") != "final"]
    params_declared = content.get("params", [])
    params = dict(test_params) if isinstance(test_params, dict) else {}
    missing = [p for p in params_declared if p not in params]
    if missing:
        # generate deterministic test values for undeclared params
        for p in missing:
            params[p] = f"test-{p}"
    from scheduler import RunManager, RunSpec
    run_id = _verification_run_id(skill_name)
    base = run_id
    n = 2
    # every verification attempt is a FRESH run: a previous failed
    # attempt's denials must not poison the next one (a resumed journal
    # would re-report them)
    while os.path.exists(os.path.join(runs_dir, run_id,
                                      "journal.jsonl")):
        run_id = f"{base}-{n}"
        n += 1
    verifier_caps = dict(capabilities) if isinstance(capabilities, dict) \
        else {}
    # the verifier's one unavoidable grant: permission to invoke THIS
    # skill under test (M4-3's allow_skills gate). Every capability the
    # skill's INNER steps need stays the verifier's choice above.
    allow_skills = list(verifier_caps.get("allow_skills") or [])
    if skill_name not in allow_skills:
        allow_skills.append(skill_name)
    verifier_caps["allow_skills"] = allow_skills
    verifier_caps["unattended"] = True  # verification runs unattended
    mgr = RunManager(runs_dir, max_workers=1)
    mgr.submit(RunSpec(
        goal=f"verify skill {skill_name}",
        run_id=run_id,
        capabilities=verifier_caps,
        steps=[{"kind": "intent",
                "intent": {"kind": "skill.run", "skill_name": skill_name,
                           "params": params}},
               {"kind": "final", "answer": "skill verified"}],
        clock=LogicalClock(0)))
    outcomes = mgr.run_all()
    outcome = outcomes.get(run_id, "unknown")
    if outcome != "finished":
        return {"verified": False,
                "reason": f"verification run did not finish cleanly "
                          f"(outcome: {outcome})",
                "run_id": run_id, "outcome": outcome}
    try:
        records = _run_records(runs_dir, run_id)
    except Exception as e:  # noqa: BLE001 — report, never rubber-stamp
        return {"verified": False, "reason": f"journal unreadable: {e}",
                "run_id": run_id}
    denials = [r for r in records if r["type"] == "intent.denied"]
    if denials:
        return {"verified": False,
                "reason": f"the monitor refused the skill's own steps: "
                          f"{denials[0]['payload'].get('reason', '')}",
                "run_id": run_id, "outcome": outcome}
    receipts = [r["payload"].get("receipt") or {}
                for r in records if r["type"] == "effect.executed"]
    errors = [r for r in receipts if r.get("error")]
    if errors:
        return {"verified": False,
                "reason": f"the skill failed mid-execution: "
                          f"{errors[0].get('error')}",
                "run_id": run_id, "outcome": outcome}
    executed = [r for r in receipts if r.get("kind") == "skill_run"]
    if not executed:
        return {"verified": False,
                "reason": "no governed skill.run effect was ever executed",
                "run_id": run_id, "outcome": outcome}
    kinds = [r.get("kind") for r in receipts
             if r.get("kind") not in (None, "skill_run")]
    if expect:
        wanted_kinds = expect.get("effect_kinds") or []
        for kind in wanted_kinds:
            if kind not in kinds:
                return {"verified": False,
                        "reason": f"expected effect {kind!r} did not "
                                  f"execute",
                        "run_id": run_id, "outcome": outcome}
        contains = expect.get("answer_contains")
        if contains is not None:
            answers = [r["payload"].get("answer", "") for r in records
                       if r["type"] == "run.finished"]
            answers += [r.get("answer", "") for r in executed]
            if not any(contains in str(a) for a in answers):
                return {"verified": False,
                        "reason": f"the run's answer never contained "
                                  f"{contains!r}",
                        "run_id": run_id, "outcome": outcome}
    return {"verified": True, "reason": "",
            "run_id": run_id, "outcome": outcome,
            "steps": len(inner_steps), "effects": len(receipts)}


def auto_verify_skills(registry, runs_dir, capabilities=None,
                       test_params=None):
    """Auto-verify every skill by EXECUTING it (see verify_skill) and
    publish a gate fact for the ones that pass. Capabilities are the
    verifier's choice and apply to every skill attempted."""
    verified = []
    for art in registry.all("skill"):
        name = art["name"]
        report = verify_skill(name, registry, runs_dir,
                              test_params=test_params,
                              capabilities=capabilities)
        if report.get("verified"):
            registry.register(
                "fact", f"fact:skill-gate:{name}",
                {"claim_kind": "skill-gate", "skill_name": name,
                 "passed": True},
                created_by="auto-verifier")
            verified.append(name)
    return verified


def improvement_dashboard(runs_dir, registry):
    """Produce a dashboard showing measurable self-improvement over time:
    skills discovered, budget adjustments, and cost trends."""
    skills = registry.all("skill")
    lines = [f"skills: {len(skills)} discovered"]
    total_effects = 0
    total_denials = 0
    for root, dirs, files in os.walk(runs_dir):
        dirs[:] = [d for d in dirs if d not in ("workspace", "artifacts",
                                                "artifact-store")]
        for name in files:
            if not name.endswith(".jsonl") or "journal" not in name:
                continue
            path = os.path.join(root, name)
            try:
                records = read_history(path)
            except Exception:  # noqa: BLE001 — a broken file must not
                continue       # hide the rest of the dashboard
            for rec in records:
                if rec["type"] == "effect.executed":
                    total_effects += 1
                elif rec["type"] == "intent.denied":
                    total_denials += 1
    lines.append(f"effects: {total_effects} executed, {total_denials} denied")
    return lines
