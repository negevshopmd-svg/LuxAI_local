"""0.4.4x: the updater asks Jarvis to close (a named event) instead of «schtasks /End», which terminated it
about 0.35 s after WM_CLOSE — its last saves were cut and the session had no «closed normally» line."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
WINDOWS = sys.platform == "win32"


class NameTests(unittest.TestCase):
    def test_the_updater_and_jarvis_use_the_same_name(self):
        import Update
        from luxai import quit_signal
        self.assertEqual(Update.quit_event_name(), quit_signal.event_name(Update.ROOT))
        self.assertTrue(Update.quit_event_name().startswith("Local\\LuxAI-Jarvis-quit-"))
        # one name per installation folder, whatever the letter case
        self.assertEqual(quit_signal.event_name(r"C:\Jarvis"), quit_signal.event_name(r"c:\JARVIS"))
        self.assertNotEqual(quit_signal.event_name(r"C:\Jarvis"), quit_signal.event_name(r"C:\Jarvis2"))


@unittest.skipUnless(WINDOWS, "named events are Windows objects")
class EventTests(unittest.TestCase):
    def folder(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        return Path(holder.name)

    def test_a_request_reaches_the_watcher(self):
        from luxai import quit_signal
        root = self.folder()
        self.assertFalse(quit_signal.request(root))  # nobody listens yet
        handle = quit_signal.create(root)
        self.assertTrue(handle)
        self.addCleanup(quit_signal._kernel().CloseHandle, handle)
        heard, stop = threading.Event(), threading.Event()
        self.addCleanup(stop.set)
        quit_signal.watch(handle, heard.set, stop)
        self.assertTrue(quit_signal.request(root))
        self.assertTrue(heard.wait(5))

    def test_another_process_can_ask(self):
        """The updater is a separate (non-elevated) process; it opens the event by name and sets it."""
        from luxai import quit_signal
        root = self.folder()
        handle = quit_signal.create(root)
        self.addCleanup(quit_signal._kernel().CloseHandle, handle)
        heard, stop = threading.Event(), threading.Event()
        self.addCleanup(stop.set)
        quit_signal.watch(handle, heard.set, stop)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from luxai import quit_signal; "
                "sys.exit(0 if quit_signal.request(sys.argv[2]) else 3)")
        result = subprocess.run([sys.executable, "-c", code, str(REPO), str(root)], timeout=60)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(heard.wait(5))

    def test_the_event_carries_the_medium_label(self):
        """An elevated Jarvis must be reachable from a non-elevated updater: the SDDL parses and is used."""
        import ctypes
        from luxai import quit_signal
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
        descriptor = ctypes.c_void_p()
        self.assertTrue(convert(quit_signal.EVENT_SDDL, 1, ctypes.byref(descriptor), None))
        quit_signal._kernel().LocalFree(descriptor)
        self.assertIn("S:(ML;;NW;;;ME)", quit_signal.EVENT_SDDL)
        self.assertIn("(A;;0x100002;;;IU)", quit_signal.EVENT_SDDL)  # set + wait only, never full access


class JarvisSideTests(unittest.TestCase):
    def test_quit_for_update_closes_dialogs_then_quits_like_the_tray(self):
        import main
        dialog = mock.Mock()
        modals = [dialog, None]
        window = SimpleNamespace(pending_confirmation_dialog=object(), pending_confirmation_result=None,
                                 quit_from_tray=mock.Mock())
        with mock.patch.object(main.QApplication, "activeModalWidget", side_effect=lambda: modals.pop(0)), \
                mock.patch("luxai.quit_signal.note") as note:
            main.MainWindow._quit_for_update(window)
        note.assert_called_once_with("closing: the updater asked")
        dialog.reject.assert_called_once()
        self.assertIs(window.pending_confirmation_result, False)  # a pending «yes/no» counts as no
        window.quit_from_tray.assert_called_once()

    def test_the_session_marker_is_optional(self):
        from luxai import quit_signal
        quit_signal.set_session_marker(None)
        quit_signal.note("anything")  # no launcher: nothing happens
        lines = []
        quit_signal.set_session_marker(lines.append)
        self.addCleanup(quit_signal.set_session_marker, None)
        quit_signal.note("closing: the updater asked")
        self.assertEqual(lines, ["closing: the updater asked"])
        quit_signal.set_session_marker(mock.Mock(side_effect=OSError("disk")))
        quit_signal.note("never raises")


class UpdaterSideTests(unittest.TestCase):
    def test_a_jarvis_that_closes_on_request_is_not_forced(self):
        import Update
        states = [True, True, False]
        with mock.patch.object(Update, "_ask_jarvis_to_quit", return_value=True), \
                mock.patch.object(Update, "_jarvis_running", side_effect=lambda ours: states.pop(0)), \
                mock.patch("time.sleep"):
            self.assertEqual(Update._wait_graceful_close("task", seconds=30), "closed")

    def test_an_older_jarvis_goes_the_old_way_at_once(self):
        import Update
        with mock.patch.object(Update, "_ask_jarvis_to_quit", return_value=False), \
                mock.patch.object(Update, "_jarvis_running") as running:
            self.assertEqual(Update._wait_graceful_close(None), "not_asked")
        running.assert_not_called()

    def test_a_jarvis_that_stays_is_given_up_on_after_the_wait(self):
        import Update
        with mock.patch.object(Update, "_ask_jarvis_to_quit", return_value=True), \
                mock.patch.object(Update, "_jarvis_running", return_value=True):
            self.assertEqual(Update._wait_graceful_close(None, seconds=0.5), "stayed")

    def test_a_forced_stop_is_written_into_the_session_log(self):
        import Update
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "logs").mkdir()
            with mock.patch.object(Update, "ROOT", root):
                Update._log_forced_close("Jarvis did not close on request - stopped by force")
            text = (root / "logs" / "fatal_error.log").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("=== Updater: Jarvis did not close on request - stopped by force"))

    def test_close_jarvis_takes_the_graceful_way_first(self):
        import Update
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".venv").mkdir()
            env = {key: value for key, value in os.environ.items() if key != "LUXAI_NO_DOWNLOADS"}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(Update, "ROOT", root), \
                    mock.patch.object(Update.sys, "platform", "win32"), \
                    mock.patch.object(Update, "our_admin_task", return_value="LuxAI Jarvis (admin)"), \
                    mock.patch.object(Update, "_wait_graceful_close", return_value="closed"), \
                    mock.patch.object(Update, "report"), mock.patch("time.sleep"), \
                    mock.patch.object(Update.subprocess, "run") as run, \
                    mock.patch.object(Update, "_jarvis_pids") as pids:
                self.assertEqual(Update.close_jarvis(), 1)
        run.assert_not_called()   # no «schtasks /End»
        pids.assert_not_called()  # no Stop-Process

    def forced_line(self, outcome, running):
        import Update
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".venv").mkdir()
            (root / "logs").mkdir()
            env = {key: value for key, value in os.environ.items() if key != "LUXAI_NO_DOWNLOADS"}
            alive = [True, False]  # running at the check, then gone after the forced stop
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(Update, "ROOT", root), \
                    mock.patch.object(Update.sys, "platform", "win32"), \
                    mock.patch.object(Update, "our_admin_task", return_value=None), \
                    mock.patch.object(Update, "_wait_graceful_close", return_value=outcome), \
                    mock.patch.object(Update, "_jarvis_running", side_effect=lambda ours: running and alive.pop(0)), \
                    mock.patch.object(Update, "_jarvis_pids", return_value=[]), \
                    mock.patch.object(Update, "report"), mock.patch("time.sleep"):
                Update.close_jarvis()
            log = root / "logs" / "fatal_error.log"
            return log.read_text(encoding="utf-8") if log.exists() else ""

    def test_the_log_says_why_jarvis_was_stopped_by_force(self):
        self.assertIn("did not close within 12 s of the request", self.forced_line("stayed", True))
        older = self.forced_line("not_asked", True)
        self.assertIn("cannot be asked to close (a version before 0.4.4x)", older)
        self.assertNotIn("did not close", older)
        self.assertEqual(self.forced_line("not_asked", False), "")  # nothing running: nothing to log


if __name__ == "__main__":
    unittest.main()
