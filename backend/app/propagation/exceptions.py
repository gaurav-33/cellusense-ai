"""Exceptions raised by the propagation engine."""


class PropagationError(Exception):
    """Base class for propagation engine errors."""


class InvalidInputError(PropagationError, ValueError):
    """An input is malformed (NaN, wrong type, unknown category, bad coordinates)."""


class OutOfRangeError(PropagationError, ValueError):
    """An input lies outside the validity range of the requested model."""
