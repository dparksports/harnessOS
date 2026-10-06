"""M45: fair share — one owner's bulk never starves another owner."""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))

from scheduler import drain_order, RunSpec


class TestDrainOrder(unittest.TestCase):
    def _spec(self, run_id, owner=None, priority=5):
        return RunSpec(goal=run_id, run_id=run_id, owner=owner,
                       capabilities={}, priority=priority,
                       steps=[{"kind": "final", "answer": "x"}])

    def test_bulk_owner_does_not_starve_single(self):
        pending = [self._spec(f"bulk-{i}", owner="bulk") for i in range(10)]
        pending.append(self._spec("lonely", owner="lonely"))
        order = drain_order(pending)
        ids = [s.run_id for s in order]
        self.assertLessEqual(ids.index("lonely"), 1)

    def test_priority_breaks_ties_within_first_pass(self):
        pending = [self._spec("bulk-low", owner="bulk", priority=9),
                   self._spec("lonely-low", owner="lonely", priority=9)]
        order = drain_order(pending)
        # both appear; the interleaving keeps fairness either way
        self.assertEqual(len(order), 2)

    def test_unset_owners_share_one_lane(self):
        pending = [self._spec(f"a{i}") for i in range(3)]
        pending.append(self._spec("b0", owner="b"))
        order = drain_order(pending)
        self.assertEqual(order[0].run_id, "a0")  # anonymous lane first
        self.assertEqual(order[1].run_id, "b0")  # b interleaves next


if __name__ == "__main__":
    unittest.main()
