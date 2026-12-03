import unittest
from api.dashboard import delta

class DashboardTests(unittest.TestCase):
    def test_change_requires_comparable_nonzero_base(self):
        self.assertIsNone(delta(None,5))
        self.assertIsNone(delta(5,None))
        self.assertIsNone(delta(5,0))
        self.assertIsNone(delta(5,-2))
        self.assertEqual(delta(0,5),-100)
        self.assertAlmostEqual(delta(110,100),10)
