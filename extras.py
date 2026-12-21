"""Local preferences, activity history and PipeWire inventory."""
from collections import deque
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time

CHANNELS = ["DAZN LaLiga", "M+ LaLiga", "Champions", "La 1", "Otro canal"]
PREFS = Path.home() / ".local" / "state" / "radiosync" / "profiles.json"
LOG = logging.getLogger("radiosync")
MAC = re.compile(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}")


class History(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.rows = deque(maxlen=100)

    def emit(self, record):
        line = re.sub(r"https?://\S+", "[URL]", record.getMessage())
        line = re.sub(r"(?:\d{1,3}\.){3}\d{1,3}", "local", line)
        line = re.sub(r"bluez_output\.\S+", "Bluetooth", line)
        self.rows.append([time.strftime("%H:%M:%S", time.localtime(record.created)),
                          record.levelname, line[:240]])

    def snapshot(self):
        with self.lock:
            return list(reversed(self.rows))


def save(data):
    PREFS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=PREFS.parent, delete=False) as f:
        try:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name, PREFS)
        finally:
            Path(f.name).unlink(missing_ok=True)


def load():
    try:
        data = json.loads(PREFS.read_text())
        if not isinstance(data, dict):
            raise ValueError
        return {k: v for k, v in data.items() if re.fullmatch("[0-4]-[01]", k)
                and type(v) is int and 0 <= v <= 3000}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        LOG.warning("No se pudieron leer los perfiles")
        return {}


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, timeout=4, check=True,
                          text=True, env=dict(os.environ, LC_ALL="C")).stdout


def discover(default):
    names = {default: "Altavoz configurado"} if default else {}
    try:
        lines = run("bluetoothctl", "devices", "Paired")
        if "Invalid" in lines or not lines.strip():
            lines = run("bluetoothctl", "paired-devices")
        for line in lines.splitlines():
            parts = line.split(maxsplit=2)
            if len(parts) != 3 or parts[0] != "Device" or not MAC.fullmatch(parts[1]):
                continue
            address = parts[1]
            if address == default or "0000110b-" in run("bluetoothctl", "info", address).lower():
                names[address] = parts[2][:60]
    except (OSError, subprocess.SubprocessError):
        LOG.warning("Inventario Bluetooth incompleto")
    return names


def outputs():
    try:
        listing = run("pactl", "list", "short", "sinks")
    except (OSError, subprocess.SubprocessError):
        return None
    status = {}
    for line in listing.splitlines():
        found = re.search(r"bluez_output\.([0-9A-Fa-f_]{17})\.", line)
        if found:
            status[found[1].replace("_", ":").upper()] = line.split()[-1]
    return status


class Devices:
    def __init__(self):
        self.default = os.getenv("BT_MAC", "").upper()
        self.names = {self.default: "Altavoz configurado"} if self.default else {}
        self.selected = self.default
        self.sinks = None
        self.refresh = threading.Event()
        self.seen = 0

    def monitor(self):
        while True:
            if self.refresh.is_set():
                self.refresh.clear()
                self.names = discover(self.default)
            if time.monotonic() - self.seen < 12:
                self.sinks = outputs()
            else:
                self.sinks = None
            self.refresh.wait(5)

    def snapshot(self):
        if not self.seen:
            self.refresh.set()
        self.seen = time.monotonic()
        sinks = self.sinks
        return dict(selected=self.selected, names=self.names, sinks=sinks)
