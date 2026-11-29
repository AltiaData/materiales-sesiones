"""Acceptance criteria; expected to fail BEFORE the coding exercise."""
from decimal import Decimal
import unittest
from hotel import allocate_rooms


class AllocationChecks(unittest.TestCase):
    def test_block_beats_greedy(self):
        self.assertEqual(allocate_rooms(10), {
            'group': 6, 'direct': 4, 'ota': 0, 'net_usd': Decimal('1360.00')})

    def test_small_capacity(self):
        self.assertEqual(allocate_rooms(6), {
            'group': 0, 'direct': 6, 'ota': 0, 'net_usd': Decimal('840.00')})

    def test_empty(self):
        self.assertEqual(allocate_rooms(0), {
            'group': 0, 'direct': 0, 'ota': 0, 'net_usd': Decimal('0.00')})

    def test_ota_commission_and_saturation(self):
        self.assertEqual(allocate_rooms(30), {
            'group': 6, 'direct': 8, 'ota': 10, 'net_usd': Decimal('3064.00')})

    def test_invalid(self):
        for capacity in (-1, 2.5, True):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                allocate_rooms(capacity)


if __name__ == '__main__':
    unittest.main()
