"""Publish one reviewed recording, then remove only a verified local copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
from urllib.parse import quote


REPO = "Leiwenz/hollow-knight-vanilla-run"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def gh(*args):
    return subprocess.check_output(["gh", *args], stdin=subprocess.DEVNULL, timeout=1800)


def release(tag, name):
    def api(*parts):
        endpoint = "/".join(("repos", REPO, *parts))
        return json.loads(gh("api", "--hostname", "github.com", endpoint))

    repo = api()
    require(repo["full_name"] == REPO and repo["visibility"] == "public"
            and repo["private"] is False, "目标仓库未公开或不匹配")
    data = api("releases", "tags", quote(tag, safe=""))
    require(data["tag_name"] == tag and data["draft"] is False and data["published_at"]
            and type(data["id"]) is int and data["id"] > 0, "找不到指定的公开发布页")
    require(isinstance(data["assets"], list), "发布页附件列表异常")
    matches = [a for a in data["assets"] if a["name"] == name]
    require(len(matches) <= 1, "远端存在多个同名附件")
    return data["id"], matches[0] if matches else None


def inspect_video(path, new):
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=format_name:stream=codec_type:stream_disposition=attached_pic",
        "-of", "json", str(path)]))
    streams = info["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    require("mp4" in info["format"]["format_name"].split(",") and len(video) == 1
            and not video[0]["disposition"]["attached_pic"], "需要包含单路视频的 MP4")
    if not new:
        return  # Previously published silent recordings can be verified and removed.
    require(sum(s["codec_type"] == "audio" for s in streams) == 1, "新录像须有且仅有一条音轨")
    # Decode to the end. A nominally silent device can still output 1 LSB of dither.
    result = subprocess.run([
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-v", "info", "-xerror",
        "-i", str(path), "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"
    ], stderr=subprocess.PIPE, check=True)
    peak = re.search(rb"max_volume:\s*(-?[\d.]+) dB", result.stderr)
    require(peak and float(peak[1]) >= -80, "音轨为空或只有底噪，未上传")


def identity(s):
    require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_size > 0, "需要无硬链接的常规文件")
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def local(path):
    for p in (*reversed(path.parents), path):
        s = p.lstat()
        require(not stat.S_ISLNK(s.st_mode)
                and not getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "路径不得包含符号链接或重解析点")
    return identity(s)


def digest(stream, expected):
    require(identity(os.fstat(stream.fileno())) == expected, "文件已被替换")
    value = hashlib.file_digest(stream, "sha256").hexdigest()
    require(identity(os.fstat(stream.fileno())) == expected, "读取时文件发生变化")
    return "sha256:" + value


def remove_verified(path, expected, checksum):
    require(local(path) == expected, "本地文件发生变化")
    if os.name == "nt":
        # Exclusive handle prevents replacement between the final hash and deletion.
        import ctypes as ct
        import msvcrt
        from ctypes import wintypes as w
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateFileW
        create.restype = w.HANDLE
        create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        # GENERIC_READ | DELETE, no sharing, OPEN_EXISTING, OPEN_REPARSE_POINT.
        handle = create(str(path), 0x80010000, 0, None, 3, 0x00200000, None)
        if handle == w.HANDLE(-1).value:
            raise ct.WinError(ct.get_last_error())
        try:
            fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        except OSError:
            kernel.CloseHandle(w.HANDLE(handle))
            raise
        with os.fdopen(fd, "rb") as stream:
            require(digest(stream, expected) == checksum, "本地内容发生变化")
            flag = ct.c_ubyte(1)
            # FileDispositionInfo marks this very handle for deletion on close.
            if not kernel.SetFileInformationByHandle(w.HANDLE(handle), 4, ct.byref(flag), 1):
                raise ct.WinError(ct.get_last_error())
    else:
        import fcntl
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            require(digest(stream, expected) == checksum and local(path) == expected, "本地文件发生变化")
            path.unlink()


def publish(tag, recording):
    path = Path(recording).absolute()
    require(tag.strip() == tag and tag and not tag.startswith("-"), "必须指定发布标签")
    require(path.suffix.lower() == ".mp4" and "#" not in str(path)
            and ":" not in path.name, "仅支持单个明确指定的 MP4，路径不能含 #")
    expected = local(path)
    with path.open("rb") as stream:
        checksum = digest(stream, expected)
    release_id, asset = release(tag, path.name)
    inspect_video(path, new=asset is None)
    if asset is None:
        require(local(path) == expected, "上传前文件发生变化")
        gh("release", "upload", tag, str(path), "--repo", "github.com/" + REPO)
        current_id, asset = release(tag, path.name)
        require(current_id == release_id, "发布页已被替换")
    require(asset is not None and asset["state"] == "uploaded"
            and type(asset["size"]) is int and asset["size"] == expected[2]
            and asset["digest"] == checksum, "远端附件未完成或与本地不符，拒绝覆盖或删除")
    remove_verified(path, expected, checksum)
    return checksum


def main():
    parser = argparse.ArgumentParser(description=(
        f"将一份已审核的 MP4 发布至 {REPO} 的指定公开 Release。"
        "新录像必须有单路视频和一条非静音音轨。同名附件不覆盖，历史静音录像可直接核验。"
        "仅在远端上传完成且文件名、字节数和 SHA-256 均匹配后删除本地 MP4。"))
    parser.add_argument("--tag", required=True, help="已发布的 Release 标签，例如 run-20270101")
    parser.add_argument("recording", type=Path, help="已审核的单个常规 MP4 文件路径")
    args = parser.parse_args()
    try:
        checksum = publish(args.tag, args.recording)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"发布核验或清理失败，未主动覆盖远端附件。{exc}\n")
    print(f"已核验并删除本地录像 {args.recording.name}  {checksum}")


if __name__ == "__main__":
    main()
