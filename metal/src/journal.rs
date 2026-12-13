//! The journal, SPEC v1, on metal — no allocator, fixed buffers.
//!
//! Canonical form (frozen contract): UTF-8 JSON, recursively sorted keys,
//! separators "," and ":", ensure_ascii=false. We control every shape we
//! emit, so "sorted keys" is achieved by emitting fields in sorted order
//! by construction — the byte-compat oracle (Day 11) enforces this
//! against the Python kernel record for record.
//!
//! hash = sha256(canonical({payload, prev, seq, ts, type, v}))
//! line = canonical({hash, payload, prev, seq, ts, type, v})

use crate::sha256::{sha256, Sha256};

// "0" * 64 as bytes (str::repeat is not const).
mod const_str {
    pub const ZEROS_64: &[u8; 64] = b"0000000000000000000000000000000000000000000000000000000000000000";
}
pub use const_str::ZEROS_64 as GENESIS_PREV_BYTES;

pub const PROTOCOL_VERSION: u32 = 1;

/// Fixed canonical-JSON writer. Overflow = hard error (the caller decides
/// boot fate); records never silently truncate — that is the whole point.
pub struct Canon {
    pub buf: [u8; 1024],
    pub len: usize,
    overflow: bool,
}

impl Canon {
    pub fn new() -> Self {
        Canon { buf: [0; 1024], len: 0, overflow: false }
    }

    pub fn raw(&mut self, s: &str) {
        for &b in s.as_bytes() {
            if self.len >= self.buf.len() {
                self.overflow = true;
                return;
            }
            self.buf[self.len] = b;
            self.len += 1;
        }
    }

    pub fn u32(&mut self, v: u32) {
        let mut tmp = [0u8; 10];
        let mut n = 0;
        let mut x = v;
        loop {
            tmp[n] = b'0' + (x % 10) as u8;
            x /= 10;
            n += 1;
            if x == 0 {
                break;
            }
        }
        for i in (0..n).rev() {
            self.raw(core::str::from_utf8(&[tmp[i]]).unwrap_or("?"));
        }
    }

    /// One byte, as-is — the UTF-8 continuation bytes of a string
    /// literal are not valid UTF-8 on their own, so `raw` cannot write
    /// them.
    pub fn byte(&mut self, b: u8) {
        if self.len >= self.buf.len() {
            self.overflow = true;
            return;
        }
        self.buf[self.len] = b;
        self.len += 1;
    }

    /// JSON string literal, written exactly as Python's canonicalize()
    /// writes it (ensure_ascii=False): `"` and `\` escaped, the short
    /// escapes \b \t \n \f \r, every other control character as \u00xx,
    /// and everything else — non-ASCII included — as its own UTF-8 bytes.
    ///
    /// The text is NOT "controlled ASCII": the first live session's
    /// final answer held a typographic dash, and the old writer stopped
    /// right there, mid-string — the journal kept a record that was not
    /// JSON, and the console said the chain verified. A string that
    /// cannot be written whole is never written at all: the overflow
    /// flag stands and the caller refuses the record.
    pub fn jstr(&mut self, s: &str) {
        self.raw("\"");
        for &b in s.as_bytes() {
            match b {
                b'"' => self.raw("\\\""),
                b'\\' => self.raw("\\\\"),
                0x08 => self.raw("\\b"),
                0x09 => self.raw("\\t"),
                0x0A => self.raw("\\n"),
                0x0C => self.raw("\\f"),
                0x0D => self.raw("\\r"),
                0x00..=0x1F => {
                    self.raw("\\u00");
                    let hx = crate::hex32(b as u32);
                    self.raw(core::str::from_utf8(&hx[6..8]).unwrap_or("??"));
                }
                _ => self.byte(b),
            }
        }
        self.raw("\"");
    }

    pub fn ok(&self) -> bool {
        !self.overflow
    }

    pub fn bytes(&self) -> &[u8] {
        &self.buf[..self.len]
    }
}

/// Days-from-civil (Howard Hinnant's algorithm) — the logical clock is
/// base epoch + seq seconds, formatted exactly as Python's
/// datetime.fromtimestamp(n, tz=utc).isoformat() for whole seconds:
/// "YYYY-MM-DDTHH:MM:SS+00:00".
pub fn iso_from_epoch_secs(secs: u64, out: &mut [u8; 25]) {
    let days = (secs / 86400) as i64;
    let rem = (secs % 86400) as u32;
    let (h, mi, s) = (rem / 3600, (rem % 3600) / 60, rem % 60);
    // civil from days
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe as i64 + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = if m <= 2 { y + 1 } else { y };
    let two = |v: u32| [(b'0' + (v / 10) as u8), (b'0' + (v % 10) as u8)];
    let yv = y as u32;
    let parts: [&[u8]; 13] = [
        &two(yv / 100), &two(yv % 100), b"-", &two(m as u32), b"-",
        &two(d as u32), b"T", &two(h), b":", &two(mi), b":", &two(s),
        b"+00:00",
    ];
    let mut i = 0;
    for p in parts.iter() {
        for &b in p.iter() {
            out[i] = b;
            i += 1;
        }
    }
}

