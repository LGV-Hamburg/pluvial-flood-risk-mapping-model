"""FlatGeobuf outputs carry the CRS of their coordinates; GeoJSON outputs are unchanged."""

from __future__ import annotations

import io

import geopandas as gpd
import orjson
import pytest

from pluvial_flood_risk.processes._pfr_base import PfRiskResult, _crs_string

# A square building in Hamburg, in EPSG:25832 (metres).
SQUARE_25832 = [[[565000.0, 5934000.0], [565010.0, 5934000.0], [565010.0, 5934010.0],
                 [565000.0, 5934010.0], [565000.0, 5934000.0]]]
FC = {
    "type": "FeatureCollection",
    "features": [{
        "type": "Feature",
        "id": "b1",
        "properties": {"pluvial_flood_risk_well_being": 0.5},
        "geometry": {"type": "Polygon", "coordinates": SQUARE_25832},
    }],
}
SERIALIZERS = [
    ("risk_buildings", "risk_buildings_to_fgb"),
    ("voronoi_diagram", "voronoi_diagram_to_fgb"),
    ("healpix_aggregation", "healpix_aggregation_to_fgb"),
]


def _read_fgb(data: bytes) -> gpd.GeoDataFrame:
    return gpd.read_file(io.BytesIO(data))


@pytest.mark.parametrize(("crs", "expected"), [
    (None, "EPSG:4326"), ("EPSG:4326", "EPSG:4326"), ("EPSG:25832", "EPSG:25832"),
])
def test_crs_string(crs: str | None, expected: str) -> None:
    assert _crs_string(crs) == expected


def test_fc_to_fgb_uses_given_crs() -> None:
    gdf = _read_fgb(PfRiskResult._fc_to_fgb(FC, "EPSG:25832"))
    assert gdf.crs.to_epsg() == 25832
    assert gdf.total_bounds.tolist() == pytest.approx([565000.0, 5934000.0, 565010.0, 5934010.0])


@pytest.mark.parametrize(("field", "serializer"), SERIALIZERS)
def test_serializers_use_output_crs(field: str, serializer: str) -> None:
    result = PfRiskResult(**{field: FC}, output_crs={field: "EPSG:25832"})
    assert _read_fgb(getattr(result, serializer)()).crs.to_epsg() == 25832


@pytest.mark.parametrize(("field", "serializer"), SERIALIZERS)
def test_serializers_default_to_wgs84(field: str, serializer: str) -> None:
    result = PfRiskResult(**{field: FC})
    assert _read_fgb(getattr(result, serializer)()).crs.to_epsg() == 4326


def test_geojson_output_unchanged() -> None:
    result = PfRiskResult(risk_buildings=FC, output_crs={"risk_buildings": "EPSG:25832"})
    assert orjson.loads(result.risk_buildings_to_json()) == FC
