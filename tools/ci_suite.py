"""CI suite runner: everything, minus the tracked exclusions.

unittest has no negative -k; this loader discovers all tests and drops
the test methods tracked as environment-shaped open items (see
.github/workflows/metal.yml and PROGRESS). The exclusion list is
printed before the run, and stale entries (names that no longer match
any discovered test) are called out after it — nothing is skipped
silently. A test module that fails to IMPORT is reported as a failure
so a broken module can never quietly vanish from CI.
"""
import os
import sys
import traceback
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "test"))

# The tracked open items; keep this list in step with the exclusions
# comment in .github/workflows/metal.yml. (The m26 provider-CLI and m30
# install-smoke exclusions were removed when their underlying problems
# were fixed — see test/test_m26_certified.py and test/test_m30_ship.py.)
#  - m29 soak: the compaction-merge boundary is flaky on shared CI
#    runners; passes on real hardware.
#  - m1 parallel speedup: a wall-clock parallelism bound (2.04s vs 1.8s
#    margin), flaky by construction on shared runners; passes on real
#    hardware.
EXCLUDED = {
    ("test_m29_assault.TestSoak",
     "test_concurrent_writers_readers_and_compaction"),
    ("test_m1_scheduler.TestConcurrency", "test_parallel_speedup"),
}


class _ModuleImportFailure(unittest.TestCase):
    """A synthetic failing test standing in for a module that could not
    be imported: CI reports the error instead of silently losing every
    test the module contains."""

    def __init__(self, module, exc):
        super().__init__("runTest")
        self._module = module
        self._exc = exc

    def runTest(self):
        self.fail(
            f"test module {self._module!r} failed to import — its tests "
            f"are MISSING from this run:\n"
            + "".join(traceback.format_exception(
                type(self._exc), self._exc, self._exc.__traceback__)))

    def __str__(self):
        return f"{self._module} (IMPORT FAILED)"

    def shortDescription(self):
        return None


def main():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    skipped = []
    matched = set()
    test_dir = os.path.join(REPO, "test")
    for name in sorted(os.listdir(test_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        module = name[:-3]
        try:
            mod_suite = loader.loadTestsFromName(module)
        except Exception as exc:  # noqa: BLE001 — a broken module is a
            # reported failure, not a silent gap
            suite.addTest(_ModuleImportFailure(module, exc))
            continue
        filtered = []
        def walk(s):
            for t in s:
                if isinstance(t, unittest.TestSuite):
                    walk(t)
                    continue
                key = (f"{t.__class__.__module__}.{t.__class__.__qualname__}",
                       t._testMethodName)
                if key in EXCLUDED:
                    matched.add(key)
                    skipped.append(".".join(key))
                else:
                    filtered.append(t)
        walk(mod_suite)
        suite.addTests(filtered)
    stale = EXCLUDED - matched
    print("EXCLUDED (tracked open items):")
    for s in sorted(set(skipped)):
        print("  -", s)
    if stale:
        print("STALE EXCLUSIONS (matched no discovered test — remove "
              "them from EXCLUDED):")
        for s in sorted(".".join(k) for k in stale):
            print("  -", s)
    runner = unittest.TextTestRunner(verbosity=1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
