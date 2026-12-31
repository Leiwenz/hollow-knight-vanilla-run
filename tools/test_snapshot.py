"""Offline regression tests. All inputs are synthetic and stay in memory."""

import json
import struct
import unittest
from unittest.mock import patch

import snapshot


def fixture():
    stats, cache = {"4": {"name": "counter"}}, {"PendingChanges": 0, "crc": 7185241}
    for group, indices in (("3", range(1, 32)), ("6", [*range(21), *range(22, 32)]), ("7", [0])):
        bits = {}
        times = {}
        mask = 0
        for i in indices:
            code = f"TEST_{group}_{i}"
            bits[str(i)] = {"name": code, "display": {
                "name": {"english": "Example", "schinese": "示例"}}}
            if (group, i) in {("3", 31), ("6", 0), ("6", 22), ("7", 0)}:
                mask |= 1 << i
                times[str(i)] = 1234567890
        stats[group] = {"bits": bits}
        cache[group] = {"data": mask, "AchievementTimes": times}
    return {"367520": {"stats": stats}}, cache


class SnapshotTests(unittest.TestCase):
    def test_parse_minimal(self):
        raw = b"\x00root\0\x01s\0OK\0\x02n\0\x01\0\0\x80\x08\x08"
        self.assertEqual(snapshot.parse_kv(raw), {"root": {"s": "OK", "n": 2147483649}})

    def test_reject_partial_duplicate_and_unknown(self):
        for raw in (b"", b"\x00root\0\x08", b"\x02n\0\x01", b"\x08junk",
                    b"\x01s\0a\0\x01s\0b\0\x08", b"\x09u\0\x08"):
            with self.subTest(raw=raw), self.assertRaises((ValueError, struct.error)):
                snapshot.parse_kv(raw)

    def test_repeatable_and_minimal(self):
        schema, cache = fixture()
        report = snapshot.summarize(schema, cache, "sample")
        self.assertEqual(snapshot.summarize(schema, cache, "sample"), report)
        self.assertEqual(set(report), {"appid", "sampled_at", "pending", "total", "achieved", "achievements"})
        self.assertEqual((report["appid"], report["total"], report["achieved"]), (367520, 63, 4))
        self.assertEqual(report["pending"], 0)
        self.assertEqual({row["id"] for row in report["achievements"] if row["achieved"]},
                         {"TEST_3_31", "TEST_6_0", "TEST_6_22", "TEST_7_0"})
        for row in report["achievements"]:
            self.assertEqual(set(row), {"id", "zh", "en", "achieved"})
        self.assertNotIn("1234567890", json.dumps(report))
        self.assertNotIn("7185241", json.dumps(report))

    def test_inconsistent_time_rejected(self):
        schema, cache = fixture()
        cache["6"]["AchievementTimes"]["1"] = 1
        with self.assertRaises(ValueError):
            snapshot.summarize(schema, cache, "sample")

    def test_missing_achievement_rejected(self):
        schema, cache = fixture()
        del schema["367520"]["stats"]["7"]
        with self.assertRaises(ValueError):
            snapshot.summarize(schema, cache, "sample")

    def test_pending_visible(self):
        schema, cache = fixture()
        cache["PendingChanges"] = 1
        self.assertEqual(snapshot.summarize(schema, cache, "sample")["pending"], 1)

    def test_no_identifier_in_error(self):
        with patch("sys.argv", ["snapshot.py"]), \
             patch("snapshot.capture", side_effect=OSError("private-path-marker")), \
             self.assertRaises(SystemExit) as error:
            snapshot.main()
        self.assertNotIn("private-path-marker", str(error.exception))


if __name__ == "__main__":
    unittest.main()
