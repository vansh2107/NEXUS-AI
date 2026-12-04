"""Tests for statistics module."""

import pytest
from mathlib.statistics import mean, median, variance, stddev


class TestStatistics:
    """Test statistical functions."""

    def test_mean_integers(self):
        assert mean([1, 2, 3, 4, 5]) == 3.0
        assert mean([10]) == 10.0
        assert mean([-2, -1, 0, 1, 2]) == 0.0

    def test_mean_floats(self):
        assert abs(mean([1.5, 2.5, 3.0]) - 2.333333) < 1e-5
        assert abs(mean([0.1, 0.2, 0.3]) - 0.2) < 1e-10

    def test_mean_empty(self):
        with pytest.raises(ValueError, match="empty"):
            mean([])

    def test_median_odd_length(self):
        assert median([1, 3, 5]) == 3
        assert median([5, 1, 3]) == 3
        assert median([10]) == 10

    def test_median_even_length(self):
        """Test median for even-length lists.
        
        This test should catch MUT-003 (incorrect median for even-length).
        median([1, 2, 3, 4]) should return (2+3)/2 = 2.5, not 2.
        """
        assert median([1, 2, 3, 4]) == 2.5
        assert median([1, 3]) == 2.0
        assert median([10, 20, 30, 40]) == 25.0

    def test_median_unsorted(self):
        assert median([4, 1, 3, 2]) == 2.5
        assert median([5, 2, 8]) == 5

    def test_median_empty(self):
        with pytest.raises(ValueError, match="empty"):
            median([])

    def test_variance(self):
        # Population variance of [1, 2, 3, 4, 5] = 2.0
        assert abs(variance([1, 2, 3, 4, 5]) - 2.0) < 1e-10
        # Variance of [2, 2, 2] = 0
        assert variance([2, 2, 2]) == 0.0

    def test_variance_insufficient_data(self):
        with pytest.raises(ValueError, match="at least 2"):
            variance([1])

    def test_stddev(self):
        # stddev of [1, 2, 3, 4, 5] = sqrt(2)
        import math
        assert abs(stddev([1, 2, 3, 4, 5]) - math.sqrt(2)) < 1e-10
        assert stddev([5, 5, 5]) == 0.0

    @pytest.mark.parametrize("data,expected_mean", [
        ([1, 2, 3], 2.0),
        ([10, 20, 30], 20.0),
        ([-5, 5], 0.0),
    ])
    def test_mean_parametrized(self, data, expected_mean):
        assert mean(data) == expected_mean