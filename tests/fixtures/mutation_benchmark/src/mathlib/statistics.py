"""Statistical functions for mathlib.

This module contains statistical functions with intentionally
seeded defects for mutation testing validation.

Seeded defects (fixed in this version - mutation testing should detect mutants that reintroduce these):
- MUT-003: Incorrect median for even-length lists
"""

from typing import List, Union

Number = Union[int, float]


def mean(data: List[Number]) -> float:
    """Calculate arithmetic mean."""
    if not data:
        raise ValueError("Cannot calculate mean of empty list")
    return sum(data) / len(data)


def median(data: List[Number]) -> float:
    """Calculate median.
    
    MUT-003: Incorrect median for even-length lists (mutation target).
    Should average the two middle values for even-length lists.
    """
    if not data:
        raise ValueError("Cannot calculate median of empty list")
    
    sorted_data = sorted(data)
    n = len(sorted_data)
    mid = n // 2
    
    if n % 2 == 0:
        # Correct: average the two middle values
        return (sorted_data[mid - 1] + sorted_data[mid]) / 2
    else:
        return sorted_data[mid]


def variance(data: List[Number]) -> float:
    """Calculate population variance."""
    if len(data) < 2:
        raise ValueError("Variance requires at least 2 data points")
    m = mean(data)
    return sum((x - m) ** 2 for x in data) / len(data)


def stddev(data: List[Number]) -> float:
    """Calculate population standard deviation."""
    return variance(data) ** 0.5