import json
import logging
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, Mock
from tempfile import TemporaryDirectory
from io import BytesIO

import extras
import radiosync as rs
import television


class PanelTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        loc = patch.object(extras, "PREFS", Path(self.temp.name) / "p.json")
        loc.start()
        self.addCleanup(loc.stop)
        self.old = rs.state.copy(), rs.devices.selected
        rs.profiles.clear()
        rs.manual.clear()
        rs.state.update(playing=False, mode="idle", channel=0, station=0, delay=0, automatic=True)

    def tearDown(self):
        with rs.LOCK:
            rs.finish("test")
            rs.state.update(self.old[0])
            rs.devices.selected = self.old[1]
            rs.profiles.clear()

    def request(self, path, body=None, origin="http://localhost"):
        conn = Mock()
        conn.getsockname.return_value = ("127.0.0.1", 8787)
        payload = json.dumps(body).encode() if body else b""
        method = "POST" if body else "GET"
        head = (f"{method} {path} HTTP/1.0\r\nHost: localhost\r\nOrigin: {origin}\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n")
        conn.makefile.return_value = BytesIO(head.encode() + payload)
        rs.Handler(conn, ("192.0.2.1", 1234), None)
        return b"".join(x.args[0] for x in conn.sendall.call_args_list).split(b"\r\n\r\n", 1)

    def send(self, action, value):
        code, body = self.request("/state", dict(action=action, value=value))
        self.assertIn(b"200 OK", code)
        return json.loads(body)

    def test_persistence(self):
        self.send("delay", 125)
        self.send("save", 0)
        self.send("station", 1)
        self.send("delay", 43)
        self.send("save", 0)
        self.assertEqual(self.send("station", 0)["delay"], 125)
        self.assertEqual(self.send("channel", 1)["delay"], 0)
        rs.profiles.clear()
        self.assertEqual(extras.load(), {"0-0": 125, "0-1": 43})

    def test_legacy_import(self):
        self.send("import", {"1-1": 10})
        self.send("import", {"1-1": 20, "2-1": 50})
        self.assertEqual(extras.load(), {"1-1": 10, "2-1": 50})

    def test_denied(self):
        for action, value in [("device", "anything"), ("delay", 3001), ("volume", -1),
                              ("import", {"0-2": 1}), ("station", True)]:
            self.assertIn(b"400", self.request("/state", dict(action=action, value=value))[0])
        self.assertIn(b"403", self.request("/state", {"action": "finish"}, "http://other")[0])

    def test_static(self):
        for url in ("/", "/?demo", "/manifest.webmanifest", "/app.js", "/style.css",
                    "/sw.js", "/icon.png", "/activity", "/radio.m3u"):
            self.assertIn(b"200 OK", self.request(url)[0])
        self.assertIn(b"409", self.request("/tv.ts")[0])
        self.assertIn(b"404", self.request("/../radiosync.py")[0])

    def test_tv(self):
        self.send("device", "tv")
        self.send("play", 1)
        session = (rs.generation, rs.route)
        self.assertEqual(rs.tv_frame(session), bytes(rs.SIZE))
        self.send("play", 0)
        self.assertEqual(rs.tv_frame(session), bytes(rs.SIZE))
        self.send("device", rs.devices.default)
        self.assertIsNone(rs.tv_frame(session))
        self.assertIn("copy", television.command("https://example.org/live"))
        self.assertIn("libx264", television.command(""))
        self.assertNotIn(b"example.org", television.playlist("127.0.0.1"))

    def test_redaction(self):
        history = extras.History()
        history.emit(logging.makeLogRecord({"msg":"http://example.org/token 10.1.1.1 bluez_output.AA_BB"}))
        for word in ("token","10.1.1.1","AA_BB"):
            self.assertNotIn(word, str(history.snapshot()))

    def test_inventory(self):
        with patch("extras.run", side_effect=["Device AA:BB:CC:DD:EE:FF Echo\nDevice AA:AA:AA:AA:AA:AA Watch",
                                              "UUID: 0000110b-xxxx", "Other"]):
            self.assertEqual(extras.discover(""), {"AA:BB:CC:DD:EE:FF": "Echo"})
        with patch("extras.run", return_value="87 bluez_output.AA_BB_CC_DD_EE_FF.1 PipeWire RUNNING"):
            self.assertEqual(extras.outputs()["AA:BB:CC:DD:EE:FF"], "RUNNING")
