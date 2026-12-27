#!/usr/bin/env python3
"""M18 demo: the extensible OS — a plugin adds a custom intent kind with
its own verifier and effector handler, without touching the kernel."""
import json, os, shutil, sys, tempfile
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
from plugins import PluginManager
from monitor import decide
from protocol import canonicalize

PLUGIN = '''
def register(api):
    api.add_intent_kind("reverse_text", validator=lambda i: isinstance(i.get("text"), str))
    api.add_verifier("reverse_schema", lambda claim, content, **kw: {"verdict": "pass", "details": "ok"})
    api.add_effector_handler("reverse_text", lambda intent, intent_id, run_id=None: {"kind": "reverse_text", "text": intent.get("text", "")[::-1]})
'''

def main():
    tmp = tempfile.mkdtemp()
    pdir = os.path.join(tmp, "plugins")
    os.makedirs(pdir, exist_ok=True)
    with open(os.path.join(pdir, "reverse.py"), "w") as f:
        f.write(PLUGIN)
    mgr = PluginManager(pdir, trust_plugins=True)
    loaded = mgr.load_all()
    api = mgr.api
    intent = {"kind": "reverse_text", "text": "hello"}
    validator = api.intent_kinds.get("reverse_text")
    assert validator is not None, "plugin intent kind not registered"
    handler = api.effector_handlers.get("reverse_text")
    assert handler is not None, "plugin effector handler not registered"
    receipt = handler(intent, "intent-1", run_id="demo")
    assert receipt["text"] == "olleh"
    print(f"plugin loaded: {loaded}")
    print(f"custom intent: reverse_text('hello') -> '{receipt['text']}'")
    print("EXTENSIBLE DEMO: PASS")
    shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__":
    main()
