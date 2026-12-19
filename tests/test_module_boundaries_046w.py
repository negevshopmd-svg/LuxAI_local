"""Keep window and plugin features independently importable and free of name collisions."""
import ast
import inspect
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import main
from luxai import extensions_runtime, runtime_common, runtime_helpers, window_audio


ROOT = Path(__file__).resolve().parents[1]
OWNERS = (main.MainWindow, extensions_runtime.ExtensionsRuntime)


class ModuleBoundaryTests(unittest.TestCase):
    def test_each_feature_method_has_one_owner(self):
        for owner in OWNERS:
            seen = {}
            for cls in owner.__mro__:
                if cls is not owner and not cls.__module__.startswith("luxai."):
                    continue
                for name, value in vars(cls).items():
                    if name.startswith("__") or not (inspect.isfunction(value) or
                            isinstance(value, (property, staticmethod, classmethod))):
                        continue
                    self.assertNotIn(name, seen, f"{cls.__name__}.{name} shadows {seen.get(name)}")
                    seen[name] = cls.__name__

    def test_features_do_not_import_their_coordinators(self):
        # Check function-local imports too, so lazy imports cannot hide a cycle.
        for owner in OWNERS:
            for cls in owner.__bases__:
                if not cls.__module__.startswith("luxai."):
                    continue
                source = Path(inspect.getfile(cls))
                tree = ast.parse(source.read_text(encoding="utf-8-sig"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    elif isinstance(node, ast.ImportFrom):
                        names = [node.module] if node.module else []
                        if node.module in (None, "luxai"):
                            names.extend(a.name for a in node.names)
                    else:
                        continue
                    self.assertFalse({"main", "extensions_runtime", "luxai.extensions_runtime"}.intersection(names),
                                     f"{source.name}:{node.lineno}")

    def test_helpers_work_without_loading_qt_or_the_application(self):
        code = """
import sys
sys.modules['PySide6'] = None
from luxai.runtime_common import AsyncReply
from luxai.runtime_helpers import plan_cleanup, expand_snippet
from luxai.window_common import _command_match_options
assert _command_match_options({}) == {}
assert expand_snippet('example') == 'example'
assert 'main' not in sys.modules and 'luxai.extensions_runtime' not in sys.modules
"""
        subprocess.run([sys.executable, "-c", code], cwd=ROOT, timeout=20, check=True)

    def test_compatibility_imports_share_types(self):
        self.assertIs(main.VoiceWorker, window_audio.VoiceWorker)
        self.assertIs(extensions_runtime.AsyncReply, runtime_common.AsyncReply)
        self.assertIs(extensions_runtime.CleanupStep, runtime_helpers.CleanupStep)
        self.assertIs(extensions_runtime.plan_cleanup, runtime_helpers.plan_cleanup)

    def test_qt_lifecycle_is_owned_by_the_coordinator(self):
        app = QApplication.instance() or QApplication([])
        runtime = extensions_runtime.ExtensionsRuntime(SimpleNamespace(cfg={}))
        self.addCleanup(runtime.deleteLater)
        try:
            self.assertIs(runtime.thread(), app.thread())
            for timer in (runtime._clip_save_timer, runtime._avatar_timer, runtime._film_timer,
                          runtime._notif_timer, runtime._tap_timer, runtime._timer_tick):
                self.assertIsInstance(timer, QTimer)
                self.assertIs(timer.parent(), runtime)
            self.assertFalse(runtime.captions_visible)
            self.assertFalse(runtime.dictating)
            self.assertIsNone(runtime._film_bridge)
            self.assertFalse(runtime._stopping)
        finally:
            runtime.stop()
        self.assertTrue(runtime._stopping)
        self.assertFalse(runtime._timer_tick.isActive())
        self.assertFalse(runtime._notif_timer.isActive())
