"""Tests for geometry module."""

import pytest
import math
from mathlib.geometry import (
    circle_area,
    circle_circumference,
    rectangle_area,
    rectangle_perimeter,
    sphere_volume,
    sphere_surface_area,
    distance,
)


class TestGeometry:
    """Test geometry functions."""

    def test_circle_area(self):
        assert abs(circle_area(1) - math.pi) < 1e-10
        assert abs(circle_area(2) - 4 * math.pi) < 1e-10
        assert circle_area(0) == 0

    def test_circle_area_negative(self):
        with pytest.raises(ValueError, match="negative"):
            circle_area(-1)

    def test_circle_circumference(self):
        assert abs(circle_circumference(1) - 2 * math.pi) < 1e-10
        assert circle_circumference(0) == 0

    def test_circle_circumference_negative(self):
        with pytest.raises(ValueError, match="negative"):
            circle_circumference(-1)

    def test_rectangle_area(self):
        assert rectangle_area(3, 4) == 12
        assert rectangle_area(5, 5) == 25
        assert rectangle_area(0, 10) == 0

    def test_rectangle_area_negative(self):
        with pytest.raises(ValueError, match="negative"):
            rectangle_area(-1, 5)
        with pytest.raises(ValueError, match="negative"):
            rectangle_area(5, -1)

    def test_rectangle_perimeter(self):
        assert rectangle_perimeter(3, 4) == 14
        assert rectangle_perimeter(5, 5) == 20
        assert rectangle_perimeter(0, 10) == 20

    def test_rectangle_perimeter_negative(self):
        with pytest.raises(ValueError, match="negative"):
            rectangle_perimeter(-1, 5)

    def test_sphere_volume(self):
        """Test sphere volume.
        
        This test should catch MUT-004 (wrong formula for sphere volume).
        Volume of sphere with radius 1 = 4/3 * pi * 1^3 = 4.18879...
        The buggy implementation returns pi * 1^3 = 3.14159...
        """
        # Radius 1: 4/3 * pi = 4.18879...
        expected = 4/3 * math.pi
        assert abs(sphere_volume(1) - expected) < 1e-5
        
        # Radius 2: 4/3 * pi * 8 = 33.510...
        expected = 4/3 * math.pi * 8
        assert abs(sphere_volume(2) - expected) < 1e-5
        
        assert sphere_volume(0) == 0

    def test_sphere_volume_negative(self):
        with pytest.raises(ValueError, match="negative"):
            sphere_volume(-1)

    def test_sphere_surface_area(self):
        assert abs(sphere_surface_area(1) - 4 * math.pi) < 1e-10
        assert abs(sphere_surface_area(2) - 16 * math.pi) < 1e-10
        assert sphere_surface_area(0) == 0

    def test_sphere_surface_area_negative(self):
        with pytest.raises(ValueError, match="negative"):
            sphere_surface_area(-1)

    def test_distance(self):
        """Test Euclidean distance.
        
        This test should catch MUT-005 (missing sqrt in distance).
        Distance between (0,0) and (3,4) should be 5, not 25.
        """
        assert distance(0, 0, 3, 4) == 5.0
        assert distance(1, 1, 4, 5) == 5.0
        assert distance(0, 0, 0, 0) == 0.0
        
        # 3-4-5 triangle
        assert abs(distance(0, 0, 3, 4) - 5.0) < 1e-10
        
        # Diagonal of unit square
        assert abs(distance(0, 0, 1, 1) - math.sqrt(2)) < 1e-10

    def test_distance_negative_coordinates(self):
        assert distance(-1, -1, 2, 3) == 5.0
        assert distance(-3, -4, 0, 0) == 5.0

    @pytest.mark.parametrize("x1,y1,x2,y2,expected", [
        (0, 0, 3, 4, 5.0),
        (1, 2, 4, 6, 5.0),
        (0, 0, 0, 0, 0.0),
        (-1, -1, 2, 3, 5.0),
    ])
    def test_distance_parametrized(self, x1, y1, x2, y2, expected):
        assert abs(distance(x1, y1, x2, y2) - expected) < 1e-10