//! The monitor, on metal — a faithful port of the write_file/run_command
//! decisions from src/monitor.py (SPEC v1 §decision procedure). Pure and
//! total: no I/O, no clock, no allocation; every input shape gets a
//! decision. Reason strings render BYTE-IDENTICAL to the Python kernel —
//! the Day 11 oracle depends on it. Dynamic pieces (program names) ride
//! as enum payloads rendered by the journal emitter.

#[derive(PartialEq, Clone, Copy)]
pub enum Decision {
    Admit,
    Deny,
}

pub enum Reason<'a> {
    Static(&'static str),
    ProgramInAllow(&'a str),
    ProgramNotInAllow(&'a str),
}

pub enum Capability<'a> {
    None,
    WorkspaceRoot,
    Command(&'a str),
}

pub struct Verdict<'a> {
    pub decision: Decision,
    pub capability: Capability<'a>,
    pub reason: Reason<'a>,
}

impl<'a> Verdict<'a> {
    fn deny_static(reason: &'static str) -> Verdict<'a> {
        Verdict { decision: Decision::Deny, capability: Capability::None,
                  reason: Reason::Static(reason) }
    }
}

/// run_command: admit iff argv[0] is in allow_commands (SPEC v1).
pub fn decide_run_command<'a>(argv: &[&'a str], allow: &[&str]) -> Verdict<'a> {
    if argv.is_empty() || argv.iter().any(|a| a.is_empty()) {
        return Verdict::deny_static(
            "run_command requires a non-empty argv of strings");
    }
    let program = argv[0];
    if allow.contains(&program) {
        Verdict {
            decision: Decision::Admit,
            capability: Capability::Command(program),
            reason: Reason::ProgramInAllow(program),
        }
    } else {
        Verdict {
            decision: Decision::Deny,
            capability: Capability::None,
            reason: Reason::ProgramNotInAllow(program),
        }
    }
}

/// Path check for write_file (SPEC v1): deny empty, absolute, or `..`
/// components — the v1 rules, byte-identical reasons.
pub fn path_error(path: &str) -> Option<&'static str> {
    if path.is_empty() {
        return Some("requires a non-empty path");
    }
    if path.starts_with('/') {
        return Some("absolute path");
    }
    // split on '/' and '\' without allocation; every component must be
    // a plain non-empty name
    let bytes = path.as_bytes();
    let mut start = 0usize;
    for i in 0..=bytes.len() {
        if i == bytes.len() || bytes[i] == b'/' || bytes[i] == b'\\' {
            let part = &path[start..i];
            if part.is_empty() || part == "." || part == ".." {
                return Some("path traversal or empty component not allowed");
            }
            start = i + 1;
        }
    }
    None
}

pub fn decide_write_file(path: &str) -> Verdict<'_> {
    match path_error(path) {
        Some(err) => Verdict::deny_static(err),
        None => Verdict {
            decision: Decision::Admit,
            capability: Capability::WorkspaceRoot,
            reason: Reason::Static("relative path within run workspace"),
        },
    }
}
