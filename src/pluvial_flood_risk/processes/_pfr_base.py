"""Shared input-resolution and validation mixin for PFR process variants.

Both :class:`~pluvial_flood_risk.processes.flood_risk_process.PluvialFloodRiskProcess`
(scatter-gather) and
:class:`~pluvial_flood_risk.processes.citywide_process.PluvialFloodRiskCitywide`
(data fan-out) resolve inputs and validate them in exactly the same way.
This module extracts that shared logic so neither process class duplicates it.
"""

from __future__ import annotations

import io
import json
import logging
from collections import Counter
from typing import ClassVar, cast
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import geopandas as gpd
import orjson
import pandas as pd
from fastprocesses import BaseProcessResult
from pyproj import CRS as ProjCRS
from referencing import Registry
from shapely.geometry import shape as shapely_shape

from ..algorithms.aggregations import aggregate_to_healpix, create_thiessen_polygons
from ..algorithms.classification import (
    ClassificationResult,
    run_classification_pipeline,
)
from ..algorithms.smoothing import smooth_risk_values
from ..io import fetch_references_cached
from ..models.field_names import (
    BUILDING_LIVING_AREA_M2,
    BUILDING_TYPE,
    CHILDREN_UNDER_10,
    COPING_CAPACITY_INDEX,
    ELDERLY_SINGLES_OVER_65,
    EXPOSURE_MOBILITY_ACCESSIBILITY,
    FLOORS_ABOVE_GROUND,
    HAZARD_MOBILITY_ACCESSIBILITY,
    HAZARD_WELL_BEING,
    LIVING_AREA_M2_STATISTICAL_UNIT,
    NO_HIGHSCHOOL_DIPLOMA,
    PLUVIAL_FLOOD_RISK_MOBILITY_ACCESSIBILITY,
    PLUVIAL_FLOOD_RISK_WELL_BEING,
    RESIDENTS_GROUND_FLOOR,
    RESIDENTS_IN_STATISTICAL_UNIT,
    RESIDENTS_PER_BUILDING,
    RISK_CLASS_MOBILITY_ACCESSIBILITY,
    RISK_CLASS_WELL_BEING,
    SENSITIVITY_INDEX,
    SOCIAL_VULNERABILITY_FLOOD_POTENTIAL,
    SOCIAL_VULNERABILITY_INDEX,
    SOCIAL_WELFARE_RECIPIENTS,
    STATISTICAL_UNIT_ID,
)
from ..models.inputs import (
    BuildingProperties,
    BuildingsFeatureCollection,
    FloodLayerProperties,
    FloodLayersFeatureCollection,
    PipelineParams,
    StatisticalUnitProperties,
    StatisticalUnitsFeatureCollection,
    StreetProperties,
    StreetsFeatureCollection,
)
from ..serialization import (
    build_enriched_features,
    round_feature_properties,
    serialize_output_value,
)
from ..settings import settings
from ..spatial_utils import (
    convert_geojson_to_gdf,
    expand_boundary_by_meters,
    filter_features_to_intersecting_units,
    project_crs_to_metric,
)
from ..validation import drop_invalid_features, load_schema_file

logger = logging.getLogger(__name__)

_HAZARD_BUFFER_HALO_M = 30.0


def apply_optional_smoothing(
    risk_df: pd.DataFrame,
    buildings_features: list[dict] | None,
    input: PipelineParams,
) -> pd.DataFrame:
    """Smooth PFR_WB/PFR_MA (Step 5.5) before classification, when requested.

    No-op — returns *risk_df* unchanged — unless
    ``input.smoothing_parameters.enabled`` is True and building geometry is
    available. Shared by both PFR process variants so smoothing behaves
    identically regardless of which one is invoked.

    Args:
        risk_df: Risk DataFrame indexed by building id (str), as returned by
            ``run_risk_pipeline`` (must include PFR_WB/PFR_MA columns).
        buildings_features: GeoJSON building feature dicts (any CRS), used
            only to derive centroid coordinates for the Delaunay neighbour
            graph. May be ``None`` when building geometry is unavailable.
        input: Parsed pipeline parameters (``target_crs``,
            ``smoothing_parameters``).
    """
    if not input.smoothing_parameters.enabled or not buildings_features:
        return risk_df

    smoothing_gdf = project_crs_to_metric(
        convert_geojson_to_gdf(buildings_features, input.target_crs),
        input.target_crs,
    )
    if "id" in smoothing_gdf.columns:
        smoothing_gdf = smoothing_gdf.set_index("id")
    smoothing_gdf.index = smoothing_gdf.index.astype(str)

    return smooth_risk_values(risk_df, smoothing_gdf, input.smoothing_parameters)


