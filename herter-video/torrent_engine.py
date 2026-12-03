"""Підтримка торентів для Herter Video.

Використовує Node.js + WebTorrent як локальний стрімінг-сервер: торент
додається у клієнт, найбільший відеофайл роздається через HTTP з
підтримкою Range, а mpv відтворює цей локальний потік.
"""

import json
import os
import shutil
import subprocess
import sys
import threading

IS_WINDOWS = os.name == "nt"
_CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

ENGINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "torrent_engine")
SERVER_JS = os.path.join(ENGINE_DIR, "server.js")


def _binary_name():
    return "node.exe" if IS_WINDOWS else "node"


def find_node():
    name = _binary_name()
    env = os.environ.get("HERTER_NODE")
    if env and os.path.exists(env):
        return env
    candidates = [
        os.path.join(ENGINE_DIR, name),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", name),
        os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "tools", name),
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.insert(0, os.path.join(meipass, "tools", name))
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return shutil.which("node") or name


def webtorrent_installed():
    return os.path.isdir(os.path.join(ENGINE_DIR, "node_modules", "webtorrent"))


def install_webtorrent(progress=None):
    """Встановлює WebTorrent через npm у папку рушія. Повертає (ok, message)."""
    npm = shutil.which("npm")
    if not npm:
        return False, "Не знайдено npm. Встанови Node.js: https://nodejs.org"
    if not os.path.isfile(os.path.join(ENGINE_DIR, "package.json")):
        return False, "Відсутній package.json рушія торентів."
    try:
        process = subprocess.run(
            [npm, "install", "--omit=dev", "--no-audit", "--no-fund"],
            cwd=ENGINE_DIR,
            capture_output=True,
            text=True,
            timeout=600,
            creationflags=_CREATE_NO_WINDOW,
        )
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    if process.returncode != 0:
        message = (process.stderr or process.stdout or "").strip().splitlines()
        return False, message[-1] if message else "npm install завершився помилкою"
    return True, "Готово"


class TorrentSession:
    """Запускає node-сервер і зберігає інформацію про потік."""

    def __init__(self, source, download_dir):
        self.source = source
        self.download_dir = download_dir
        self.process = None
        self.url = None
        self.name = ""
        self._stderr = []
        self._reader = None

    def start(self, timeout=90):
        if not webtorrent_installed():
            raise RuntimeError(
                "Рушій торентів не встановлено. Відкрий «Налаштування → "
                "Торенти» і натисни «Встановити WebTorrent»."
            )
        node = find_node()
        if not os.path.exists(node) and shutil.which("node") is None:
            raise RuntimeError("Не знайдено Node.js. Встанови його з nodejs.org.")
        os.makedirs(self.download_dir, exist_ok=True)
        source = self.source
        if os.path.exists(source):
            source = os.path.abspath(source)
        self.process = subprocess.Popen(
            [node, SERVER_JS, source, os.path.abspath(self.download_dir)],
            cwd=ENGINE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            creationflags=_CREATE_NO_WINDOW,
        )
        result = {}
        event = threading.Event()

        def read_stdout():
            for line in self.process.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    payload = json.loads(line)
                except ValueError:
                    continue
                if payload.get("url"):
                    result.update(payload)
                    event.set()
                    break

        def read_stderr():
            for line in self.process.stderr:
                self._stderr.append(line.strip())

        threading.Thread(target=read_stdout, daemon=True).start()
        threading.Thread(target=read_stderr, daemon=True).start()

        if not event.wait(timeout):
            self.stop()
            message = self._stderr[-1] if self._stderr else "торент не відповів вчасно"
            if any("WE_TORRENT_MISSING" == line for line in self._stderr):
                message = "Не встановлено WebTorrent (npm install webtorrent)"
            raise RuntimeError(message)

        self.url = result.get("url")
        self.name = result.get("name") or ""
        return self.url

    def stop(self):
        if self.process is not None:
            try:
                self.process.terminate()
                self.process.wait(timeout=3)
            except Exception:  # noqa: BLE001
                try:
                    self.process.kill()
                except Exception:  # noqa: BLE001
                    pass
            self.process = None
        self.url = None
