"""Read the active Steam user's Hollow Knight cache. No Steam API or game access."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import struct
import sys


APP_ID = 367520
TOTAL = 63


def parse_kv(raw):
    """Read the subset of binary KeyValues present in these two cache files."""
    pos = 0

    def string():
        nonlocal pos
        end = raw.index(b"\0", pos)
        value = raw[pos:end].decode("utf-8")
        pos = end + 1
        return value

    def read_object(depth):
        nonlocal pos
        result = {}
        while pos < len(raw):
            tag = raw[pos]
            pos += 1
            if tag == 8:
                return result
            name = string()
            if name in result:
                raise ValueError("duplicate key")
            if tag == 0 and depth < 12:
                result[name] = read_object(depth + 1)
            elif tag == 1:
                result[name] = string()
            elif tag == 2:
                result[name] = struct.unpack_from("<I", raw, pos)[0]
                pos += 4
            else:
                raise ValueError("unknown cache encoding")
        raise ValueError("incomplete cache")

    decoded = read_object(0)
    if pos != len(raw):
        raise ValueError("trailing data")
    return decoded


def summarize(schema, cache, sampled_at):
    """Use Steam's explicit bit positions, including gaps. Omit all unlock times."""
    rows, seen = [], set()
    for group, stat in schema[str(APP_ID)]["stats"].items():
        if "bits" not in stat:
            continue
        values = cache[group]
        mask, times = values["data"], values["AchievementTimes"]
        if type(mask) is not int or not isinstance(times, dict):
            raise ValueError("invalid achievement group")
        for bit, item in stat["bits"].items():
            index = int(bit)
            if not 0 <= index < 32 or bit != str(index):
                raise ValueError("invalid bit")
            unlocked = bool(mask & (1 << index))
            if unlocked != bool(times.get(bit, 0)):
                raise ValueError("inconsistent cache")
            key, names = item["name"], item["display"]["name"]
            if key in seen or not re.fullmatch("[A-Z0-9_]+", key):
                raise ValueError("invalid ID")
            seen.add(key)
            rows.append({"id": key, "zh": names["schinese"], "en": names["english"],
                         "achieved": unlocked})
    if len(rows) != TOTAL or type(cache["PendingChanges"]) is not int:
        raise ValueError("unexpected schema or pending state")
    return {"appid": APP_ID, "sampled_at": sampled_at, "pending": cache["PendingChanges"],
            "achieved": sum(row["achieved"] for row in rows), "total": len(rows),
            "achievements": rows}


def capture():
    import winreg

    def reg(subkey, name):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam" + subkey,
                            0, winreg.KEY_READ) as key:
            return winreg.QueryValueEx(key, name)[0]

    account = reg("\\ActiveProcess", "ActiveUser")
    if type(account) is not int or account <= 0:
        raise ValueError("no active Steam user")
    root = Path(reg("", "SteamPath")) / "appcache" / "stats"
    schema = parse_kv((root / f"UserGameStatsSchema_{APP_ID}.bin").read_bytes())
    cache = parse_kv((root / f"UserGameStats_{account}_{APP_ID}.bin").read_bytes())
    if reg("\\ActiveProcess", "ActiveUser") != account:
        raise ValueError("active Steam user changed")
    return summarize(schema, cache["cache"], datetime.now().astimezone().isoformat(timespec="seconds"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="New JSON filename next to this script. Default: stdout.")
    args = parser.parse_args()
    if args.output and not re.fullmatch(r"[A-Za-z0-9_-]+\.json", args.output):
        parser.error("Use a plain JSON filename.")
    try:
        report = capture()
    except (OSError, LookupError, TypeError, ValueError, AttributeError, struct.error, ImportError):
        # Keep account-specific filenames and other raw values out of errors.
        sys.exit("Cannot verify the active Steam cache for 367520. No snapshot created.")
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if not args.output:
        sys.stdout.buffer.write(encoded.encode("utf-8"))
        return
    try:
        with Path(__file__).resolve().with_name(args.output).open("x", encoding="utf-8", newline="\n") as out:
            out.write(encoded)
    except FileExistsError:
        sys.exit("Snapshot already exists. Choose another filename.")
    except OSError:
        sys.exit("Cannot save snapshot.")
    print(f"{report['achieved']}/{report['total']} pending={report['pending']}")


if __name__ == "__main__":
    main()
