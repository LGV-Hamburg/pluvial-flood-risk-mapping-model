"""Tests for the optional Delaunay-neighbour smoothing (Step 5.5)."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from pluvial_flood_risk.algorithms.smoothing import smooth_risk_values
from pluvial_flood_risk.models.field_names import PLUVIAL_FLOOD_RISK_WELL_BEING
from pluvial_flood_risk.models.inputs import SmoothingParams


def _frame(points, values):
    ids = [str(i) for i in range(len(points))]
    gdf = gpd.GeoDataFrame(geometry=points, index=ids, crs="EPSG:25832")
    risk = pd.DataFrame({PLUVIAL_FLOOD_RISK_WELL_BEING: values}, index=ids)
    return risk, gdf


def test_defaults_match_process_description():
    params = SmoothingParams()
    assert params.iterations == 3
    assert params.max_distance_m == 150.0


def test_max_distance_cutoff_excludes_far_neighbours():
    risk, gdf = _frame(
        [Point(0, 0), Point(50, 0), Point(0, 50), Point(500, 500)],
        [1.0, 2.0, 3.0, 10.0],
    )
    near = smooth_risk_values(
        risk, gdf, SmoothingParams(enabled=True, iterations=1, max_distance_m=10)
    )
    assert near.equals(risk)

    far = smooth_risk_values(
        risk, gdf, SmoothingParams(enabled=True, iterations=1, max_distance_m=1000)
    )
    assert far.loc["3", PLUVIAL_FLOOD_RISK_WELL_BEING] != 10.0


def test_empty_and_null_geometries_are_left_unchanged():
    risk, gdf = _frame(
        [Point(0, 0), Point(), Point(0, 50), Point(50, 0), None],
        [1.0, 2.0, 3.0, 4.0, 5.0],
    )
    out = smooth_risk_values(risk, gdf, SmoothingParams(enabled=True))
    assert out.loc["1", PLUVIAL_FLOOD_RISK_WELL_BEING] == 2.0
    assert out.loc["4", PLUVIAL_FLOOD_RISK_WELL_BEING] == 5.0
    assert out.loc["0", PLUVIAL_FLOOD_RISK_WELL_BEING] != 1.0
