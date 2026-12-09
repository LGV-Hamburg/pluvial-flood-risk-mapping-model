# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/en/1.0.0/)
and this project adheres to [Semantic Versioning](http://semver.org/spec/v2.0.0.html).

<!-- insertion marker -->

## [Unreleased]

### Added

- Relative shares in vulnerability and sensitivity analysis

## [0.14.0] - 2026-12-09

### Added

- Progress callback for process execution
- Graphify cache

### Fixed

- `target_crs` no longer accepts geographic CRS (not applicable)
- Voronoi and HEALPix output floats are now rounded
- Duplicate authors entry

## [0.13.4] - 2026-09-30

### Fixed

- Dropping/mutating inputs moved out of the `late_validate` hook

## [0.13.3] - 2026-09-30

### Fixed

- CRS handling regression for inline geodata
- Detected CRS is forwarded and aligned; `Content-Crs` is read from remote inputs
- Clarified `target_crs` parameter usage

## [0.13.2] - 2026-09-03

### Changed

- Process description updated with smoothing parameters

## [0.13.1] - 2026-09-03

### Changed

- Updated fastprocesses to 0.24.0rc5

## [0.13.0] - 2026-09-02

### Added

- Optional Delaunay smoothing of results, with request input parameters
- HEALPix aggregation with exposed parameters and output selection (centroids calculated in local CRS)
- Structured logging

### Changed

- Shared final steps moved into `finalize_risk_outputs`

## [0.12.3] - 2026-08-18

### Added

- New setting

### Changed

- Updated fastprocesses to 0.24.0rc4

## [0.12.2] - 2026-08-05

### Changed

- Serialization with `orjson`
- Updated fastprocesses to 0.24.0rc3 (lower memory consumption on large results)

## [0.12.1] - 2026-08-05

### Fixed

- Out-of-memory bug (via fastprocesses update)

## [0.12.0] - 2026-08-04

### Changed

- Updated fastprocesses to 0.24.0

## [0.11.3] - 2026-08-03

### Changed

- Increased read timeout for large remote datasets

### Fixed

- Reassigning buildings and scored buildings datasets
- `run_vulnerability_pipeline` now returns the same type as its input

## [0.11.2] - 2026-07-31

### Added

- Multiple sessions across multiple servers/pods with speculative parallel batching

### Changed

- Reworked remote data loading to reduce complexity
- Updated fastprocesses to 0.23.3

### Fixed

- Jobs are now marked as failed when max retries are reached
- Speculative batching/paging was never used

## [0.11.1] - 2026-07-29

### Changed

- Updated fastprocesses to 0.23.2
- Extended README with general project information and unattended execution

### Fixed

- Redis out-of-memory errors on startup are now caught, no longer crashing the app

## [0.11.0] - 2026-07-24

### Added

- Allowed input origins setting
- New environment settings for the dev container

### Fixed

- Error message prefix (`PFR_` instead of `FP_`)

## [0.10.0] - 2026-07-17

### Added

- Publisher and href reference for `transmissionMode: reference` (mocked remote server)

### Changed

- Updated fastprocesses to 0.23.0

## [0.9.1] - 2026-07-16

### Fixed

- Canonical ID is used end-to-end

## [0.9.0] - 2026-07-16

### Added

- Execution examples for both processes
- Logs directory and volume

### Changed

- City-wide process uses the same feature enrichment as the regional process
- Target CRS and output feature CRS are aligned

## [0.8.0] - 2026-07-03

### Added

- Option for the data chunk size a worker handles

### Fixed

- Missing process description path

## [0.7.0] - 2026-07-01

### Added

- City-wide pluvial flood risk process (shared base with the regional process)
- FlatGeobuf output format
- Validation of allowed origins in settings

### Changed

- Processes renamed (dashes instead of underscores)
- Updated fastprocesses to 0.22.6

### Fixed

- Empty GeoDataFrames and regions without flood layers are handled

## [0.6.0] - 2026-06-30

### Added

- Calculation boundary parameter; input data is filtered to the boundary (with 30 m halo)
- Global statistics (`GlobalStats`, `TopsisStats`) so normalization thresholds stay global for bounded areas
- Fetching of remote input data (async, retries via tenacity, paging, parallel requests, joblib cache)
- Late validation of downloaded geodata; optional dropping of invalid features
- Thiessen (Voronoi) aggregation outputs and validation reports
- Celery Flower
- Process description loaded from file

### Changed

- Buildings are included in outputs by default
- Updated fastprocesses to 0.22.4
- Moved flood-risk logic to modular pipeline phases and helpers

### Removed

- Statistical-unit aggregation

## [0.4.0] - 2026-06-08

### Added

- Buildings data in outputs by default

### Changed

- Optional parameters flattened by one nesting level; process description aligned with the inputs model

## [0.3.6] - 2026-05-26

### Added

- `curl` in the image (debugging)

### Fixed

- Cache was not used for identical input data (fastprocesses update)

## [0.3.5] - 2026-05-26

### Added

- Separate Redis connections for broker and result backend (fastprocesses update)

## [0.3.4] - 2026-05-22

### Changed

- Updated fastprocesses to 0.20.2

## [0.3.3] - 2026-05-21

### Changed

- Updated fastprocesses to 0.20.0

## [0.3.2] - 2026-05-21

### Added

- Optional inclusion of single parents in the vulnerability pipeline (controlled by weight parameters)

### Fixed

- Global worker shutdown (fastprocesses update)

## [0.3.1] - 2026-05-21

### Changed

- Pipeline logs raised from debug to info

## [0.3.0] - 2026-05-21

### Added

- Statistical data is joined onto buildings

### Changed

- Missing statistical data columns are handled; regions without meaningful data are omitted

### Fixed

- Cache mount target

## [0.2.0] - 2026-05-20

### Added

- Per-step pipeline logging
- CA certificates for SSL connections
- Schemas for buildings, streets, statistical units and multipolygons

### Changed

- Container runs as a local user

### Fixed

- Buildings, streets and statistical units schemas

## [0.1.7] - 2026-05-18

### Added

- GeoJSON polygon schema
- Additional logs to trace upstream 'server disconnected' errors

### Fixed

- `residents_in_statistical_unit` in statistical units schema

## [0.1.6] - 2026-05-18

### Fixed

- Middlewares and logger

## [0.1.5] - 2026-05-18

### Added

- Ingress logging
- Body size middleware on the app instance

## [0.1.4] - 2026-05-18

### Added

- Initial release
- Vulnerability, exposure, hazard, risk calculation and classification modules
- Spatial join of buildings and statistical units
- Hazard well-being algorithm
- Unified `flood_levels` input and `target_crs` (URI CRS identifiers supported)
- Output precision control
- Local schema registry
- End-to-end and integration tests
- Image version labelling and bump-my-version configuration

### Changed

- Python 3.13
- Updated fastprocesses to 0.18.4

[Unreleased]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.14.0...HEAD
[0.14.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.13.4...v0.14.0
[0.13.4]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.13.3...v0.13.4
[0.13.3]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.13.2...v0.13.3
[0.13.2]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.13.1...v0.13.2
[0.13.1]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.13.0...v0.13.1
[0.13.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.12.3...v0.13.0
[0.12.3]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.12.2...v0.12.3
[0.12.2]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.12.1...v0.12.2
[0.12.1]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.12.0...v0.12.1
[0.12.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.11.3...v0.12.0
[0.11.3]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.11.2...v0.11.3
[0.11.2]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.11.1...v0.11.2
[0.11.1]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.11.0...v0.11.1
[0.11.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.10.0...v0.11.0
[0.10.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.9.1...v0.10.0
[0.9.1]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.9.0...v0.9.1
[0.9.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.8.0...v0.9.0
[0.8.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.7.0...v0.8.0
[0.7.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.6.0...v0.7.0
[0.6.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.4.0...v0.6.0
[0.4.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.6...v0.4.0
[0.3.6]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.5...v0.3.6
[0.3.5]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.4...v0.3.5
[0.3.4]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.3...v0.3.4
[0.3.3]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.2...v0.3.3
[0.3.2]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.1...v0.3.2
[0.3.1]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.3.0...v0.3.1
[0.3.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.2.0...v0.3.0
[0.2.0]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.1.7...v0.2.0
[0.1.7]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.1.6...v0.1.7
[0.1.6]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.1.5...v0.1.6
[0.1.5]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/compare/v0.1.4...v0.1.5
[0.1.4]: https://gitlab.opencode.de/lgvhh/udp/urban-pluvial-flood-risk-mapping/-/tags/v0.1.4
