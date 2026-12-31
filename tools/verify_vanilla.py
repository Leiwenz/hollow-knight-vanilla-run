"""Read-only Hollow Knight (Steam Windows, 367520) file audit, Python >= 3.11.

python -B verify_vanilla.py --steamapps "<library>/steamapps" --depotcache "<Steam>/depotcache"

Only stdout receives JSON. No paths to machine-specific or extra files are reported.
This compares files to the local Steam cache. It does not authenticate the cache,
prove what ran, check game saves, or certify past gameplay.
"""

import argparse
import hashlib
import json
import re
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath


def require(condition):
    if not condition:
        raise ValueError("Invalid or unsupported Steam manifest")


def varint(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        b = data[pos]
        pos += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, pos
    raise ValueError("Oversized varint")


def fields(data):
    """Decode protobuf wire types used by unencrypted Steam depot manifests."""
    pos = 0
    while pos < len(data):
        tag, pos = varint(data, pos)
        kind = tag & 7
        require(tag >> 3 and kind in (0, 1, 2, 5))
        if kind == 0:
            value, pos = varint(data, pos)
        else:
            if kind == 2:
                length, pos = varint(data, pos)
            else:
                length = 8 if kind == 1 else 4
            require(length <= len(data) - pos)
            value = data[pos:pos + length]
            pos += length
        yield tag >> 3, value


def section(data, pos, magic):
    actual, size = struct.unpack_from("<II", data, pos)
    require(actual == magic and pos + 8 + size <= len(data))
    return data[pos + 8:pos + 8 + size], pos + 8 + size


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha1").hexdigest()


def manifest_files(data, manifest_id):
    payload, next_pos = section(data, 0, 0x71F617D0)
    meta = dict(fields(section(data, next_pos, 0x1F4812BE)[0]))
    require(meta[1] == 367521 and meta[2] == int(manifest_id) and not meta.get(4))
    files = {}
    for tag, row in fields(payload):
        if tag != 1:
            continue
        record = dict(fields(row))
        if record.get(3, 0) & 64:  # Directory
            continue
        name = PureWindowsPath(record[1].decode("utf-8"))
        require(not name.anchor and ".." not in name.parts and ":" not in str(name))
        require(str(name) not in files and len(record[5]) == 20)
        files[str(name)] = record.get(2, 0), record[5].hex()
    require(files and sum(size for size, _ in files.values()) == meta[5])
    return files


def classify(name):
    key = PureWindowsPath(name).as_posix().lower()
    if key.startswith("hollow_knight_data/managed/mods/"):
        return "mods_directory"
    if key == "hollow_knight_data/config.ini":
        return "game_settings"
    if key.startswith("hollow_knight_data/managed/"):
        if key.endswith((".xml", ".md")):
            return "managed_docs"
        if key.endswith(".dll.v"):
            return "alternate_assembly"
        if PureWindowsPath(key).name.startswith(("mono.cecil", "monomod.", "mmhook_")):
            return "mod_support_libraries"
    return "other"


def audit(steamapps, depotcache):
    acf = (steamapps / "appmanifest_367520.acf").read_text(encoding="utf-8-sig")
    require(re.search(r'"appid"\s+"367520"', acf))
    require(re.search(r'"installdir"\s+"Hollow Knight"', acf))
    build = re.search(r'"buildid"\s+"(\d+)"', acf)[1]
    manifest = re.search(r'"InstalledDepots"\s*\{\s*"367521"\s*\{\s*"manifest"\s+"(\d+)"', acf)[1]
    root = (steamapps / "common" / "Hollow Knight").resolve(strict=True)
    raw = (depotcache / f"367521_{manifest}.manifest").read_bytes()
    files = manifest_files(raw, manifest)
    actual = {str(PureWindowsPath(p.relative_to(root))): p for p in root.rglob("*") if p.is_file()}
    keys = {
        "hollow_knight.exe", "UnityPlayer.dll",
        r"hollow_knight_Data\Managed\Assembly-CSharp.dll",
        r"hollow_knight_Data\Managed\Assembly-CSharp-firstpass.dll",
        r"hollow_knight_Data\Plugins\x86_64\steam_api64.dll",
        r"hollow_knight_Data\globalgamemanagers",
    }
    missing = len(files.keys() - actual.keys())
    mismatched = matched = 0
    key_hashes = {}
    versions = {}
    for name, (size, expected) in files.items():
        if name not in actual:
            continue
        path = actual[name]
        require(path.resolve(strict=True).is_relative_to(root))
        sha = digest(path)
        if path.stat().st_size != size or sha != expected:
            mismatched += 1
            continue
        matched += 1
        if name in keys:
            key_hashes[PureWindowsPath(name).name] = sha
        if name == r"hollow_knight_Data\globalgamemanagers":
            data = path.read_bytes()
            for label, pattern in (("game", rb"\b1\.\d+\.\d{4,}\b"),
                                   ("unity", rb"\b\d{4}\.\d+\.\d+f\d+\b")):
                values = set(re.findall(pattern, data))
                if len(values) == 1:
                    versions[label] = values.pop().decode("ascii")
    extras = actual.keys() - files.keys()
    counts = {}
    for name in extras:
        kind = classify(name)
        counts[kind] = counts.get(kind, 0) + 1
    return {
        "checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "app_id": 367520, "game": "Hollow Knight", "steam_build": build,
        "versions_from_globalgamemanagers": versions,
        "depot_id": 367521, "manifest_id": manifest,
        "local_manifest_sha1": hashlib.sha1(raw).hexdigest(),
        "official_files": len(files), "official_bytes": sum(size for size, _ in files.values()),
        "size_and_sha1_matched": matched, "missing": missing, "mismatched": mismatched,
        "all_manifest_files_match": matched == len(files),
        "selected_matching_sha1": key_hashes,
        "extra_files": len(extras), "extra_bytes": sum(actual[n].stat().st_size for n in extras),
        "extra_counts_by_category": counts,
        "scope": "Local cached Steam manifest comparison only. Extra files are present if extra_files > 0. Runtime module loading, save history and achievements are not verified.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only Steam 367520 audit")
    parser.add_argument("--steamapps", type=Path, required=True)
    parser.add_argument("--depotcache", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = audit(args.steamapps, args.depotcache)
    except (OSError, ValueError, struct.error, IndexError, TypeError, KeyError):
        sys.exit("Unable to inspect the specified game or local Steam manifest.")
    print(json.dumps(result, indent=2, sort_keys=True))
    sys.exit(0 if result["all_manifest_files_match"] else 1)
