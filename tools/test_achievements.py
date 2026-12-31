"""Exercise report logic with temporary, in-memory changes to the public baseline."""

from copy import deepcopy
import json
from pathlib import Path
import re
import unittest
from unittest.mock import Mock

from achievements import render


def memory_snapshot(data):
    return Mock(read_text=Mock(return_value=json.dumps(data)))


class AchievementReportTests(unittest.TestCase):
    def setUp(self):
        self.baseline = Path("records/baseline.json")
        self.start = json.loads(self.baseline.read_text(encoding="utf-8-sig"))
        self.latest = deepcopy(self.start)

    def report(self):
        return render(self.baseline, memory_snapshot(self.latest))

    def test_reordering_and_redaction(self):
        self.latest["achievements"].reverse()
        self.latest["unrelated"] = "PRIVATE_METADATA"
        self.latest["achievements"][0]["unrelated"] = "PRIVATE_METADATA"
        content, audit = self.report()
        self.assertEqual(len(re.findall(r"^\| \d+ \|", content, re.MULTILINE)), 63)
        self.assertNotIn("PRIVATE_METADATA", content)
        self.assertIn("本次新增 0", audit)
        self.assertIn("(../records/baseline.json)", content)
        self.assertIn("(../records/latest.json)", content)

    def test_increase_and_pending(self):
        row = next(r for r in self.latest["achievements"] if not r["achieved"])
        row["achieved"] = True
        self.latest["achieved"] += 1
        content, audit = self.report()
        self.assertIn(f"`{row['id']}` | 本次新增", content)
        self.assertIn("本次新增 1", audit)
        self.latest["pending"] = 1
        content, audit = self.report()
        self.assertIn(f"`{row['id']}` | 连接待核", content)
        self.assertIn("本次新增 0", audit)

    def test_regression(self):
        row = next(r for r in self.latest["achievements"] if r["achieved"])
        row["achieved"] = False
        self.latest["achieved"] -= 1
        content, _ = self.report()
        self.assertIn(f"`{row['id']}` | 连接待核", content)

    def test_reject_incomplete_or_inconsistent_data(self):
        for case in ("missing", "duplicate", "text", "type", "count", "game", "time"):
            with self.subTest(case=case):
                self.latest = deepcopy(self.start)
                rows = self.latest["achievements"]
                if case == "missing":
                    rows.pop()
                elif case == "duplicate":
                    rows[-1] = rows[0]
                elif case == "text":
                    rows[0]["zh"] = "PRIVATE_METADATA"
                elif case == "type":
                    rows[0]["achieved"] = 1
                elif case == "count":
                    self.latest["achieved"] += 1
                elif case == "game":
                    self.latest["appid"] = 0
                elif case == "time":
                    self.latest["sampled_at"] = "2000-01-01T00:00:00+08:00"
                with self.assertRaises(ValueError):
                    self.report()


if __name__ == "__main__":
    unittest.main()
