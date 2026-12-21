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
