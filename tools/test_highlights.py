"""Offline checks for the January 1 continuous edit, without local video files."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import unittest


class RecordingTimeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.plan = json.loads((root / "records/continuous.json").read_text("utf8"))

    def test_every_original_once(self):
        self.assertEqual(len(self.plan), 31)
        self.assertEqual(len({s["file"] for s in self.plan}), 31)
        self.assertEqual(len({s["sha256"] for s in self.plan}), 31)
        self.assertEqual(sum(s["frames"] for s in self.plan), 17980)
        self.assertEqual(
            [s["file"] for s in self.plan if s["file"].startswith("03-")],
            ["03-moss-knight.mp4", "03-moss-battle.mp4", "03-zote-pass.mp4"],
        )

    def test_position_order_and_chapters(self):
        cursor = 0
        end = None
        chapters = []
        for s in self.plan:
            self.assertEqual(s["output_start"], cursor)
            self.assertTrue(s["keep"])
            start = datetime.fromisoformat(s["started_at"])
            if not chapters or chapters[-1] != s["chapter"]:
                self.assertNotIn(s["chapter"], chapters)
                chapters.append(s["chapter"])
            for a, b in s["keep"]:
                self.assertTrue(0 <= a < b <= s["frames"])
                if end is not None:
                    self.assertGreaterEqual(start + timedelta(milliseconds=50*a), end)
                end = start + timedelta(milliseconds=50*b)
                cursor += b - a
        self.assertEqual(len(chapters), 22)
        self.assertEqual(cursor, 10748)

    def test_key_frames(self):
        ranges = {s["file"]: s["keep"] for s in self.plan}
        self.assertEqual(ranges["18-dream-platforms.mp4"], [[0, 1080]])
        self.assertEqual(ranges["12-neglect.mp4"], [[83, 84], [85, 135]])
        self.assertEqual(ranges["26-storerooms.mp4"][0][0], 4)
        self.assertEqual(ranges["15-husk-guard.mp4"][-1][1], 960)


if __name__ == "__main__":
    unittest.main()
