"""RadioSync LAN remote. Audio stays on the Raspberry Pi."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

LOG = logging.getLogger("radiosync")
NAMES = ("Onda Cero", "Cadena SER")
SOURCES = [
    [os.environ["ONDA_URL"]] if os.getenv("ONDA_URL") else [
        "https://atres-live.ondacero.es/live/ondacero/bitrate_1.m3u8",
        "https://livefastly-webs.ondacero.es/ondacero/audio/master.m3u8",
    ],
    [os.getenv("SER_URL", "https://playerservices.streamtheworld.com/api/livestream-redirect/CADENASER.mp3")],
]
# Mono 24 kHz, signed 16-bit. One block per tenth of a second.
SIZE = 4800
LOCK = threading.Lock()
buffers = [deque(maxlen=3030) for _ in SOURCES]
state = dict(station=0, delay=0, playing=False, volume=75, status="En reposo", mode="idle")


def seconds(tenths):
    return f"{tenths / 10:.1f} s".replace(".", ",")


def log_control(before, data, client):
    changes = []
    if data["playing"] != before["playing"]:
        changes.append("Reproducir" if data["playing"] else "Pausa")
    if data["station"] != before["station"]:
        changes.append("Cambio de emisora")
    if data["delay"] != before["delay"]:
        changes.append(f'Retardo {seconds(before["delay"])} → {seconds(data["delay"])}')
    if data["volume"] != before["volume"]:
        changes.append(f'Volumen {data["volume"]}%')
    if changes:
        LOG.info("Mando %s · %s · %s", client, NAMES[data["station"]], " · ".join(changes))


def validate(data):
    limits = dict(station=1, delay=3000, volume=100)
    if set(data) != set(limits) | {"playing"} or type(data["playing"]) is not bool:
        raise ValueError
    for key, limit in limits.items():
        if type(data[key]) is not int or not 0 <= data[key] <= limit:
            raise ValueError
    return data


def decoder(url, check=False):
    return ["ffmpeg", "-nostdin", "-loglevel", "error", "-rw_timeout", "12000000",
            "-re", "-i", url, "-vn", "-ac", "1", "-ar", "24000",
            *(["-t", "5"] if check else []), "-f", "s16le", "pipe:1"]


def check_sources():
    failed = False
    for name, urls in zip(NAMES, SOURCES):
        for number, url in enumerate(urls, 1):
            print(f"{name} · fuente {number}", flush=True)
            try:
                result = subprocess.run(decoder(url, True), capture_output=True, timeout=30)
            except subprocess.TimeoutExpired:
                print("Tiempo agotado")
                continue
            if result.returncode == 0 and len(result.stdout) >= 49 * SIZE:
                print(f"OK · {len(result.stdout)/(10*SIZE):.2f} s de audio")
                break
            print("Error HTTP 503" if b"503" in result.stderr else "Sin audio suficiente")
        else:
            failed = True
    return int(failed)


def retry(failures, count):
    # Try all mirrors before backing off. Keep the two stations independent.
    if failures % count:
        return 1
    return min(120, 5 * 2 ** min(5, failures // count - 1))


# All transitions and decoder registration share LOCK. A generation prevents
# a late read from an old match entering the next match's buffer.
MATCH = threading.Condition(LOCK)
PAUSE_SECONDS = 900
deadline = None
generation = 0
decoders = {}


def finish(reason):
    global deadline, generation
    deadline = None
    generation += 1
    state.update(playing=False, mode="idle", status="En reposo")
    for proc in decoders.values():
        proc.kill()
    for buf in buffers:
        buf.clear()
    MATCH.notify_all()
    LOG.info("Reposo · %s · Búferes vacíos", reason)


def control(data):
    global deadline
    if data == {"action": "finish"}:
        finish("Fin de partido")
        return
    if data["playing"] and not state["playing"]:
        deadline = None
        state.update(mode="match", status="Iniciando")
        MATCH.notify_all()
        LOG.info("Partido · Recepción de ambas emisoras")
    elif not data["playing"] and state["playing"]:
        deadline = time.monotonic() + PAUSE_SECONDS
        state.update(mode="paused", status="En pausa")
        LOG.info("Pausa · Reposo automático en 15 minutos")
    state.update(data)


def expire():
    if deadline is not None and time.monotonic() >= deadline:
        finish("15 minutos en pausa")


class RadioServer(ThreadingHTTPServer):
    def service_actions(self):
        # Runs even with no browser connected.
        with LOCK:
            expire()


def receive(index):
    buf = buffers[index]
    urls = SOURCES[index]
    failures = source = 0
    session = None
    while True:
        with MATCH:
            MATCH.wait_for(lambda: state["mode"] != "idle")
            if session != generation:
                failures = source = 0
                session = generation
            cmd = decoder(urls[source])
        blocks = 0
        try:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
                try:
                    with LOCK:
                        if session != generation:
                            continue
                        decoders[index] = proc
                    while True:
                        block = proc.stdout.read(SIZE)
                        if len(block) != SIZE:
                            break
                        with LOCK:
                            if session != generation:
                                break
                            blocks += 1
                            buf.append((time.monotonic(), block))
                        if blocks == 1:
                            LOG.info("%s · Fuente %d · Recibiendo audio", NAMES[index], source + 1)
                finally:
                    proc.kill()
                    with LOCK:
                        decoders.pop(index, None)
                        buf.clear()
        except OSError as exc:
            LOG.error("%s · Error FFmpeg · %s", NAMES[index], exc)
        with MATCH:
            if generation != session:
                continue
            previous = source
            if blocks >= 100:
                failures = 0
            else:
                source = (source + 1) % len(urls)
            failures += 1
            wait = retry(failures, len(urls))
            LOG.warning("%s · Fuente %d · %s · Reintento en %d s con fuente %d",
                        NAMES[index], previous + 1, "Señal perdida" if blocks else "Sin audio",
                        wait, source + 1)
            MATCH.wait_for(lambda: generation != session, timeout=wait)


def pick(buf, delay, now):
    if not buf or now - buf[-1][0] > 3:
        return None, "Sin señal"
    if len(buf) <= delay + 3:
        return None, "Cargando retardo"
    return buf[-delay-4][1], "En reproducción"


def playing():
    with LOCK:
        return state["playing"]


def output():
    from array import array
    from echo_sink import connect_sink, find_sink
    address = os.getenv("BT_MAC")
    while True:
        with LOCK:
            run = state["playing"]
        if not run:
            time.sleep(.1)
            continue
        cmd = ["aplay", "-q", "-D", os.getenv("AUDIO_DEVICE", "default"),
               "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", "24000", "-B", "200000"]
        try:
            env = os.environ.copy()
            if address:
                with LOCK:
                    if not state["playing"]:
                        continue
                    state["status"] = "Conectando BT"
                sink = connect_sink(address, playing)
                if not playing():
                    continue
                if not sink:
                    raise OSError("Altavoz Bluetooth no disponible")
                env.update(PULSE_SINK=sink)
                LOG.info("Salida Bluetooth · %s", sink)
                check_at = time.monotonic() + 5
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, bufsize=0, env=env) as proc:
                last = None
                reported = None
                while True:
                    with LOCK:
                        if not state["playing"]:
                            break
                        buf = buffers[state["station"]]
                        delay = state["delay"]
                        block, state["status"] = pick(buf, delay, time.monotonic())
                        volume = state["volume"]
                        event = (state["station"], state["status"])
                        available = max(0, min(3000, len(buf) - 4))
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
                    if address and time.monotonic() >= check_at:
                        if find_sink(address) != sink:
                            proc.terminate()
                            raise OSError("Salida Bluetooth desconectada")
                        check_at = time.monotonic() + 5
                    if block is None:
                        raw = bytes(SIZE)
                    else:
                        samples = array("h", block)
                        raw = array("h", (int(v * volume / 100) for v in samples)).tobytes()
                    while raw:
                        raw = raw[proc.stdin.write(raw):]
                    if reported != event:
                        LOG.info("%s · %s · Retardo %s · Búfer %s",
                                 NAMES[event[0]], event[1], seconds(delay), seconds(available))
                        reported = event
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            LOG.error("Error de salida de audio · %s", exc)
            with LOCK:
                if not state["playing"]:
                    continue
                if not address:
                    finish("Revisar salida ALSA")
                    state["status"] = "Revisar salida ALSA"
                    continue
                state["status"] = "Reintento BT"
            LOG.warning("Se reintentará en 15 s si sigue activa la reproducción")
            for _ in range(150):
                if not playing():
                    break
                time.sleep(.1)


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        if isinstance(code, int) and code >= 400:
            LOG.warning("HTTP %s · %s · %s", code, self.command, self.client_address[0])
        else:
            LOG.debug("HTTP %s · %s · %s", code, self.command, self.client_address[0])

    def log_error(self, fmt, *args):
        # send_error also calls log_request. Avoid duplicate logs and raw request data.
        if not fmt.startswith("code "):
            LOG.warning("Error HTTP · %s", self.client_address[0])

    def reply(self, body, mime="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif self.path == "/":
            LOG.info("Panel abierto · %s", self.client_address[0])
            self.reply(Path(__file__).with_name("index.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/state":
            with LOCK:
                remaining = max(0, math.ceil(deadline - time.monotonic())) if deadline else 0
                data = dict(state, remaining=remaining, available=[max(0, min(3000, len(b)-4)) for b in buffers])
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
            data = json.loads(self.rfile.read(length))
            if data != {"action": "finish"}:
                validate(data)
        except (ValueError, TypeError, KeyError):
            return self.send_error(400)
        with LOCK:
            if "action" not in data:
                log_control(state, data, self.client_address[0])
            control(data)
        self.do_GET()


if __name__ == "__main__":
    import shutil
    if sys.argv[1:] == ["--check"]:
        sys.exit(check_sources())
    if not all(shutil.which(x) for x in ("ffmpeg", "aplay")):
        raise SystemExit("Instala ffmpeg y alsa-utils")
    server = RadioServer((os.getenv("BIND", "127.0.0.1"), 8787), Handler)
    logging.basicConfig(level=logging.DEBUG if os.getenv("RADIOSYNC_DEBUG") == "1" else logging.INFO,
                        format="%(asctime)s · %(levelname)s · %(message)s", datefmt="%H:%M:%S")
    LOG.info("RadioSync · http://%s:%d · Salida configurada %s",
             *server.server_address, "Bluetooth automático" if os.getenv("BT_MAC") else os.getenv("PULSE_SINK") or os.getenv("AUDIO_DEVICE", "default"))
    for i in range(len(SOURCES)):
        threading.Thread(target=receive, args=(i,), daemon=True).start()
    threading.Thread(target=output, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info("RadioSync detenido")
    finally:
        with LOCK:
            finish("Servicio detenido")
        server.server_close()
