"""Verifier chains for the believe pipe (M5-1).

Pure decision combiners: a chain runs ordered checks until one returns
verified or rejected; otherwise the claim stays quarantined. Deterministic —
no LLM judges in this milestone.
"""

MAX_OBSERVE = 1024 * 1024


def schema_check(claim, content, reobserve=None, trusted=None) -> dict:
    if content is None or not str(content).strip():
        return {"verdict": "rejected", "details": "empty content"}
    return {"verdict": "pass", "details": "schema ok"}


def size_sanity(claim, content, reobserve=None, trusted=None,
                cap=MAX_OBSERVE) -> dict:
    if content is None or len(content) < 1:
        return {"verdict": "rejected", "details": "empty content"}
    if len(content) > cap:
        return {"verdict": "rejected",
                "details": f"content exceeds {cap} bytes"}
    return {"verdict": "pass", "details": "size ok"}


def registered_source(claim, content, reobserve=None, trusted=None) -> dict:
    if claim["source_ref"] in (trusted or []):
        return {"verdict": "verified",
                "details": "source in trusted_sources"}
    return {"verdict": "pass", "details": "source not registered"}


def spot_reexec(claim, content, reobserve=None, trusted=None) -> dict:
    if reobserve is None:
        return {"verdict": "quarantined",
                "details": "no re-observation available"}
    fresh = reobserve(claim["source_ref"])
    if fresh is None:
        return {"verdict": "quarantined", "details": "re-observation failed"}
    if fresh != content:
        return {"verdict": "rejected",
                "details": "source changed between observations"}
    return {"verdict": "verified", "details": "re-observation matches"}


VERIFIERS = {
    "schema_check": schema_check,
    "size_sanity": size_sanity,
    "registered_source": registered_source,
    "spot_reexec": spot_reexec,
}

CHAINS = {
    "web": ["schema_check", "size_sanity", "spot_reexec"],
    "file-external": ["schema_check", "size_sanity"],
}
TRUSTED_CHAINS = {
    "web": ["registered_source", "schema_check"],
    "file-external": ["registered_source", "schema_check"],
}


def run_chain(source_kind: str, claim: dict, content, reobserve=None,
              trusted=None, trusted_policy: bool = False) -> dict:
    """Run the source kind's chain in order; first verified/rejected wins,
    an explicit quarantine inside a verifier wins, and falling off the end
    leaves the claim quarantined."""
    chain = (TRUSTED_CHAINS if trusted_policy else CHAINS).get(source_kind)
    if not chain:
        return {"verdict": "quarantined", "method": "no-chain",
                "details": f"no chain configured for {source_kind!r}"}
    for name in chain:
        verdict = VERIFIERS[name](claim, content, reobserve=reobserve,
                                  trusted=trusted)
        if verdict["verdict"] in ("verified", "rejected", "quarantined"):
            return {"verdict": verdict["verdict"], "method": name,
                    "details": verdict["details"]}
    return {"verdict": "quarantined", "method": "chain-exhausted",
            "details": "no verifier concluded"}
