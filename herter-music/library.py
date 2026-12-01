"""Сканування музичної бібліотеки, читання тегів та обкладинок."""

import base64
import os
from dataclasses import asdict, dataclass

import mutagen
from PyQt5.QtCore import QThread, pyqtSignal

AUDIO_EXTS = {
    ".mp3", ".flac", ".wav", ".wave", ".ogg", ".oga", ".opus", ".m4a", ".m4b",
    ".aac", ".wma", ".ape", ".alac", ".aiff", ".aif", ".wv", ".tta", ".dts",
    ".ac3", ".mka", ".mp2", ".mp1", ".spx", ".amr", ".au", ".snd", ".ra",
    ".mid", ".midi", ".kar", ".mod", ".xm", ".it", ".s3m",
}

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")


def is_audio(path):
    return os.path.splitext(path)[1].lower() in AUDIO_EXTS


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


@dataclass
class Track:
    path: str
    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    duration: float = 0.0
    format: str = ""
    bitrate: int = 0
    samplerate: int = 0
    channels: int = 0
    size: int = 0
    track_no: str = ""

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(data):
        allowed = {f for f in Track.__dataclass_fields__}
        return Track(**{k: v for k, v in (data or {}).items() if k in allowed})


def _safe_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _tag(tags, *keys):
    if not tags:
        return ""
    for key in keys:
        try:
            value = tags.get(key)
        except Exception:
            value = None
        if value:
            if isinstance(value, (list, tuple)):
                value = value[0] if value else ""
            text = str(value).strip()
            if text:
                return text
    return ""


def read_track(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    track = Track(path=path, size=_safe_size(path), format=ext.upper())
    file_obj = None
    try:
        file_obj = mutagen.File(path, easy=True)
    except Exception:
        file_obj = None

    if file_obj is not None:
        info = getattr(file_obj, "info", None)
        if info is not None:
            try:
                track.duration = float(getattr(info, "length", 0) or 0)
            except (TypeError, ValueError):
                track.duration = 0.0
            try:
                track.bitrate = int(round((getattr(info, "bitrate", 0) or 0) / 1000.0))
            except (TypeError, ValueError):
                track.bitrate = 0
            try:
                track.samplerate = int(getattr(info, "sample_rate", 0) or 0)
            except (TypeError, ValueError):
                track.samplerate = 0
            try:
                track.channels = int(getattr(info, "channels", 0) or 0)
            except (TypeError, ValueError):
                track.channels = 0

        tags = getattr(file_obj, "tags", None) or {}
        track.title = _tag(tags, "title")
        track.artist = _tag(tags, "artist", "albumartist")
        track.album = _tag(tags, "album")
        date = _tag(tags, "date", "year", "originaldate")
        track.year = date[:4] if date[:4].isdigit() else date
        track.genre = _tag(tags, "genre")
        track.track_no = _tag(tags, "tracknumber").split("/")[0]

    if not track.title:
        name = os.path.splitext(os.path.basename(path))[0]
        track.title = name.strip() or os.path.basename(path)
    if not track.artist:
        track.artist = "Невідомий виконавець"
    return track


def collect_files(folder):
    found = []
    if not folder or not os.path.isdir(folder):
        return found
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            if is_audio(name):
                found.append(os.path.join(root, name))
    return found


def _windows_drives():
    """Знаходить локальні та знімні диски на Windows (окрім системного)."""
    roots = []
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        bitmask = kernel32.GetLogicalDrives()
        system = os.environ.get("SystemDrive", "C:").upper()
        for index in range(26):
            if not bitmask & (1 << index):
                continue
            letter = chr(ord("A") + index)
            path = letter + ":\\"
            if letter == system:
                continue
            drive_type = kernel32.GetDriveTypeW(path)
            if drive_type in (2, 3):
                label = "Флешка" if drive_type == 2 else "Диск"
                roots.append(("%s (%s:)" % (label, letter), path))
    except Exception:
        pass
    return roots


def removable_roots():
    """Повертає список (назва, шлях) змонтованих флешок і зовнішніх дисків."""
    if os.name == "nt":
        return _windows_drives()
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    bases = []
    if user:
        bases.append((os.path.join("/media", user), False))
        bases.append((os.path.join("/run/media", user), False))
    bases.append(("/media", True))
    bases.append(("/run/media", True))
    bases.append(("/mnt", True))

    home = os.path.realpath(os.path.expanduser("~"))
    seen = set()
    roots = []
    for base, only_mounts in bases:
        if not os.path.isdir(base):
            continue
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        for name in names:
            path = os.path.join(base, name)
            if not os.path.isdir(path):
                continue
            if only_mounts:
                try:
                    if not os.path.ismount(path):
                        continue
                except OSError:
                    continue
            real = os.path.realpath(path)
            if real == home or real in seen:
                continue
            seen.add(real)
            roots.append((os.path.basename(path) or path, path))
    return roots


def files_from_paths(paths):
    found = []
    for path in paths:
        if os.path.isdir(path):
            found.extend(collect_files(path))
        elif os.path.isfile(path) and is_audio(path):
            found.append(path)
    seen = set()
    unique = []
    for path in found:
        real = os.path.realpath(path)
        if real not in seen:
            seen.add(real)
            unique.append(path)
    return unique


def _embedded_cover(path):
    try:
        file_obj = mutagen.File(path)
    except Exception:
        return None
    if file_obj is None:
        return None

    pictures = getattr(file_obj, "pictures", None)
    if pictures:
        try:
            return pictures[0].data
        except Exception:
            pass

    tags = getattr(file_obj, "tags", None)
    if tags is not None:
        try:
            apics = tags.getall("APIC")
            if apics:
                return apics[0].data
        except Exception:
            pass
        try:
            if "covr" in tags:
                return bytes(tags["covr"][0])
        except Exception:
            pass
        try:
            encoded = tags.get("metadata_block_picture")
            if encoded:
                if isinstance(encoded, (list, tuple)):
                    encoded = encoded[0]
                if isinstance(encoded, bytes):
                    encoded = encoded.decode("ascii", "ignore")
                raw = base64.b64decode(encoded)
                from mutagen.flac import Picture

                return Picture(raw).data
        except Exception:
            pass
    return None


def _folder_cover(path):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        return None
    for name in ("cover", "folder", "front", "album", "artwork", "albumart", "thumb"):
        for ext in IMAGE_EXTS:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate):
                try:
                    with open(candidate, "rb") as handle:
                        return handle.read()
                except OSError:
                    pass
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None
    for name in names:
        if name.lower().endswith(IMAGE_EXTS):
            try:
                with open(os.path.join(folder, name), "rb") as handle:
                    return handle.read()
            except OSError:
                continue
    return None


def load_cover_bytes(path):
    """Повертає байти обкладинки: вбудована в теги, або файл у папці."""
    data = _embedded_cover(path)
    if data:
        return data
    return _folder_cover(path)


class ScanTask(QThread):
    progress = pyqtSignal(int, int, str)
    done = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, folder=None, files=None, folders=None, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.files = list(files) if files is not None else None
        self.folders = list(folders) if folders is not None else None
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
                    result.append(read_track(path).to_dict())
                except Exception:
                    continue
                if index % 5 == 0 or index == total - 1:
                    self.progress.emit(index + 1, total, os.path.basename(path))
            if not self._stop:
                self.done.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
