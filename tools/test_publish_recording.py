"""Offline publishing tests. Only temporary synthetic recordings and a fake gh."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

if __package__:
    from . import publish_recording as pub
else:
    import publish_recording as pub


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
class PublishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        for name, sound, tracks in [("normal", "sine", 1), ("legacy", "sine", 0),
                                    ("muted", "anullsrc", 1), ("double", "sine", 2)]:
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n",
                            "-f", "lavfi", "-i", "color=s=48x32:r=20",
                            "-f", "lavfi", "-i", sound, "-map", "0:v",
                            *(["-map", "1:a"] * tracks), "-t", "0.25",
                            "-c:v", "libx264", "-c:a", "aac", str(cls.folder / f"{name}.mp4")],
                           check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=self.folder)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "30-test.mp4"
        self.copy("normal")
        self.repo = dict(full_name=pub.REPO, visibility="public", private=False)
        self.release = dict(id=77, tag_name="run-test", published_at="2027-01-01", draft=False,
                            assets=[])
        self.uploads = 0
        self.after_upload = lambda: None
        self.gh = self.enterContext(patch.object(pub, "gh", side_effect=self.fake_gh))

    def copy(self, name):
        shutil.copyfile(self.folder / f"{name}.mp4", self.path)
        content = self.path.read_bytes()
        self.asset = dict(name=self.path.name, size=len(content), state="uploaded",
                          digest="sha256:" + hashlib.sha256(content).hexdigest())

    def fake_gh(self, *args):
        if args[0] == "api":
            self.assertEqual(args[:3], ("api", "--hostname", "github.com"))
            if args[3] == "repos/" + pub.REPO:
                return json.dumps(self.repo)
            self.assertEqual(args[3], f"repos/{pub.REPO}/releases/tags/run-test")
            return json.dumps(self.release)
        self.assertEqual(args, ("release", "upload", "run-test", str(self.path.absolute()),
                                "--repo", "github.com/" + pub.REPO))
        self.uploads += 1
        self.release["assets"] = [self.asset]
        self.after_upload()

    def run_publish(self):
        return pub.publish("run-test", self.path)

    def test_upload_verify_and_remove_only_the_mp4(self):
        others = [self.path.with_suffix(ext) for ext in (".jpg", ".json", ".log", ".jsonl")]
        for path in others:
            path.write_bytes(b"keep")
        self.assertEqual(self.run_publish(), self.asset["digest"])
        self.assertEqual(self.uploads, 1)
        self.assertFalse(self.path.exists())
        self.assertTrue(all(p.read_bytes() == b"keep" for p in others))

    def test_published_legacy_can_be_removed_without_upload(self):
        self.copy("legacy")
        self.release["assets"] = [self.asset]
        self.run_publish()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.uploads, 0)

    def test_new_audio_required(self):
        for name in ("muted", "legacy", "double"):
            with self.subTest(name=name):
                self.copy(name)
                with self.assertRaises(ValueError):
                    self.run_publish()
                self.assertTrue(self.path.is_file())
        self.assertEqual(self.uploads, 0)

    def test_fail_closed_before_upload(self):
        for obj, key, bad in [(self.repo, "visibility", "private"), (self.release, "draft", True),
                              (self.release, "tag_name", "wrong"), (self.release, "published_at", None)]:
            with self.subTest(field=key), patch.dict(obj, {key: bad}):
                with self.assertRaises(ValueError):
                    self.run_publish()
        for changes in ({"state": "starter"}, {"size": 7}, {"digest": "sha256:" + "0"*64},
                        {"digest": None}):
            with self.subTest(changes=changes):
                self.release["assets"] = [dict(self.asset, **changes)]
                with self.assertRaises(ValueError):
                    self.run_publish()
        self.assertTrue(self.path.exists())
        self.assertEqual(self.uploads, 0)

    def test_bad_or_missing_confirmation_keeps_local(self):
        for change in ({"assets": []}, {"assets": [dict(self.asset, name="other.mp4")]},
                       {"assets": [dict(self.asset, digest=None)]}, {"id": 78}, {"draft": True}):
            with self.subTest(change=change), patch.dict(self.release, assets=[]):
                self.after_upload = lambda: self.release.update(change)
                with self.assertRaises(ValueError):
                    self.run_publish()
                self.assertTrue(self.path.exists())

    def test_network_failure_keeps_local(self):
        def fail():
            raise subprocess.CalledProcessError(1, "gh")
        self.after_upload = fail
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_publish()
        self.assertTrue(self.path.exists())

    def test_changed_file_kept_even_with_same_length_and_mtime(self):
        def change():
            s = self.path.stat()
            with self.path.open("r+b") as f:
                f.write(b"bad")
            os.utime(self.path, ns=(s.st_atime_ns, s.st_mtime_ns))
        self.after_upload = change
        with self.assertRaises(ValueError):
            self.run_publish()
        self.assertTrue(self.path.exists())

    def test_locked_copy_can_be_retried(self):
        with self.path.open("rb") as stream:
            if os.name != "nt":
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX)
            with self.assertRaises(OSError):
                self.run_publish()
            self.assertTrue(self.path.exists())
        self.run_publish()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.uploads, 1)

    def test_invalid_paths_and_hard_links_rejected_locally(self):
        alias = self.path.with_name("alias.mp4")
        alias.hardlink_to(self.path)
        directory = self.path.with_name("dir.mp4")
        directory.mkdir()
        for p in [alias, directory, self.path.with_suffix(".json"), self.path.with_name("a#b.mp4")]:
            with self.subTest(path=p), self.assertRaises(ValueError):
                pub.publish("run-test", p)
        self.assertTrue(self.path.exists() and alias.exists() and directory.is_dir())
        self.gh.assert_not_called()

    def test_symlink_and_linked_parent_rejected(self):
        alias = self.path.with_name("alias.mp4")
        parent = self.path.with_name("linked")
        target = self.path.with_name("target")
        target.mkdir()
        shutil.copyfile(self.path, target / "normal.mp4")
        if os.name == "nt":
            # Junctions work without the Windows privilege required to create symlinks.
            import _winapi
            _winapi.CreateJunction(str(target), str(parent))
            lstat = Path.lstat
            self.enterContext(patch.object(Path, "lstat", lambda p:
                SimpleNamespace(st_mode=stat.S_IFLNK) if p == alias else lstat(p)))
        else:
            alias.symlink_to(self.path)
            parent.symlink_to(target, target_is_directory=True)
        for p in (alias, parent / "normal.mp4"):
            with self.subTest(path=p), self.assertRaises(ValueError):
                pub.publish("run-test", p)
        self.assertTrue((target / "normal.mp4").exists())
        self.gh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