def _crs_string(crs: object) -> str:
    """Return *crs* as a string for the FlatGeobuf header (``EPSG:4326`` if unknown)."""
    if crs is None:
        return "EPSG:4326"
    epsg = ProjCRS.from_user_input(crs).to_epsg()
    return f"EPSG:{epsg}" if epsg else ProjCRS.from_user_input(crs).to_wkt()


def finalize_risk_outputs(
    risk_df: pd.DataFrame,
    buildings_features: list[dict] | None,
    input: PipelineParams,
    requested: list[str] | None,
    *,
    output_columns: list[str],
    candidate_cols: list[str],
) -> "PfRiskResult":
    """Classify, enrich, tessellate, and serialize the shared merge-results tail.

    Identical for both PFR process variants. Order is significant and load-bearing,
    not just conventional:

    1. Classification MUST run first — ``build_enriched_features`` reads risk-class
       labels out of *classified*, and the breaks below are computed from it too.
    2. The Voronoi tessellation and HEALPix aggregation MUST both consume
       ``source_buildings_gdf`` returned by ``build_enriched_features`` (already
       carrying the classification columns), not the raw input buildings —
       otherwise their cells would lack risk labels. They are two distinct,
       independently requestable alternatives for a continuous/aggregated view
       alongside ``risk_buildings`` — Voronoi via Delaunay-neighbour smoothed
       per-building cells, HEALPix via a fixed geometric grid.

    Callers must run smoothing (:func:`apply_optional_smoothing`) on *risk_df*
    themselves before calling this, since that step still differs slightly per
    variant (different building-feature lists feed the smoothing graph).

    Args:
        risk_df: PFR_WB/PFR_MA (optionally smoothed) indexed by building id.
        buildings_features: GeoJSON building feature dicts, or ``None``/empty
            when geometry is unavailable (``risk_buildings``/``voronoi_diagram``/
            ``healpix_aggregation`` outputs are then empty).
        input: Parsed pipeline parameters.
        requested: ``exec_body["outputs"]`` keys, or ``None`` for "all outputs".
        output_columns: Columns written onto each enriched building feature.
        candidate_cols: Numeric columns eligible for aggregation outputs.
    """
    classified: ClassificationResult = run_classification_pipeline(
        risk_df, input.n_classification_iterations
    )

    want_risk_buildings = requested is None or "risk_buildings" in requested
    want_voronoi = requested is None or "voronoi_diagram" in requested
    want_healpix = requested is None or "healpix_aggregation" in requested
    want_breaks_wb = requested is None or "classification_breaks_wb" in requested
    want_breaks_ma = requested is None or "classification_breaks_ma" in requested

    enriched_features: list[dict] = []
    source_buildings_gdf = None
    if want_risk_buildings or want_voronoi or want_healpix:
        if buildings_features:
            enriched_features, source_buildings_gdf = build_enriched_features(
                buildings_features, classified, input,
                output_columns, candidate_cols,
                _INPUT_BUILDING_OUTPUT_COLUMNS,
            )
        else:
            logger.warning(
                "finalize_risk_outputs: buildings geometry unavailable — "
                "risk_buildings, voronoi_diagram, and healpix_aggregation "
                "will be empty"
            )

    risk_buildings = (
        {"type": "FeatureCollection", "features": enriched_features}
        if want_risk_buildings else None
    )
    # CRS of each geometry output, used only by the FlatGeobuf serializers.
    output_crs = {"healpix_aggregation": "EPSG:4326"}
    if source_buildings_gdf is not None:
        output_crs["risk_buildings"] = _crs_string(source_buildings_gdf.crs)

    decimal_prec = input.output_settings.decimal_precision
    voronoi_diagram_fc = None
    blds_metric = None
    if want_voronoi and source_buildings_gdf is not None:
        blds_metric = project_crs_to_metric(source_buildings_gdf, input.target_crs)
        thiessen_gdf = create_thiessen_polygons(blds_metric)
        source_crs = (
            str(source_buildings_gdf.crs) if source_buildings_gdf.crs else "EPSG:4326"
        )
        voronoi_crs = input.target_crs or source_crs
        voronoi_diagram_fc = json.loads(thiessen_gdf.to_crs(voronoi_crs).to_json())
        output_crs["voronoi_diagram"] = _crs_string(voronoi_crs)
        round_feature_properties(voronoi_diagram_fc, output_columns, decimal_prec)

    healpix_fc = None
    if want_healpix and source_buildings_gdf is not None:
        # Centroids must be computed on a metric CRS, else they are skewed —
        # reuse blds_metric when voronoi already projected it.
        healpix_input_gdf = (
            blds_metric
            if blds_metric is not None
            else project_crs_to_metric(source_buildings_gdf, input.target_crs)
        )
        healpix_gdf = aggregate_to_healpix(
            healpix_input_gdf,
            depth=input.healpix_params.depth,
            risk_columns=input.healpix_params.columns,
            agg_func=input.healpix_params.agg_func,
            min_buildings=input.healpix_params.min_buildings,
        )
        healpix_fc = json.loads(healpix_gdf.to_json())
        numeric_columns = list(healpix_gdf.select_dtypes(include="number").columns)
        round_feature_properties(healpix_fc, numeric_columns, decimal_prec)

    classification_breaks_wb = (
        [
            cast(float, serialize_output_value(v, decimal_prec))
            for v in classified.breaks_well_being
        ]
        if want_breaks_wb else None
    )
    classification_breaks_ma = (
        [
            cast(float, serialize_output_value(v, decimal_prec))
            for v in classified.breaks_mobility_accessibility
        ]
        if want_breaks_ma else None
    )

    return PfRiskResult(
        risk_buildings=risk_buildings,
        voronoi_diagram=voronoi_diagram_fc,
        healpix_aggregation=healpix_fc,
        classification_breaks_wb=classification_breaks_wb,
        classification_breaks_ma=classification_breaks_ma,
        validation_report=None,
        output_crs=output_crs,
    )


