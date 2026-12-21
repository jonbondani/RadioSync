import unittest
from radiosync import pick, validate


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.b = [(i/10, i) for i in range(3030)]

    def test_limit(self):
        self.assertEqual(pick(self.b, 0, 303)[0] - pick(self.b, 3000, 303)[0], 3000)

    def test_fine(self):
        self.assertEqual(pick(self.b, 1, 303)[0], 3025)

    def test_warmup(self):
        self.assertIsNone(pick(self.b[:25], 25, 2.5)[0])

    def test_offline(self):
        self.assertIsNone(pick(self.b, 10, 308)[0])
        self.assertIsNone(pick([], 10, 1)[0])

    def test_invalid(self):
        data = dict(station=0, volume=10, delay=1, playing=True)
        self.assertEqual(validate(data), data)
        for field, value in [('delay', -1), ('delay', 3001), ('station', 2),
                             ('volume', 101), ('playing', 1), ('station', False)]:
            with self.assertRaises(ValueError):
                validate(dict(data, **{field:value}))

    def test_backoff(self):
        from radiosync import retry
        self.assertEqual([retry(i, 2) for i in range(1, 5)], [1, 5, 1, 10])
        self.assertEqual(retry(10000, 1), 120)

    def test_check_alternate(self):
        from unittest.mock import patch
        from subprocess import CompletedProcess
        import radiosync as rs
        ok = CompletedProcess([], 0, bytes(rs.SIZE * 50), b'')
        unavailable = CompletedProcess([], 1, b'', b'HTTP 503')
        with patch.object(rs, 'SOURCES', [['a', 'b'], ['c']]), patch(
                'subprocess.run', side_effect=[unavailable, ok, ok]) as run:
            self.assertEqual(rs.check_sources(), 0)
            self.assertEqual(run.call_count, 3)
            self.assertIn('b', run.call_args_list[1].args[0])

class LogTests(unittest.TestCase):
    def test_control(self):
        import radiosync as rs
        before = dict(station=0, delay=0, playing=False, volume=75)
        after = dict(station=1, delay=100, playing=True, volume=60)
        with self.assertLogs(rs.LOG, "INFO") as logs:
            rs.log_control(before, after, "192.0.2.1")
        self.assertIn("Cadena SER · Reproducir · Cambio de emisora · Retardo 0,0 s → 10,0 s · Volumen 60%", logs.output[0])
        with self.assertNoLogs(rs.LOG, "INFO"):
            rs.log_control(after, after, "192.0.2.1")

    def test_http(self):
        import radiosync as rs
        from io import BytesIO
        from unittest.mock import Mock
        def request(path):
            conn = Mock()
            conn.makefile.return_value = BytesIO(f"GET {path} HTTP/1.0\r\n\r\n".encode())
            rs.Handler(conn, ("192.0.2.1", 1234), None)
            return conn.sendall.call_args_list[0].args[0]
        with self.assertNoLogs(rs.LOG, "INFO"):
            self.assertIn(b"200 OK", request("/state"))
            self.assertIn(b"204 No Content", request("/favicon.ico"))
        with self.assertLogs(rs.LOG, "WARNING") as logs:
            request("/missing?secret=hidden")
        self.assertEqual(len(logs.output), 1)
        self.assertNotIn("hidden", logs.output[0])

class SpeakerTests(unittest.TestCase):
    def test_select_matching_sink_only(self):
        from unittest.mock import patch
        from echo_sink import connect_sink
        with patch("echo_sink.subprocess.run") as run:
            run.return_value.stdout = "1 alsa_output.fake\n2 bluez_output.AA_BB_CC_DD_EE_FF.3 PipeWire SUSPENDED"
            self.assertIsNone(connect_sink("AA:BB:CC:DD:EE:00", lambda: False))
            self.assertEqual(connect_sink("aa:bb:cc:dd:ee:ff", lambda: True),
                             "bluez_output.AA_BB_CC_DD_EE_FF.3")
            self.assertEqual(run.call_count, 2)

    def test_reconnect(self):
        from unittest.mock import patch
        from echo_sink import connect_sink
        with patch("echo_sink.find_sink", side_effect=[None, "speaker"]), patch("echo_sink.subprocess.run") as run:
            self.assertEqual(connect_sink("AA:BB:CC:DD:EE:FF", lambda: True), "speaker")
            self.assertEqual(run.call_args.args[0], ["bluetoothctl", "connect", "AA:BB:CC:DD:EE:FF"])


class MatchTests(unittest.TestCase):
    def setUp(self):
        import radiosync as rs
        self.rs = rs
        self.original = rs.state.copy()
        self.command = dict(station=0, delay=20, volume=75, playing=True)

    def tearDown(self):
        with self.rs.LOCK:
            self.rs.finish("test")
            self.rs.state.update(self.original)

    def test_idle_changes_do_not_start(self):
        with self.rs.LOCK:
            self.rs.control(dict(self.command, playing=False))
            self.assertEqual(self.rs.state['mode'], 'idle')
            self.assertIsNone(self.rs.deadline)

    def test_pause_resume_and_expire(self):
        from unittest.mock import patch
        rs = self.rs
        pause = dict(self.command, playing=False)
        with rs.LOCK, patch("radiosync.time.monotonic", return_value=20) as now:
            rs.control(self.command)
            rs.control(pause)
            self.assertEqual(rs.deadline, 920)
            now.return_value = 919
            rs.control(dict(pause, volume=30))
            rs.expire()
            self.assertEqual(rs.state['mode'], 'paused')
            self.assertEqual(rs.deadline, 920)
            rs.control(self.command)
            now.return_value = 930
            rs.expire()
            self.assertEqual(rs.state['mode'], 'match')
            rs.control(pause)
            now.return_value = 1830
            rs.expire()
            self.assertEqual(rs.state['mode'], 'idle')

    def test_finish_stops_both(self):
        from unittest.mock import Mock, patch
        rs = self.rs
        procs = {0: Mock(), 1: Mock()}
        with rs.LOCK, patch.dict(rs.decoders, procs):
            rs.control(self.command)
            for buf in rs.buffers:
                buf.append((1, b'block'))
            rs.control({"action": "finish"})
            for proc in procs.values():
                proc.kill.assert_called_once()
            self.assertFalse(any(rs.buffers))
            self.assertFalse(rs.state["playing"])
            self.assertEqual(rs.state["mode"], "idle")
