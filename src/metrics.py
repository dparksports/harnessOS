"""Metrics export (M12-0): Prometheus-format counters and gauges.

Read-only — scans the namespace and produces metrics from journal state.
No daemon, no port — the caller (CLI, server, or an external scraper)
invokes `export_metrics(runs_dir)` and gets the text.
"""

import json
import os

from ledger import verify_chain


def export_metrics(runs_dir: str) -> str:
    """Produce Prometheus-format metrics from the namespace."""
    lines = []
    runs = {}  # run_id -> latest outcome
    total_runs = 0
    total_effects = 0
    total_denials = 0
    total_claims = {"verified": 0, "rejected": 0, "quarantined": 0}
    total_model_turns = 0
    cached_turns = 0
    tokens_in = 0
    tokens_out = 0
    journal_count = 0
    journal_bytes = 0

    for root, dirs, files in os.walk(runs_dir):
        dirs[:] = [d for d in dirs
                   if d not in ("workspace", "artifacts", "artifact-store")]
        for name in sorted(files):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(root, name)
            journal_count += 1
            journal_bytes += os.path.getsize(path)
            rel = os.path.relpath(path, runs_dir)
            try:
                with open(path) as f:
                    records = [json.loads(line)
                               for line in f if line.strip()]
            except (json.JSONDecodeError, OSError):
                continue
            for rec in records:
                rtype = rec["type"]
                p = rec.get("payload", {})
                if rtype == "run.started":
                    total_runs += 1
                elif rtype == "effect.executed":
                    total_effects += 1
                elif rtype == "intent.denied":
                    total_denials += 1
                elif rtype == "model.turn":
                    total_model_turns += 1
                    if p.get("cached"):
                        cached_turns += 1
                elif rtype == "claim.verdict":
                    v = p.get("verdict", "unknown")
                    if v in total_claims:
                        total_claims[v] += 1
                if rtype == "sched.completed":
                    runs[p.get("run_id", "?")] = p
                    tokens_in += int(p.get("tokens_in") or 0)
                    tokens_out += int(p.get("tokens_out") or 0)

    outcome_counts = {}
    for p in runs.values():
        o = p.get("outcome", "unknown")
        outcome_counts[o] = outcome_counts.get(o, 0) + 1

    def gauge(name, desc, value):
        """Emit a Prometheus gauge metric line."""
        lines.append(f"# HELP {name} {desc}")
        lines.append(f"# TYPE {name} gauge")
        lines.append(f"{name} {value}")

        """Emit a Prometheus counter metric line."""
    def counter(name, desc, value):
        lines.append(f"# HELP {name} {desc}")
        lines.append(f"# TYPE {name} counter")
        lines.append(f"{name} {value}")

    counter("harnessos_runs_total", "Total runs executed", total_runs)
    counter("harnessos_effects_total", "Total effects executed",
            total_effects)
    counter("harnessos_denials_total", "Total intents denied", total_denials)
    counter("harnessos_model_turns_total", "Total model turns",
            total_model_turns)
    counter("harnessos_cache_hits_total",
            "Model turns served from cache", cached_turns)
    counter("harnessos_tokens_input_total", "Total input tokens", tokens_in)
    counter("harnessos_tokens_output_total", "Total output tokens",
            tokens_out)
    counter("harnessos_claims_verified_total",
            "Claims verified", total_claims["verified"])
    counter("harnessos_claims_rejected_total",
            "Claims rejected", total_claims["rejected"])
    counter("harnessos_claims_quarantined_total",
            "Claims quarantined", total_claims["quarantined"])
    gauge("harnessos_journals", "Number of journal files", journal_count)
    gauge("harnessos_journal_bytes", "Total journal bytes", journal_bytes)

    for outcome, count in sorted(outcome_counts.items()):
        safe = outcome.replace("-", "_").replace(" ", "_")
        lines.append(f'harnessos_runs_by_outcome{{outcome="{safe}"}} {count}')

    # M51: run duration histogram, per-workflow counters, budget gauges
    durations = []
    by_workflow = {}
    budgets = {}
    registry_journal = os.path.join(runs_dir, "registry.journal.jsonl")
    workflow_names = {}
    if os.path.isfile(registry_journal):
        with open(registry_journal) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec["type"] == "registry.published" and \
                        rec["payload"].get("kind") == "workflow":
                    workflow_names[rec["payload"]["name"]] = True
    run_recs = {}
    for root, dirs, files in os.walk(runs_dir):
        dirs[:] = [d for d in dirs
                   if d not in ("workspace", "artifacts", "artifact-store")]
        for name in sorted(files):
            if name != "journal.jsonl":
                continue
            jp = os.path.join(root, name)
            run_id = os.path.basename(root)
            with open(jp) as f:
                recs = [json.loads(l) for l in f if l.strip()]
            run_recs[run_id] = recs
    for run_id, recs in run_recs.items():
        started = finished = None
        wf = None
        for rec in recs:
            p = rec.get("payload", {})
            if rec["type"] == "run.started":
                started = rec["ts"]
                goal = p.get("goal", "")
                if goal.startswith("workflow "):
                    wf = goal[len("workflow "):]
            elif rec["type"] == "run.finished":
                finished = rec["ts"]
        if started and finished:
            from datetime import datetime
            try:
                dur = (datetime.fromisoformat(finished)
                       - datetime.fromisoformat(started)).total_seconds()
                durations.append(dur)
            except ValueError:
                pass
        if wf:
            by_workflow[wf] = by_workflow.get(wf, 0) + 1
    for run_id, recs in run_recs.items():
        for rec in recs:
            pass
    # budget gauges from the registry
    budgets = {}
    from registry import Registry
    reg = Registry(runs_dir)
    for art in reg.all("budget"):
        budgets[art["name"]] = art["content"]
    lines.append("# HELP harnessos_run_duration_seconds Run durations")
    lines.append("# TYPE harnessos_run_duration_seconds histogram")
    buckets = [1, 5, 10, 30, 60, 300, float("inf")]
    counts = [sum(1 for d in durations if d <= b) for b in buckets]
    for b, c in zip(buckets, counts):
        label = "+Inf" if b == float("inf") else str(b)
        lines.append(f'harnessos_run_duration_seconds_bucket{{le="{label}"}} {c}')
    lines.append(f"harnessos_run_duration_seconds_count {len(durations)}")
    for wf, count in sorted(by_workflow.items()):
        lines.append(f'harnessos_workflow_runs_total{{workflow="{wf}"}} {count}')
    for name, content in sorted(budgets.items()):
        ceiling = content.get("tokens")
        if ceiling is not None:
            lines.append(f'harnessos_budget_tokens{{budget="{name}"}} {ceiling}')
    return "\n".join(lines) + "\n"
