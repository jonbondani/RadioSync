"""Single LAN MPEG-TS client. Input URL comes exclusively from local configuration."""
import logging
import os
import subprocess
import threading
import time

LOG = logging.getLogger("radiosync")
VIDEO = os.getenv("RADIOSYNC_VIDEO_URL", "")
busy = threading.Lock()


def command(video):
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "s16le", "-ar", "24000",
            "-ac", "1", "-probesize", "4096", "-analyzeduration", "0", "-i", "pipe:0"]
    if video:
        if not video.startswith(("https://", "http://")):
            raise ValueError("Se necesita una fuente HTTP o HTTPS")
        args += ["-rw_timeout", "12000000", "-protocol_whitelist", "http,https,tcp,tls,crypto", "-i", video]
        codec = ["-c:v", "copy"]
    else:
        args += ["-re", "-f", "lavfi", "-i", "smptebars=size=320x180:rate=10"]
        codec = ["-c:v", "libx264", "-threads", "1", "-preset", "ultrafast",
                 "-tune", "zerolatency", "-g", "10", "-pix_fmt", "yuv420p"]
    return args + ["-map", "1:v:0", "-map", "0:a:0", *codec, "-c:a", "aac",
                   "-ar", "48000", "-ac", "2", "-b:a", "96k", "-muxdelay", "0",
                   "-f", "mpegts", "pipe:1"]


def playlist(ip):
    name = "RadioSync" if VIDEO else "RadioSync - Prueba"
    return f"#EXTM3U\n#EXTINF:-1,{name}\nhttp://{ip}:8787/tv.ts\n".encode()


def stream(handler, frame, active):
    if not busy.acquire(False):
        return handler.send_error(409)
    done = threading.Event()
    proc = None
    try:
        proc = subprocess.Popen(command(VIDEO), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        def feed():
            next_tick = time.monotonic()
            try:
                while not done.is_set():
                    block = frame()
                    if block is None:
                        return
                    proc.stdin.write(block)
                    proc.stdin.flush()
                    next_tick = max(next_tick + .1, time.monotonic())
                    done.wait(max(0, next_tick - time.monotonic()))
            except OSError:
                pass
            finally:
                proc.kill()

        def watch():
            while not done.wait(.4):
                if not active():
                    proc.kill()
                    return

        threading.Thread(target=feed, daemon=True).start()
        threading.Thread(target=watch, daemon=True).start()
        handler.connection.settimeout(8)
        handler.send_response(200)
        handler.send_header("Content-Type", "video/mp2t")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Connection", "close")
        handler.end_headers()
        LOG.info("TV · Cliente conectado")
        while True:
            chunk = proc.stdout.read1(188 * 128)
            if not chunk:
                if active():
                    LOG.warning("TV · FFmpeg terminó. Comprueba la fuente y el códec")
                break
            handler.wfile.write(chunk)
    except (ValueError, OSError):
        LOG.warning("TV · Se cerró la conexión o falló la fuente")
    finally:
        done.set()
        if proc:
            proc.kill()
            proc.wait()
            proc.stdout.close()
            try:
                proc.stdin.close()
            except OSError:
                pass
        busy.release()
        LOG.info("TV · Sesión cerrada")


def check():
    """Offline check of the actual encoder and MPEG-TS muxer on the Pi."""
    import json
    cmd = command("")
    cmd[-1:-1] = ["-t", "2"]
    try:
        result = subprocess.run(cmd, input=bytes(24000 * 2 * 3), capture_output=True,
                                timeout=15, check=True)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                "stream=codec_name", "-of", "json", "pipe:0"],
                               input=result.stdout, capture_output=True, timeout=10, check=True)
        codecs = {s["codec_name"] for s in json.loads(probe.stdout)["streams"]}
        if {"h264", "aac"} <= codecs:
            print("OK · Canal de prueba MPEG-TS con vídeo H.264 y audio AAC")
            return 0
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print("Error de prueba TV:", exc)
    print("Revisa FFmpeg, ffprobe y los codificadores libx264 y AAC")
    return 1


if __name__ == "__main__":
    raise SystemExit(check())