def _build_pfr_schema_registry() -> Registry:
    """Return a pre-loaded JSON schema Registry shared by all PFR process variants."""
    return Registry().with_resources([
        (
            "https://geojson.org/schema/FeatureCollection.json",
            load_schema_file("schemas/geojson-featurecollection.json"),
        ),
        (
            "https://geojson.org/schema/Polygon.json",
            load_schema_file("schemas/geojson-Polygon.json"),
        ),
        (
            "https://geojson.org/schema/MultiPolygon.json",
            load_schema_file("schemas/geojson-MultiPolygon.json"),
        ),
        (
            "https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping"
            "/-/raw/main/schemas/buildings-schema.json",
            load_schema_file("schemas/buildings-schema.json"),
        ),
        (
            "https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping"
            "/-/raw/main/schemas/streets-schema.json",
            load_schema_file("schemas/streets-schema.json"),
        ),
        (
            "https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping"
            "/-/raw/main/schemas/statistical-units-schema.json",
            load_schema_file("schemas/statistical-units-schema.json"),
        ),
        (
            "https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping"
            "/-/raw/main/schemas/flood-layers-schema.json",
            load_schema_file("schemas/flood-layers-schema.json"),
        ),
    ])


class BasePfRProcess:
    """Mixin with shared input-resolution and validation logic for PFR processes.

    Inherit alongside a fastprocesses base class::

        class PluvialFloodRiskProcess(BasePfRProcess, BaseScatterProcess): ...
        class PluvialFloodRiskCitywide(BasePfRProcess, BaseParallelProcess): ...

    Python MRO ensures these methods are found before the framework base class,
    so fastprocesses will invoke the correct ``resolve_remote_inputs`` and
    ``late_validate`` hooks.
    """

    schema_registry = _build_pfr_schema_registry()

    _REFERENCE_INPUTS = ("buildings", "streets", "flood_layers")

    _LAYER_VALIDATORS = (
        ("buildings",         BuildingProperties,       BuildingsFeatureCollection),
        ("streets",           StreetProperties,         StreetsFeatureCollection),
        ("flood_layers",      FloodLayerProperties,     FloodLayersFeatureCollection),
        ("statistical_units", StatisticalUnitProperties, StatisticalUnitsFeatureCollection),
    )

    # ------------------------------------------------------------------
    # Remote input resolution
    # ------------------------------------------------------------------

    def resolve_remote_inputs(
        self,
        exec_body: dict,
        job_progress_callback=None,
    ) -> dict:
        """Download URL-valued inputs and replace them with resolved FeatureCollections.

        Detects ``{href, type}`` reference objects in ``buildings``, ``streets``,
        and ``flood_layers``.  Inline FeatureCollection dicts pass through unchanged.
        When a ``calculation_boundary`` is present, injects ``bbox`` / ``crs`` /
        ``bbox-crs`` OGC API parameters into the streets and flood_layers URLs before
        fetching so only the relevant region is downloaded in the target CRS.
        Then, for remote and inline data alike, drops invalid features (when
        ``drop_invalid_input_features`` is set) and derives ``buildings_local`` —
        the city buildings pre-filtered to the statistical units that intersect
        the boundary — so it is built from already-cleaned layers.
        """
        inputs = dict(exec_body["inputs"])
        references = [
            key for key in self._REFERENCE_INPUTS
            if isinstance(inputs.get(key), dict) and "href" in inputs[key]
        ]
        cb = inputs.get("calculation_boundary")
        
        if references:

            if job_progress_callback:
                job_progress_callback(0, "Starting download of remote inputs: %s" % ", ".join(references))

            self._download_references(inputs, references, cb)

        if settings.drop_invalid_input_features:
            for layer_name, props_model, _ in self._LAYER_VALIDATORS:
                fc = inputs.get(layer_name)
                if fc is not None:
                    inputs[layer_name] = drop_invalid_features(
                        fc, props_model, layer_name
                    )
        if cb is not None:
            self._prefilter_buildings_by_boundary_units(inputs, cb)

        if references and job_progress_callback:
            job_progress_callback(0, "Downloaded remote inputs: %s" % ", ".join(references))
        return {**exec_body, "inputs": inputs}

    def _download_references(
        self, inputs: dict, references: list[str], cb: dict | None
    ) -> None:
        """Fetch URL-valued inputs and replace them in *inputs* with the data."""
        logger.info("resolve_remote_inputs: downloading remote inputs: %s", references)
        if cb is not None:
            self._inject_bbox_params(inputs, references, cb)
            self._inject_crs_params(inputs, references, inputs.get("target_crs"))

        ref_map = {key: inputs[key] for key in references}
        allowed_origins = settings.allowed_input_origins
        if not allowed_origins:
            raise ValueError(
                "PFR_ALLOWED_INPUT_ORIGINS is not set. "
                "Configure an allowlist of trusted origin prefixes "
                "(JSON array or comma-separated) before accepting URL inputs."
            )
        try:
            resolved = fetch_references_cached(
                ref_map,
                allowed_origins=allowed_origins,
                page_limit=settings.ogc_page_limit,
                max_concurrent_requests=settings.max_parallel_requests,
                n_sessions=settings.ogc_sessions_per_domain,
            )
        except Exception as exc:
            raise ValueError(
                f"Failed to download remote input(s) {list(ref_map)} "
                f"after {exc.__class__.__name__}: {exc}"
            ) from exc
        for key, data in resolved.items():
            logger.info("Resolved '%s': %d features", key, len(data.get("features", [])))
            inputs[key] = data

    @staticmethod
    def _inject_bbox_params(inputs: dict, references: list[str], cb: dict) -> None:
        """Narrow streets/flood_layers fetch URLs to the boundary+halo bounding box.

        Buildings are intentionally excluded — the vulnerability step needs
        city-wide TOPSIS statistics.
        """
        halo = expand_boundary_by_meters(cb, _HAZARD_BUFFER_HALO_M)
        minx, miny, maxx, maxy = shapely_shape(halo).bounds
        bbox = f"{minx:.6f},{miny:.6f},{maxx:.6f},{maxy:.6f}"
        for key in ("streets", "flood_layers"):
            if key not in references:
                continue
            ref = dict(inputs[key])
            parsed = urlparse(ref["href"])
            params = parse_qs(parsed.query, keep_blank_values=True)
            params["bbox"] = [bbox]
            ref["href"] = urlunparse(parsed._replace(query=urlencode(params, doseq=True)))
            inputs[key] = ref
            logger.info(
                "resolve_remote_inputs: bbox (±%.0fm halo) applied to '%s': %s",
                _HAZARD_BUFFER_HALO_M, key, bbox,
            )

    @staticmethod
    def _inject_crs_params(inputs: dict, references: list[str], target_crs: object) -> None:
        """Add ``crs=`` and ``bbox-crs=`` OGC API parameters to streets/flood_layers URLs.

        Requests data in the target projected CRS so features arrive pre-projected.
        ``bbox-crs`` declares that the existing bbox parameter is in WGS-84 (CRS84),
        not in the response CRS.  Skipped for flatgeobuf references (embed own CRS)
        and when ``target_crs`` is absent or unresolvable.
        """
        if not isinstance(target_crs, str) or not target_crs:
            return
        try:
            auth, code = ProjCRS.from_user_input(target_crs).to_authority()
            crs_uri = f"http://www.opengis.net/def/crs/{auth}/0/{code}"
        except Exception:
            logger.warning(
                "resolve_remote_inputs: could not derive OGC URI for "
                "target_crs=%r — crs parameter injection skipped",
                target_crs,
            )
            return
        wgs84_uri = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
        for key in ("streets", "flood_layers"):
            if key not in references:
                continue
            ref = dict(inputs[key])
            if ref.get("type") != "application/geo+json":
                continue
            parsed = urlparse(ref["href"])
            params = parse_qs(parsed.query, keep_blank_values=True)
            params["crs"] = [crs_uri]
            params["bbox-crs"] = [wgs84_uri]
            ref["href"] = urlunparse(parsed._replace(query=urlencode(params, doseq=True)))
            inputs[key] = ref
            logger.debug(
                "resolve_remote_inputs: crs=%r bbox-crs=%r injected into '%s'",
                crs_uri, wgs84_uri, key,
            )

    @staticmethod
    def _prefilter_buildings_by_boundary_units(inputs: dict, cb: dict) -> None:
        """Store a boundary-area subset of city buildings in ``inputs['buildings_local']``.

        Keeps every building that falls inside a statistical unit which intersects
        the calculation boundary.  Retaining whole units (rather than clipping to
        the boundary polygon itself) ensures that unit-level aggregations such as
        the living-area sum and TOPSIS normalisation remain correct for units that
        straddle the boundary edge.  Falls back to the 30 m halo region when no
        statistical units are provided.
        """
        buildings = inputs.get("buildings")
        units = inputs.get("statistical_units")
        if (
            not (isinstance(buildings, dict) and buildings.get("features"))
            or not (isinstance(units, dict) and units.get("features"))
        ):
            return
        local_features = filter_features_to_intersecting_units(
            buildings["features"],
            units["features"],
            cb,
            expand_boundary_by_meters(cb, _HAZARD_BUFFER_HALO_M),
            features_crs=inputs.get("target_crs"),
        )
        inputs["buildings_local"] = {"type": "FeatureCollection", "features": local_features}
        logger.info(
            "resolve_remote_inputs: buildings_local = %d / %d features",
            len(local_features), len(buildings["features"]),
        )

    # ------------------------------------------------------------------
    # Validation hook
    # ------------------------------------------------------------------

    def late_validate(self, inputs: dict) -> bool:
        """Validate resolved FeatureCollections against typed geojson-pydantic models.

        Called by fastprocesses after ``resolve_remote_inputs`` substitutes any
        URL-valued inputs with downloaded data.  At this point every spatial input
        is a plain GeoJSON dict and can be parsed against its typed alias.

        Raises ``ValueError`` (forwarded to the job as a user-facing error) if any
        FeatureCollection is structurally invalid or a feature is missing required
        properties (e.g. ``depth_cm`` on flood layers, ``residents`` on statistical
        units).  Extra properties are silently ignored (``extra='ignore'``).
        """
        logger.info("late_validate: validating resolved FeatureCollections")
        for name in ("buildings", "streets", "flood_layers", "statistical_units"):
            fc = inputs.get(name)
            if fc is None:
                continue
            geom_types = Counter(
                (f.get("geometry") or {}).get("type", "null")
                for f in fc.get("features", [])
            )
            if geom_types.keys() - {"Polygon", "MultiPolygon"}:
                logger.warning(
                    "late_validate: '%s' contains unexpected geometry types: %s",
                    name, dict(geom_types),
                )
            else:
                logger.debug(
                    "late_validate: '%s' geometry types: %s", name, dict(geom_types)
                )
        for layer_name, _, fc_model in self._LAYER_VALIDATORS:
            fc = inputs.get(layer_name)
            if fc is None:
                continue
            if not settings.drop_invalid_input_features:
                fc_model.model_validate(fc)
                logger.debug(
                    "late_validate: '%s' OK (%d features)",
                    layer_name, len(fc.get("features", [])),
                )
        for name in (
            "buildings", "streets", "flood_layers", "statistical_units",
            "buildings_local",
        ):
            fc = inputs.get(name)
            if fc is not None and not fc.get("features"):
                reason = (
                    " Check calculation_boundary, building coordinates and CRS alignment."
                    if name == "buildings_local"
                    else " Check the source data and spatial filters."
                )
                raise ValueError(
                    f"Input '{name}' has no features after validation.{reason}"
                )
        logger.info("late_validate: all inputs valid")
        return True

