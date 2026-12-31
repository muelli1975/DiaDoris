import unittest

from diadoris.windows_dpi import NormalPlacement


class PlacementTest(unittest.TestCase):
    work = (0, 0, 1920, 1040)
    initial = (212, 4, 1496, 1032)
    smaller = (212, 0, 1496, 1028)

    def setUp(self):
        self.observe = NormalPlacement().observe
        self.assertIsNone(self.observe(1, 96, self.work, self.initial))
        self.assertIsNone(self.observe(1, 120, (0, 0, 1920, 1030), self.initial))
        self.assertIsNone(self.observe(1, 144, (0, 0, 1920, 1020), self.smaller))

    def test_round_trip_once(self):
        self.assertIsNone(self.observe(1, 144, (0, 0, 1920, 1020), self.smaller))
        self.assertEqual(self.observe(1, 96, self.work, self.smaller), self.initial)
        self.assertIsNone(self.observe(1, 96, self.work, self.initial))

    def test_manual_resize_wins(self):
        self.assertIsNone(self.observe(1, 144, (0, 0, 1920, 1020), (5, 6, 1200, 900)))
        self.assertIsNone(self.observe(1, 96, self.work, self.smaller))

    def test_changed_taskbar(self):
        self.assertIsNone(self.observe(1, 96, (0, 0, 1920, 1000), self.smaller))

    def test_monitor_change(self):
        left = (-1920, 0, 0, 1040)
        self.assertIsNone(self.observe(2, 96, left, (-1800, 0, 1496, 1028)))
        self.assertIsNone(self.observe(1, 96, self.work, self.smaller))

    def test_no_adjustment_needed(self):
        self.assertIsNone(self.observe(1, 96, self.work, self.initial))