pub fn iso_str<'a>(secs: u64, buf: &'a mut [u8; 25]) -> &'a str {
    iso_from_epoch_secs(secs, buf);
    core::str::from_utf8(&buf[..25]).unwrap_or("1970-01-01T00:00:00+00:00")
}

/// The record body in canonical order: payload, prev, seq, ts, type, v.
/// The caller emits the payload's INNER fields pre-sorted.
pub struct Record {
    pub seq: u32,
    pub rtype: &'static str,
    pub prev: [u8; 64],
    pub ts_secs: u64,
}

impl Record {
    pub fn body<F: FnOnce(&mut Canon)>(&self, emit_payload: F) -> [u8; 1024] {
        let mut c = Canon::new();
        c.raw("{\"payload\":");
        emit_payload(&mut c);
        c.raw(",\"prev\":");
        let prev_str = core::str::from_utf8(&self.prev).unwrap_or("");
        c.jstr(prev_str);
        c.raw(",\"seq\":");
        c.u32(self.seq);
        c.raw(",\"ts\":");
        let mut tb = [0u8; 25];
        c.jstr(iso_str(self.ts_secs, &mut tb));
        c.raw(",\"type\":");
        c.jstr(self.rtype);
        c.raw(",\"v\":1}");
        if !c.ok() {
            return [0u8; 1024]; // does not fit: nothing, never a prefix
        }
        let mut out = [0u8; 1024];
        out[..c.len].copy_from_slice(&c.bytes()[..c.len]);
        out
    }

    pub fn hash_of(body: &[u8]) -> [u32; 8] {
        sha256(body)
    }

    /// The journal line: {"hash":…,"payload":…,"prev":…,"seq":…,"ts":…,
    /// "type":…,"v":1} — same body, hash first.
    ///
    /// Total (review fix): a record that does not fit the 1024-byte
    /// line, or that carries a string which cannot be written whole,
    /// yields n == 0 — the caller refuses it. The old path copied
    /// `body[1..]` behind a 75-byte prefix without a bound (a panic for
    /// every body of 951 bytes or more: the "refusing to truncate"
    /// branch behind it could never be reached), and never looked at
    /// Canon::ok().
    pub fn line<F: FnOnce(&mut Canon)>(
        &self,
        emit_payload: F,
    ) -> ([u8; 1024], usize, [u32; 8]) {
        let mut body = [0u8; 1024];
        let blen;
        let digest;
        {
            let mut c = Canon::new();
            c.raw("{\"payload\":");
            emit_payload(&mut c);
            c.raw(",\"prev\":");
            let prev_str = core::str::from_utf8(&self.prev).unwrap_or("");
            c.jstr(prev_str);
            c.raw(",\"seq\":");
            c.u32(self.seq);
            c.raw(",\"ts\":");
            let mut tb = [0u8; 25];
            c.jstr(iso_str(self.ts_secs, &mut tb));
            c.raw(",\"type\":");
            c.jstr(self.rtype);
            c.raw(",\"v\":1}");
            if !c.ok() {
                return ([0u8; 1024], 0, [0u32; 8]);
            }
            blen = c.len;
            body[..c.len].copy_from_slice(&c.bytes()[..c.len]);
            digest = {
                let mut h = Sha256::new();
                h.update(&body[..c.len]);
                h.finish()
            };
        }
        // line = body with "hash":"…" prepended after the opening brace
        let mut c = Canon::new();
        c.raw("{\"hash\":\"");
        for w in digest {
            let hx = crate::hex32(w);
            let s = core::str::from_utf8(&hx).unwrap_or("????????");
            c.raw(s);
        }
        c.raw("\",");
        let mut line = [0u8; 1024];
        if !c.ok() || c.len + blen - 1 > line.len() {
            return (line, 0, digest);
        }
        let n = c.len;
        line[..c.len].copy_from_slice(&c.bytes()[..c.len]);
        line[n..n + blen - 1].copy_from_slice(&body[1..blen]); // skip '{'
        (line, n + blen - 1, digest)
    }
}

/// hex digest of [u32;8] into a 64-byte ASCII buffer
pub fn digest_hex(d: &[u32; 8]) -> [u8; 64] {
    let mut out = [0u8; 64];
    for (i, w) in d.iter().enumerate() {
        let hx = crate::hex32(*w);
        out[i * 8..(i + 1) * 8].copy_from_slice(&hx);
    }
    out
}
