import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from protocol import (  # noqa: E402
    GENESIS_PREV, RUN_STARTED, canonicalize, record_hash, validate_record,
)


def sample_record():
    return {
        "v": 1,
        "seq": 0,
        "ts": "2026-09-26T00:00:00+00:00",
        "type": RUN_STARTED,
        "payload": {
            "run_id": "demo-run",
            "goal": "prove the ledger thesis",
            "capabilities": {"allow_commands": ["echo"]},
        },
        "prev": GENESIS_PREV,
        "hash": "0" * 64,  # placeholder; recomputed in tests
    }


class TestProtocol(unittest.TestCase):
    def test_canonicalize_is_key_order_independent(self):
        a = canonicalize({"b": 1, "a": {"d": 2, "c": 3}})
        b = canonicalize({"a": {"c": 3, "d": 2}, "b": 1})
        self.assertEqual(a, b)
        self.assertEqual(a, b'{"a":{"c":3,"d":2},"b":1}')

    def test_sample_record_validates(self):
        rec = sample_record()
        rec["hash"] = record_hash(rec)
        validate_record(rec)  # must not raise

    def test_validate_rejects_missing_field(self):
        rec = sample_record()
        del rec["prev"]
        with self.assertRaises(ValueError):
            validate_record(rec)

    def test_validate_rejects_extra_field(self):
        rec = sample_record()
        rec["extra"] = 1
        with self.assertRaises(ValueError):
            validate_record(rec)

    def test_validate_rejects_unknown_type(self):
        rec = sample_record()
        rec["type"] = "agent.vibes"
        with self.assertRaises(ValueError):
            validate_record(rec)

    def test_tampering_any_field_changes_hash(self):
        rec = sample_record()
        base_hash = record_hash(rec)
        for field, tampered in [
            ("seq", 1),
            ("ts", "2026-09-26T00:00:01+00:00"),
            ("type", "run.finished"),
            ("payload", {"run_id": "other"}),
            ("prev", "f" * 64),
        ]:
            mutated = sample_record()
            mutated[field] = tampered
            self.assertNotEqual(record_hash(mutated), base_hash, field)

    def test_hash_is_deterministic(self):
        rec = sample_record()
        self.assertEqual(record_hash(rec), record_hash(rec))
        self.assertRegex(record_hash(rec), r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
