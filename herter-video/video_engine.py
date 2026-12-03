"""Відео-рушій Herter Video на базі mpv (IPC через JSON-сокет).

mpv вбудовується у віджет Qt через --wid, тому відео показується прямо
у вікні програми, а всі елементи керування працюють через IPC.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from catalog import find_ytdlp

IS_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


def find_mpv():
    name = "mpv.exe" if IS_WINDOWS else "mpv"
    env = os.environ.get("HERTER_MPV")
    if env and os.path.exists(env):
        return env
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "tools", name))
    base = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(base, "tools", name))
    candidates.append(
        os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "tools", name)
    )
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return shutil.which("mpv") or "mpv"


class VideoEngine(QObject):
    positionChanged = pyqtSignal(float)
    durationChanged = pyqtSignal(float)
    pauseChanged = pyqtSignal(bool)
    volumeChanged = pyqtSignal(int)
    metadataChanged = pyqtSignal(dict)
    videoParamsChanged = pyqtSignal(dict)
    trackListChanged = pyqtSignal(list)
    fileLoaded = pyqtSignal()
    endFile = pyqtSignal(str)
    errorOccurred = pyqtSignal(str)
    fullscreenChanged = pyqtSignal(bool)
    escapePressed = pyqtSignal()
    speedChanged = pyqtSignal(float)

    def __init__(self, window_id=None, parent=None):
        super().__init__(parent)
        self._window_id = window_id
        self._proc = None
        self._sock = None
        self._wsock = None
        self._reader = None
        self._running = False
        self._lock = threading.Lock()
        self._req_id = 0
        self._pending = {}
        self._props = {}
        self._sock_path = os.path.join(
            tempfile.gettempdir(), "herter-video-%d.sock" % os.getpid()
        )
        if IS_WINDOWS:
            self._sock_path = r"\\.\pipe\herter-video-%d" % os.getpid()
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._poll_position)

    def start(self):
        self._remove_stale_socket()
        args = [
            find_mpv(),
            "--idle=yes",
            "--no-terminal",
            "--keep-open=no",
            "--gapless-audio=yes",
            "--input-ipc-server=" + self._sock_path,
            "--volume-max=130",
            "--volume=80",
            "--osc=no",
            "--osd-level=1",
            "--msg-level=all=warn",
            *(["--vo=gpu,direct3d", "--hwdec=no"] if IS_WINDOWS else ["--hwdec=auto-safe"]), "--ytdl=yes", "--ytdl-format=bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        ]
        ytdlp_bin = find_ytdlp()
        if ytdlp_bin and os.path.exists(ytdlp_bin):
            args.append("--script-opts=ytdl_hook-ytdl_path=" + ytdlp_bin)
        if self._window_id:
            args.append("--wid=%d" % int(self._window_id))
        else:
            args.append("--force-window=yes")
        try:
            self._proc = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=None,
                stdin=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
            )
        except FileNotFoundError:
            self.errorOccurred.emit(
                "Не знайдено mpv. Встанови командою: sudo apt install mpv"
                if not IS_WINDOWS
                else "Не знайдено mpv.exe поруч із програмою."
            )
            return False

        deadline = time.time() + 8.0
        if IS_WINDOWS:
            sock = None
            while time.time() < deadline:
                try:
                    sock = open(self._sock_path, "r+b", buffering=0)
                    break
                except OSError:
                    if self._proc.poll() is not None:
                        self.errorOccurred.emit("mpv завершився одразу після запуску.")
                        return False
                    time.sleep(0.05)
            if sock is None:
                self.errorOccurred.emit("Не вдалося під'єднатися до mpv.")
                return False
        else:
            while time.time() < deadline:
                if os.path.exists(self._sock_path):
                    break
                if self._proc.poll() is not None:
                    self.errorOccurred.emit("mpv завершився одразу після запуску.")
                    return False
                time.sleep(0.05)
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(5.0)
                sock.connect(self._sock_path)
                sock.settimeout(None)
            except OSError as exc:
                self.errorOccurred.emit("Не вдалося під'єднатися до mpv: %s" % exc)
                return False

        self._sock = sock
        self._running = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

        for name in (
            "pause",
            "volume",
            "duration",
            "metadata",
            "media-title",
            "video-params",
            "track-list",
            "fullscreen",
            "speed",
        ):
            self._observe(name)
        self._send({"command": ["keybind", "ESC", "script-message herter-escape"]})
        self._poll.start()
        return True

    def shutdown(self):
        self._running = False
        self._poll.stop()
        self._send({"command": ["quit"]})
        time.sleep(0.05)
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:  # noqa: BLE001
                pass
            self._proc = None
        self._remove_stale_socket()

    def _remove_stale_socket(self):
        if IS_WINDOWS:
            return
        try:
            if os.path.exists(self._sock_path):
                os.unlink(self._sock_path)
        except OSError:
            pass

    def _send(self, payload):
        if self._sock is None or not self._running:
            return
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            try:
                if IS_WINDOWS:
                    import ctypes, msvcrt
                    h = msvcrt.get_osfhandle(self._sock.fileno())
                    wn = ctypes.c_ulong(0)
                    ctypes.windll.kernel32.WriteFile(h, data, len(data), ctypes.byref(wn), None)
                else:
                    self._sock.sendall(data)
            except OSError:
                pass

    def _observe(self, name):
        self._req_id += 1
        self._send({"command": ["observe_property", self._req_id, name]})

    def _request(self, command, callback):
        if self._sock is None or not self._running:
            return
        self._req_id += 1
        rid = self._req_id
        self._pending[rid] = callback
        self._send({"command": command, "request_id": rid})

    def _iter_lines(self):
        if IS_WINDOWS:
            import ctypes, msvcrt
            h = msvcrt.get_osfhandle(self._sock.fileno())
            avail = ctypes.c_ulong(0)
            rn = ctypes.c_ulong(0)
            buf = b""
            while self._running:
                if not ctypes.windll.kernel32.PeekNamedPipe(h, None, 0, None, ctypes.byref(avail), None):
                    break
                if avail.value == 0:
                    time.sleep(0.02)
                    continue
                chunk = ctypes.create_string_buffer(min(avail.value, 4096))
                if not ctypes.windll.kernel32.ReadFile(h, chunk, len(chunk), ctypes.byref(rn), None) or rn.value == 0:
                    break
                buf += chunk.raw[:rn.value]
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        yield line
        else:
            reader = self._sock.makefile("rb")
            while self._running:
                try:
                    line = reader.readline()
                except (OSError, ValueError):
                    break
                if not line:
                    break
                yield line

    def _read_loop(self):
        for line in self._iter_lines():
            try:
                message = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                continue
            if "request_id" in message:
                callback = self._pending.pop(message.get("request_id"), None)
                if callback is not None:
                    try:
                        callback(message.get("error", ""), message.get("data"))
                    except Exception:  # noqa: BLE001
                        pass
            elif "event" in message:
                self._handle_event(message)
        self._running = False

    def _handle_event(self, message):
        event = message.get("event")
        if event == "property-change":
            name = message.get("name")
            data = message.get("data")
            self._props[name] = data
            if name == "pause" and data is not None:
                self.pauseChanged.emit(bool(data))
            elif name == "volume" and data is not None:
                try:
                    self.volumeChanged.emit(int(round(float(data))))
                except (TypeError, ValueError):
                    pass
            elif name == "duration" and data is not None:
                try:
                    self.durationChanged.emit(float(data))
                except (TypeError, ValueError):
                    pass
            elif name == "metadata":
                self.metadataChanged.emit(data or {})
            elif name == "video-params":
                self.videoParamsChanged.emit(data or {})
            elif name == "track-list":
                self.trackListChanged.emit(data or [])
            elif name == "fullscreen":
                self.fullscreenChanged.emit(bool(data))
            elif name == "speed" and data is not None:
                try:
                    self.speedChanged.emit(float(data))
                except (TypeError, ValueError):
                    pass
        elif event == "file-loaded":
            self.fileLoaded.emit()
        elif event == "end-file":
            self.endFile.emit(str(message.get("reason", "")))
        elif event == "client-message" and message.get("args") == ["herter-escape"]:
            self.escapePressed.emit()
        elif event == "shutdown":
            self._running = False

    def _poll_position(self):
        if not self._running:
            return

        def callback(error, data):
            if error == "success" and data is not None:
                try:
                    self.positionChanged.emit(float(data))
                except (TypeError, ValueError):
                    pass

        self._request(["get_property", "time-pos"], callback)

    # ------------------------------------------------------------- commands
    def play(self, path, extra=None):
        self._send({"command": ["loadfile", path, "replace"]})
        if extra:
            tracks = [extra] if isinstance(extra, str) else list(extra)
            for track in tracks:
                if track:
                    self._send({"command": ["audio-add", track]})
        self._send({"command": ["set_property", "pause", False]})

    def set_pause(self, paused):
        self._send({"command": ["set_property", "pause", bool(paused)]})

    def toggle_pause(self):
        self.set_pause(not bool(self._props.get("pause", False)))

    def is_paused(self):
        return bool(self._props.get("pause", False))

    def seek(self, seconds):
        self._send({"command": ["seek", max(0.0, float(seconds)), "absolute"]})

    def seek_relative(self, delta):
        self._send({"command": ["seek", float(delta), "relative"]})

    def set_volume(self, value):
        value = max(0, min(130, int(value)))
        self._send({"command": ["set_property", "volume", value]})

    def set_speed(self, value):
        self._send({"command": ["set_property", "speed", float(value)]})

    def set_fullscreen(self, enabled):
        self._send({"command": ["set_property", "fullscreen", bool(enabled)]})

    def toggle_fullscreen(self):
        self.set_fullscreen(not bool(self._props.get("fullscreen", False)))

    def set_track(self, kind, track_id):
        prop = "aid" if kind == "audio" else "sid"
        self._send({"command": ["set_property", prop, track_id]})

    def add_subtitle(self, path):
        self._send({"command": ["sub-add", path]})

    def set_aspect(self, ratio):
        self._send({"command": ["set_property", "video-aspect", ratio]})

    def screenshot(self, path):
        self._send({"command": ["screenshot-to-file", path, "video"]})

    def stop(self):
        self._send({"command": ["stop"]})
