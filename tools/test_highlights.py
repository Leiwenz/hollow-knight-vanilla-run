"""Offline checks for the continuous edit and synthetic audio/video cuts."""
from array import array
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

if __package__:
    from . import highlights
else:
    import highlights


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


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class AudioCuts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def ffmpeg(self, *args):
        return subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-n", *args])

    def clip(self, name, rate=None, tracks=1):
        # Twelve frames. A short, delayed 1 kHz tone coincides with white frames 4..7.
        src = self.folder / name
        args = ["-f", "lavfi", "-i", "color=c=black:s=64x48:r=20:d=0.6"]
        if rate:
            args += ["-itsoffset", "0.2", "-f", "lavfi", "-i",
                     f"sine=frequency=1000:sample_rate={rate}:duration=0.2",
                     "-vf", "drawbox=color=white:t=fill:enable='between(n,4,7)'",
                     "-map", "0:v", *(["-map", "1:a"] * tracks),
                     "-c:a", "aac", "-ac", "2" if rate == 48000 else "1"]
        self.ffmpeg(*args, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src))
        return src

    def cut(self, name, clips, keep, continuous=False):
        count = sum(b - a for a, b in keep)
        plan = [
            {"chapter": f"chapter {i}", "file": src.name, "frames": 12, "keep": keep,
             "sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
             "output_start": i * count, "started_at": f"2027-01-01T00:00:{i:02}"}
            for i, src in enumerate(clips)
        ]
        path = self.folder / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf8")
        output = self.folder / name
        with redirect_stdout(io.StringIO()) as log:
            highlights.render(self.folder, output, plan_path=path, continuous=continuous)
        return output, log.getvalue()

    def check_sync(self, output, expected):
        # Inspect the decoded picture and PCM, including cuts not on AAC packet boundaries.
        pixels = self.ffmpeg("-i", str(output), "-map", "0:v:0", "-vf", "scale=2:2,format=gray",
                             "-f", "rawvideo", "-")
        self.assertEqual([p > 128 for p in pixels[::4]], expected)
        pcm = array("h", self.ffmpeg("-i", str(output), "-map", "0:a:0", "-ac", "1",
                                     "-f", "s16le", "-"))
        self.assertGreaterEqual(len(pcm), len(expected) * 2400)
        for i, active in enumerate(expected):
            frame = pcm[i * 2400:(i + 1) * 2400]
            strong = [j for j, sample in enumerate(frame) if abs(sample) > 800]
            # Allow 2 ms for the AAC attack/decay at each tone edge.
            if active:
                self.assertTrue(strong, i)
                self.assertLess(strong[0], 96, i)
                self.assertGreater(strong[-1], 2400 - 96, i)
            else:
                self.assertFalse(any(96 <= j < 2400 - 96 for j in strong), i)

    def test_disjoint_cuts_and_resampling(self):
        a = self.clip("01-game.mp4", 48000)
        b = self.clip("02-mono.mp4", 44100)
        out, _ = self.cut("output.mp4", [a, b], [[1, 3], [4, 5], [6, 10], [11, 12]], True)
        self.check_sync(out, [0, 0, 1, 1, 1, 0, 0, 0] * 2)

    def test_silent_chapter_track_and_mixed_cuts(self):
        old = self.clip("01-silent.mp4")
        silent, _ = self.cut("02-legacy.mp4", [old], [[0, 12]])
        self.assertIsNone(highlights.audio_offset(silent))
        game = self.clip("03-game.mp4", 48000)
        out, log = self.cut("mixed.mp4", [silent, game, silent, game], [[3, 6], [8, 9]])
        self.assertIn("02-legacy.mp4", log)
        self.check_sync(out, [0, 0, 0, 0, 0, 1, 1, 0] * 2)

    def test_reject_multiple_audio_tracks(self):
        src = self.clip("01-multiple.mp4", 48000, tracks=2)
        with self.assertRaisesRegex(ValueError, "single game audio track"):
            self.cut("output.mp4", [src], [[0, 12]])
        self.assertFalse((self.folder / "output.mp4").exists())


if __name__ == "__main__":
    unittest.main()
