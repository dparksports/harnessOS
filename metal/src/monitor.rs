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

/// Path check for write_file (SPEC v1): every reason monitor.py's
/// `_path_error` gives, in its order, byte-identical — empty, too long,
/// absolute, then each component (after `\` is read as `/`): empty, `.`
/// or `..`, then anything outside the safe set. The port used to stop
/// after the third: a `~`, a `%`, a unicode look-alike or a 513-byte
/// path was admitted here and denied by Python — two kernels, two
/// decisions.
pub fn path_error(path: &str) -> Option<&'static str> {
    if path.is_empty() {
        return Some("requires a non-empty path");
    }
    if path.chars().count() > 512 {
        return Some("path too long");
    }
    if path.starts_with('/') {
        return Some("absolute path");
    }
    // split on '/' and '\' without allocation; every component must be
    // a plain non-empty safe name
    let bytes = path.as_bytes();
    let mut start = 0usize;
    for i in 0..=bytes.len() {
        if i == bytes.len() || bytes[i] == b'/' || bytes[i] == b'\\' {
            let part = &path[start..i];
            if part.is_empty() || part == "." || part == ".." {
                return Some("path traversal or empty component not allowed");
            }
            if !part.bytes().all(safe_component_byte) {
                return Some("unsafe characters in path component");
            }
            start = i + 1;
        }
    }
    None
}

/// One byte of a safe component — the mirror of monitor.py's
/// `_SAFE_COMPONENT` = `[A-Za-z0-9._@ +{}\[\]-]+`. A non-ASCII character
/// is all bytes >= 0x80, so it fails exactly as Python's match fails.
fn safe_component_byte(b: u8) -> bool {
    matches!(b,
        b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9'
        | b'.' | b'_' | b'@' | b' ' | b'+' | b'{' | b'}' | b'[' | b']' | b'-'
    )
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
