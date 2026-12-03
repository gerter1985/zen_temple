"""Аудіо-рушій Herter Music.

Керує плеєром mpv через його IPC-протокол (JSON по unix-сокету).
mpv обрано тому, що він відтворює практично будь-який аудіоформат.
"""

import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

IS_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


def _config_dir():
    if IS_WINDOWS:
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "Herter Music")
    return os.path.expanduser("~/.config/herter-music")


def _wait_named_pipe(path, timeout_ms):
    """Чекає, доки іменований канал Windows стане доступним для підключення."""
    if not IS_WINDOWS:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        func = kernel32.WaitNamedPipeW
        func.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
        func.restype = wintypes.BOOL
        return bool(func(path, int(timeout_ms)))
    except Exception:
        return False


def find_mpv():
    """Знаходить виконуваний файл mpv (системний або вбудований поруч з програмою)."""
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
    found = shutil.which("mpv")
    return found or "mpv"


class MpvEngine(QObject):
    positionChanged = pyqtSignal(float)
    durationChanged = pyqtSignal(float)
    pauseChanged = pyqtSignal(bool)
    volumeChanged = pyqtSignal(int)
    metadataChanged = pyqtSignal(dict)
    mediaInfoChanged = pyqtSignal(dict)
    fileLoaded = pyqtSignal()
    endFile = pyqtSignal(str)
    errorOccurred = pyqtSignal(str)
    idleChanged = pyqtSignal(bool)
    connected = pyqtSignal()

    def __init__(self, extra_args=None, parent=None):
        super().__init__(parent)
        self._extra_args = list(extra_args or [])
        self._proc = None
        self._sock = None
        self._wsock = None
        self._reader = None
        self._log_handle = None
        self._connect_thread = None
        self._writer = None
        self._send_queue = queue.Queue()
        self._running = False
        self._lock = threading.Lock()
        self._req_id = 0
        self._pending = {}
        self._props = {}
        self._eq_gains = [0.0] * 10
        self._normalize = False
        self._socket_path = os.path.join(
            tempfile.gettempdir(), "herter-music-%d.sock" % os.getpid()
        )
        if IS_WINDOWS:
            self._socket_path = r"\\.\pipe\herter-music-%d" % os.getpid()
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._poll_position)
        self.connected.connect(self._on_connected)

    # ------------------------------------------------------------------ life
    def start(self):
        self._remove_stale_socket()
        self._open_log()
        self._log("Запуск mpv: %s" % find_mpv())
        args = [
            find_mpv(),
            "--idle=yes",
            "--no-video",
            "--no-terminal",
            "--force-window=no",
            "--audio-display=no",
            "--gapless-audio=yes",
            "--keep-open=no",
            "--input-ipc-server=" + self._socket_path,
            "--volume-max=130",
            "--volume=80",
            "--msg-level=all=warn",
        ]
        if IS_WINDOWS:
            args.append("--ao=wasapi,winmm,sdl")
        args += self._extra_args
        try:
            self._proc = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=self._log_handle or subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
            )
        except FileNotFoundError:
            if IS_WINDOWS:
                message = "Не знайдено mpv.exe поруч із програмою."
            else:
                message = (
                    "Не знайдено програму mpv. Встанови її командою: "
                    "sudo apt install mpv"
                )
            self.errorOccurred.emit(message)
            return False

        self._log("mpv pid=%s, IPC: %s" % (self._proc.pid, self._socket_path))

        self._running = True
        target = self._connect_windows if IS_WINDOWS else self._connect_unix
        self._connect_thread = threading.Thread(target=target, daemon=True)
        self._connect_thread.start()
        return True

    def _connect_unix(self):
        deadline = time.time() + 8.0
        last_error = None
        while self._running and time.time() < deadline:
            proc = self._proc
            if proc is not None and proc.poll() is not None:
                self._running = False
                self._log("mpv завершився, код %s" % proc.returncode)
                self.errorOccurred.emit("mpv завершився одразу після запуску.")
                return
            if os.path.exists(self._socket_path):
                try:
                    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    sock.settimeout(1.0)
                    sock.connect(self._socket_path)
                    sock.settimeout(None)
                except OSError as exc:
                    last_error = exc
                    time.sleep(0.05)
                    continue
                self._sock = sock
                self._log("Підключено до IPC mpv.")
                self.connected.emit()
                return
            time.sleep(0.05)
        if self._running:
            self._running = False
            self._log("Не вдалося підключитися до mpv: %s" % last_error)
            self.errorOccurred.emit("Не вдалося під'єднатися до mpv.")

    def _open_log(self):
        try:
            os.makedirs(_config_dir(), exist_ok=True)
            self._log_handle = open(os.path.join(_config_dir(), "mpv.log"), "wb")
        except OSError:
            self._log_handle = None

    def _log(self, text):
        handle = self._log_handle
        if handle is None:
            return
        try:
            handle.write(
                (time.strftime("[%Y-%m-%d %H:%M:%S] ") + text + "\n").encode("utf-8")
            )
            handle.flush()
        except OSError:
            pass

    def _connect_windows(self):
        deadline = time.time() + 8.0
        last_error = None
        self._log("Очікую IPC-канал mpv...")
        while self._running and time.time() < deadline:
            proc = self._proc
            if proc is not None and proc.poll() is not None:
                self._running = False
                self._log("mpv завершився, код %s" % proc.returncode)
                self.errorOccurred.emit("mpv завершився одразу після запуску.")
                return
            if _wait_named_pipe(self._socket_path, 100):
                try:
                    sock = open(self._socket_path, "r+b", buffering=0)
                except OSError as exc:
                    last_error = exc
                    time.sleep(0.05)
                    continue
                self._sock = sock
                self._log("Підключено до IPC mpv.")
                self.connected.emit()
                return
            time.sleep(0.05)
        if self._running:
            self._running = False
            self._log("Не вдалося підключитися до mpv: %s" % last_error)
            self.errorOccurred.emit("Не вдалося під'єднатися до mpv.")

    def _on_connected(self):
        sock = self._sock
        if sock is None or not self._running:
            return
        self._start_writer()
        self._start_reader()
        self._poll.start()
        self._observe_props()

    def _start_reader(self):
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _start_writer(self):
        self._writer = threading.Thread(target=self._write_loop, daemon=True)
        self._writer.start()

    def _write_loop(self):
        while True:
            try:
                data = self._send_queue.get(timeout=0.5)
            except queue.Empty:
                if not self._running:
                    return
                continue
            if data is None:
                return
            sock = self._sock
            if sock is None:
                continue
            if not self._write_all(sock, data):
                self._log("Не вдалося записати команду в IPC mpv.")
                return

    def _observe_props(self):
        for name in (
            "pause",
            "volume",
            "duration",
            "metadata",
            "media-title",
            "audio-params",
            "file-format",
            "idle-active",
        ):
            self._observe(name)

    def shutdown(self):
        self._running = False
        self._poll.stop()
        try:
            self._send_queue.put_nowait(None)
        except queue.Full:
            pass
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
            except Exception:
                pass
            self._proc = None
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            except OSError:
                pass
            self._log_handle = None
        self._remove_stale_socket()

    # --------------------------------------------------------------- helpers
    def _remove_stale_socket(self):
        if IS_WINDOWS:
            return
        try:
            if os.path.exists(self._socket_path):
                os.unlink(self._socket_path)
        except OSError:
            pass

    def _send(self, payload):
        if not self._running:
            return
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        try:
            self._send_queue.put_nowait(data)
        except queue.Full:
            pass

    @staticmethod
    def _write_all(sock, data):
        view = memoryview(data)
        while view:
            try:
                if hasattr(sock, "send"):
                    written = sock.send(view)
                elif IS_WINDOWS:
                    import ctypes, msvcrt
                    h = msvcrt.get_osfhandle(sock.fileno())
                    wn = ctypes.c_ulong(0)
                    b = bytes(view)
                    if not ctypes.windll.kernel32.WriteFile(h, b, len(b), ctypes.byref(wn), None):
                        return False
                    written = wn.value
                else:
                    written = sock.write(view)
                    sock.flush()
            except OSError:
                return False
            if not written:
                return False
            view = view[written:]
        return True

    def _observe(self, name):
        self._req_id += 1
        self._send({"command": ["observe_property", self._req_id, name]})

    def _request(self, command, callback):
        if not self._running:
            return
        self._req_id += 1
        rid = self._req_id
        self._pending[rid] = callback
        self._send({"command": command, "request_id": rid})

    def _read_loop(self):
        if IS_WINDOWS:
            self._read_loop_raw()
        else:
            self._read_loop_buffered()
        self._running = False
        try:
            self._send_queue.put_nowait(None)
        except queue.Full:
            pass

    def _read_loop_buffered(self):
        reader = self._sock.makefile("rb")
        while self._running:
            try:
                line = reader.readline()
            except (OSError, ValueError):
                break
            if not line:
                break
            self._handle_line(line)

    def _read_loop_raw(self):
        import ctypes, msvcrt
        h = msvcrt.get_osfhandle(self._sock.fileno())
        avail = ctypes.c_ulong(0)
        read_n = ctypes.c_ulong(0)
        buf = b""
        while self._running:
            if not ctypes.windll.kernel32.PeekNamedPipe(h, None, 0, None, ctypes.byref(avail), None):
                break
            if avail.value == 0:
                time.sleep(0.02)
                continue
            chunk = ctypes.create_string_buffer(min(avail.value, 4096))
            if not ctypes.windll.kernel32.ReadFile(h, chunk, len(chunk), ctypes.byref(read_n), None) or read_n.value == 0:
                break
            buf += chunk.raw[:read_n.value]
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip():
                    self._handle_line(line)

    def _handle_line(self, line):
        try:
            message = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            return
        if "request_id" in message:
            callback = self._pending.pop(message.get("request_id"), None)
            if callback is not None:
                try:
                    callback(message.get("error", ""), message.get("data"))
                except Exception:
                    pass
        elif "event" in message:
            self._handle_event(message)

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
            elif name in ("audio-params", "file-format"):
                self._emit_media_info()
            elif name == "idle-active":
                self.idleChanged.emit(bool(data))
        elif event == "file-loaded":
            self.fileLoaded.emit()
        elif event == "end-file":
            self.endFile.emit(str(message.get("reason", "")))
        elif event == "shutdown":
            self._running = False

    def _emit_media_info(self):
        self.mediaInfoChanged.emit(
            {
                "file-format": self._props.get("file-format"),
                "audio-params": self._props.get("audio-params"),
            }
        )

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

    # -------------------------------------------------------------- commands
    def play(self, path):
        self._send({"command": ["loadfile", path, "replace"]})
        self._send({"command": ["set_property", "pause", False]})

    def set_pause(self, paused):
        self._send({"command": ["set_property", "pause", bool(paused)]})

    def toggle_pause(self):
        self.set_pause(not bool(self._props.get("pause", False)))

    def is_paused(self):
        return bool(self._props.get("pause", False))

    def seek(self, seconds):
        self._send({"command": ["seek", max(0.0, float(seconds)), "absolute+exact"]})

    def set_volume(self, value):
        value = max(0, min(130, int(value)))
        self._send({"command": ["set_property", "volume", value]})

    def set_speed(self, value):
        self._send({"command": ["set_property", "speed", float(value)]})

    def set_audio_device(self, device):
        if device:
            self._send({"command": ["set_property", "audio-device", device]})

    def set_normalize(self, enabled):
        self._normalize = bool(enabled)
        self._apply_audio_filters()

    def set_equalizer(self, gains):
        """Встановлює 10-смуговий еквалайзер. gains: список з 10 значень дБ (-12..12)."""
        bands = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
        clean = []
        for i, freq in enumerate(bands):
            g = 0.0
            if i < len(gains):
                try:
                    g = float(gains[i])
                except (TypeError, ValueError):
                    g = 0.0
            g = max(-12.0, min(12.0, g))
            clean.append(g)
        self._eq_gains = clean
        self._apply_audio_filters()

    def get_equalizer(self):
        return list(getattr(self, "_eq_gains", [0.0] * 10))

    def _apply_audio_filters(self):
        filters = []
        gains = getattr(self, "_eq_gains", [0.0] * 10)
        bands = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
        if any(abs(g) > 0.01 for g in gains):
            eq_parts = []
            for freq, g in zip(bands, gains):
                eq_parts.append(
                    "equalizer=f=%d:t=o:w=2:g=%.2f" % (freq, g)
                )
            filters.append("@eq:lavfi=[%s]" % ",".join(eq_parts))
        if getattr(self, "_normalize", False):
            filters.append("@norm:dynaudnorm")
        if filters:
            self._send({"command": ["af", "set", ",".join(filters)]})
        else:
            self._send({"command": ["af", "set", ""]})

    def stop(self):
        self._send({"command": ["stop"]})

    @staticmethod
    def list_audio_devices():
        """Повертає список (назва, опис) доступних аудіопристроїв mpv."""
        devices = [("auto", "Автоматично")]
        try:
            out = subprocess.run(
                [find_mpv(), "--audio-device=help"],
                capture_output=True,
                text=True,
                timeout=4,
            ).stdout
        except Exception:
            return devices
        seen = {"auto"}
        for line in out.splitlines():
            line = line.strip()
            if not line or line.startswith("List of detected") or line.startswith("--"):
                continue
            if line.startswith("'") or line.startswith('"'):
                parts = line.split("' " if line.startswith("'") else '" ')
                if len(parts) >= 2:
                    name = parts[0].strip("'\" ")
                    desc = parts[1].strip()
                    if not name or name in seen:
                        continue
                    seen.add(name)
                    devices.append((name, desc or name))
        return devices
