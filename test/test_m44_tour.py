"""M44: the tour — the OS introduces itself."""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "test"))

import json

from harness_cli import main, EXIT_OK  # noqa: E402


def run_cli(*argv):
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(list(argv))
    out = buf.getvalue().strip()
    return code, (json.loads(out) if out else None)


class TestTour(unittest.TestCase):
    def test_tour_completes_with_all_stops(self):
        code, payload = run_cli("--json", "tour")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(len(payload["stops"]), 5)
        names = [s["stop"] for s in payload["stops"]]
        self.assertEqual(names, ["init", "run", "story", "selfcheck",
                                 "spend"])

    def test_tour_is_sandboxed_and_repeatable(self):
        # running twice in a row works — the sandbox is temp
        for _ in range(2):
            code, payload = run_cli("--json", "tour")
            self.assertEqual(code, EXIT_OK)


if __name__ == "__main__":
    unittest.main()
