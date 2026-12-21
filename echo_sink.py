"""Find an already paired speaker. Never change the system default sink."""
import re
import subprocess
import logging
import time

LOG = logging.getLogger("radiosync")


def find_sink(address):
    prefix = "bluez_output." + address.replace(":", "_").upper() + "."
    result = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True,
                            timeout=4, text=True, check=True)
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) > 1 and fields[1].lower().startswith(prefix.lower()):
            return fields[1]
    return None


def connect_sink(address, active):
    if not re.fullmatch(r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}", address):
        raise ValueError("Dirección BT_MAC incorrecta")
    sink = find_sink(address)
    if sink or not active():
        return sink
    LOG.info("Conectando el altavoz Bluetooth")
    subprocess.run(["bluetoothctl", "connect", address], timeout=15,
                   stdin=subprocess.DEVNULL, capture_output=True)
    for _ in range(10):
        if not active():
            return None
        sink = find_sink(address)
        if sink:
            return sink
        time.sleep(.5)
    return None
