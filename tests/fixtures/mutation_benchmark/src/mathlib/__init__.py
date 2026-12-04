"""Mathlib package for mutation testing benchmark."""

__version__ = "0.1.0"

from .arithmetic import (
    add,
    subtract,
    multiply,
    divide,
    power,
    factorial,
    fibonacci,
    sum_range,
)
from .statistics import (
    mean,
    median,
    variance,
    stddev,
)
from .geometry import (
    circle_area,
    circle_circumference,
    rectangle_area,
    rectangle_perimeter,
    sphere_volume,
    sphere_surface_area,
    distance,
)

__all__ = [
    "add",
    "subtract",
    "multiply",
    "divide",
    "power",
    "factorial",
    "fibonacci",
    "sum_range",
    "mean",
    "median",
    "variance",
    "stddev",
    "circle_area",
    "circle_circumference",
    "rectangle_area",
    "rectangle_perimeter",
    "sphere_volume",
    "sphere_surface_area",
    "distance",
]