# Day 2 Implementation Report

## Delivered

- Checksum-verified, resumable Geofabrik Sri Lanka PBF download.
- Official Valhalla 3.9.3 scripted image pinned by digest, opt-in Compose routing profile, and persistent local graph storage.
- PowerShell tile-build/startup script that reuses the verified PBF, waits for service readiness, checks Colombo graph coverage, and sets Valhalla's hierarchy-culling distance limit to 500,000 m.
- Internal asynchronous Valhalla client with coordinate checks, integer-metre distance conversion, polyline6 geometry, endpoint snap enforcement, and explicit unavailable/invalid/unreachable errors.
- Cached FastAPI readiness probe and mocked unit tests.
- Live integration coverage for eight Sri Lankan route pairs, outside-network handling, one-way directionality, and a motor-vehicle-prohibited road.

## Docker and tile generation

- Docker Desktop 4.99.0 / Engine 29.9.3 was healthy on the `desktop-linux` context.
- The pinned `ghcr.io/valhalla/valhalla-scripted:3.9.3` image was pulled and verified at digest `sha256:d438516425e785442562852d2f38d048478b6895bb15850491b81332f85bc4be`.
- Tile generation succeeded from the existing PBF. Valhalla reported 600,142 graph nodes, 1,421,660 directed edges, and built 122 local tiles. The persistent graph directory contains 141 `.gph` files across tile levels.
- The tile archive is 135,260,160 bytes; SHA-256 `5f74fdb2d47b7b5865347a65bb486c11b835aa203a294bd149de008aa3e954d6`.
- Valhalla `/status` reports version 3.9.3; Colombo Fort `/locate` returns two routing edges.
- A controlled `docker compose restart valhalla` reused the existing graph. Archive SHA-256, archive modification time, and the 141-file graph count were unchanged after restart.
- The generated Valhalla config sets `service_limits.max_distance_disable_hierarchy_culling` to 500,000 m. Valhalla compares this limit with the bee-line distance between waypoints; the tested Sri Lankan pairs are below it. The startup script applies the value and restarts the service. Starting a fresh container directly without this script would retain the image default of zero and may cause Valhalla to ignore the no-culling option.
- Existing unrelated Docker containers were left untouched.

## Dataset verification

The local extract is the Geofabrik snapshot dated 2026-12-06, downloaded and verified on 2026-12-07.

- Resolved URL: <https://download.geofabrik.de/asia/sri-lanka/sri-lanka-261206.osm.pbf>
- Size: 144,900,211 bytes (138.19 MiB)
- Upstream Geofabrik MD5: `940581bf6c8cc1ab25c06b52bde06a95`
- Local SHA-256: `5a4c1ef9124dfe535775bb68aaa331b4f35e844c3e9630679b7b6a28db93624d`

The PBF and its metadata remain local ignored data; neither is committed.

## Live Sri Lankan route distances

These are Valhalla road-distance results in integer metres after configuration and tile restart. They are directed; reversing endpoints can change the result.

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

Every request uses `costing=auto`, `shortest=true`, and `disable_hierarchy_pruning=true`. Unit tests inspect the request payload; the generated service limit now permits no-culling for the tested Sri Lanka pairs.

## Controlled accuracy and legal-road checks

- An independent Dijkstra calculation over the local OSM PBF's directed road graph gave Nugegoda-to-Maharagama as 5,059.8 m; Valhalla returned 5,066 m, a 6.2 m (0.12%) difference. The audit graph applied one-way/access tags and simple via-node restrictions. It did not model 29 complex/unknown restriction relations, so this is a controlled comparison, not a country-wide exactness proof.
- For OSM one-way way `18598833`, the independent geodesic sum between nodes `3164313473` and `91030417` is 466.38 m. Valhalla returned 466 m in the mapped direction and 1,677 m in reverse.
- OSM way `116896784` is tagged `motor_vehicle=no`; its independent geometry length is 88.10 m. Auto routes between its endpoints were 1,644 m and 261 m in opposite directions, both more than twice the prohibited segment length, consistent with the engine avoiding that direct edge.
- These controlled results support the tested options and examples; they do not prove mathematical optimality for every route or restriction combination. The kilometre-to-integer-metre conversion also retains Valhalla's source precision limits.

## Backend and mobile verification

- FastAPI was started locally on `127.0.0.1:8081` because port 8080 was already occupied by another process. `/api/v1/health` returned HTTP 200; `/api/v1/health/ready` returned HTTP 200 with Valhalla 3.9.3 available.
- Backend Ruff lint and formatting checks passed.
- Backend tests with live routing enabled: **29 passed** (18 unit tests and 11 live integration tests).
- Flutter analyzer: no issues. Flutter tests: **3 passed**.
- Default and routing-profile Compose configuration validation passed.
- Both PowerShell scripts passed syntax parsing.

## Remaining scope and completion

- The public point-to-point route endpoint was implemented and live-validated on Day 3; see `DAY_03_REPORT.md`. The distance matrix and optimization APIs remain future work. Live matrix parity has not been tested.
- Mathematical optimality is supported only by the controlled comparisons above; do not claim a global guarantee.
- Day 2 operational acceptance is complete: tiles build, Valhalla and FastAPI communicate, health/readiness are good, real route and restriction tests pass, and tile persistence was verified.
- Day 2 operational acceptance is complete, and Day 3 point-to-point routing is complete. Day 4 may begin with the directed distance-matrix contract and service. Preserve the explicit accuracy caveat and add broader independent graph validation before claiming universal exactness.

Git history was not rewritten. No commit or push was made. Repository-local Git identity remains `Deepthi Devindi <226458050+DeepthiDevindi@users.noreply.github.com>`.