_INPUT_BUILDING_OUTPUT_COLUMNS: list[str] = [
    FLOORS_ABOVE_GROUND,
    BUILDING_TYPE,
    CHILDREN_UNDER_10,
    ELDERLY_SINGLES_OVER_65,
    SOCIAL_WELFARE_RECIPIENTS,
    NO_HIGHSCHOOL_DIPLOMA,
    STATISTICAL_UNIT_ID,
    RESIDENTS_IN_STATISTICAL_UNIT,
    LIVING_AREA_M2_STATISTICAL_UNIT,
]

# All computed output columns produced by the full pipeline.
# Matches the enriched-feature properties written by both process variants.
_OUTPUT_COLUMNS: list[str] = [
    SENSITIVITY_INDEX,
    COPING_CAPACITY_INDEX,
    SOCIAL_VULNERABILITY_INDEX,
    SOCIAL_VULNERABILITY_FLOOD_POTENTIAL,
    BUILDING_LIVING_AREA_M2,
    RESIDENTS_PER_BUILDING,
    RESIDENTS_GROUND_FLOOR,
    EXPOSURE_MOBILITY_ACCESSIBILITY,
    HAZARD_WELL_BEING,
    HAZARD_MOBILITY_ACCESSIBILITY,
    PLUVIAL_FLOOD_RISK_WELL_BEING,
    PLUVIAL_FLOOD_RISK_MOBILITY_ACCESSIBILITY,
    RISK_CLASS_WELL_BEING,
    RISK_CLASS_MOBILITY_ACCESSIBILITY,
]


