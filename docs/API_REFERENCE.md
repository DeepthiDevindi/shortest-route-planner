# Routing API reference

The interactive contract is available at `/docs`; the generated OpenAPI document is `/openapi.json`.

## Point-to-point route

`POST /api/v1/routing/route`

Calculates a shortest-distance automobile road route between two Sri Lankan coordinates. The supported region currently uses a coarse bounding box (latitude 5.5–10.1, longitude 79.3–82.1); being inside the box does not guarantee road coverage.

### Request

```json
{
  "origin": {
    "latitude": 6.8699688,
    "longitude": 79.8882835
  },
  "destination": {
    "latitude": 6.8472783,
    "longitude": 79.9266082
  }
}
```

Both coordinates are required, finite numbers in geographic ranges. Extra request fields are rejected. The service fixes Valhalla `costing=auto`, `shortest=true`, and `disable_hierarchy_pruning=true`; callers cannot select another vehicle, cost objective, departure time, or engine option. Identical endpoints are invalid. The maximum body size is 8 KiB.

### Successful response

The following response was captured from the live Valhalla 3.9.3 service for the one-way road pair documented in the [Day 2 report](DAY_02_REPORT.md). Coordinates in GeoJSON use `[longitude, latitude]`, unlike the request object's named fields.

```json
{
  "status": "ok",
  "origin": {"latitude": 6.9232812, "longitude": 79.84563},
  "destination": {"latitude": 6.9272155, "longitude": 79.8441735},
  "snapped_origin": {"latitude": 6.923281, "longitude": 79.84563},
  "snapped_destination": {"latitude": 6.927215, "longitude": 79.844173},
  "origin_snap_distance_meters": 0.022,
  "destination_snap_distance_meters": 0.078,
  "distance_meters": 466,
  "distance_kilometers": 0.466,
  "geometry": {
    "type": "LineString",
    "coordinates": [
      [79.84563, 6.923281],
      [79.845489, 6.923633],
      [79.845246, 6.924171],
      [79.845143, 6.924431],
      [79.845042, 6.924722],
      [79.844866, 6.925235],
      [79.844746, 6.925589],
      [79.84459, 6.926056],
      [79.84436, 6.92673],
      [79.844269, 6.926986],
      [79.844174, 6.927216]
    ]
  },
  "routing": {
    "engine": "Valhalla",
    "engine_version": "3.9.3",
    "vehicle_profile": "auto",
    "objective": "shortest_road_distance",
    "shortest_requested": true,
    "hierarchy_pruning_disabled_requested": true,
    "configured_hierarchy_culling_limit_meters": 500000,
    "hierarchy_pruning_effective": null,
    "dataset_identifier": "geofabrik-sri-lanka-261206",
    "snap_distance_method": "great-circle offset from requested coordinate to Valhalla correlated coordinate",
    "optimality_status": "unverified",
    "optimality_note": "Valhalla distance-only costing and shortest-route options were requested. Global road-level optimality is not verified; the effective hierarchy-pruning state is not returned by Valhalla. Culling may apply beyond the configured service limit."
  }
}
```

Distance is Valhalla's route-summary length in kilometres converted to integer metres using decimal half-up rounding. It is road distance, not a straight-line estimate. The source summary precision is retained as-is; values that round below one metre are rejected.

Valhalla does not include snap distance in its route response. Each reported snap offset is calculated as the great-circle distance from the requested coordinate to Valhalla's returned correlated coordinate. This is diagnostic displacement only, not a distance fallback. Snaps over the configured 1,000 m limit fail the request.

The returned LineString is decoded from Valhalla polyline6 geometry, checked for valid coordinates, duplicate consecutive positions are removed, and its endpoints must be within 100 m of the correlated locations. Geometry is capped at 50,000 positions.

`configured_hierarchy_culling_limit_meters` reports the deployment setting, not a per-request engine attestation. `hierarchy_pruning_effective` remains `null` because Valhalla does not report the effective per-route state. `optimality_status` is therefore always `unverified`; no global mathematical-optimality guarantee is made.

### Errors

All errors use `{"error":{"code":"...","message":"...","details":null}}`. Request validation may populate `details` with field-level validation information, with submitted values omitted.

| HTTP | Error code(s) | Meaning |
|---|---|---|
| 413 | `REQUEST_TOO_LARGE` | Request body exceeds 8 KiB. |
| 422 | `INVALID_COORDINATES`, `INVALID_REQUEST`, `UNSUPPORTED_ROUTING_OPTIONS` | Missing, invalid, non-finite, or unsupported request fields/options. |
| 422 | `OUTSIDE_SUPPORTED_REGION` | A coordinate is outside the configured Sri Lanka bounds. |
| 422 | `LOCATION_NOT_ROUTABLE`, `EXCESSIVE_SNAPPING_DISTANCE` | Valhalla cannot snap an endpoint or the snap exceeds 1,000 m. |
| 422 | `ROUTING_LIMIT_EXCEEDED` | Valhalla's configured maximum route-distance limit was exceeded. |
| 404 | `ROUTE_NOT_FOUND` | No connected road route was found. |
| 502 | `INVALID_ROUTING_RESPONSE` | The routing engine returned malformed, incomplete, or unusable route data. |
| 503 | `ROUTING_UNAVAILABLE` | Valhalla could not be reached or returned a server failure. |
| 504 | `ROUTING_TIMEOUT` | The route request exceeded its time limit. |
| 500 | `INTERNAL_ERROR` | An unexpected API error occurred. |

## Day 4 distance-matrix contract

Implemented in Day 4 at `POST /api/v1/routing/matrix`.

The request contains a fixed `start` and 1–15 ordered `destinations`. Each location requires a unique non-empty ID and has latitude/longitude plus an optional name. Extra fields are rejected. Duplicate IDs return HTTP 422.

```json
{
  "start": {
    "id": "start",
    "latitude": 6.9337271,
    "longitude": 79.8500803
  },
  "destinations": [
    {
      "id": "destination_1",
      "latitude": 6.8699688,
      "longitude": 79.8882835
    },
    {
      "id": "destination_2",
      "latitude": 6.8472783,
      "longitude": 79.9266082
    }
  ]
}
```

The response preserves supplied location order. Index 0 is the fixed start. Distances are directed integer metres. Diagonal entries are zero. A different ID at the exact same coordinate is defined as a zero-distance pair. Unreachable entries use JSON `null` and explicit pair status; they are never replaced by straight-line distance or fabricated values.

The matrix uses pairwise Valhalla `/route` requests. Matrix concurrency is bounded to four in the default configuration, and the matrix deadline is 60 seconds. A 16-location matrix contains 256 entries and 240 directed non-diagonal pairs. Cache hits/misses, successful, unreachable, unresolved and infrastructure-error counts are reported.

The native `/sources_to_targets` response was evaluated but not selected for production Day 4. It returned live cost-matrix distances matching tested point-to-point values, including one-way asymmetry, but unrelated coordinates can produce HTTP 400 for routing-distance limits instead of a reliable confirmed-disconnection response.
