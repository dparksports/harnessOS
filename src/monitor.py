"""The monitor: pure decision procedure. Frozen contract: SPEC.md.

decide() has no I/O, no logging, no side effects. Denied decisions are decisions
too — the caller journals them.
"""

WORKSPACE_ROOT_GRANT = "workspace-root"


def _deny(reason: str) -> dict:
    return {"decision": "deny", "reason": reason}


def _admit(capability: str, reason: str) -> dict:
    return {"decision": "admit", "capability": capability, "reason": reason}


def decide(intent: dict, capabilities: dict) -> dict:
    kind = intent.get("kind")

    if kind == "write_file":
        path = intent.get("path")
        if not isinstance(path, str) or not path:
            return _deny("write_file requires a non-empty path")
        if path.startswith("/"):
            return _deny("absolute paths not allowed")
        if ".." in path.split("/"):
            return _deny("path traversal ('..') not allowed")
        return _admit(WORKSPACE_ROOT_GRANT,
                      "relative path within run workspace")

    if kind == "run_command":
        argv = intent.get("argv")
        if not isinstance(argv, list) or not argv or \
                not all(isinstance(a, str) for a in argv):
            return _deny("run_command requires a non-empty argv of strings")
        program = argv[0]
        allowed = capabilities.get("allow_commands", []) \
            if isinstance(capabilities, dict) else []
        if program in allowed:
            return _admit(f"command:{program}",
                          f"program {program!r} in allow_commands")
        return _deny(f"program {program!r} not in allow_commands")

    return _deny("unknown intent kind")
