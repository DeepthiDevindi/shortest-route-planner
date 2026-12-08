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

## Future Day 4 distance-matrix contract

The matrix is not implemented in Day 3. The next service should preserve the same directed automobile/distance-only routing profile and explicit accuracy limits:

- Request separate `sources` and `targets` arrays of stable point IDs and coordinates; do not assume the matrix is symmetric.
- Return each source-target pair with its IDs, status, and integer-metre road distance. An unreachable pair must be explicitly unavailable/null, never replaced with a straight-line distance.
- Preserve `auto`, shortest-distance settings, dataset/engine metadata, and the same snap/optimality caveats. Matrix responses need not include per-pair geometry.
- Bound source, target, and total pair counts; validate the same coordinate, region, and snapping constraints as the route endpoint.
- Consumers must treat `A → B` and `B → A` as independent values and handle unreachable pairs before optimization.
