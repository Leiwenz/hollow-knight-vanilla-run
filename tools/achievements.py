"""Build docs/achievements.md from two redacted Hollow Knight snapshots."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path


APP_ID, TOTAL = 367520, 63
# Sorted (id, zh, en) triples only. Reject changed or unrecognized display text.
CATALOG_SHA256 = "3cd11a7a3f3e97d8a2db2ff89edc11edfde37c415d3dfab2e122a663a138a3b0"
BEIJING = timezone(timedelta(hours=8))
START, NEW, LOCKED, REVIEW = "起点已达", "本次新增", "未达成", "连接待核"


def load_snapshot(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data["appid"] != APP_ID or data["total"] != TOTAL:
        raise ValueError("unexpected game or total")
    if type(data["pending"]) is not int or data["pending"] < 0:
        raise ValueError("invalid pending flag")
    when = datetime.fromisoformat(data["sampled_at"])
    if when.tzinfo is None:
        raise ValueError("missing timezone")
    rows = data["achievements"]
    by_id = {row["id"]: row for row in rows}
    if len(rows) != TOTAL or len(by_id) != TOTAL:
        raise ValueError("expected 63 distinct achievements")
    names = sorted((r["id"], r["zh"], r["en"]) for r in rows)
    encoded = json.dumps(names, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if sha256(encoded).hexdigest() != CATALOG_SHA256:
        raise ValueError("unrecognized achievement catalog")
    if not all(type(r["achieved"]) is bool for r in rows):
        raise ValueError("invalid achievement flag")
    if type(data["achieved"]) is not int or sum(r["achieved"] for r in rows) != data["achieved"]:
        raise ValueError("incorrect unlocked count")
    return when.astimezone(BEIJING), data["pending"], by_id


def render(baseline, latest):
    start_time, start_pending, before = load_snapshot(baseline)
    end_time, end_pending, after = load_snapshot(latest)
    if end_time < start_time:
        raise ValueError("latest snapshot predates baseline")
    rows = []
    for key, row in before.items():
        old, now = row["achieved"], after[key]["achieved"]
        if old == now:
            status = START if old else LOCKED
        elif old or start_pending or end_pending:
            status = REVIEW
        else:
            status = NEW
        rows.append((row, status))
    counts = Counter(status for _, status in rows)
    if sum(counts.values()) != TOTAL:
        raise ValueError("report is incomplete")
    audit = " + ".join(f"{key} {counts[key]}" for key in (START, NEW, LOCKED, REVIEW))
    audit += f" = {TOTAL}"
    lines = [
        "# 《空洞骑士》Hollow Knight 成就记录",
        "",
        f"最新缓存记录了 **{sum(r['achieved'] for r in after.values())} / {TOTAL}** 项解锁，"
        f"本次新增 **{counts[NEW]}** 项。",
        "",
        "| 快照 | 采样时间（北京时间） | 缓存已解锁 | 待处理标记 |",
        "| --- | --- | ---: | ---: |",
    ]
    for label, name, when, pending, snapshot in (
        ("起点", "baseline", start_time, start_pending, before),
        ("最新", "latest", end_time, end_pending, after),
    ):
        unlocked = sum(r["achieved"] for r in snapshot.values())
        lines.append(f"| [{label}](../records/{name}.json) | {when:%Y-%m-%d %H:%M:%S} "
                     f"| {unlocked} / {TOTAL} | {pending} |")
    lines += ["", "## 本次进度", ""]
    for key in (NEW, LOCKED, REVIEW):
        names = [f"{r['zh']}（{r['en']}）" for r, status in rows if status == key]
        lines.append(f"- **{key} {len(names)} 项**" + ("　" + "、".join(names) if names else ""))
    lines += [
        "",
        "本次新增按成就 ID 比对两份本地缓存。起点已解锁的项目不计入新增。"
        "如出现解锁回退，或缓存有待处理标记且状态发生变化，该项列入待核。"
        "待处理标记为 0 也不能单独证明服务器已同步。",
        "",
        "## 全部成就",
        "",
        audit,
        "",
        "| 序号 | 中文名 | English | 成就 ID | 进度 |",
        "| ---: | --- | --- | --- | --- |",
    ]
    for i, (row, status) in enumerate(rows, 1):
        lines.append(f"| {i} | {row['zh']} | {row['en']} | `{row['id']}` | {status} |")
    return "\n".join(lines) + "\n", audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=Path("records/baseline.json"))
    parser.add_argument("--latest", type=Path, default=Path("records/latest.json"))
    parser.add_argument("--output", type=Path, default=Path("docs/achievements.md"))
    parser.add_argument("--check", action="store_true", help="Check current Markdown without writing.")
    args = parser.parse_args()
    try:
        content, audit = render(args.baseline, args.latest)
        if args.check:
            if args.output.read_text(encoding="utf-8") != content:
                parser.error("Markdown does not match the snapshots.")
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(content.encode("utf-8"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        parser.error("Cannot verify the two Hollow Knight snapshots or report. Expected 63 unique IDs.")
    print(audit)


if __name__ == "__main__":
    main()
