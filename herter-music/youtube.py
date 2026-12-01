"""Підтримка YouTube для Herter Music.

Модуль відповідає за:
- пошук yt-dlp (системного або вбудованого поруч із програмою);
- завантаження інформації про плейлист/відео;
- отримання прямого аудіопотоку для mpv;
- завантаження обкладинок (мініатюр) у кеш.

Уся робота з мережею виконується у фонових потоках, щоб інтерфейс
не «замерзав» під час довгих запитів.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

from PyQt5.QtCore import QThread, pyqtSignal

IS_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)


def _binary_names():
    if IS_WINDOWS:
        return ("yt-dlp.exe", "youtube-dl.exe")
    return ("yt-dlp", "youtube-dl")


def find_ytdlp():
    """Знаходить yt-dlp/youtube-dl: вбудований, системний або в ~/.local/bin."""
    env = os.environ.get("HERTER_YTDLP")
    if env and os.path.exists(env):
        return env

    names = _binary_names()
    bases = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(meipass)
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    home = os.path.expanduser("~")
    for base in bases:
        for name in names:
            for sub in (os.path.join("tools", name), name):
                candidate = os.path.join(base, sub)
                if os.path.exists(candidate):
                    return candidate

    for folder in (
        os.path.join(home, ".local", "bin"),
        "/usr/local/bin",
        os.path.dirname(os.path.abspath(sys.executable)),
        "/usr/bin",
        "/opt/homebrew/bin",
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


def is_youtube_url(text):
    value = (text or "").strip().lower()
    if not value:
        return False
    return "youtube.com" in value or "youtu.be" in value


def _video_url(video_id):
    return "https://www.youtube.com/watch?v=%s" % video_id


def _thumbnail_url(video_id):
    return "https://i.ytimg.com/vi/%s/hqdefault.jpg" % video_id


def _pick_thumbnail(entry, video_id):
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
        return _thumbnail_url(video_id)
    return ""


def _entry_to_track(entry, index, playlist_title):
    video_id = (
        entry.get("id")
        or entry.get("video_id")
        or entry.get("url")
        or ""
    )
    if isinstance(video_id, str) and "v=" in video_id:
        video_id = video_id.split("v=", 1)[1].split("&", 1)[0]
    video_id = (video_id or "").strip()
    title = (entry.get("title") or "").strip() or "Відео YouTube"
    artist = (
        entry.get("uploader")
        or entry.get("channel")
        or entry.get("artist")
        or "YouTube"
    )
    try:
        duration = float(entry.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    webpage = entry.get("webpage_url") or entry.get("original_url")
    if not webpage and video_id:
        webpage = _video_url(video_id)
    return {
        "path": "yt:%s" % (video_id or index),
        "source": "youtube",
        "video_id": video_id,
        "title": title,
        "artist": str(artist).strip() or "YouTube",
        "album": playlist_title or "YouTube",
        "duration": duration,
        "format": "YouTube",
        "bitrate": 0,
        "samplerate": 0,
        "channels": 0,
        "size": 0,
        "year": "",
        "track_no": str(index + 1),
        "webpage_url": webpage or "",
        "thumbnail": _pick_thumbnail(entry, video_id),
        "cover_path": "",
    }


def _run_ytdlp(args, timeout=180):
    command = [find_ytdlp()]
    command += [
        "--no-warnings",
        "--ignore-config",
        "--no-call-home",
        "--socket-timeout",
        "20",
    ]
    command += args
    process = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=_CREATE_NO_WINDOW,
    )
    return process


def fetch_playlist(url):
    """Повертає словник плейлиста: title, uploader, url, entries[track]."""
    process = _run_ytdlp(
        ["--flat-playlist", "--dump-single-json", url],
        timeout=240,
    )
    output = (process.stdout or "").strip()
    if not output:
        error = (process.stderr or "").strip().splitlines()
        message = error[-1] if error else "yt-dlp не повернув даних"
        raise RuntimeError(message)

    try:
        data = json.loads(output)
    except ValueError as exc:
        raise RuntimeError("Не вдалося розібрати відповідь yt-dlp: %s" % exc)

    entries = data.get("entries")
    if entries is None:
        entries = [data]
    entries = [entry for entry in entries if isinstance(entry, dict)]

    title = (data.get("title") or "").strip()
    if not title and entries:
        title = (entries[0].get("title") or "").strip()
    title = title or "Плейлист YouTube"
    uploader = (
        data.get("uploader")
        or data.get("channel")
        or (entries[0].get("uploader") if entries else "")
        or "YouTube"
    )

    tracks = [
        _entry_to_track(entry, index, title)
        for index, entry in enumerate(entries)
    ]
    video_ids = {track["video_id"] for track in tracks if track["video_id"]}
    return {
        "url": url,
        "title": title,
        "uploader": str(uploader).strip() or "YouTube",
        "entries": tracks,
        "count": len(tracks),
        "unique": len(video_ids),
    }


def resolve_audio_url(url):
    """Повертає прямий URL аудіопотоку для mpv."""
    process = _run_ytdlp(
        [
            "--no-playlist",
            "-f",
            "bestaudio[ext=m4a]/bestaudio/best",
            "-g",
            url,
        ],
        timeout=120,
    )
    for line in (process.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("http://") or line.startswith("https://"):
            return line
    error = (process.stderr or "").strip().splitlines()
    message = error[-1] if error else "не вдалося отримати потік"
    raise RuntimeError(message)


def thumb_path_for(cache_dir, video_id):
    safe = "".join(ch for ch in (video_id or "video") if ch.isalnum() or ch in "-_")
    return os.path.join(cache_dir, "%s.jpg" % (safe or "video"))


def download_thumbnail(url, destination, timeout=20):
    """Завантажує мініатюру у файл (атомарно). Повертає шлях."""
    if not url:
        raise RuntimeError("немає посилання на мініатюру")
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    temporary = destination + ".part"
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read()
    if not payload:
        raise RuntimeError("порожня мініатюра")
    with open(temporary, "wb") as handle:
        handle.write(payload)
    os.replace(temporary, destination)
    return destination


class PlaylistFetchTask(QThread):
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, url, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self):
        try:
            self.done.emit(fetch_playlist(self.url))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class StreamResolveTask(QThread):
    done = pyqtSignal(int, str)
    failed = pyqtSignal(int, str)

    def __init__(self, token, url, parent=None):
        super().__init__(parent)
        self.token = token
        self.url = url

    def run(self):
        try:
            self.done.emit(self.token, resolve_audio_url(self.url))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.token, str(exc))


class ThumbnailTask(QThread):
    done = pyqtSignal(str, str)
    failed = pyqtSignal(str, str)

    def __init__(self, video_id, url, destination, parent=None):
        super().__init__(parent)
        self.video_id = video_id
        self.url = url
        self.destination = destination

    def run(self):
        try:
            path = download_thumbnail(self.url, self.destination)
            self.done.emit(self.video_id, path)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.video_id, str(exc))
