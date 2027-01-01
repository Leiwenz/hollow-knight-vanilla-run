"""Capture a Hollow Knight window and its own audio, with a shared monotonic clock."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from ctl import ROOT, read, end, now
from pilot.game_audio import GameAudio, HIDDEN, RATE


def game_source():
    from pilot.native import window, snap
    from win32process import GetWindowThreadProcessId
    hwnd = window()
    pid = GetWindowThreadProcessId(hwnd)[1]

    def frame():
        if window() != hwnd or GetWindowThreadProcessId(hwnd)[1] != pid:
            raise RuntimeError('original game window no longer available')
        state = read()
        if state['scene'] == 'Menu_Title' or not state['attached']:
            return None
        picture = snap(hwnd)
        if picture.size != (960, 540) or picture.mode != 'RGB':
            raise RuntimeError('game frame format changed')
        return state['scene'], picture.tobytes()

    return pid, frame


def _mux(video, pcm, output, frames, fps):
    samples = frames * RATE // fps
    subprocess.run([
        'ffmpeg', '-nostdin', '-loglevel', 'error', '-n', '-i', str(video),
        '-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', str(pcm),
        '-map', '0:v:0', '-map', '1:a:0', '-map_metadata', '-1', '-c:v', 'copy',
        '-af', f'apad=whole_len={samples},atrim=end_sample={samples},asetpts=PTS-STARTPTS',
        '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(output)
    ], creationflags=HIDDEN, check=True)
    streams = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(output)
    ], creationflags=HIDDEN))['streams']
    videos = [s for s in streams if s['codec_type'] == 'video']
    audios = [s for s in streams if s['codec_type'] == 'audio']
    if len(videos) != 1 or len(audios) != 1:
        raise RuntimeError('missing or unexpected media tracks')
    v, a = videos[0], audios[0]
    if (int(v['nb_frames']) != frames or v['avg_frame_rate'] != f'{fps}/1'
            or v['start_pts'] != 0 or a['start_pts'] != 0 or a['codec_name'] != 'aac'
            or a['channels'] != 2 or int(a['sample_rate']) != RATE
            or a['time_base'] != f'1/{RATE}' or a['duration_ts'] != samples):
        raise RuntimeError('audio/video duration or format mismatch')
    # Test the encoded track itself: padding or a sound AFTER the clip must not pass.
    test = subprocess.run([
        'ffmpeg', '-nostdin', '-hide_banner', '-nostats', '-v', 'info', '-xerror',
        '-i', str(output), '-map', '0:a:0', '-af', 'volumedetect', '-f', 'null', '-'
    ], stderr=subprocess.PIPE, creationflags=HIDDEN, check=True)
    result = re.search(rb'max_volume:\s*(-?[\d.]+) dB', test.stderr)
    if not result or float(result[1]) < -80:
        raise RuntimeError('the encoded game track is silent')
    return float(result[1])


def _capture(folder, pid, frame, seconds, fps, deadline):
    video, pcm = folder / 'picture.mp4', folder / 'game.pcm'
    scenes = set()
    samples = frames = maxlag = 0
    command = [
        'ffmpeg', '-nostdin', '-loglevel', 'error', '-n', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
        '-s:v', '960x540', '-r', str(fps), '-i', 'pipe:0', '-map_metadata', '-1', '-threads', '2',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p', str(video)
    ]
    with GameAudio(pid, pcm) as audio:
        if time.time() + seconds >= deadline:
            raise TimeoutError('session deadline')
        stamp = now()
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, creationflags=HIDDEN)
        try:
            while frames < seconds * fps:
                elapsed = (time.perf_counter_ns() - audio.writer.start_ns) / 1e9
                delay = frames / fps - elapsed
                if delay > 0:
                    time.sleep(delay)
                if time.time() >= deadline:
                    break
                audio.check()
                item = frame()
                if item is None:
                    break
                scene, rgb = item
                if len(rgb) != 960 * 540 * 3:
                    raise ValueError('invalid frame')
                scenes.add(scene)
                samples += 1
                elapsed_ns = time.perf_counter_ns() - audio.writer.start_ns
                lag = max(0, elapsed_ns * fps // 1_000_000_000 - frames)
                if lag >= fps:
                    raise RuntimeError('capture stalled')
                maxlag = max(lag, maxlag)
                for _ in range(min(lag + 1, seconds * fps - frames)):
                    proc.stdin.write(rgb)
                    frames += 1
            # Receive the last audio packet, then trim it to the last video sample.
            remaining = frames / fps + .05 - (time.perf_counter_ns() - audio.writer.start_ns) / 1e9
            if remaining > 0:
                time.sleep(min(remaining, max(0, deadline - time.time())))
        finally:
            try:
                proc.stdin.close()
            finally:
                try:
                    proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
        if proc.returncode or not frames:
            raise RuntimeError('no complete video')
    output = folder / 'verified.mp4'
    peak = _mux(video, pcm, output, frames, fps)
    with output.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    info = dict(start=stamp, seconds=frames/fps, frames=frames, captures=samples,
                max_repeats=maxlag, scenes=sorted(scenes), bytes=output.stat().st_size,
                sha256=digest, audio=dict(source='game_process_tree', codec='aac',
                sample_rate=RATE, channels=2, samples=frames*RATE//fps, peak_dbfs=peak,
                gap_samples=audio.writer.gaps, timestamp_fallbacks=audio.writer.fallbacks))
    return output, info


def record(name, seconds, fps=20):
    if not re.fullmatch('[a-z0-9-]{1,52}', name) or not isinstance(seconds, int) or seconds < 1 or fps != 20:
        raise ValueError('expected a safe clip name and a positive duration at 20 fps')
    if time.time() + seconds + 15 >= end:
        raise RuntimeError('recording would exceed this session')
    folder = ROOT / 'clips'
    folder.mkdir(exist_ok=True)
    dest = folder / (name + '.mp4')
    log = dest.with_suffix('.json')
    if dest.exists() or log.exists():
        raise FileExistsError('use a new recording name, including after upload')
    pid, frame = game_source()
    with tempfile.TemporaryDirectory(prefix='record-', dir=folder) as tmp:
        video, info = _capture(Path(tmp), pid, frame, seconds, fps, end)
        info['name'] = dest.name
        # Exclusive link on the same volume. Never replace another recording.
        os.link(video, dest)
        with log.open('x', encoding='utf8') as f:
            json.dump(info, f, indent=2)
    print(json.dumps(info), flush=True)
    return info


if __name__ == '__main__':
    record(sys.argv[1], int(sys.argv[2]))
