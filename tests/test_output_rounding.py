"""Serialized outputs are not rounded by default (small hazard and risk values stay non-zero)."""

from __future__ import annotations

import pytest

from pluvial_flood_risk.models.inputs import OutputParams
from pluvial_flood_risk.serialization import serialize_output_value

# Well-being hazard of one depth level for 5 % and 10 % flooded share of the 2 m ring
# (lognormal CDF, mu = 0, sigma = 0.25): both are meaningful, non-zero values.
SMALL_VALUES = [6.063e-11, 1.236e-04]


def test_default_is_no_rounding() -> None:
    assert OutputParams().decimal_precision is None


@pytest.mark.parametrize("value", SMALL_VALUES)
def test_small_values_kept_by_default(value: float) -> None:
    assert serialize_output_value(value, OutputParams().decimal_precision) == value


def test_rounding_still_available_on_request() -> None:
    assert OutputParams(decimal_precision=4).decimal_precision == 4
    assert serialize_output_value(1.23456, 2) == 1.23
    assert serialize_output_value(6.063e-11, 4) == 0.0
