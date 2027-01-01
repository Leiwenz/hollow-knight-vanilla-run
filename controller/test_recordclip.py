"""Offline capture checks. No window, recording device, or game process is opened."""
from array import array
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from pilot.game_audio import RATE, STRIDE, TIMESTAMP_ERROR, TimedPCM
import recordclip as rc


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.out = io.BytesIO()
        self.start = 10_000_000_000
        self.track = TimedPCM(self.out, self.start)
        self.tone = array("h", [512, -512] * 480).tobytes()

    def send(self, ms, flags=0):
        stamp = self.start + ms * 1_000_000
        self.track.write(stamp // 100, flags, self.tone, stamp + 10_000_000)

    def test_gaps_keep_time_instead_of_moving_later_sound_forward(self):
        self.send(0)
        self.send(40)
        self.assertEqual(self.out.getvalue(), self.tone + bytes(1440 * STRIDE) + self.tone)
        self.assertEqual(self.track.gaps, 1440)
        self.assertEqual(self.track.total, RATE // 20)

    def test_overlaps_and_preroll(self):
        self.send(-5)
        self.send(0)
        self.assertEqual(self.out.getvalue(), self.tone)
        self.assertEqual(self.track.total, 480)

    def test_bad_timestamp_uses_arrival_minus_packet_duration(self):
        self.send(0)
        self.send(10, TIMESTAMP_ERROR)
        self.assertEqual(self.out.getvalue(), self.tone * 2)
        self.assertEqual(self.track.fallbacks, 1)

    def test_truncated_packet_rejected(self):
        with self.assertRaises(ValueError):
            self.track.write(0, 0, b'123', self.start)


class RecordGuardTests(unittest.TestCase):
    def test_deadline_stops_before_accessing_devices(self):
        with patch.object(rc, 'end', 0), patch.object(rc, 'game_source') as source:
            with self.assertRaises(RuntimeError):
                rc.record('late', 2)
            source.assert_not_called()

    def test_metadata_survives_upload_and_prevents_reuse(self):
        with tempfile.TemporaryDirectory() as d, patch.object(rc, 'ROOT', Path(d)), \
                patch.object(rc, 'end', time.time() + 60), patch.object(rc, 'game_source') as source:
            saved = Path(d) / 'clips' / 'old.json'
            saved.parent.mkdir()
            saved.write_bytes(b'{}')
            with self.assertRaises(FileExistsError):
                rc.record('old', 1)
            self.assertEqual(saved.read_bytes(), b'{}')
            source.assert_not_called()


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs FFmpeg')
class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.video, self.pcm, self.out = [folder / n for n in ('v.mp4', 'a.pcm', 'o.mp4')]
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'lavfi', '-i',
                        'color=c=black:s=64x48:r=20:d=0.5', '-c:v', 'libx264', str(self.video)],
                       check=True)

    def test_audio_padded_to_video_duration(self):
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-f', 'lavfi', '-i',
                        'sine=frequency=997:sample_rate=48000:duration=0.25', '-ac', '2',
                        '-f', 's16le', str(self.pcm)], check=True)
        self.assertGreater(rc._mux(self.video, self.pcm, self.out, 10, 20), -40)

    def test_silent_export_with_noise_only_after_last_frame_is_rejected(self):
        self.pcm.write_bytes(bytes(RATE * STRIDE // 2) + bytes([80]) * 2400 * STRIDE)
        with self.assertRaisesRegex(RuntimeError, 'silent'):
            rc._mux(self.video, self.pcm, self.out, 10, 20)
