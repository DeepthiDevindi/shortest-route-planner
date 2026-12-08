# Day 3 Implementation Report

## Result

Day 3 delivers a public, validated point-to-point shortest-road-distance API on the existing FastAPI and Valhalla stack. The API returns directed road distance, snapped endpoint metadata, GeoJSON LineString geometry, and explicit accuracy caveats. The distance matrix and optimizer were not implemented.

The existing Day 2 Sri Lanka tiles and dataset were reused. Docker Engine, Valhalla 3.9.3, the FastAPI readiness probe, and public routing all worked during final verification on 2026-12-07.

## Runtime and Day 2 preservation

- Docker Desktop Engine 29.9.3 was available on the `desktop-linux` context.
- The existing `shortest-route-planner-valhalla-1` container was running and healthy on `127.0.0.1:8002`, with zero restarts at final inspection.
- Valhalla `/status` and backend readiness reported version 3.9.3. Backend `/api/v1/health` returned `ok`; `/api/v1/health/ready` returned `ready`.
- FastAPI ran on `127.0.0.1:8081` because port 8080 was already occupied. The public route returned HTTP 200.
- No Sri Lanka PBF was downloaded again and no production tile rebuild was needed.
- The Day 2 report's controlled production-container restart verified tile persistence: the archive SHA-256, archive modification time, and 141 graph-file count remained unchanged. Day 3's isolated fixture script used its own temporary directory and container and did not touch the production tile volume.
- Other running containers were left untouched.

## Delivered API

`POST /api/v1/routing/route` accepts strict origin and destination coordinates. Extra fields and caller-supplied routing options are rejected. The request size is capped at 8 KiB; the service applies Sri Lanka bounds and a 1,000 m snapping threshold.

Routing is fixed to Valhalla `auto`, `shortest=true`, and `disable_hierarchy_pruning=true`. Valhalla's kilometre route length is converted to integer metres with decimal half-up rounding. Polyline6 is decoded into a validated GeoJSON LineString in `[longitude, latitude]` order. Route responses include no time-based objective or duration.

Valhalla does not return a snap-distance field. The API reports the great-circle offset from each requested coordinate to Valhalla's correlated coordinate and does not use this offset as a route-distance fallback. Routing metadata reports the configured 500,000 m hierarchy-culling limit and `hierarchy_pruning_effective: null`; global optimality remains `unverified`.

The request, success schema, error responses, limits, and live example are in [API_REFERENCE.md](API_REFERENCE.md); interactive docs are at `/docs`.

## Actual Sri Lankan road routes

The complete public-API live suite verified these directed distances against the existing Day 2 values:

| Origin | Destination | Road distance |
|---|---|---:|
| Colombo Fort | Nugegoda | 10,383 m |
| Nugegoda | Maharagama | 5,066 m |
| Maharagama | Piliyandala | 6,699 m |
| Moratuwa | Colombo Fort | 21,378 m |
| Colombo Fort | Kandy | 114,258 m |
| Colombo Fort | Galle | 117,620 m |
| Kurunegala | Anuradhapura | 106,787 m |
| Nugegoda | Colombo Fort | 9,709 m |

A live Nugegoda-to-Maharagama API request returned **5,066 m / 5.066 km**, a 152-position LineString, and snap offsets of **0.105 m** and **0.040 m**. The published engine and dataset metadata were Valhalla 3.9.3 and `geofabrik-sri-lanka-261206`.

For the mapped OSM one-way road, the public API returned **466 m forward** and **1,677 m in reverse**. The direct vehicle-prohibited-road check avoided the OSM `motor_vehicle=no` segment in both directions; the resulting routes were 1,644 m and 261 m versus the segment's 88.11 m length.

## Shortest-distance accuracy checks

The reproducible `scripts/test_valhalla_distance_fixture.ps1` built a small isolated graph using the pinned Valhalla image and ran three public-API integration tests against it. Its independent Dijkstra reference applies the fixture's direction and access tags.

- For the fixture's short, slow residential path, independent distance Dijkstra selected OSM way 1000 at **1,107.475 m**. Valhalla with the API's shortest-distance options returned **1,109 m**, within the test's 3 m tolerance. The faster-costed route selected a longer path and returned **1,550 m**.
- The fixture's one-way edge returned **221 m** forward versus an independent **220.779 m**. The legal reverse detour returned **347 m** versus **346.774 m** independently calculated.
- The disconnected fixture component returned structured `ROUTE_NOT_FOUND` (HTTP 404), with no fallback distance.
- Existing independent Sri Lankan graph comparison remains **5,059.8 m** versus Valhalla's **5,066 m** for Nugegoda to Maharagama (6.2 m / 0.12% difference). That audit graph did not model 29 complex or unknown turn-restriction relations.

These are controlled comparisons, not proof of mathematical optimality for every route, restriction, or point in the country. No global optimality claim is made.

## Verification

- `uv sync --locked`: passed.
- Ruff lint and format checks: passed; all 24 Python files are formatted.
- Backend suite with live Sri Lanka routing enabled: **61 passed, 3 skipped**. The three controlled-fixture cases are gated out of the general run and were run independently by the script: **3 passed**.
- Both internal Valhalla and public API live tests covered the eight Sri Lankan route pairs, one-way/access behavior, invalid/outside coordinates, and routing-option enforcement.
- Flutter formatting check and analyzer passed; Flutter tests: **3 passed**.
- Docker Compose default and routing-profile configuration validation passed.
- The fixture, tile-build, and dataset-download PowerShell scripts passed parser validation; the isolated fixture script completed and cleaned only its own container and temporary files.
- Final live HTTP checks confirmed health, readiness, route response, OpenAPI request/response schemas and error statuses, unsupported-option rejection, and outside-region rejection.
- The test run emitted one existing Starlette deprecation warning about `httpx` in `TestClient`; it did not fail tests.

### Small local latency sample

Observed request times on the local Windows/Docker Desktop setup, measured from the FastAPI caller through the live route response. This is a small verification sample, not a capacity test or service-level objective.

| Sample | Requests | Errors | Mean | Median | Maximum |
|---|---:|---:|---:|---:|---:|
| Sequential short/medium routes | 5 | 0 | 20.1 ms | 18.7 ms | 31.0 ms |
| Sequential long routes (3 distinct pairs) | 5 | 0 | 124.4 ms | 129.0 ms | 146.9 ms |
| Concurrent long routes | 3 | 0 | 174.4 ms | 160.3 ms | 218.8 ms |

## Acceptance and remaining limits

- Day 2 operational acceptance remains satisfied: the existing tiles persist, Valhalla is healthy, and real road routes are available.
- Day 3 route API, validation, structured errors, geometry, accuracy metadata, controlled shortest/one-way/unreachable comparisons, live Sri Lankan checks, documentation, and benchmark are complete.
- The supported-region check is a bounding box, not a country polygon. Effective hierarchy-pruning state is not exposed by Valhalla. Routes beyond the configured culling limit may therefore remain non-optimal; metadata makes the uncertainty explicit.
- The directed distance matrix and route optimizer are future work. Their proposed Day 4 contract is documented in [API_REFERENCE.md](API_REFERENCE.md).

## Git and identity

The worktree contains the preserved Day 2 changes and Day 3 implementation/documentation. The branch remains `master`, the remote remains `https://github.com/DeepthiDevindi/shortest-route-planner.git`, and the repository identity remains Deepthi Devindi. No commit was created and no push was made.

**Final status: Day 2 accepted; Day 3 complete and verified. Day 4 can safely begin with the directed distance-matrix work.**
