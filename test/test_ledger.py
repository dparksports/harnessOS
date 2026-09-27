import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from ledger import ChainError, Ledger, verify_chain  # noqa: E402
from protocol import GENESIS_PREV, RUN_STARTED  # noqa: E402


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "journal.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_genesis_prev_is_64_zeros(self):
        led = Ledger(self.path).open()
        rec = led.append(RUN_STARTED, {"run_id": "r", "goal": "g"})
        self.assertEqual(rec["prev"], GENESIS_PREV)
        self.assertEqual(rec["seq"], 0)
        verify_chain(led.records)
        led.close()

    def test_append_1000_and_verify(self):
        led = Ledger(self.path).open()
        for i in range(1000):
            led.append(RUN_STARTED, {"run_id": "r", "goal": f"g{i}"})
        self.assertEqual(len(led.records), 1000)
        verify_chain(led.records)
        led.close()

    def test_corruption_is_detected(self):
        led = Ledger(self.path).open()
        for i in range(5):
            led.append(RUN_STARTED, {"run_id": "r", "goal": f"goals-{i}-aaaaaaaaaa"})
        led.close()
        # flip one byte inside a middle record's payload (keeps JSON parseable)
        with open(self.path, "rb") as f:
            data = bytearray(f.read())
        idx = data.find(b"goals-2")
        data[idx] = ord("X")
        with open(self.path, "wb") as f:
            f.write(data)
        with self.assertRaises(ChainError):
            Ledger.verify_file(self.path)

    def test_crash_simulation_reopen_and_continue(self):
        led = Ledger(self.path).open()
        a = led.append(RUN_STARTED, {"run_id": "r", "goal": "before crash"})
        led.close()  # simulated process death

        led2 = Ledger(self.path).open()  # fresh instance, fresh process
        self.assertEqual(led2.cursor, 1)
        b = led2.append(RUN_STARTED, {"run_id": "r", "goal": "after crash"})
        self.assertEqual(b["prev"], a["hash"])
        verify_chain(led2.records)
        led2.close()
        Ledger.verify_file(self.path)

    def test_torn_tail_is_truncated(self):
        led = Ledger(self.path).open()
        led.append(RUN_STARTED, {"run_id": "r", "goal": "survivor"})
        led.close()
        with open(self.path, "ab") as f:
            f.write(b'{"v":1,"seq":1,"ts":"2026')  # torn mid-write
        led2 = Ledger(self.path).open()
        self.assertEqual(led2.cursor, 1)
        led2.append(RUN_STARTED, {"run_id": "r", "goal": "appended after repair"})
        verify_chain(led2.records)
        led2.close()

    def test_refuses_to_append_to_invalid_journal(self):
        led = Ledger(self.path).open()
        led.append(RUN_STARTED, {"run_id": "r", "goal": "one"})
        led.close()
        with open(self.path, "r+b") as f:
            data = bytearray(f.read())
            data[120] = data[120]  # locate; flip a byte in first record
            for i, byte in enumerate(data):
                if byte == ord("o"):  # first 'o' of goal text region
                    data[i] = ord("0")
                    break
            f.seek(0)
            f.write(data)
        led2 = Ledger(self.path)
        with self.assertRaises(ChainError):
            led2.open()


if __name__ == "__main__":
    unittest.main()
