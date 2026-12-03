"""Каталог відео, мініатюри, посилання з сайтів і YouTube."""

import json
import os
import shutil
import subprocess
import sys
import urllib.request

from PyQt5.QtCore import QThread, pyqtSignal

IS_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

VIDEO_EXTS = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
    ".mpg", ".mpeg", ".ts", ".m2ts", ".mts", ".vob", ".ogv", ".3gp",
    ".divx", ".xvid", ".rmvb", ".rm", ".asf", ".f4v", ".mxf", ".m2v",
}

DIRECT_VIDEO_EXTS = VIDEO_EXTS

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)


def is_video(path):
    return os.path.splitext(path)[1].lower() in VIDEO_EXTS


def collect_files(folder):
    found = []
    if not folder or not os.path.isdir(folder):
        return found
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            if is_video(name):
                found.append(os.path.join(root, name))
    return found


def files_from_paths(paths):
    found = []
    for path in paths:
        if os.path.isdir(path):
            found.extend(collect_files(path))
        elif os.path.isfile(path) and is_video(path):
            found.append(path)
    seen = set()
    unique = []
    for path in found:
        real = os.path.realpath(path)
        if real not in seen:
            seen.add(real)
            unique.append(path)
    return unique


def _binary(name):
    if IS_WINDOWS and not name.endswith(".exe"):
        return name + ".exe"
    return name


def _tool(names, env_name):
    env = os.environ.get(env_name)
    if env and os.path.exists(env):
        return env
    for name in names:
        found = shutil.which(name)
        if found:
            return found
        local = os.path.join(os.path.expanduser("~"), ".local", "bin", name)
        if os.path.exists(local):
            return local
    return names[0]


def find_ffmpeg():
    return _tool([_binary("ffmpeg")], "HERTER_FFMPEG")


def find_ffprobe():
    return _tool([_binary("ffprobe")], "HERTER_FFPROBE")


def find_ytdlp():
    env = os.environ.get("HERTER_YTDLP")
    if env and os.path.exists(env):
        return env
    names = [_binary("yt-dlp")]
    bases = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(meipass)
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    for base in bases:
        for name in names:
            candidate = os.path.join(base, "tools", name)
            if os.path.exists(candidate):
                return candidate
    home = os.path.expanduser("~")
    for folder in (
        os.path.join(home, ".local", "bin"),
        "/usr/local/bin",
        os.path.dirname(os.path.abspath(sys.executable)),
        "/usr/bin",
    ):
        for name in names:
            candidate = os.path.join(folder, name)
            if os.path.exists(candidate):
                return candidate
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return names[0]


def is_web_url(text):
    value = (text or "").strip().lower()
    return value.startswith("http://") or value.startswith("https://")


def is_magnet(text):
    return (text or "").strip().lower().startswith("magnet:")


def is_direct_video_url(text):
    value = (text or "").strip().lower()
    if not is_web_url(value):
        return False
    path = value.split("?", 1)[0].split("#", 1)[0]
    return os.path.splitext(path)[1] in DIRECT_VIDEO_EXTS


def fmt_duration(seconds):
    try:
        seconds = int(round(float(seconds)))
    except (TypeError, ValueError):
        seconds = 0
    if seconds < 0:
        seconds = 0
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%d:%02d" % (minutes, secs)


def fmt_size(size):
    try:
        size = int(size)
    except (TypeError, ValueError):
        size = 0
    if size <= 0:
        return "—"
    if size >= 1024 ** 3:
        return "%.2f ГБ" % (size / 1024.0 ** 3)
    if size >= 1024 ** 2:
        return "%.1f МБ" % (size / 1024.0 ** 2)
    return "%d КБ" % (size / 1024)


