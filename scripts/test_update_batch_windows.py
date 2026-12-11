"""Exercise the real updater batch in cmd.exe without contacting GitHub.

The real bootstrap helper reads fixture responses in the temporary installation.
Python selection, signature validation, self-replacement and exit handling remain real.
Run explicitly in Windows installer CI, outside the Linux unittest discovery.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv

if __package__:
    from . import release_signature
else:
    import release_signature


REPO = Path(__file__).resolve().parents[1]


class UpdateBatchWindowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sys.platform != "win32":
            raise RuntimeError("Run this Windows cmd.exe integration test on Windows.")
        cls.temp = tempfile.TemporaryDirectory(prefix="luxai-batch-")
        cls.base = Path(cls.temp.name)
        cls.fixture_key = bytes(range(32))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_batch(self, updater_source, *, fish_dir=False, with_helper=True):
        folder = tempfile.TemporaryDirectory(prefix="instalare ășț-", dir=self.base)
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        venv.EnvBuilder(with_pip=False).create(root / ".venv")
        shutil.copyfile(REPO / "Update.bat", root / "Update.bat")
        if fish_dir:
            (root / "models/fishaudio").mkdir(parents=True)
            (root / "models/fishaudio/s2-pro-q4_k_m.gguf").write_text("old model")
        installed = root / "Update.py"
        installed.write_text("# previous working updater\n", encoding="utf-8")
        if with_helper:
            self.seed_bootstrap(root, updater_source.encode("utf-8"))
        # EOF lets a genuine failure pause finish. Success must not print a
        # pause prompt at all. A double-click uses the equivalent cmd /c flow.
        result = subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "Update.bat"],
            cwd=root, input=b"", capture_output=True, timeout=30,
        )
        return root, result

    def seed_bootstrap(self, root, updater):
        scripts = root / "scripts"
        scripts.mkdir()
        helper = (REPO / "scripts" / "fetch_updater.py").read_text(encoding="utf-8")
        # Only the network reader and the public key are fixtures. Signature and blob checks stay real.
        fixture_reader = """def _get(url):
    responses = json.loads((ROOT / "github-fixture.json").read_text(encoding="utf-8"))
    return responses[url.split(API, 1)[1]]


"""
        helper = helper.replace('if __name__ == "__main__":', fixture_reader + 'if __name__ == "__main__":')
        (scripts / "fetch_updater.py").write_text(helper, encoding="utf-8")
        verifier = (REPO / "scripts" / "release_signature.py").read_text(encoding="utf-8")
        public = release_signature.public_key(self.fixture_key).hex()
        (scripts / "release_signature.py").write_text(
            verifier.replace(release_signature.PUBLIC_KEY_HEX, public), encoding="utf-8",
        )
        manifest = json.dumps({"format": 1, "version": "0.4.6h", "files": {
            "Update.py": release_signature.file_digest("Update.py", updater),
        }}).encode("utf-8")
        commit = "a" * 40
        responses = {"/commits/main": {"sha": commit}}
        for name, data in (
            ("Update.py", updater), (release_signature.MANIFEST, manifest),
            (release_signature.SIGNATURE, release_signature.sign(self.fixture_key, manifest).hex().encode("ascii")),
        ):
            responses[f"/contents/{name}?ref={commit}"] = {
                "encoding": "base64",
                "sha": hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(),
                "content": base64.b64encode(data).decode("ascii"),
            }
        (root / "github-fixture.json").write_text(json.dumps(responses), encoding="utf-8")

    def test_missing_bootstrap_fails_closed(self):
        root, result = self.run_batch("raise AssertionError('unexpected run')", with_helper=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"Lipseste scripts", result.stdout)
        self.assertEqual((root / "Update.py").read_text(), "# previous working updater\n")

    def test_success_exits_after_replacing_running_batch_without_pause_or_backup(self):
        root, result = self.run_batch(
            "from pathlib import Path\n"
            "Path('ran.txt').write_text('downloaded updater executed')\n"
            "Path('Update.bat').write_text('@echo off\\nexit /b 99\\n')\n"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((root / "ran.txt").is_file())
        self.assertEqual((root / "Update.py").read_text(), "# previous working updater\n")
        self.assertFalse((root / "Update.py.new").exists())
        self.assertFalse(any(root.glob("Update.*.new.py")))
        self.assertFalse((root / ".luxai_bootstrap.lock").exists())
        self.assertFalse((root / "backups").exists())
        self.assertEqual(result.stdout.decode("utf-8", errors="replace").splitlines(), [
            "=== Lux AI Updater ===",
            "Inchide Jarvis inainte de actualizare.",
            "Descarc versiunea actuala a programului de actualizare din GitHub...",
        ])

    def test_successful_batch_removes_remaining_fish_s2_folder(self):
        fixture = (
            "import sys, shutil\n"
            "from pathlib import Path\n"
            "if sys.argv[1:] == ['--remove-fish-local']:\n"
            "    shutil.rmtree('models/fishaudio')\n"
            "else:\n"
            "    Path('Update.py').write_text(Path(__file__).read_text())\n"
        )
        root, result = self.run_batch(fixture, fish_dir=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((root / "models/fishaudio").exists())

    def test_failed_downloaded_updater_preserves_installed_copy_and_failure_exit(self):
        root, result = self.run_batch("raise SystemExit(7)\n")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual((root / "Update.py").read_text(), "# previous working updater\n")
        self.assertFalse((root / "Update.py.new").exists())
        self.assertFalse(any(root.glob("Update.*.new.py")))
        self.assertFalse((root / ".luxai_bootstrap.lock").exists())
        self.assertIn(b"NU s-a incheiat", result.stdout)

    def test_invalid_bootstrap_cannot_replace_or_execute_installed_updater(self):
        root, result = self.run_batch("def invalid(:\n")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual((root / "Update.py").read_text(), "# previous working updater\n")
        self.assertFalse(any(root.glob("Update.*.new.py")))
        self.assertFalse((root / ".luxai_bootstrap.lock").exists())
        self.assertIn(b"SyntaxError", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
