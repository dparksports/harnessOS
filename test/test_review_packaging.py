"""Review remediation: the wheel ships EVERY module in src/ — asserted
against the actual archive contents, not just a successful build.

The py-modules list used to be hand-maintained in pyproject.toml and
had drifted: a freshly pip-installed `harness` crashed on first use
because shipped monitor/agent code imports modules the list forgot
(attenuate, fencing, modes, devices, replay, ws, ...). setup.py now
derives the module list from the src/ directory at build time, so a
new module is picked up automatically; these tests are the belt to
that brace — the built archive is compared against the source tree in
BOTH directions, and the console scripts are checked too.

The build never installs anything into the interpreter running the
suite: `pip wheel --no-build-isolation` only reads the ambient build
backend.
"""
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")


def _src_modules():
    """The modules setup.py ships: every src/*.py, underscore files
    excluded (the usual py-modules convention)."""
    return sorted(
        name[:-3] for name in os.listdir(SRC)
        if name.endswith(".py") and not name.startswith("_"))


class TestWheelShipsEveryModule(unittest.TestCase):
    """The shipped artifact covers the whole source tree."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        dist = os.path.join(cls.tmp.name, "dist")
        build = subprocess.run(
            [sys.executable, "-m", "pip", "wheel", "--no-deps",
             "--no-build-isolation", "-w", dist, REPO],
            capture_output=True, text=True, timeout=600)
        wheels = []
        if os.path.isdir(dist):
            wheels = [f for f in os.listdir(dist) if f.endswith(".whl")]
        if build.returncode != 0 or not wheels:
            raise AssertionError(
                f"wheel build failed:\n{build.stderr[-800:]}")
        cls.wheel_path = os.path.join(dist, wheels[0])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _wheel_names(self):
        with zipfile.ZipFile(self.wheel_path) as zf:
            return zf.namelist()

    def test_every_src_module_is_in_the_wheel(self):
        shipped = {n for n in self._wheel_names() if n.endswith(".py")}
        for module in _src_modules():
            self.assertIn(
                f"{module}.py", shipped,
                f"src/{module}.py is NOT in the wheel — the installed "
                f"harness would crash on import")

    def test_wheel_ships_no_stray_top_level_modules(self):
        shipped_top = sorted(
            n[:-3] for n in self._wheel_names()
            if n.endswith(".py") and "/" not in n)
        self.assertEqual(shipped_top, _src_modules())

    def test_console_script_entry_points_are_declared(self):
        entries = [n for n in self._wheel_names()
                   if n.endswith("entry_points.txt")]
        self.assertTrue(entries, "no entry_points.txt in the wheel")
        with zipfile.ZipFile(self.wheel_path) as zf:
            text = zf.read(entries[0]).decode()
        self.assertIn("harness = harness_cli:main", text)
        self.assertIn("harnessos = cli:main", text)


if __name__ == "__main__":
    unittest.main()
