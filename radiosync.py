"""RadioSync LAN remote. Audio stays on the Raspberry Pi."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading
import time

SOURCES = [
    os.getenv("ONDA_URL", "https://livefastly-webs.ondacero.es/ondacero/audio/master.m3u8"),
    os.getenv("SER_URL", "https://playerservices.streamtheworld.com/api/livestream-redirect/CADENASER.mp3"),
]
# Mono 24 kHz, signed 16-bit. One block per tenth of a second.
SIZE = 4800
LOCK = threading.Lock()
buffers = [deque(maxlen=3030) for _ in SOURCES]
state = dict(station=0, delay=0, playing=False, volume=75, status="En pausa")


def validate(data):
    limits = dict(station=1, delay=3000, volume=100)
    if set(data) != set(limits) | {"playing"} or type(data["playing"]) is not bool:
        raise ValueError
    for key, limit in limits.items():
        if type(data[key]) is not int or not 0 <= data[key] <= limit:
            raise ValueError
    return data


def receive(index):
    buf = buffers[index]
    while True:
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-rw_timeout", "12000000",
               "-re", "-i", SOURCES[index], "-vn", "-ac", "1", "-ar", "24000",
               "-f", "s16le", "pipe:1"]
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            try:
                while True:
                    block = proc.stdout.read(SIZE)
                    if len(block) != SIZE:
                        break
                    with LOCK:
                        buf.append((time.monotonic(), block))
            finally:
                proc.kill()
                with LOCK:
                    buf.clear()
        time.sleep(3)


def pick(buf, delay, now):
    if not buf or now - buf[-1][0] > 3:
        return None, "Sin señal"
    if len(buf) <= delay + 3:
        return None, "Cargando retardo"
    return buf[-delay-4][1], "En reproducción"


def output():
    from array import array
    while True:
        with LOCK:
            run = state["playing"]
        if not run:
            time.sleep(.1)
            continue
        cmd = ["aplay", "-q", "-D", os.getenv("AUDIO_DEVICE", "default"),
               "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", "24000", "-B", "200000"]
        try:
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, bufsize=0) as proc:
                last = None
                while True:
                    with LOCK:
                        if not state["playing"]:
                            break
                        buf = buffers[state["station"]]
                        delay = state["delay"]
                        block, state["status"] = pick(buf, delay, time.monotonic())
                        volume = state["volume"]
                        # Follow consecutive blocks despite minor input jitter.
                        if block is not None and last is not None:
                            stamp, previous_delay, previous_station = last
                            if previous_delay == delay and previous_station == state["station"]:
                                for offset in range(6, -1, -1):
                                    if len(buf) > delay + offset and buf[-delay-offset-1][0] > stamp:
                                        block = buf[-delay-offset-1][1]
                                        break
                        last = None
                        if block is not None:
                            for offset in range(7):
                                if len(buf) > delay + offset and buf[-delay-offset-1][1] is block:
                                    last = (buf[-delay-offset-1][0], delay, state["station"])
                                    break
                    if block is None:
                        raw = bytes(SIZE)
                    else:
                        samples = array("h", block)
                        raw = array("h", (int(v * volume / 100) for v in samples)).tobytes()
                    while raw:
                        raw = raw[proc.stdin.write(raw):]
        except OSError:
            with LOCK:
                state.update(playing=False, status="Revisar salida ALSA")


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.reply(Path(__file__).with_name("index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/state":
            with LOCK:
                data = dict(state, available=[max(0, min(3000, len(b)-4)) for b in buffers])
            self.reply(json.dumps(data).encode())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/state" or self.headers.get("Origin") != "http://" + self.headers.get("Host", ""):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 512 or self.headers.get_content_type() != "application/json":
                raise ValueError
            data = validate(json.loads(self.rfile.read(length)))
        except (ValueError, TypeError, KeyError):
            return self.send_error(400)
        with LOCK:
            state.update(data)
            if not data["playing"]:
                state.update(status="En pausa")
        self.do_GET()


if __name__ == "__main__":
    import shutil
    if not all(shutil.which(x) for x in ("ffmpeg", "aplay")):
        raise SystemExit("Instala ffmpeg y alsa-utils")
    server = ThreadingHTTPServer((os.getenv("BIND", "127.0.0.1"), 8787), Handler)
    for i in range(len(SOURCES)):
        threading.Thread(target=receive, args=(i,), daemon=True).start()
    threading.Thread(target=output, daemon=True).start()
    server.serve_forever()
