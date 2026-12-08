# ADR 0002: Directed Distance Matrix Strategy

Status: accepted 2026-12-08.

## Context

Day 4 requires a complete directed integer-metre road-distance matrix for one fixed start and up to 15 destinations. A matrix entry must be independently directed, and diagonal entries must be zero. Confirmed disconnected pairs must be distinguishable from infrastructure and routing-limit failures.

Valhalla 3.9.3's `/sources_to_targets` endpoint was evaluated against the production Sri Lanka graph and the isolated Day 3 OSM fixture. Native matrix responses agreed with point-to-point distances for tested one-way roads and returned kilometres plus correlated endpoint coordinates. Its `costmatrix` algorithm reported:

- Colombo Fort→Nugegoda: 10.383 km
- Nugegoda→Colombo Fort: 9.710 km
- Nugegoda→Maharagama: 5.067 km
- Forward/reverse one-way fixture pair: 466 m and 1,678 m

However, a source-to-target request to a genuinely unrelated coordinate can return HTTP 400 for Valhalla's maximum-distance limit rather than a reliable confirmed-disconnection representation. Native matrix behavior also does not expose whether hierarchy pruning was effectively disabled for each pair.

## Decision

Use bounded pairwise routing through the existing `/route` adapter as the Day 4 production matrix strategy. The public matrix service will generate every non-diagonal directed pair independently. It will preserve:

- `costing=auto`
- `shortest=true`
- `disable_hierarchy_pruning=true`
- Valhalla's existing coordinate correlation and 1,000 m snap limit
- Decimal half-up conversion to integer metres
- Shared HTTPX client lifecycle and downstream timeouts

The isolated fixture disproved native costmatrix suitability for this objective: `/sources_to_targets` returned 1,550 m for the short/slow-versus-long/fast route instead of the `/route` shortest result of 1,109 m, and native costmatrix reported the 105→106 and reverse fixture pairs symmetrically at 347 m while pairwise `/route` returned 221 m forward and 347 m reverse. Native Valhalla matrix therefore remains unsuitable for a distance-only asymmetric matrix. It may be reconsidered only if future live fixtures prove it reliably preserves shortest routing, direction, unreachable pairs and hierarchy-pruning semantics.

## Consequences

- The API is more dependent on individual route requests, but pair statuses match the existing point-to-point routing contract.
- `ROUTE_NOT_FOUND`, `LOCATION_NOT_ROUTABLE`, and excessive snapping are explicit unreachable/null pair states.
- Routing distance limits remain unresolved pair states rather than confirmed disconnected roads.
- Downtime, connection failures, invalid downstream responses, and matrix deadlines are dependency failures, not unreachable-road classifications.
- The pairwise matrix is bounded by four concurrent requests, a 60-second matrix deadline, and 15 destinations.
- Identical coordinate pairs are a documented zero-distance policy for different IDs. Diagonal entries are always zero.
- A bounded in-memory cache is keyed by ordered directed coordinates and routing/dataset/configuration metadata.

No Held–Karp or OR-Tools optimization is implemented in this decision.
