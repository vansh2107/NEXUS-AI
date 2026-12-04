"""Geometry functions for mathlib.

This module contains geometry functions with intentionally
seeded defects for mutation testing validation.

Seeded defects (fixed in this version - mutation testing should detect mutants that reintroduce these):
- MUT-004: Wrong formula for sphere volume
- MUT-005: Missing sqrt in distance calculation
"""

from typing import Union
import math

Number = Union[int, float]


def circle_area(radius: Number) -> float:
    """Calculate area of a circle."""
    if radius < 0:
        raise ValueError("Radius cannot be negative")
    return math.pi * radius * radius


def circle_circumference(radius: Number) -> float:
    """Calculate circumference of a circle."""
    if radius < 0:
        raise ValueError("Radius cannot be negative")
    return 2 * math.pi * radius


def rectangle_area(width: Number, height: Number) -> float:
    """Calculate area of a rectangle."""
    if width < 0 or height < 0:
        raise ValueError("Width and height cannot be negative")
    return width * height


def rectangle_perimeter(width: Number, height: Number) -> float:
    """Calculate perimeter of a rectangle."""
    if width < 0 or height < 0:
        raise ValueError("Width and height cannot be negative")
    return 2 * (width + height)


def sphere_volume(radius: Number) -> float:
    """Calculate volume of a sphere.
    
    MUT-004: Wrong formula for sphere volume (mutation target).
    Should be: (4/3) * pi * r^3
    """
    if radius < 0:
        raise ValueError("Radius cannot be negative")
    # Correct: (4/3) * pi * r^3
    return (4/3) * math.pi * radius ** 3


def sphere_surface_area(radius: Number) -> float:
    """Calculate surface area of a sphere."""
    if radius < 0:
        raise ValueError("Radius cannot be negative")
    return 4 * math.pi * radius * radius


def distance(x1: Number, y1: Number, x2: Number, y2: Number) -> float:
    """Calculate Euclidean distance between two points.
    
    MUT-005: Missing sqrt in distance calculation (mutation target).
    Should be: sqrt((x2-x1)^2 + (y2-y1)^2)
    """
    dx = x2 - x1
    dy = y2 - y1
    # Correct: with math.sqrt
    return math.sqrt(dx * dx + dy * dy)