# ---------------------------------------------------------------------------
# Shared output model
# ---------------------------------------------------------------------------


class PfRiskResult(BaseProcessResult):
    """Combined output of the pluvial flood risk pipeline.

    Fields mirror the process outputs declared in the process description YAML.
    Shared by both :class:`PluvialFloodRiskProcess` (scatter-gather) and
    :class:`PluvialFloodRiskCitywide` (data fan-out).
    """

    output_serializers: ClassVar = {
        "risk_buildings": {
            "application/geo+json": "risk_buildings_to_json",
            "application/flatgeobuf": "risk_buildings_to_fgb",
        },
        "voronoi_diagram": {
            "application/geo+json": "voronoi_diagram_to_json",
            "application/flatgeobuf": "voronoi_diagram_to_fgb",
        },
        "healpix_aggregation": {
            "application/geo+json": "healpix_aggregation_to_json",
            "application/flatgeobuf": "healpix_aggregation_to_fgb",
        },
        "classification_breaks_wb": {
            "application/json": "classification_breaks_wb_to_json",
        },
        "classification_breaks_ma": {
            "application/json": "classification_breaks_ma_to_json",
        },
    }

    @staticmethod
    def _fc_to_fgb(fc: dict, crs: str = "EPSG:4326") -> bytes:
        """Serialise a GeoJSON FeatureCollection dict to FlatGeobuf bytes in *crs*."""
        gdf = gpd.GeoDataFrame.from_features(fc["features"], crs=crs)
        buf = io.BytesIO()
        gdf.to_file(buf, driver="FlatGeobuf")
        return buf.getvalue()

    def _crs_of(self, output: str) -> str:
        """CRS of *output* (``EPSG:4326`` if not recorded)."""
        return (self.output_crs or {}).get(output, "EPSG:4326")

    def risk_buildings_to_json(self) -> bytes:
        result = self.model_dump(
            mode="json", include={"risk_buildings"}
        )["risk_buildings"]
        return orjson.dumps(result)

    def risk_buildings_to_fgb(self) -> bytes:
        fc = self.model_dump(mode="json", include={"risk_buildings"})["risk_buildings"]
        return self._fc_to_fgb(fc, self._crs_of("risk_buildings"))

    def voronoi_diagram_to_json(self) -> bytes:
        result = self.model_dump(
            mode="json", include={"voronoi_diagram"}
        )["voronoi_diagram"]
        return orjson.dumps(result)

    def voronoi_diagram_to_fgb(self) -> bytes:
        fc = self.model_dump(
            mode="json", include={"voronoi_diagram"}
        )["voronoi_diagram"]
        return self._fc_to_fgb(fc, self._crs_of("voronoi_diagram"))

    def healpix_aggregation_to_json(self) -> bytes:
        result = self.model_dump(
            mode="json", include={"healpix_aggregation"}
        )["healpix_aggregation"]
        return orjson.dumps(result)

    def healpix_aggregation_to_fgb(self) -> bytes:
        fc = self.model_dump(
            mode="json", include={"healpix_aggregation"}
        )["healpix_aggregation"]
        return self._fc_to_fgb(fc, self._crs_of("healpix_aggregation"))

    def classification_breaks_wb_to_json(self) -> bytes:
        result = self.model_dump(
            mode="json", include={"classification_breaks_wb"}
        )["classification_breaks_wb"]
        return orjson.dumps(result)

    def classification_breaks_ma_to_json(self) -> bytes:
        result = self.model_dump(
            mode="json", include={"classification_breaks_ma"}
        )["classification_breaks_ma"]
        return orjson.dumps(result)

    risk_buildings: dict | None = None
    voronoi_diagram: dict | None = None
    healpix_aggregation: dict | None = None
    classification_breaks_wb: list[float] | None = None
    classification_breaks_ma: list[float] | None = None
    validation_report: dict | None = None
    # CRS of each geometry output; GeoJSON outputs carry no CRS (RFC 7946), so the
    # FlatGeobuf serializers take it from here.
    output_crs: dict[str, str] | None = None
