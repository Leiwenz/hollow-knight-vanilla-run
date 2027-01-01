"""Time-aligned PCM from Windows process loopback. Never use a desktop fallback."""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from array import array

RATE = 48_000
STRIDE = 4  # two signed 16-bit samples per frame
PACKET = struct.Struct('<QII')
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
TIMESTAMP_ERROR = 4


def build_helper():
    src = Path(__file__).with_suffix('.cpp')
    version = hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    exe = src.with_name(f'game-audio-{version}.exe')
    if not exe.is_file():
        cxx = shutil.which('g++.exe')
        if not cxx:
            raise RuntimeError('MinGW-w64 g++ is required to build the game audio helper')
        with tempfile.TemporaryDirectory(dir=src.parent) as build:
            tmp = Path(build) / 'audio.exe'
            subprocess.run([cxx, '-std=c++17', '-O2', '-Wall', '-Wextra', '-static', '-s',
                            str(src), '-o', str(tmp), '-lmmdevapi', '-lole32', '-luuid'],
                           creationflags=HIDDEN, check=True, timeout=90)
            os.replace(tmp, exe)
    return exe


class TimedPCM:
    """Map each packet's QPC stamp to the video clock, including quiet gaps."""
    def __init__(self, stream, start_ns):
        self.stream = stream
        self.start_ns = start_ns
        self.total = self.peak = self.gaps = self.fallbacks = 0

    def write(self, qpc, flags, pcm, received_ns):
        if not pcm or len(pcm) % STRIDE:
            raise ValueError('invalid stereo packet')
        count = len(pcm) // STRIDE
        stamp_ns = qpc * 100
        if not qpc or flags & TIMESTAMP_ERROR or abs(stamp_ns - received_ns) > 2_000_000_000:
            stamp_ns = received_ns - round(count * 1_000_000_000 / RATE)
            self.fallbacks += 1
        start = round((stamp_ns - self.start_ns) * RATE / 1_000_000_000)
        # Avoid trimming individual samples in a contiguous packet sequence.
        delta = start - self.total
        if self.total and abs(delta) <= RATE // 500:
            delta = 0
        if delta < 0:
            pcm = pcm[min(count, -delta) * STRIDE:]
            if not pcm:
                return
        if delta > 0:
            self.gaps += delta
            self.stream.seek(delta * STRIDE, os.SEEK_CUR)
            self.total += delta
        self.stream.write(pcm)
        self.total += len(pcm) // STRIDE
        values = array('h', pcm)
        self.peak = max(self.peak, max(values), -min(values))


class GameAudio:
    """One bounded helper with a private pipe. Terminate only our own child on error."""
    def __init__(self, pid, path):
        self.pid = pid
        self.path = path
        self.ready = threading.Event()
        self.stopping = threading.Event()
        self.failure = None
        self.writer = None
        self.warned = False

    def __enter__(self):
        self.proc = subprocess.Popen([str(build_helper()), str(self.pid)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, creationflags=HIDDEN)
        self.thread = threading.Thread(target=self._consume, name='Game audio', daemon=True)
        self.thread.start()
        try:
            if not self.ready.wait(8):
                raise TimeoutError('game audio initialization timed out')
            self.check()
            return self
        except BaseException:
            self._stop()
            raise

    def _consume(self):
        try:
            pipe = self.proc.stdout
            if pipe.read(8) != b'HKPCM01\n':
                raise RuntimeError('cannot start game-only audio capture')
            with self.path.open('xb') as stream:
                self.writer = TimedPCM(stream, time.perf_counter_ns())
                self.ready.set()
                while True:
                    header = pipe.read(PACKET.size)
                    if not header:
                        if self.stopping.is_set():
                            break
                        raise RuntimeError('game audio pipe closed early')
                    stamp, count, flags = PACKET.unpack(header)
                    if not 0 < count <= RATE:
                        raise ValueError('invalid game audio frame count')
                    pcm = pipe.read(count * STRIDE)
                    if len(pcm) != count * STRIDE:
                        raise EOFError('truncated game audio packet')
                    self.writer.write(stamp, flags, pcm, time.perf_counter_ns())
        except Exception as exc:
            self.failure = exc
        finally:
            self.ready.set()

    def check(self):
        if self.failure is not None:
            raise RuntimeError(f'game audio failed: {self.failure}') from self.failure
        if self.writer is None or self.proc.poll() is not None:
            raise RuntimeError('game audio helper not running')
        if (not self.warned and self.writer.peak < 4
                and time.perf_counter_ns() - self.writer.start_ns > 5_000_000_000):
            self.warned = True
            print('警告：已连续 5 秒未收到有效游戏声音。请检查游戏音量。', file=sys.stderr, flush=True)

    def _stop(self):
        self.stopping.set()
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.thread.join(timeout=3)
        self.detail = self.proc.stderr.read().decode('utf-8', 'replace').strip()
        self.proc.stdout.close()
        self.proc.stderr.close()

    def __exit__(self, exc_type, exc, tb):
        self._stop()
        if exc_type is None:
            if self.proc.returncode or self.failure or self.thread.is_alive():
                raise RuntimeError(self.detail or str(self.failure or 'game audio failed to stop'))
            # The Windows mixer can emit 1 LSB of dither on silent streams.
            if self.writer.peak < 4:
                raise RuntimeError('no audible game samples, refusing to export a silent recording')
