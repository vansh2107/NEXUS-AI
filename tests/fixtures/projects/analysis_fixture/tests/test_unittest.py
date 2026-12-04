"""Tests using unittest style."""

import unittest
from mypkg.calculator import add, multiply, divide


class TestCalculatorUnittest(unittest.TestCase):
    """Unittest-style test case."""

    def setUp(self):
        """Set up test fixtures."""
        self.a = 10
        self.b = 5

    def tearDown(self):
        """Tear down test fixtures."""
        pass

    def test_add(self):
        self.assertEqual(add(self.a, self.b), 15)

    def test_multiply(self):
        self.assertEqual(multiply(self.a, self.b), 50)

    def test_divide(self):
        self.assertAlmostEqual(divide(self.a, self.b), 2.0)

    def test_divide_by_zero(self):
        with self.assertRaises(ValueError):
            divide(self.a, 0)

    def test_add_negative(self):
        self.assertEqual(add(-5, 5), 0)

    def test_multiply_by_zero(self):
        self.assertEqual(multiply(self.a, 0), 0)


if __name__ == "__main__":
    unittest.main()