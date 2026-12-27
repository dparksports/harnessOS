"""The plugin architecture (M18): developers can add new intent kinds,
verifiers, and effector handlers without touching the kernel.

A plugin is a Python module with a `register(plugin_api)` function that
receives a `PluginAPI` object. The plugin calls `api.add_intent_kind()`,
`api.add_verifier()`, or `api.add_effector_handler()` to extend the system.

What a plugin IS, plainly: arbitrary Python, executed in this process
with everything this process can do. There is no schema validation and
no capability scoping at load time — an earlier version of this
docstring claimed both — because none is possible for code that runs
in-process: a plugin can read the journal, the environment and the
network exactly as the kernel can. The monitor governs agent intents,
not imported code. So loading is an explicit, acknowledged act:
`PluginManager(dir, trust_plugins=True)`. Leave it False and load()
refuses, saying why. A plugin directory is as trusted as the kernel's
own source; install from it accordingly.
"""

import importlib
import importlib.util
import os

from protocol import INTENT_KINDS


class PluginAPI:
    """The interface plugins use to extend the system."""

    def __init__(self):
        self._intent_kinds = {}
        self._verifiers = {}
        self._effector_handlers = {}

    def add_intent_kind(self, kind: str, validator=None):
        """Register a new intent kind with an optional validator."""
        if kind in INTENT_KINDS:
            raise ValueError(f"intent kind {kind!r} already exists")
        self._intent_kinds[kind] = validator

    def add_verifier(self, name: str, verifier):
        """Register a named verifier for the believe pipe."""
        if name in self._verifiers:
            raise ValueError(f"verifier {name!r} already exists")
        self._verifiers[name] = verifier

    def add_effector_handler(self, kind: str, handler):
        """Register an effector handler for a custom intent kind."""
        if kind in self._effector_handlers:
            raise ValueError(f"effector handler for {kind!r} already exists")
        self._effector_handlers[kind] = handler

    @property
    def intent_kinds(self):
        return dict(self._intent_kinds)

    @property
    def verifiers(self):
        return dict(self._verifiers)

    @property
    def effector_handlers(self):
        return dict(self._effector_handlers)


class PluginManager:
    """Discovers, loads, and manages plugins from a directory."""

    def __init__(self, plugins_dir: str, trust_plugins: bool = False):
        self.plugins_dir = os.path.abspath(plugins_dir)
        os.makedirs(self.plugins_dir, exist_ok=True)
        self.trust_plugins = trust_plugins
        self.load_errors = {}  # plugin name -> why it did not load
        self._plugins = {}  # name -> module
        self._api = PluginAPI()

    def _acknowledged(self) -> None:
        if not self.trust_plugins:
            raise PermissionError(
                "a plugin is arbitrary Python executed in this process "
                "with full privileges; construct PluginManager(dir, "
                "trust_plugins=True) to load from "
                f"{self.plugins_dir!r}")

    @property
    def api(self):
        return self._api

    def discover(self) -> list:
        """Find all .py files in the plugins directory."""
        return [f[:-3] for f in os.listdir(self.plugins_dir)
                if f.endswith(".py") and not f.startswith("_")]

    def load(self, name: str):
        """Load a plugin by name from the plugins directory."""
        self._acknowledged()
        path = os.path.join(self.plugins_dir, f"{name}.py")
        if not os.path.isfile(path):
            raise ValueError(f"plugin {name!r} not found at {path}")
        spec = importlib.util.spec_from_file_location(
            f"harnessos_plugin_{name}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if not hasattr(module, "register"):
            raise ValueError(f"plugin {name!r} has no register() function")
        module.register(self._api)
        self._plugins[name] = module
        return module

    def load_all(self) -> list:
        """Load all discoverable plugins."""
        loaded = []
        for name in self.discover():
            try:
                self.load(name)
                loaded.append(name)
            except Exception as e:  # noqa: BLE001
                # a broken plugin doesn't prevent others from loading —
                # but it is never silently skipped: the reason is kept
                self.load_errors[name] = f"{type(e).__name__}: {e}"[:200]
        return loaded

    @property
    def loaded_plugins(self) -> list:
        return list(self._plugins.keys())

    def get_intent_validator(self, kind: str):
        return self._api.intent_kinds.get(kind)

    def get_verifier(self, name: str):
        return self._api.verifiers.get(name)

    def get_effector_handler(self, kind: str):
        return self._api.effector_handlers.get(kind)
