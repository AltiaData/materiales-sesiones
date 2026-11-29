"""Acceptance criteria; expected to fail BEFORE the coding exercise."""
import unittest
from hotel import occupancy_pct


class OccupancyChecks(unittest.TestCase):
    def test_weighted(self):
        self.assertAlmostEqual(occupancy_pct([(60, 80), (10, 20)]), 70.0)

    def test_empty(self):
        self.assertEqual(occupancy_pct([]), 0.0)

    def test_invalid(self):
        for hotels in ([(1, 0)], [(-1, 10)], [(11, 10)]):
            with self.subTest(hotels=hotels), self.assertRaises(ValueError):
                occupancy_pct(hotels)


if __name__ == '__main__':
    unittest.main()