def probe_video(path):
    info = {"duration": 0.0, "width": 0, "height": 0, "codec": ""}
    try:
        process = subprocess.run(
            [
                find_ffprobe(),
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=25,
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception:  # noqa: BLE001
        return info
    if process.returncode != 0 or not process.stdout.strip():
        return info
    try:
        data = json.loads(process.stdout)
    except ValueError:
        return info
    fmt = data.get("format") or {}
    try:
        info["duration"] = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        info["duration"] = 0.0
    for stream in data.get("streams") or []:
        if stream.get("codec_type") != "video":
            continue
        info["width"] = int(stream.get("width") or 0)
        info["height"] = int(stream.get("height") or 0)
        info["codec"] = str(stream.get("codec_name") or "").upper()
        break
    return info


def thumbnail_path(cache_dir, key):
    safe = "".join(ch for ch in str(key) if ch.isalnum() or ch in "-_.")
    return os.path.join(cache_dir, "%s.jpg" % (safe or "thumb"))


def generate_thumbnail(path, cache_dir, key=None):
    if not os.path.isdir(cache_dir):
        try:
            os.makedirs(cache_dir, exist_ok=True)
        except OSError:
            return None
    key = key or os.path.basename(path)
    destination = thumbnail_path(cache_dir, key)
    if os.path.isfile(destination) and os.path.getsize(destination) > 0:
        return destination
    info = probe_video(path)
    duration = info.get("duration") or 0
    seek = max(1.0, duration * 0.1) if duration > 4 else 1.0
    command = [
        find_ffmpeg(),
        "-y",
        "-ss",
        "%.2f" % seek,
        "-i",
        path,
        "-frames:v",
        "1",
        "-vf",
        "scale=480:-1",
        "-q:v",
        "4",
        destination,
    ]
    try:
        subprocess.run(
            command,
            capture_output=True,
            timeout=40,
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception:  # noqa: BLE001
        return None
    if os.path.isfile(destination) and os.path.getsize(destination) > 0:
        return destination
    return None


def download_thumbnail(url, destination, timeout=20):
    if not url:
        return None
    try:
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
        if not payload:
            return None
        temporary = destination + ".part"
        with open(temporary, "wb") as handle:
            handle.write(payload)
        os.replace(temporary, destination)
        return destination
    except Exception:  # noqa: BLE001
        return None


def _pick_thumbnail(entry, video_id):
    if video_id:
        return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    thumbnails = entry.get("thumbnails")
    if isinstance(thumbnails, list) and thumbnails:
        best = None
        best_width = -1
        for thumb in thumbnails:
            if not isinstance(thumb, dict):
                continue
            url = thumb.get("url")
            width = int(thumb.get("width") or 0)
            if url and width >= best_width:
                best = url
                best_width = width
        if best:
            return best
    if video_id:
        return "https://i.ytimg.com/vi/%s/hqdefault.jpg" % video_id
    return ""


def _entry_to_item(entry, index, playlist_title, fallback_url=""):
    video_id = entry.get("id") or ""
    try:
        duration = float(entry.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    webpage = entry.get("webpage_url") or entry.get("original_url") or fallback_url or ""
    title = (entry.get("title") or "").strip() or "Відео"
    artist = (
        entry.get("uploader")
        or entry.get("channel")
        or entry.get("artist")
        or "Інтернет"
    )
    return {
        "kind": "link",
        "path": "link:%s:%d" % (video_id or index, index),
        "title": title,
        "artist": str(artist).strip() or "Інтернет",
        "album": playlist_title or "Посилання",
        "duration": duration,
        "format": "WEB",
        "video_id": video_id,
        "webpage_url": webpage,
        "thumbnail": _pick_thumbnail(entry, video_id),
        "cover_path": "",
        "track_no": str(index + 1),
    }


def _cookie_args():
    import os
    home = os.path.expanduser("~")
    if os.name == "nt":
        if os.path.exists(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome")):
            return ["--cookies-from-browser", "chrome"]
        if os.path.exists(os.path.join(os.environ.get("APPDATA", ""), "Mozilla", "Firefox")):
            return ["--cookies-from-browser", "firefox"]
        return []
    for b, d in (("chrome", ".config/google-chrome"), ("chromium", ".config/chromium"), ("brave", ".config/BraveSoftware"), ("firefox", ".mozilla/firefox")):
        if os.path.exists(os.path.join(home, d)):
            return ["--cookies-from-browser", b]
    return []

def fetch_links(url):
    """Отримує інформацію про відео/плейлист через yt-dlp."""
    process = subprocess.run(
        [
            find_ytdlp(),
            "--no-warnings", *_cookie_args(), "--extractor-args", "youtube:player_client=tv,web_safari",
            "--ignore-config",
            "--socket-timeout",
            "20",
            *(["--flat-playlist"] if "/playlist" in url else ["--no-playlist"]),
            "--ignore-no-formats-error", "--dump-single-json",
            url,
        ],
        capture_output=True,
        text=True,
        timeout=240,
        creationflags=_CREATE_NO_WINDOW,
    )
    output = (process.stdout or "").strip()
    if not output:
        error = (process.stderr or "").strip().splitlines()
        msg = error[-1] if error else "yt-dlp не повернув даних"
        if "Sign in to confirm your age" in msg:
            msg = "Це відео YouTube має вікове обмеження 18+ і недоступне без авторизації."
        raise RuntimeError(msg)
    try:
        data = json.loads(output)
    except ValueError as exc:
        raise RuntimeError("Не вдалося розібрати відповідь yt-dlp: %s" % exc)
    if not isinstance(data, dict):
        error = (process.stderr or "").strip().splitlines()
        raise RuntimeError(error[-1] if error else "yt-dlp не повернув інформацію")
    entries = data.get("entries")
    if entries is None:
        entries = [data]
    entries = [entry for entry in entries if isinstance(entry, dict)]
    title = (data.get("title") or "").strip()
    if not title and entries:
        title = (entries[0].get("title") or "").strip()
    title = title or "Посилання"
    items = [
        _entry_to_item(entry, index, title, url) for index, entry in enumerate(entries)
    ]
    return {"url": url, "title": title, "entries": items}


def resolve_stream(url):
    """Повертає прямий URL відеопотоку (або кілька URL для mpv)."""
    if is_direct_video_url(url) or "://youtube.com" in url or "youtu.be/" in url:
        return [url]
    process = subprocess.run(
        [
            find_ytdlp(),
            "--no-warnings", *_cookie_args(), "--extractor-args", "youtube:player_client=tv,web_safari",
            "--ignore-config",
            "--no-playlist",
            "-f",
            "bv*[height<=1080]+ba/b[height<=1080]/best", "-S", "vcodec:h264,res:1080",
            "-g",
            url,
        ],
        capture_output=True,
        text=True,
        timeout=120,
        creationflags=_CREATE_NO_WINDOW,
    )
    urls = [
        line.strip()
        for line in (process.stdout or "").splitlines()
        if line.strip().startswith("http")
    ]
    if urls:
        return urls
    error = (process.stderr or "").strip().splitlines()
    raise RuntimeError(error[-1] if error else "не вдалося отримати потік")


class ScanTask(QThread):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, folder=None, files=None, folders=None, cache_dir=None, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.files = list(files) if files is not None else None
        self.folders = list(folders) if folders is not None else None
        self.cache_dir = cache_dir
        self._stop = False

    def stop(self):
        self._stop = True

    def _collect(self):
        if self.files is not None:
            return self.files
        if self.folders is not None:
            found = []
            for folder in self.folders:
                found.extend(collect_files(folder))
            return found
        return collect_files(self.folder)

    def run(self):
        try:
            files = self._collect()
            total = len(files)
            result = []
            for index, path in enumerate(files):
                if self._stop:
                    return
                try:
                    info = probe_video(path)
                except Exception:  # noqa: BLE001
                    info = {}
                cover = None
                if self.cache_dir:
                    try:
                        cover = generate_thumbnail(path, self.cache_dir)
                    except Exception:  # noqa: BLE001
                        cover = None
                try:
                    size = os.path.getsize(path)
                except OSError:
                    size = 0
                item = {
                    "kind": "video",
                    "path": path,
                    "title": os.path.splitext(os.path.basename(path))[0],
                    "artist": os.path.basename(os.path.dirname(path)),
                    "album": "",
                    "duration": info.get("duration") or 0,
                    "width": info.get("width") or 0,
                    "height": info.get("height") or 0,
                    "format": os.path.splitext(path)[1].lower().lstrip(".").upper(),
                    "codec": info.get("codec") or "",
                    "size": size,
                    "cover_path": cover or "",
                }
                result.append(item)
                if index % 2 == 0 or index == total - 1:
                    self.progress.emit(index + 1, total, os.path.basename(path))
            if not self._stop:
                self.done.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class LinkFetchTask(QThread):
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, url, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self):
        try:
            self.done.emit(fetch_links(self.url))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ResolveTask(QThread):
    done = pyqtSignal(int, list)
    failed = pyqtSignal(int, str)

    def __init__(self, token, url, parent=None):
        super().__init__(parent)
        self.token = token
        self.url = url

    def run(self):
        try:
            self.done.emit(self.token, resolve_stream(self.url))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.token, str(exc))


class ThumbnailTask(QThread):
    done = pyqtSignal(str, str)
    failed = pyqtSignal(str, str)

    def __init__(self, key, url, destination, parent=None):
        super().__init__(parent)
        self.key = key
        self.url = url
        self.destination = destination

    def run(self):
        path = download_thumbnail(self.url, self.destination)
        if path:
            self.done.emit(self.key, path)
        else:
            self.failed.emit(self.key, "не вдалося завантажити мініатюру")
