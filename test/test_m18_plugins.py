import json, os, sys, tempfile, unittest
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from plugins import PluginAPI, PluginManager

PLUGIN_GOOD = '''
def register(api):
    api.add_intent_kind("translate", validator=lambda i: isinstance(i.get("text"), str))
    api.add_verifier("translate_schema", lambda claim, content, **kw: {"verdict": "pass", "details": "ok"})
    api.add_effector_handler("translate", lambda intent, intent_id, run_id=None: {"kind": "translate", "text": intent.get("text", "")[::-1]})
'''

PLUGIN_BAD = '''
def register(api):
    raise RuntimeError("broken plugin")
'''

class TestPluginManager(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pdir = os.path.join(self.tmp.name, "plugins")
        os.makedirs(self.pdir, exist_ok=True)
        with open(os.path.join(self.pdir, "translate.py"), "w") as f:
            f.write(PLUGIN_GOOD)
        self.mgr = PluginManager(self.pdir, trust_plugins=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_discover_finds_plugins(self):
        self.assertIn("translate", self.mgr.discover())

    def test_load_registers_intent_verifier_effector(self):
        self.mgr.load("translate")
        self.assertIn("translate", self.mgr.api.intent_kinds)
        self.assertIn("translate_schema", self.mgr.api.verifiers)
        self.assertIn("translate", self.mgr.api.effector_handlers)

    def test_cannot_override_existing_intent_kind(self):
        api = PluginAPI()
        with self.assertRaises(ValueError):
            api.add_intent_kind("write_file", None)

    def test_broken_plugin_doesnt_prevent_others(self):
        with open(os.path.join(self.pdir, "broken.py"), "w") as f:
            f.write(PLUGIN_BAD)
        loaded = self.mgr.load_all()
        self.assertIn("translate", loaded)
        self.assertNotIn("broken", loaded)

    def test_plugin_registry_round_trip(self):
        from registry import Registry
        reg = Registry(os.path.join(self.tmp.name, "reg"))
        self.mgr.load("translate")
        api = self.mgr.api
        for kind, validator in api.intent_kinds.items():
            reg.register("workflow", f"plugin-{kind}", {"plugin_kind": kind}, "test")
        self.assertTrue(any(a["name"].startswith("plugin-") for a in reg.all("workflow")))

if __name__ == "__main__":
    unittest.main()
