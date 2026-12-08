# Accuracy Requirements

All optimization inputs are integer metres. Each result must identify exact or heuristic status. `distance` costs must be used for road distance; Valhalla travel time is never an optimization objective. Directed source-destination pairs are mandatory because one-way roads and legal restrictions make reverse distances potentially different.

Unreachable pairs must be returned or treated as hard errors; production code must never replace them with straight-line values. Matrix and route geometry must use the same costing profile, vehicle type and routing options.

The Valhalla 3.9.3 route contract requests `costing=auto`, `costing_options.auto.shortest=true` and `disable_hierarchy_pruning=true`. Official documentation says `shortest` removes time and other costing weights, but alone can still produce suboptimal results due to hierarchy culling. Disabling culling permits a shortest-route search only while the bee-line distance between waypoints is within Valhalla's configured maximum; exceeding that limit causes Valhalla to ignore the option. This project configures a 500,000 m limit and has live controlled comparisons documented in `docs/DAY_02_REPORT.md`, but does not claim global mathematical optimality.

Valhalla returns route length in kilometers and an encoded polyline6 geometry. The backend rounds the reported kilometre value to integer metres for downstream use. The conversion does not increase source precision: numerical quantization and matrix/route agreement must be measured against the selected Valhalla build. Unit tests validate parsing and request options; live route and controlled independent-distance results are in `docs/DAY_02_REPORT.md`.

The tile-build script sets `service_limits.max_distance_disable_hierarchy_culling` to 500,000 metres (Valhalla checks bee-line distance between waypoints) and restarts the service to apply it. This covers Sri Lanka pairwise separations. Starting a fresh container without running the script leaves Valhalla's default limit at zero, so requests asking to disable hierarchy culling may be ignored. Distances beyond the configured threshold are not covered by the no-culling request.

Valhalla's matrix endpoint can return directed source-to-target distances and durations, with unreachable pairs represented as null; it does not return route geometry for every pair. This project has not implemented its matrix service yet. When added, matrix distance-only behavior and parity with point-to-point routing must be verified against a live Sri Lankan graph. Do not mix matrix and route options or infer reverse-direction distance.

## Public point-to-point route

`POST /api/v1/routing/route` accepts a fixed origin and destination in latitude/longitude form and always requests Valhalla `auto` costing with `shortest=true` and `disable_hierarchy_pruning=true`. Callers cannot select time costing or supply Valhalla options. The API marks optimality `unverified` because the engine does not expose whether hierarchy pruning was effectively disabled for an individual request and a route result is not a proof of global optimality.

The configured Sri Lanka no-culling threshold is 500,000 m. It is the deployment's configured value, not a per-request Valhalla confirmation; Valhalla may ignore the option for bee-line waypoint distances beyond its configured limit. The current service configuration was verified in the Day 2 report. Route results remain explicitly unverified.

Valhalla's `/route` response supplies correlated endpoint coordinates but not a snap-distance field. The API computes the geodesic offset between each requested coordinate and Valhalla's returned correlated coordinate, labels the calculation method in response metadata, and rejects offsets above the configured 1,000 m threshold. This offset is only a coordinate-snap diagnostic; it is never used as a route-distance fallback.

Valhalla's encoded polyline6 shapes are decoded and range-checked, consecutive duplicates are removed, and the first/last coordinates are checked against the correlated endpoints. GeoJSON positions are emitted as `[longitude, latitude]`. Route distance uses Valhalla's `summary.length` in kilometres and decimal half-up conversion to integer metres. Values below the supported integer-metre precision are rejected. The conversion does not increase Valhalla's source precision.

An isolated deterministic OSM fixture exercises the same pinned Valhalla engine against a short, slow residential road and a longer, faster primary road, one-way connectivity, alternative legal paths and a disconnected component. An independent Dijkstra calculation confirms the fixture's distance-optimal path; test evidence and command are recorded in `docs/DAY_03_REPORT.md`.

## Directed matrix

The Day 4 matrix uses pairwise calls to the validated `/route` adapter rather than native `/sources_to_targets`. This preserves the existing integer-metre, snap, direction and structured-error behavior. Native matrix evaluation showed live Valhalla cost-matrix agreement for several Sri Lankan pairs and one-way roads, but unrelated endpoint coordinates can return a routing-distance-limit HTTP 400 instead of a dependable unreachable-road representation.

Every non-diagonal matrix pair is calculated independently. Diagonal entries are zero, identical-coordinate locations are zero between IDs, and confirmed road-disconnection statuses use null distance entries. Routing-limit pairs are unresolved, not disconnected. Infrastructure and timeout errors are returned as structured dependency failures.

The matrix cache is keyed by ordered directed coordinates, not by an unordered pair. It includes dataset, engine version, culling limit and snap-limit metadata. It has configurable size and TTL limits and never caches infrastructure failures.
