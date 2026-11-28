"""Calculator module - BUGGY starting point for the REWIND2 demo task."""


def add(a, b):
    return a + b  # fixed: addition instead of subtraction


def multiply(a, b):
    return a * b  # fixed: multiplication instead of addition


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value  # fixed: bounds are now respected
