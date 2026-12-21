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
