"""0.4.5h: Steam sync for the island. Reported: «RimWorld 0 %» stayed on the island while Steam said the update was
finished. It was a WORKSHOP (mods) update: Steam writes «Workshop update changed» and closes it only with
«scheduler finished : removed from schedule» — no «finished update» line — and neither was recognised."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

# the user's real lines (2026-12-06), RimWorld's mods
RIMWORLD = """[2026-12-06 12:30:54] AppID 294100 state changed : Fully Installed,Update Queued,Update Running,
[2026-12-06 12:30:54] AppID 294100 Workshop update changed : Running Update,
[2026-12-06 12:30:54] AppID 294100 Workshop update changed : Running Update,Reconfiguring,
[2026-12-06 12:30:55] AppID 294100 Workshop update changed : Running Update,Preallocating,
[2026-12-06 12:30:55] AppID 294100 preallocated 0 files (0 MB)
[2026-12-06 12:30:55] AppID 294100 update started : download 0/94064, store 0/0, reuse 0/0, delta 0/0, stage 0/228864
[2026-12-06 12:30:55] AppID 294100 Workshop update changed : Running Update,Downloading,Staging,
[2026-12-06 12:30:56] AppID 294100 Workshop update changed : Running Update,Committing,
[2026-12-06 12:30:56] AppID 294100 Workshop update changed : Running Update,
[2026-12-06 12:30:56] AppID 294100 Workshop update changed : None
[2026-12-06 12:30:56] AppID 294100 state changed : Fully Installed,
[2026-12-06 12:30:56] AppID 294100 scheduler finished : removed from schedule (result No Error, state 0xc)
""".splitlines()


def reader():
    from luxai.steam_activity import SteamDownloads
    return SteamDownloads(Path("unused.txt"))


class WorkshopTests(unittest.TestCase):
    def test_a_workshop_update_is_followed_and_finished(self):
        steam = reader()
        for line in RIMWORLD[:7]:
            steam.feed(line)
        state = steam.state(now=steam.app["at"])
        self.assertEqual((state["appid"], state["phase"], state["workshop"]), ("294100", "downloading", True))
        for line in RIMWORLD[7:]:
            steam.feed(line)
        self.assertIsNone(steam.state())  # gone from the island — it used to stay at «preparing 0 %»
        done = steam.take_done()
        self.assertEqual(len(done), 1)
        self.assertEqual((done[0]["appid"], done[0]["workshop"], done[0]["total"]), ("294100", True, 94064.0))

    def test_a_game_update_is_not_finished_twice(self):
        steam = reader()
        for line in ("[2026-12-05 13:44:21] AppID 252490 update started : download 0/207841456, store 0/0, "
                     "reuse 0/13409655528, delta 0/144811731, stage 0/15076843827",
                     "[2026-12-05 13:44:22] AppID 252490 App update changed : Running Update,Downloading,Staging,",
                     "[2026-12-05 13:45:02] AppID 252490 finished update, 2 mounted depots (BuildID 27149536) : x",
                     "[2026-12-05 13:45:02] AppID 252490 scheduler finished : removed from schedule (result No Error, "
                     "state 0xc)"):
            steam.feed(line)
        self.assertEqual(len(steam.take_done()), 1)

    def test_suspended_and_failed_updates(self):
        steam = reader()
        steam.feed("[2026-12-06 00:11:54] AppID 252490 update started : download 0/193114592, store 0/0, "
                   "reuse 0/6160143788, delta 0/123050924, stage 0/7203208048")
        steam.feed("[2026-12-06 00:12:01] AppID 252490 scheduler finished : staying in schedule (result Suspended, "
                   "state 0x40e)")
        self.assertEqual(steam.state(now=steam.app["at"])["phase"], "paused")
        steam.feed("[2026-12-06 00:12:05] AppID 252490 scheduler finished : removed from schedule (result Disk write "
                   "failure, state 0x40e)")
        self.assertIsNone(steam.app)  # given up: not shown, not announced as installed
        self.assertEqual(steam.take_done(), [])

    def test_a_quiet_preparation_does_not_stay_for_hours(self):
        steam = reader()
        steam.feed(RIMWORLD[5])
        at = steam.app["at"]
        self.assertIsNotNone(steam.state(now=at + 60))
        self.assertIsNone(steam.state(now=at + 3600))

    def test_what_finished_before_the_start_is_not_announced_again(self):
        from luxai.steam_activity import SteamDownloads
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "content_log.txt"
            log.write_text("\n".join(RIMWORLD) + "\n", encoding="utf-8")
            steam = SteamDownloads(log)
            steam.poll()  # Jarvis starts: the log already holds a finished update
            self.assertEqual(steam.take_done(), [])
            self.assertIsNone(steam.state())
            with open(log, "a", encoding="utf-8") as handle:  # a new one, while Jarvis runs
                handle.write("\n".join(RIMWORLD).replace("2026-12-06 12:30", "2026-12-06 13:10") + "\n")
            steam.poll()
            self.assertEqual(len(steam.take_done()), 1)

    def test_the_island_names_the_mods(self):
        from luxai.status_island import steam_activity
        activity = steam_activity({"appid": "294100", "name": "RimWorld", "phase": "downloading", "downloaded": 1.0,
                                   "total": 94064.0, "workshop": True}, "ro")
        self.assertEqual(activity.title, "RimWorld · Workshop")
        plain = steam_activity({"appid": "252490", "name": "Rust", "phase": "downloading", "total": 10.0}, "ro")
        self.assertEqual(plain.title, "Rust")


if __name__ == "__main__":
    unittest.main()
