# Day 4 Implementation Report

## Overall status

Day 4 is complete. The public directed road-distance matrix endpoint is implemented, validated, live-tested and documented. Native Valhalla matrix behavior was evaluated and rejected for production use because controlled evidence showed objective and asymmetry inconsistencies.

## Prerequisites

- Docker Engine 29.9.3 and Docker Desktop Linux context were available.
- The existing Valhalla 3.9.3 container remained healthy on `127.0.0.1:8002`.
- Existing Sri Lanka routing tiles and the pinned Valhalla dataset were reused.
- FastAPI health and readiness were verified at `127.0.0.1:8081`.
- The existing 61-test Day 3 backend suite passed before matrix implementation.
- Day 3 files and work remained intact. No repository reset or unrelated Docker cleanup was performed.

## Implementation

Added:

- Typed matrix request/response models and explicit pair statuses.
- `POST /api/v1/routing/matrix`.
- Reusable pairwise matrix service.
- Bounded four-request concurrency with 60-second matrix deadline.
- 15-destination/16-location limits.
- Ordered location-ID and directed matrix output.
- Null unreachable distances and explicit pair metadata.
- Dependency-failure separation.
- Shared directed-coordinate cache with 256-entry and 300-second defaults.
- Live and unit matrix tests.
- Native Valhalla cost-matrix fixture coverage.
- API, architecture, accuracy, setup and ADR documentation.

Preserved:

- `master` branch.
- DeepthiDevindi GitHub remote and repository identity.
- Existing route endpoint and Day 1–3 tests.
- Fixed automobile/distance-only routing.

No Held–Karp, OR-Tools, mobile UI or matrix optimization was implemented.

## Matrix contract

Index 0 is always the fixed start. Destination IDs and coordinates retain supplied order. For N locations:

- Matrix dimension is N×N.
- Each non-diagonal entry is calculated independently.
- Diagonal entries are zero.
- A different ID at identical coordinates is zero.
- Distances are integer metres.
- Null entries represent confirmed unreachable pairs or unavailable road connectivity.
- Confirmed infrastructure failures are HTTP 503/504 structured errors, not null unreachable distances.
- Routing-limit pairs are unresolved rather than disconnected.

The API defaults to 15 destinations, allowing 16 total locations and 240 directed non-diagonal pairs.

## Live Sri Lankan matrix sample

The live 3-location matrix was:

| Start / target | Colombo | Nugegoda | Maharagama |
|---|---:|---:|---:|
| Colombo | 0 | 10,383 | 15,252 |
| Nugegoda | 9,709 | 0 | 5,066 |
| Maharagama | 14,555 | 5,362 | 0 |

The 3-location live API returned:

- Status: `complete`
- Locations: Colombo, Nugegoda, Maharagama
- All directed pairs successful
- Engine: Valhalla 3.9.3
- Dataset: `geofabrik-sri-lanka-261206`
- Strategy: pairwise
- Road optimality: unverified

The direct Nugegoda route pair matched `POST /api/v1/routing/route` within 1 m.

## Native Valhalla matrix evaluation

Live native `/sources_to_targets` responses matched several tested production route distances:

- Colombo Fort→Nugegoda: 10.383 km
- Nugegoda→Colombo Fort: 9.710 km
- Nugegoda→Maharagama: 5.067 km
- Controlled forward/reverse one-way pair: 466 m and 1,678 m

The isolated fixture exposed decisive inconsistencies:

- Independent shortest Dijkstra: 1,107.475 m.
- Pairwise `/route` shortest: 1,109 m.
- Native `/sources_to_targets`: 1,550 m for the same short/slow-versus-long/fast fixture route.
- Pairwise one-way: 221 m forward and 347 m reverse.
- Native costmatrix: 347 m in both directions for that pair.
- An unrelated-coordinate matrix request returned HTTP 400 routing-limit error 154 rather than a reliable disconnected-pair representation.

Therefore native Valhalla matrix was not selected. The production strategy is pairwise `/route` through the existing validated adapter.

## Controlled accuracy

The controlled fixture script now ran 4 tests successfully:

- Shorter road versus faster alternative.
- Forward/reverse one-way roads.
- Disconnected-component behavior.
- Native-matrix versus pairwise behavior.

Native matrix inconsistency was retained as a negative test result: 1,550 m fast/long and 347 m/347 m one-way symmetry, both unsuitable for this accuracy contract.

## Concurrency and cache

- Default concurrency: 4.
- Matrix deadline: 60 seconds.
- Cache maximum: 256 entries.
- Cache TTL: 300 seconds.
- Cache key includes ordered source/destination coordinates, dataset, engine version, culling limit and snap limit.
- Reverse pairs are distinct cache keys.
- Infrastructure failures are never cached as road distances.
- Identical-coordinate pairs bypass downstream routing and return zero.
- Cache hits and misses are returned in the matrix response.

## Performance benchmark

Live benchmark from the Windows/Docker Desktop environment, measured from FastAPI caller to completed matrix response:

| Locations | Directed non-diagonal pairs | Cold-cache duration | Warm-cache duration |
|---:|---:|---:|---:|
| 2 | 2 | 52.8 ms | 5.2 ms |
| 5 | 20 | 236.3 ms | 4.3 ms |
| 10 | 90 | 6,706.2 ms | 5.5 ms |
| 16 | 240 | 16,793.5 ms | 19.8 ms |

The 16-location cold-cache run reported 0 cache hits, 240 cache misses, 256 successful matrix entries including diagonal, and zero unreachable or unresolved pairs.

These are local verification measurements, not capacity guarantees or service-level objectives.

## Verification

- `uv sync --locked`: passed.
- Ruff check: passed.
- Ruff format check: passed.
- Backend suite: **70 passed, 4 skipped**.
- Controlled fixture suite: **4 passed**.
- Flutter Dart formatting: passed.
- Flutter analyze: no issues.
- Flutter test: **3 passed**.
- Docker Compose default and routing-profile configuration: passed.
- Docker Engine: 29.9.3; Valhalla container healthy.
- FastAPI health: `ok`.
- FastAPI readiness: `ready`.
- OpenAPI includes `/api/v1/routing/matrix`.
- Live 3-location matrix and live one-way matrix passed.
- One existing Starlette/HTTPX deprecation warning was emitted; tests passed.

## Remaining limitations

- Effective Valhalla hierarchy-pruning state remains unverified per pair.
- Global road-level optimality remains unverified.
- Routing-distance-limit pairs are unresolved and return partial-matrix status rather than confirmed disconnectivity.
- The Sri Lanka coverage check remains a coarse bounding box.
- Native Valhalla matrix is deliberately not used.
- The matrix is not a multi-stop optimizer and does not implement Held–Karp or OR-Tools.

## Git status

- Branch: `master`
- Remote: `https://github.com/DeepthiDevindi/shortest-route-planner.git`
- Identity: `Deepthi Devindi <226458050+DeepthiDevindi@users.noreply.github.com>`
- No commit or push was performed.
- Existing work is preserved.

Recommended commit separation:

1. Day 3 route/API commit if not already committed.
2. Day 4 matrix implementation and tests.
3. Day 4 report and documentation.

Recommended Day 4 commit message:

`feat: implement validated directed road distance matrix service`

Day 5 can begin with Held–Karp over this stable matrix contract. The optimizer must consume integer-metre values, treat null unreachable entries explicitly, honor the fixed start and free-end policy, and never add a return cost.
