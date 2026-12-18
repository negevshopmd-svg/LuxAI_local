"""Offline Windows compatibility probes must distinguish unavailable wheels from failures."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import URLError

from packaging.tags import cpython_tags

if __package__:
    from . import probe_windows_wheels as wheels
else:
    import probe_windows_wheels as wheels


def windows_tags(minor):
    return set(cpython_tags(python_version=(3, minor), abis=[f"cp3{minor}"], platforms=["win_amd64"]))


def entry(project, tags, **extra):
    return {"filename": f"{project}-1.0-{tags}.whl", **extra}


class WheelTests(unittest.TestCase):
    def test_stable_abi_still_requires_supported_python(self):
        data = {"name": "pyside6", "files": [
            entry("pyside6", "cp310-abi3-win_amd64", **{"requires-python": ">=3.10,<3.16"})]}
        self.assertTrue(wheels.has_wheel("PySide6", data, windows_tags(15), "3.15.0"))
        self.assertFalse(wheels.has_wheel("PySide6", data, windows_tags(16), "3.16.0"))

    def test_wrong_abi_platform_withdrawn_and_source_only_are_not_installable(self):
        data = {"name": "onnxruntime", "files": [
            entry("onnxruntime", "cp314-cp314-win_amd64"),
            entry("onnxruntime", "cp315-cp315t-win_amd64"),
            entry("onnxruntime", "cp315-cp315-win_arm64"),
            entry("onnxruntime", "cp315-cp315-manylinux_2_28_x86_64"),
            entry("onnxruntime", "cp315-cp315-win_amd64", yanked=""),
            {"filename": "onnxruntime-2.0rc1-cp315-cp315-win_amd64.whl"},
            {"filename": "onnxruntime-1.0.tar.gz"}]}
        self.assertFalse(wheels.has_wheel("onnxruntime", data, windows_tags(15), "3.15.0"))
        data["files"].append(entry("onnxruntime", "cp315-cp315-win_amd64"))
        self.assertTrue(wheels.has_wheel("onnxruntime", data, windows_tags(15), "3.15.0"))

    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.summary, self.output = tmp / "summary", tmp / "output"
        self.enterContext(patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(self.summary),
                                     GITHUB_OUTPUT=str(self.output)))
        self.enterContext(patch.object(wheels, "sys_tags", return_value=windows_tags(15)))
        self.enterContext(patch("builtins.print"))
        self.minor = f"{sys.version_info.major}.{sys.version_info.minor}"

    def test_only_the_unavailable_package_is_named_and_probe_recovers(self):
        packages = {p: {"name": p, "files": [entry(p, "cp315-cp315-win_amd64")]} for p in wheels.NATIVE}
        packages["onnxruntime"]["files"] = [entry("onnxruntime", "cp314-cp314-win_amd64")]
        with patch.object(wheels, "fetch_index", side_effect=packages.__getitem__):
            wheels.probe(self.minor)
            self.assertEqual(self.output.read_text().strip(), "ready=false")
            self.assertIn("onnxruntime", self.summary.read_text(encoding="utf-8"))
            self.assertNotIn("PySide6", self.summary.read_text(encoding="utf-8"))
            packages["onnxruntime"]["files"].append(entry("onnxruntime", "cp315-cp315-win_amd64"))
            wheels.probe(self.minor)
            self.assertEqual(self.output.read_text().splitlines()[-1], "ready=true")

    def test_broken_index_and_network_cannot_skip_install_as_unsupported(self):
        with patch.object(wheels, "fetch_index", side_effect=URLError("offline")), self.assertRaises(URLError):
            wheels.probe(self.minor)
        with patch.object(wheels, "fetch_index", return_value={"name": "pyside6", "files": []}), \
                self.assertRaises(ValueError):
            wheels.probe(self.minor)
        with self.assertRaises(RuntimeError):
            wheels.probe("wrong-version")
        self.assertFalse(self.output.exists())
        self.assertFalse(self.summary.exists())
